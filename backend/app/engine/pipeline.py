"""Orchestrates the full assessment pipeline. Pure Python."""
from __future__ import annotations

from ..domain.enums import Severity
from ..domain.reference import ReferenceData
from ..domain.schemas import (
    Alert,
    AssessmentResponse,
    AssessmentSummary,
    Patient,
)
from .explainer import ProseFormatter, explain
from .polypharmacy import review_polypharmacy
from .prioritizer import prioritize
from .reconciler import reconcile
from .resolver import MedicationResolver
from .safety import (
    check_contraindications,
    check_duplicates,
    check_interactions,
    check_renal,
)


def run_assessment(
    patient: Patient,
    reference: ReferenceData,
    prose_formatter: ProseFormatter | None = None,
) -> AssessmentResponse:
    resolver = MedicationResolver(reference)
    resolved = [
        resolver.resolve(med, idx) for idx, med in enumerate(patient.medications)
    ]

    rec = reconcile(patient.medications, resolved)

    alerts: list[Alert] = []
    alerts += check_interactions(reference, patient, rec.active_resolved)
    alerts += check_renal(reference, patient, rec.active_resolved)
    alerts += check_contraindications(reference, patient, rec.active_resolved)
    alerts += check_duplicates(reference, rec)

    poly = review_polypharmacy(reference, patient, rec.active_resolved, alerts)

    alerts = prioritize(alerts, patient)
    alerts = [explain(a, prose_formatter=prose_formatter) for a in alerts]

    summary = AssessmentSummary(
        total_medications=len(patient.medications),
        total_alerts=len(alerts),
        high=sum(1 for a in alerts if a.severity == Severity.HIGH),
        moderate=sum(1 for a in alerts if a.severity == Severity.MODERATE),
        low=sum(1 for a in alerts if a.severity == Severity.LOW),
        review_recommended=sum(
            1 for a in alerts if a.severity == Severity.REVIEW_RECOMMENDED
        ),
        unresolved_medications=len(rec.unresolved),
    )

    return AssessmentResponse(
        patient_id=str(patient.id),
        reference_version=reference.version,
        alerts=alerts,
        unresolved_medications=[r for r in resolved if r.med_id is None],
        summary=summary,
        polypharmacy_review=poly,
    )
