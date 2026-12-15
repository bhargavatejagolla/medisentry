from __future__ import annotations

import math
import re
import unicodedata

from ..ocr.contracts import OCRDocumentResult
from ..ocr.preprocessing import PreprocessedPage
from .schemas import BoundingBox, NormalizedOCRBlock


def normalize_ocr_text(raw: str) -> str:
    """Normalize Unicode/whitespace without altering clinical numbers, units, or punctuation."""
    text = unicodedata.normalize("NFKC", raw)
    # Collapse horizontal whitespace while preserving line structure.
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return text.strip()


def _clamp_box(
    x_min: int,
    y_min: int,
    x_max: int,
    y_max: int,
    *,
    max_w: int,
    max_h: int,
    space: str,
    approximate: bool,
) -> BoundingBox:
    cx1 = max(0, min(x_min, max_w)) if max_w > 0 else max(0, x_min)
    cy1 = max(0, min(y_min, max_h)) if max_h > 0 else max(0, y_min)
    cx2 = max(cx1, min(x_max, max_w)) if max_w > 0 else max(cx1, x_max)
    cy2 = max(cy1, min(y_max, max_h)) if max_h > 0 else max(cx1, y_max)
    return BoundingBox(
        x_min=cx1,
        y_min=cy1,
        x_max=cx2,
        y_max=cy2,
        coordinate_space="original_page_pixels" if space == "original_page_pixels" else "processed_image_pixels",
        approximate=approximate,
    )


def _inverse_deskew_box(
    box: BoundingBox,
    *,
    width: int,
    height: int,
    skew_angle_deg: float,
) -> BoundingBox:
    if width <= 0 or height <= 0 or abs(skew_angle_deg) < 0.01:
        return BoundingBox(
            x_min=box.x_min,
            y_min=box.y_min,
            x_max=box.x_max,
            y_max=box.y_max,
            coordinate_space="original_page_pixels",
            approximate=False,
        )
    # Inverse rotation around image center: cv2.getRotationMatrix2D rotated by +skew_angle_deg.
    rad = math.radians(skew_angle_deg)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    cx, cy = width / 2.0, height / 2.0
    corners = [
        (box.x_min, box.y_min),
        (box.x_max, box.y_min),
        (box.x_max, box.y_max),
        (box.x_min, box.y_max),
    ]
    orig_pts: list[tuple[float, float]] = []
    for px, py in corners:
        dx = px - cx
        dy = py - cy
        ox = cx + dx * cos_a - dy * sin_a
        oy = cy + dx * sin_a + dy * cos_a
        orig_pts.append((ox, oy))
    xs = [p[0] for p in orig_pts]
    ys = [p[1] for p in orig_pts]
    return _clamp_box(
        int(round(min(xs))),
        int(round(min(ys))),
        int(round(max(xs))),
        int(round(max(ys))),
        max_w=width,
        max_h=height,
        space="original_page_pixels",
        approximate=True,
    )


def normalize_ocr_document(
    ocr_result: OCRDocumentResult,
    pages_meta: dict[int, PreprocessedPage] | None = None,
) -> list[NormalizedOCRBlock]:
    """Normalize OCR blocks across providers, preserving raw text, reading order, and coordinate mapping."""
    normalized: list[NormalizedOCRBlock] = []
    seen_keys: set[tuple[int, str, tuple[int, int, int, int]]] = set()

    for page in ocr_result.pages:
        meta = pages_meta.get(page.page_number) if pages_meta else None
        page_w = meta.width if meta else 0
        page_h = meta.height if meta else 0
        skew_deg = meta.quality.skew_angle if meta else 0.0
        has_deskew = bool(meta and any(t.startswith("deskew_") for t in meta.transformations_applied))
        has_exif_rot = bool(meta and meta.quality.rotation_detected != 0)

        for idx, blk in enumerate(page.blocks):
            raw = blk.text
            norm = normalize_ocr_text(raw)
            if not norm:
                continue

            raw_box = blk.bounding_box if len(blk.bounding_box) >= 4 else [0, 0, 0, 0]
            x1, y1, x2, y2 = (int(raw_box[0]), int(raw_box[1]), int(raw_box[2]), int(raw_box[3]))
            if x2 < x1:
                x1, x2 = x2, x1
            if y2 < y1:
                y1, y2 = y2, y1

            dedup_key = (page.page_number, norm, (x1, y1, x2, y2))
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            proc_box = _clamp_box(
                x1,
                y1,
                x2,
                y2,
                max_w=page_w,
                max_h=page_h,
                space="processed_image_pixels",
                approximate=False,
            )

            if has_deskew and page_w > 0 and page_h > 0:
                orig_box = _inverse_deskew_box(
                    proc_box,
                    width=page_w,
                    height=page_h,
                    skew_angle_deg=skew_deg,
                )
            elif has_exif_rot:
                orig_box = BoundingBox(
                    x_min=proc_box.x_min,
                    y_min=proc_box.y_min,
                    x_max=proc_box.x_max,
                    y_max=proc_box.y_max,
                    coordinate_space="original_page_pixels",
                    approximate=True,
                )
            else:
                orig_box = BoundingBox(
                    x_min=proc_box.x_min,
                    y_min=proc_box.y_min,
                    x_max=proc_box.x_max,
                    y_max=proc_box.y_max,
                    coordinate_space="original_page_pixels",
                    approximate=False,
                )

            conf = blk.confidence
            if conf is not None:
                conf = max(0.0, min(1.0, float(conf)))

            normalized.append(
                NormalizedOCRBlock(
                    block_id=f"page-{page.page_number}-block-{idx:03d}",
                    page_number=page.page_number,
                    raw_text=raw,
                    normalized_text=norm,
                    bounding_box=orig_box,
                    processed_bounding_box=proc_box,
                    ocr_confidence=conf,
                    reading_order=blk.reading_order,
                    source_engine=ocr_result.engine_name,
                    engine_version=ocr_result.engine_version,
                    model_version=ocr_result.model_version,
                    preprocessing_profile=ocr_result.preprocessing_profile,
                )
            )

    return normalized
