from __future__ import annotations

from .schemas import PrescriptionEvidencePack, ReferencePassage

# Governed local reference store (approved clinical abbreviations & reconciliation rules).
# Completely isolated from backend/app/h4/ competition data.
_APPROVED_REFERENCES: list[tuple[frozenset[str], ReferencePassage]] = [
    (
        frozenset({"od", "bd", "bid", "tds", "tid", "qid", "hs", "sos", "prn", "frequency"}),
        ReferencePassage(
            reference_id="ref-abbr-freq-v1",
            source_name="MediSentry Governed Terminology Guide",
            version="1.0",
            section="Section 2.1 — Prescription Frequency Abbreviations",
            passage="Standard Latin abbreviations (OD=once daily, BD/BID=twice daily, TDS/TID=three times daily, HS=at bedtime, SOS/PRN=as needed) must be confirmed against source text; ambiguous or smudged marks remain uncertain.",
        ),
    ),
    (
        frozenset({"strength", "possible_strength_change", "dose", "mg", "mcg", "ml"}),
        ReferencePassage(
            reference_id="ref-recon-strength-v1",
            source_name="MediSentry Clinical Reconciliation Policy",
            version="1.0",
            section="Section 4.2 — Strength vs Dose & Intentional Changes",
            passage="Strength (e.g., 500 mg vs 850 mg) and dose (e.g., 1 tablet or 5 ml) are distinct clinical attributes. A strength difference from an existing record is classified as a possible intentional change requiring clinician review, never automatically as a medication error.",
        ),
    ),
    (
        frozenset({"possible_restart", "discontinued", "historical"}),
        ReferencePassage(
            reference_id="ref-recon-hist-v1",
            source_name="MediSentry Clinical Reconciliation Policy",
            version="1.0",
            section="Section 4.5 — Historical & Discontinued Medications",
            passage="Discontinued or historical medication records are not assumed to represent current active therapy; reappearance on a new prescription is flagged as a possible restart for clinician verification.",
        ),
    ),
]


def retrieve_approved_references(pack: PrescriptionEvidencePack) -> list[ReferencePassage]:
    """Retrieve approved, versioned local reference passages relevant to the evidence pack."""
    corpus_tokens: set[str] = set()
    for d in pack.draft_summaries:
        corpus_tokens.update(v.lower() for v in d.values())
    for f in pack.finding_summaries:
        corpus_tokens.update(v.lower() for v in f.values())
    text_blob = " ".join(corpus_tokens)

    matched: list[ReferencePassage] = []
    for keywords, passage in _APPROVED_REFERENCES:
        if any(kw in text_blob for kw in keywords):
            matched.append(passage)
    return matched
