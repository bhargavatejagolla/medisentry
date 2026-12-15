from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import cv2
import numpy as np

QualityStatus = Literal["good", "acceptable", "poor", "unusable"]
PreprocessingProfile = Literal["original", "basic", "enhanced", "document_scan"]


@dataclass(frozen=True, slots=True)
class PageQualityReport:
    """Image suitability metrics for OCR (never a clinical confidence score)."""

    page_number: int
    width: int
    height: int
    dpi: int | None
    rotation_detected: int
    blur_score: float
    contrast_score: float
    skew_angle: float
    is_blank: bool
    is_cropped: bool
    quality_status: QualityStatus
    quality_warnings: list[str] = field(default_factory=list)
    preprocessing_profile: PreprocessingProfile = "original"


def estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate dominant text skew angle in degrees within [-15, 15]."""
    if gray.size == 0:
        return 0.0
    # Invert so dark ink becomes foreground for minAreaRect.
    thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 50:
        return 0.0
    rect = cv2.minAreaRect(coords)
    angle = float(rect[-1])
    if angle < -45.0:
        angle = -(90.0 + angle)
    else:
        angle = -angle
    # Normalize near-90/0 ambiguity and clamp to safe deskew range.
    if abs(angle) > 45.0:
        angle = 0.0
    if abs(angle) > 15.0:
        return 0.0
    return round(angle, 2)


def assess_page_quality(
    image: np.ndarray,
    *,
    page_number: int,
    dpi: int | None = None,
    rotation_detected: int = 0,
    skew_angle: float | None = None,
    profile: PreprocessingProfile = "original",
) -> PageQualityReport:
    """Compute objective image quality metrics without modifying the source image."""
    if image.ndim == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    else:
        gray = image

    height, width = int(gray.shape[0]), int(gray.shape[1])
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    contrast_score = float(gray.std())
    computed_skew = estimate_skew_angle(gray) if skew_angle is None else float(skew_angle)

    # Blank check: near-uniform brightness and negligible ink variance.
    ink_ratio = float(np.mean(gray < 235))
    is_blank = contrast_score < 4.0 and ink_ratio < 0.002

    # Cropped border check: dark ink touching outer 2px margins.
    border_dark = False
    if height > 10 and width > 10:
        top = float(np.mean(gray[:2, :] < 120))
        bottom = float(np.mean(gray[-2:, :] < 120))
        left = float(np.mean(gray[:, :2] < 120))
        right = float(np.mean(gray[:, -2:] < 120))
        border_dark = max(top, bottom, left, right) > 0.25

    warnings: list[str] = []
    if is_blank:
        warnings.append("page_appears_blank")
    if width < 600 or height < 600:
        warnings.append("low_resolution")
    if dpi is not None and dpi < 150:
        warnings.append("low_dpi")
    if blur_score < 45.0 and not is_blank:
        warnings.append("blurry_image")
    if contrast_score < 18.0 and not is_blank:
        warnings.append("low_contrast")
    if abs(computed_skew) >= 3.0:
        warnings.append("skewed_text")
    if border_dark:
        warnings.append("possible_cropped_border")

    if is_blank or width < 100 or height < 100:
        status: QualityStatus = "unusable"
    elif blur_score < 25.0 or contrast_score < 12.0 or (width < 400 and height < 400):
        status = "poor"
    elif warnings:
        status = "acceptable"
    else:
        status = "good"

    return PageQualityReport(
        page_number=page_number,
        width=width,
        height=height,
        dpi=dpi,
        rotation_detected=rotation_detected,
        blur_score=round(blur_score, 2),
        contrast_score=round(contrast_score, 2),
        skew_angle=round(computed_skew, 2),
        is_blank=is_blank,
        is_cropped=border_dark,
        quality_status=status,
        quality_warnings=warnings,
        preprocessing_profile=profile,
    )
