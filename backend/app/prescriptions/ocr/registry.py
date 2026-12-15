from __future__ import annotations

from collections.abc import Callable

from app.core.config import get_settings

from .contracts import OCRProvider, OCRProviderError

ProviderFactory = Callable[[], OCRProvider]

_REGISTRY: dict[str, ProviderFactory] = {}


def register_ocr_provider(name: str, factory: ProviderFactory) -> None:
    _REGISTRY[name.strip().lower()] = factory


def list_registered_providers() -> list[str]:
    _ensure_defaults_registered()
    return sorted(_REGISTRY.keys())


def _ensure_defaults_registered() -> None:
    if "paddleocr" not in _REGISTRY:
        from .providers.paddle import PaddleOCRProvider

        register_ocr_provider("paddleocr", PaddleOCRProvider)
    if "tesseract" not in _REGISTRY:
        from .providers.tesseract import TesseractOCRProvider

        register_ocr_provider("tesseract", TesseractOCRProvider)


def get_ocr_provider(name: str | None = None) -> OCRProvider:
    _ensure_defaults_registered()
    selected = (name or get_settings().ocr_provider).strip().lower()
    factory = _REGISTRY.get(selected)
    if factory is None:
        raise OCRProviderError(
            "OCR_PROVIDER_ERROR",
            f"Unknown OCR provider configured: {selected}",
            retryable=False,
        )
    return factory()
