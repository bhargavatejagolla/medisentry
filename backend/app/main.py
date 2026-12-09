from pathlib import Path
from typing import Any

from fastapi import FastAPI

from .domain.reference import load_reference
from .domain.schemas import Patient
from .engine.pipeline import run_assessment
from .intelligence.groq_client import format_alert_prose

app = FastAPI(title="MediSentry API", version="0.1.0")

_REFERENCE = load_reference(
    Path(__file__).resolve().parent.parent / "data" / "reference"
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "reference_version": _REFERENCE.version}


@app.post("/assessments/preview")
def assess_preview(patient: Patient) -> dict[str, Any]:
    return run_assessment(
        patient,
        _REFERENCE,
        prose_formatter=format_alert_prose,
    ).model_dump()
