from __future__ import annotations

from datetime import UTC, datetime

from .schemas import PrescriptionEvidencePack, ReferencePassage

# Governed local reference store (approved clinical abbreviations & reconciliation rules).
# Completely isolated from backend/app/h4/ competition data.
_APPROVED_REFERENCES: list[tuple[frozenset[str], ReferencePassage]] = [
    (
        frozenset({"od", "bd", "bid", "tds", "tid", "qid", "hs", "sos", "prn", "frequency"}),
        ReferencePassage(
            reference_id="ref-abbr-freq-v1",
            source_name="MediSentry Governed Terminology Guide",
            source_location="internal://governance/terminology-guide/v1.0#section-2.1",
            version="1.0",
            publication_date="2026-01-15",
            licensing="MediSentry Internal Clinical Governance License (CC-BY-4.0)",
            clinical_applicability="Outpatient & inpatient prescription transcription review (India-first)",
            review_date="2026-12-01",
            expiry_date="2027-12-31",
            section="Section 2.1 — Prescription Frequency Abbreviations",
            passage="Standard Latin abbreviations (OD=once daily, BD/BID=twice daily, TDS/TID=three times daily, HS=at bedtime, SOS/PRN=as needed) must be confirmed against source text; ambiguous or smudged marks remain uncertain.",
            review_status="approved",
        ),
    ),
    (
        frozenset({"strength", "possible_strength_change", "dose", "mg", "mcg", "ml"}),
        ReferencePassage(
            reference_id="ref-recon-strength-v1",
            source_name="MediSentry Clinical Reconciliation Policy",
            source_location="internal://governance/reconciliation-policy/v1.0#section-4.2",
            version="1.0",
            publication_date="2026-01-15",
            licensing="MediSentry Internal Clinical Governance License (CC-BY-4.0)",
            clinical_applicability="Medication reconciliation strength vs dose disambiguation",
            review_date="2026-12-01",
            expiry_date="2027-12-31",
            section="Section 4.2 — Strength vs Dose & Intentional Changes",
            passage="Strength (e.g., 500 mg vs 850 mg) and dose (e.g., 1 tablet or 5 ml) are distinct clinical attributes. A strength difference from an existing record is classified as a possible intentional change requiring clinician review, never automatically as a medication error.",
            review_status="approved",
        ),
    ),
    (
        frozenset({"possible_restart", "discontinued", "historical"}),
        ReferencePassage(
            reference_id="ref-recon-hist-v1",
            source_name="MediSentry Clinical Reconciliation Policy",
            source_location="internal://governance/reconciliation-policy/v1.0#section-4.5",
            version="1.0",
            publication_date="2026-01-15",
            licensing="MediSentry Internal Clinical Governance License (CC-BY-4.0)",
            clinical_applicability="Longitudinal medication history & restart detection",
            review_date="2026-12-01",
            expiry_date="2027-12-31",
            section="Section 4.5 — Historical & Discontinued Medications",
            passage="Discontinued or historical medication records are not assumed to represent current active therapy; reappearance on a new prescription is flagged as a possible restart for clinician verification.",
            review_status="approved",
        ),
    ),
]


def retrieve_approved_references(pack: PrescriptionEvidencePack) -> list[ReferencePassage]:
    """Retrieve approved, unexpired, versioned local reference passages relevant to the evidence pack."""
    today_iso = datetime.now(UTC).date().isoformat()
    corpus_tokens: set[str] = set()
    for d in pack.draft_summaries:
        corpus_tokens.update(v.lower() for v in d.values())
    for f in pack.finding_summaries:
        corpus_tokens.update(v.lower() for v in f.values())
    text_blob = " ".join(corpus_tokens)

    matched: list[ReferencePassage] = []
    for keywords, passage in _APPROVED_REFERENCES:
        if passage.review_status != "approved":
            continue
        if passage.expiry_date < today_iso:
            continue
        if any(kw in text_blob for kw in keywords):
            matched.append(passage)
    return matched
