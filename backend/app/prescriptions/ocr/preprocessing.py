from __future__ import annotations

import io
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import cv2
import numpy as np
from PIL import ExifTags, Image, ImageOps

from .quality import PageQualityReport, PreprocessingProfile, assess_page_quality, estimate_skew_angle

PageSourceType = Literal["pdf_text", "pdf_rendered", "image"]
PagePrepStatus = Literal["completed", "skipped_text_layer", "failed"]

DEFAULT_MAX_PAGES = 10
DEFAULT_MAX_PIXELS = 25_000_000
DEFAULT_RENDER_DPI = 200


@dataclass(frozen=True, slots=True)
class PreprocessedPage:
    page_number: int
    source_type: PageSourceType
    extracted_text_layer: str | None
    image_path: Path | None
    width: int
    height: int
    preprocessing_profile: PreprocessingProfile
    transformations_applied: list[str]
    quality: PageQualityReport
    processing_time_ms: int
    status: PagePrepStatus
    error_code: str | None = None
    error_message: str | None = None


@dataclass(slots=True)
class PreprocessedDocument:
    document_id: str
    content_type: str
    page_count: int
    pages: list[PreprocessedPage]
    temp_dir: Path
    warnings: list[str] = field(default_factory=list)

    def cleanup(self) -> None:
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir, ignore_errors=True)

    def __enter__(self) -> PreprocessedDocument:
        return self

    def __exit__(self, *_args: object) -> None:
        self.cleanup()


def _exif_rotation_degrees(img: Image.Image) -> int:
    exif = img.getexif()
    if not exif:
        return 0
    orientation_tag = next((k for k, v in ExifTags.TAGS.items() if v == "Orientation"), None)
    if orientation_tag is None:
        return 0
    val = exif.get(orientation_tag) if orientation_tag is not None else None
    return {3: 180, 6: 90, 8: 270}.get(int(val) if isinstance(val, int) else -1, 0)


