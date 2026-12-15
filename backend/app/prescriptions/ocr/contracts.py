from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from .preprocessing import PreprocessedDocument

OCRErrorCode = Literal[
    "ENGINE_NOT_INSTALLED",
    "ENGINE_INITIALIZATION_FAILED",
    "UNSUPPORTED_LANGUAGE",
    "PAGE_RENDER_FAILED",
    "OCR_TIMEOUT",
    "OCR_OUT_OF_MEMORY",
    "OCR_EMPTY_RESULT",
    "OCR_PROVIDER_ERROR",
]

OCRPageStatus = Literal["completed", "empty", "failed", "requires_review", "not_processed"]
OCRDocumentStatus = Literal["completed", "partial_failure", "failed", "empty"]


class OCRProviderError(RuntimeError):
    """Sanitized, structured OCR failure (must never contain PHI or prescription text)."""

    def __init__(
        self,
        code: OCRErrorCode,
        sanitized_message: str,
        *,
        retryable: bool = False,
    ) -> None:
        super().__init__(sanitized_message)
        self.code = code
        self.sanitized_message = sanitized_message
        self.retryable = retryable


@dataclass(frozen=True, slots=True)
class OCRTextBlock:
    text: str
    confidence: float | None
    bounding_box: list[int]  # [x1, y1, x2, y2]
    page_number: int
    reading_order: int
    block_type: Literal["text", "line", "word"] = "line"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class OCRPageResult:
    page_number: int
    blocks: list[OCRTextBlock]
    full_text: str
    mean_confidence: float | None
    processing_time_ms: int
    status: OCRPageStatus
    error_code: OCRErrorCode | None = None
    error_message: str | None = None


@dataclass(frozen=True, slots=True)
class OCRDocumentResult:
    document_id: str
    engine_name: str
    engine_version: str
    model_version: str | None
    preprocessing_profile: str
    pages: list[OCRPageResult]
    status: OCRDocumentStatus
    total_processing_time_ms: int


class OCRProvider(Protocol):
    engine_name: str

    def is_available(self) -> bool: ...

    def get_versions(self) -> tuple[str, str | None]: ...

    def process_document(
        self,
        doc: PreprocessedDocument,
        *,
        language: str = "en",
        page_timeout_seconds: float = 30.0,
    ) -> OCRDocumentResult: ...


def aggregate_document_status(pages: list[OCRPageResult]) -> OCRDocumentStatus:
    """Derive document-level OCR status without hiding partial page failures."""
    if not pages:
        return "empty"
    statuses = {p.status for p in pages}
    if statuses == {"failed"}:
        return "failed"
    if "failed" in statuses or "not_processed" in statuses:
        return "partial_failure"
    if statuses == {"empty"}:
        return "empty"
    return "completed"
