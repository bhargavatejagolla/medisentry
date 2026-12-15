# Phase 8.2.A — Environment & Dependency Audit

**Audit Date:** 2026-12-15  
**Scope:** Read-only inspection of Python runtime, hardware resources, installed packages, and system OCR binaries. Zero packages were installed or upgraded during this audit.

---

## 1. Hardware & Runtime Profile

| Dimension | Measured Value | Engineering Implication |
|---|---|---|
| **Operating System** | `Windows-11-10.0.26300-SP0 AMD64` | Windows 64-bit; system binaries (`tesseract.exe`) must be resolved via `PATH` or explicit config. |
| **Python Runtime** | `3.12.4` (`MSC v.1940 64 bit (AMD64)`) | Requires `cp312-win_amd64` wheels. |
| **Virtual Environment** | `backend\.venv` | Isolated project venv. |
| **CPU** | `12` physical cores / `16` logical cores | CPU-only inference; bound thread/worker count to avoid starving FastAPI/Next.js. |
| **Memory** | `15.65 GB` total RAM (`4.64 GB` available at audit time) | **Critical constraint:** `~4.6 GB` free headroom means OCR worker concurrency must be `1`, PDF rendering must be page-bounded, and heavy models must not be duplicated per request. |

---

## 2. Installed Python Packages & System Binaries

| Category | Package / Binary | Observed Status | Notes |
|---|---|---|---|
| **Image Processing** | `pillow` | `11.3.0` (Installed) | Ready for image decoding, EXIF orientation, grayscale/contrast, and safe temp rendering. |
| **Image Processing** | `opencv-python` | `4.10.0.84` (Installed) | Ready for blur/Laplacian variance, deskewing, adaptive thresholding/CLAHE. |
| **Image Processing** | `opencv-python-headless` | `4.11.0.86` (Installed) | Note: both `opencv-python` and `opencv-python-headless` are present in `.venv`. |
| **Numerics** | `numpy` | `2.5.5` (Installed) | **Compatibility risk:** `numpy 2.x` can break older `paddlepaddle` (`<3.0`) wheels that pin `numpy<2.0`. |
| **PDF Processing** | `pymupdf` (`fitz`) | `NOT_INSTALLED` | Recommended over `pdf2image` because it bundles MuPDF and requires **no Poppler binary**. |
| **PDF Processing** | `pdf2image` + `pdftoppm` | `NOT_INSTALLED` (`pdftoppm_bin: None`) | Avoid: requires external Poppler binaries on Windows. |
| **OCR Engine A** | `paddleocr` / `paddlepaddle` | `NOT_INSTALLED` | Needs Python 3.12 Windows CPU wheel (`paddlepaddle>=3.0.0` or compatible) verified against `numpy 2.5.5`. |
| **OCR Engine B** | `pytesseract` | `NOT_INSTALLED` | Python wrapper only; does **not** include the Tesseract binary. |
| **OCR System Binary** | `tesseract.exe` | `NOT_FOUND` (`PATH` and `Program Files` checked) | **System gap:** Tesseract OCR executable is not installed on this machine. |
| **Profiling & Testing** | `psutil` | `5.9.8` (Installed) | Ready for peak RSS memory and CPU utilization measurement in benchmark runner. |
| **Testing** | `pytest` | `9.2.0` (Installed) | Ready; `pytest-benchmark` is not installed (can measure reproducible latency via `time.perf_counter()` + `psutil`). |

---

## 3. Compatibility Risks & Dependency Decisions

1. **NumPy `2.5.5` vs `paddlepaddle` CPU Compatibility:**
   - Do **not** downgrade `numpy` blindly, as `pandas>=2.2` and `opencv-python-headless 4.11.0.86` are already working in `.venv`.
   - When installing `paddlepaddle` + `paddleocr`, verify `pip`/`uv` resolution without downgrading `fastapi`, `sqlalchemy`, `pydantic`, `numpy`, or `pandas`. If `paddlepaddle` conflicts with `numpy 2.5.5` on `win_amd64`, document the exact conflict and evaluate `paddlepaddle==3.x` CPU or `rapidocr-onnxruntime` (ONNX Runtime execution of PaddleOCR PP-OCRv4 models, which supports `numpy 2.x` cleanly on CPU with lower RAM footprint).
2. **Missing `tesseract.exe` System Binary:**
   - Installing `pytesseract` alone will raise `TesseractNotFoundError` (`ENGINE_NOT_INSTALLED`).
   - Either install Tesseract OCR for Windows (e.g., `winget install UB-Mannheim.TesseractOCR` or `tesseract-ocr-w64-setup`) and verify `tesseract --version` + `eng` language pack, or configure `TESSERACT_CMD` in `.env`.
3. **PDF Rendering Choice:**
   - Recommend **`pymupdf`** (`fitz`) as the single PDF inspection and selective page-rendering library: supports text-layer detection, page count, page dimensions, rotation metadata, and direct rasterization without Poppler.

---

## 4. Recommended Installation Plan (Pending Approval / Next Step)

- **PDF Support:** `pymupdf>=1.24,<1.26`
- **Tesseract Wrapper:** `pytesseract>=0.3.13` (+ Windows `tesseract.exe` binary with `eng` tessdata)
- **PaddleOCR CPU:** Test `paddlepaddle` + `paddleocr` compatibility in dry-run (`uv pip install --dry-run` or `pip install --dry-run`) against current `.venv` before committing; keep `fastapi`, `sqlalchemy`, `pydantic`, `numpy` untouched.