def _apply_profile_to_rgb(
    rgb: np.ndarray,
    profile: PreprocessingProfile,
    *,
    skew_angle: float,
) -> tuple[np.ndarray, list[str]]:
    transforms: list[str] = []
    if profile == "original":
        return rgb, transforms

    out = rgb
    if profile == "basic":
        # Gentle contrast normalization preserving handwriting and decimal points.
        gray = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY)
        out = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
        transforms.append("grayscale_rgb")
        return out, transforms

    # enhanced & document_scan: gentle CLAHE on luminance, never harsh binary thresholding.
    gray = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    enhanced_gray = clahe.apply(gray)
    transforms.extend(["grayscale", "clahe_gentle"])

    if profile == "document_scan" and 1.0 <= abs(skew_angle) <= 15.0:
        h, w = enhanced_gray.shape[:2]
        center = (w / 2.0, h / 2.0)
        mat = cv2.getRotationMatrix2D(center, skew_angle, 1.0)
        enhanced_gray = cv2.warpAffine(
            enhanced_gray,
            mat,
            (w, h),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
        transforms.append(f"deskew_{skew_angle:.2f}deg")

    out = cv2.cvtColor(enhanced_gray, cv2.COLOR_GRAY2RGB)
    return out, transforms


def _process_rgb_page(
    rgb: np.ndarray,
    *,
    page_number: int,
    source_type: PageSourceType,
    dpi: int | None,
    rotation_detected: int,
    profile: PreprocessingProfile,
    temp_dir: Path,
    extracted_text_layer: str | None = None,
) -> PreprocessedPage:
    t0 = time.perf_counter()
    h, w = int(rgb.shape[0]), int(rgb.shape[1])
    if w * h > DEFAULT_MAX_PIXELS:
        scale = (DEFAULT_MAX_PIXELS / float(w * h)) ** 0.5
        new_w = max(1, int(w * scale))
        new_h = max(1, int(h * scale))
        rgb = cv2.resize(rgb, (new_w, new_h), interpolation=cv2.INTER_AREA)

    gray_pre = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    skew = estimate_skew_angle(gray_pre) if profile in {"enhanced", "document_scan"} else 0.0
    processed_rgb, transforms = _apply_profile_to_rgb(rgb, profile, skew_angle=skew)
    if rotation_detected:
        transforms.insert(0, f"exif_rotate_{rotation_detected}deg")

    quality = assess_page_quality(
        processed_rgb,
        page_number=page_number,
        dpi=dpi,
        rotation_detected=rotation_detected,
        skew_angle=skew,
        profile=profile,
    )

    out_path = temp_dir / f"page_{page_number:03d}_{uuid4().hex[:8]}.png"
    Image.fromarray(processed_rgb).save(out_path, format="PNG")
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    return PreprocessedPage(
        page_number=page_number,
        source_type=source_type,
        extracted_text_layer=extracted_text_layer,
        image_path=out_path,
        width=int(processed_rgb.shape[1]),
        height=int(processed_rgb.shape[0]),
        preprocessing_profile=profile,
        transformations_applied=transforms,
        quality=quality,
        processing_time_ms=elapsed_ms,
        status="completed",
    )


def preprocess_document_bytes(
    data: bytes,
    *,
    content_type: str,
    document_id: str = "unnamed",
    profile: PreprocessingProfile = "basic",
    max_pages: int = DEFAULT_MAX_PAGES,
    render_dpi: int = DEFAULT_RENDER_DPI,
    skip_text_layer_render: bool = False,
) -> PreprocessedDocument:
    """Convert PDF/JPEG/PNG bytes into ordered, quality-assessed temporary PNG pages.

    Original bytes are never mutated. Caller must call `.cleanup()` or use `with ...:`.
    """
    temp_dir = Path(tempfile.mkdtemp(prefix="medisentry_ocr_"))
    try:
        if not data:
            raise ValueError("Empty document payload")

        if content_type in {"image/jpeg", "image/png"}:
            with Image.open(io.BytesIO(data)) as raw_img:
                raw_img.load()
                rot = _exif_rotation_degrees(raw_img)
                oriented = ImageOps.exif_transpose(raw_img).convert("RGB")
                dpi_tuple = raw_img.info.get("dpi")
                dpi = int(dpi_tuple[0]) if isinstance(dpi_tuple, tuple) and dpi_tuple else None
                rgb = np.array(oriented)
            page = _process_rgb_page(
                rgb,
                page_number=1,
                source_type="image",
                dpi=dpi,
                rotation_detected=rot,
                profile=profile,
                temp_dir=temp_dir,
            )
            return PreprocessedDocument(
                document_id=document_id,
                content_type=content_type,
                page_count=1,
                pages=[page],
                temp_dir=temp_dir,
            )

        if content_type == "application/pdf":
            try:
                import pymupdf
                fitz: Any = pymupdf
            except ImportError as exc:
                raise RuntimeError("PDF_ENGINE_NOT_INSTALLED: PyMuPDF (fitz) is required for PDF preprocessing") from exc

            try:
                doc = fitz.open(stream=data, filetype="pdf")
            except Exception as exc:
                raise ValueError("CORRUPT_DOCUMENT: Unable to open PDF stream") from exc

            warnings: list[str] = []
            pages: list[PreprocessedPage] = []
            try:
                total_pages = len(doc)
                if total_pages == 0:
                    raise ValueError("CORRUPT_DOCUMENT: PDF has zero pages")
                if total_pages > max_pages:
                    warnings.append(f"page_count_capped_at_{max_pages}_of_{total_pages}")
                process_count = min(total_pages, max_pages)

                for idx in range(process_count):
                    page_num = idx + 1
                    t0 = time.perf_counter()
                    try:
                        pdf_page = doc.load_page(idx)
                        text_layer = (pdf_page.get_text("text") or "").strip() or None
                        if text_layer and skip_text_layer_render:
                            rect = pdf_page.rect
                            quality = PageQualityReport(
                                page_number=page_num,
                                width=int(rect.width),
                                height=int(rect.height),
                                dpi=None,
                                rotation_detected=int(pdf_page.rotation or 0),
                                blur_score=0.0,
                                contrast_score=0.0,
                                skew_angle=0.0,
                                is_blank=False,
                                is_cropped=False,
                                quality_status="good",
                                quality_warnings=[],
                                preprocessing_profile=profile,
                            )
                            pages.append(
                                PreprocessedPage(
                                    page_number=page_num,
                                    source_type="pdf_text",
                                    extracted_text_layer=text_layer,
                                    image_path=None,
                                    width=int(rect.width),
                                    height=int(rect.height),
                                    preprocessing_profile=profile,
                                    transformations_applied=["text_layer_extracted"],
                                    quality=quality,
                                    processing_time_ms=int((time.perf_counter() - t0) * 1000),
                                    status="skipped_text_layer",
                                )
                            )
                            continue

                        zoom = render_dpi / 72.0
                        pix = pdf_page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                        rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                        if pix.n == 1:
                            rgb = cv2.cvtColor(rgb, cv2.COLOR_GRAY2RGB)
                        pages.append(
                            _process_rgb_page(
                                rgb,
                                page_number=page_num,
                                source_type="pdf_text" if text_layer else "pdf_rendered",
                                dpi=render_dpi,
                                rotation_detected=int(pdf_page.rotation or 0),
                                profile=profile,
                                temp_dir=temp_dir,
                                extracted_text_layer=text_layer,
                            )
                        )
                    except Exception:
                        pages.append(
                            PreprocessedPage(
                                page_number=page_num,
                                source_type="pdf_rendered",
                                extracted_text_layer=None,
                                image_path=None,
                                width=0,
                                height=0,
                                preprocessing_profile=profile,
                                transformations_applied=[],
                                quality=PageQualityReport(
                                    page_number=page_num,
                                    width=0,
                                    height=0,
                                    dpi=None,
                                    rotation_detected=0,
                                    blur_score=0.0,
                                    contrast_score=0.0,
                                    skew_angle=0.0,
                                    is_blank=True,
                                    is_cropped=False,
                                    quality_status="unusable",
                                    quality_warnings=["page_render_failed"],
                                    preprocessing_profile=profile,
                                ),
                                processing_time_ms=int((time.perf_counter() - t0) * 1000),
                                status="failed",
                                error_code="PAGE_RENDER_FAILED",
                                error_message="Unable to render PDF page",
                            )
                        )
            finally:
                doc.close()

            return PreprocessedDocument(
                document_id=document_id,
                content_type=content_type,
                page_count=len(pages),
                pages=pages,
                temp_dir=temp_dir,
                warnings=warnings,
            )

        raise ValueError(f"Unsupported content type for preprocessing: {content_type}")
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
