from __future__ import annotations

import re
from datetime import datetime

from .layout import PageLayoutResult, PageLine
from .rows import SegmentedMedicationRow
from .schemas import (
    BoundingBox,
    ExtractedField,
    FieldEvidence,
    FieldState,
    MedicationRowDraft,
    PrescriptionHeaderExtraction,
)

_RULE_VERSION = "8.3.0"

_STRENGTH_RE = re.compile(
    r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|g|iu|%)(?:\s*/\s*\d*(?:\.\d+)?\s*(?:ml|l|mg|g))?)\b",
    re.IGNORECASE,
)
_FORM_MAP = {
    "tab": "Tablet",
    "tabs": "Tablet",
    "tablet": "Tablet",
    "tablets": "Tablet",
    "cap": "Capsule",
    "caps": "Capsule",
    "capsule": "Capsule",
    "capsules": "Capsule",
    "syr": "Syrup",
    "syrup": "Syrup",
    "susp": "Suspension",
    "suspension": "Suspension",
    "inj": "Injection",
    "injection": "Injection",
    "drop": "Drops",
    "drops": "Drops",
    "cream": "Cream",
    "ointment": "Ointment",
    "oint": "Ointment",
    "gel": "Gel",
    "inhaler": "Inhaler",
}
_FORM_RE = re.compile(
    r"\b(" + "|".join(sorted(_FORM_MAP.keys(), key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_DOSE_RE = re.compile(
    r"\b(?:take\s+)?((?:\d+(?:\.\d+)?|one|two|three|half)\s+(?:tablet|tab|capsule|cap|ml|drop|puff|spoon)s?)\b",
    re.IGNORECASE,
)
_FREQ_RE = re.compile(
    r"\b(once\s+daily|twice\s+daily|thrice\s+daily|every\s+\d+\s+hours?|at\s+bedtime|OD|BD|BID|TDS|TID|QID|HS|SOS|PRN)\b",
    re.IGNORECASE,
)
_ROUTE_MAP = {
    "po": "Oral",
    "oral": "Oral",
    "orally": "Oral",
    "by mouth": "Oral",
    "iv": "Intravenous",
    "intravenous": "Intravenous",
    "im": "Intramuscular",
    "intramuscular": "Intramuscular",
    "sc": "Subcutaneous",
    "subcutaneous": "Subcutaneous",
    "topical": "Topical",
    "topically": "Topical",
    "ophthalmic": "Ophthalmic",
    "nasal": "Nasal",
    "inhaled": "Inhalation",
    "inhalation": "Inhalation",
}
_ROUTE_RE = re.compile(
    r"\b(" + "|".join(sorted(_ROUTE_MAP.keys(), key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(
    r"\b(?:for\s+)?(\d+\s+(?:day|days|week|weeks|month|months))\b",
    re.IGNORECASE,
)
_QUANTITY_RE = re.compile(
    r"\b(?:qty|quantity|dispense)\s*[:#]?\s*(\d+\s*(?:tablet|tab|capsule|cap|bottle|ml|strip)s?)\b",
    re.IGNORECASE,
)
_UNREADABLE_RE = re.compile(r"\b(?:unclear|unreadable|illegible)\b|\?{2,}", re.IGNORECASE)
_INSTR_TRAIL_RE = re.compile(r"\b(?:before\s+meals?|after\s+meals?|with\s+food|empty\s+stomach|if\s+needed)\b", re.IGNORECASE)


def _mean_conf(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    if not present:
        return None
    return round(sum(present) / len(present), 4)


def _make_evidence(
    lines: list[PageLine],
    *,
    raw_text: str,
    rule_id: str,
    span: tuple[int, int] | None = None,
) -> list[FieldEvidence]:
    if not lines:
        return []
    blocks = [b for ln in lines for b in ln.blocks]
    first_blk = blocks[0]
    return [
        FieldEvidence(
            source_page=lines[0].page_number,
            source_block_ids=[b.block_id for b in blocks],
            raw_text=raw_text,
            bounding_boxes=[ln.bounding_box for ln in lines],
            text_span=span,
            ocr_engine=first_blk.source_engine,
            ocr_version=first_blk.engine_version,
            preprocessing_profile=first_blk.preprocessing_profile,
            rule_id=rule_id,
            rule_version=_RULE_VERSION,
        )
    ]


def _missing_field(field_name: str) -> ExtractedField:
    return ExtractedField(
        field_name=field_name,
        status="missing",
        extraction_confidence=1.0,
        extraction_method="deterministic_rule",
    )


def _extract_labeled_line_value(
    lines: list[PageLine],
    pattern: re.Pattern[str],
    field_name: str,
    rule_id: str,
) -> ExtractedField:
    for ln in lines:
        m = pattern.search(ln.text)
        if m:
            val = m.group(1).strip()
            ocr_conf = _mean_conf([b.ocr_confidence for b in ln.blocks])
            if not val or _UNREADABLE_RE.search(val):
                return ExtractedField(
                    field_name=field_name,
                    raw_text=ln.text,
                    normalized_value=None,
                    status="unreadable",
                    ocr_confidence=ocr_conf,
                    extraction_confidence=0.3,
                    extraction_method="deterministic_label",
                    ambiguity_reasons=["unreadable_marker_in_field"],
                    evidence=_make_evidence([ln], raw_text=ln.text, rule_id=rule_id),
                )
            return ExtractedField(
                field_name=field_name,
                raw_text=val,
                normalized_value=val,
                status="extracted",
                ocr_confidence=ocr_conf,
                extraction_confidence=0.9,
                extraction_method="deterministic_label",
                evidence=_make_evidence([ln], raw_text=val, rule_id=rule_id, span=m.span(1)),
            )
    return _missing_field(field_name)


def extract_prescription_header(
    page_layouts: list[PageLayoutResult],
    *,
    page_count: int,
) -> PrescriptionHeaderExtraction:
    all_lines = [ln for pl in page_layouts for ln in pl.lines]
    header_lines = [
        ln for ln in all_lines
        if ln.region_type in {"header", "patient_info", "prescriber_info", "date_info", "signature_stamp"}
    ]

    patient_name = _extract_labeled_line_value(
        header_lines,
        re.compile(r"patient(?:\s*name)?\s*:\s*([^|\n]+?)(?=\s+(?:date|id|age|rx)\s*:|$)", re.IGNORECASE),
        "patient_name",
        "header.patient_name.v1",
    )
    patient_id = _extract_labeled_line_value(
        header_lines,
        re.compile(r"(?:patient\s*id|mrn|uhid|rx\s*id)\s*:\s*([A-Za-z0-9_-]+)", re.IGNORECASE),
        "patient_identifier",
        "header.patient_id.v1",
    )
    prescriber = _extract_labeled_line_value(
        header_lines,
        re.compile(r"(?:prescriber|doctor|dr\.?)\s*[:.]?\s*([A-Za-z][A-Za-z\s.]{1,60})", re.IGNORECASE),
        "prescriber_name",
        "header.prescriber.v1",
    )
    reg_no = _extract_labeled_line_value(
        header_lines,
        re.compile(r"(?:reg\.?\s*no\.?|mci|license)\s*[:#]?\s*([A-Za-z0-9/-]+)", re.IGNORECASE),
        "registration_number",
        "header.reg_no.v1",
    )
    facility = _missing_field("facility")
    for ln in header_lines:
        if ln.region_type == "header" and re.search(r"\b(?:clinic|hospital|medical)\b", ln.text, re.IGNORECASE):
            facility = ExtractedField(
                field_name="facility",
                raw_text=ln.text,
                normalized_value=ln.text.split(" - ")[0].strip(),
                status="extracted",
                ocr_confidence=_mean_conf([b.ocr_confidence for b in ln.blocks]),
                extraction_confidence=0.85,
                extraction_method="deterministic_heading",
                evidence=_make_evidence([ln], raw_text=ln.text, rule_id="header.facility.v1"),
            )
            break

    # Date extraction with explicit DD/MM vs MM/DD ambiguity preservation.
    rx_date = _missing_field("prescription_date")
    date_re = re.compile(
        r"(?:date\s*:\s*)?(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        re.IGNORECASE,
    )
    for ln in header_lines:
        m = date_re.search(ln.text)
        if m:
            raw_d = m.group(1).strip()
            ocr_conf = _mean_conf([b.ocr_confidence for b in ln.blocks])
            slash_match = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})$", raw_d)
            if slash_match:
                p1, p2 = int(slash_match.group(1)), int(slash_match.group(2))
                if p1 <= 12 and p2 <= 12 and p1 != p2:
                    rx_date = ExtractedField(
                        field_name="prescription_date",
                        raw_text=raw_d,
                        normalized_value=None,
                        status="uncertain",
                        ocr_confidence=ocr_conf,
                        extraction_confidence=0.5,
                        extraction_method="deterministic_date",
                        ambiguity_reasons=["ambiguous_date_format_dd_mm_vs_mm_dd"],
                        evidence=_make_evidence([ln], raw_text=raw_d, rule_id="header.date.v1", span=m.span(1)),
                    )
                    break
            norm_d = raw_d
            for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
                try:
                    norm_d = datetime.strptime(raw_d, fmt).date().isoformat()
                    break
                except ValueError:
                    continue
            rx_date = ExtractedField(
                field_name="prescription_date",
                raw_text=raw_d,
                normalized_value=norm_d,
                status="extracted",
                ocr_confidence=ocr_conf,
                extraction_confidence=0.92,
                extraction_method="deterministic_date",
                evidence=_make_evidence([ln], raw_text=raw_d, rule_id="header.date.v1", span=m.span(1)),
            )
            break

    sig_present = any(ln.region_type == "signature_stamp" for ln in all_lines)
    identity_warning = (
        "Patient name not detected on prescription; confirm identity before verification."
        if patient_name.status != "extracted"
        else "Verify extracted patient name against the active patient chart."
    )

    return PrescriptionHeaderExtraction(
        patient_name=patient_name,
        patient_identifier=patient_id,
        prescription_date=rx_date,
        prescriber_name=prescriber,
        registration_number=reg_no,
        facility=facility,
        document_type="prescription",
        page_count=page_count,
        signature_present=sig_present,
        patient_identity_warning=identity_warning,
    )


def _extract_multi_candidate_field(
    field_name: str,
    matches: list[re.Match[str]],
    lines: list[PageLine],
    *,
    rule_id: str,
    normalizer: dict[str, str] | None = None,
    row_ocr_conf: float | None,
) -> ExtractedField:
    if not matches:
        return _missing_field(field_name)

    raw_vals = [m.group(1).strip() if m.lastindex else m.group(0).strip() for m in matches]
    norm_vals: list[str] = []
    for rv in raw_vals:
        if normalizer:
            norm_vals.append(normalizer.get(rv.lower(), rv))
        else:
            norm_vals.append(" ".join(rv.split()))

    unique_norms = list(dict.fromkeys(v.lower() for v in norm_vals))
    if len(unique_norms) > 1:
        return ExtractedField(
            field_name=field_name,
            raw_text="; ".join(raw_vals),
            normalized_value=None,
            status="conflicting",
            ocr_confidence=row_ocr_conf,
            extraction_confidence=0.35,
            extraction_method="deterministic_rule",
            ambiguity_reasons=[f"conflicting_{field_name}_values"],
            conflicting_candidates=list(dict.fromkeys(norm_vals)),
            evidence=_make_evidence(lines, raw_text="; ".join(raw_vals), rule_id=rule_id),
        )

    return ExtractedField(
        field_name=field_name,
        raw_text=raw_vals[0],
        normalized_value=norm_vals[0],
        status="extracted",
        ocr_confidence=row_ocr_conf,
        extraction_confidence=0.9,
        extraction_method="deterministic_rule",
        evidence=_make_evidence(lines, raw_text=raw_vals[0], rule_id=rule_id, span=matches[0].span()),
    )


def extract_medication_row_fields(row: SegmentedMedicationRow) -> MedicationRowDraft:
    """Extract structured medication fields with explicit uncertainty and evidence provenance."""
    first_line = row.lines[0]
    full_text = row.raw_line_text
    all_blocks = [b for ln in row.lines for b in ln.blocks]
    row_ocr_conf = _mean_conf([b.ocr_confidence for b in all_blocks])

    # Medication name is anchored on the first line of the row (before strength/dose/punctuation).
    head_text = first_line.text.strip()
    head_clean = re.sub(r"^\s*(?:rx\s*)?\d{1,2}[\.\)]\s+", "", head_text, flags=re.IGNORECASE)
    head_clean = re.sub(r"^(?:" + _FORM_RE.pattern + r")\s+", "", head_clean, flags=re.IGNORECASE).strip()
    # Cut before strength, dash separator, or dose expression.
    cut_match = re.search(
        r"\s+(?:\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)|[-—–]|take\b|\d+\s+(?:tab|cap|ml))",
        head_clean,
        re.IGNORECASE,
    )
    med_raw = head_clean[: cut_match.start()].strip(" -—–,:") if cut_match else head_clean.strip(" -—–,:")
    # Strip trailing parenthetical generic if present, preserving generic separately.
    generic_field = _missing_field("generic_name")
    paren_match = re.search(r"\(([^)]+)\)\s*$", med_raw)
    if paren_match:
        gen_txt = paren_match.group(1).strip()
        med_raw = med_raw[: paren_match.start()].strip()
        if gen_txt:
            generic_field = ExtractedField(
                field_name="generic_name",
                raw_text=gen_txt,
                normalized_value=gen_txt,
                status="extracted",
                ocr_confidence=row_ocr_conf,
                extraction_confidence=0.85,
                extraction_method="deterministic_parenthetical",
                evidence=_make_evidence([first_line], raw_text=gen_txt, rule_id="med.generic.v1"),
            )

    if row.continuation_from_previous_page or not med_raw:
        med_name_field = ExtractedField(
            field_name="medication_name",
            raw_text=first_line.text if med_raw else None,
            normalized_value=None,
            status="uncertain" if row.continuation_from_previous_page else "missing",
            ocr_confidence=row_ocr_conf,
            extraction_confidence=0.2 if row.continuation_from_previous_page else 1.0,
            extraction_method="deterministic_row_head",
            ambiguity_reasons=(["cross_page_continuation_without_name"] if row.continuation_from_previous_page else []),
            evidence=_make_evidence([first_line], raw_text=first_line.text, rule_id="med.name.v1"),
        )
    elif _UNREADABLE_RE.search(med_raw):
        med_name_field = ExtractedField(
            field_name="medication_name",
            raw_text=med_raw,
            normalized_value=None,
            status="unreadable",
            ocr_confidence=row_ocr_conf,
            extraction_confidence=0.2,
            extraction_method="deterministic_row_head",
            ambiguity_reasons=["unreadable_marker_in_medication_name"],
            evidence=_make_evidence([first_line], raw_text=med_raw, rule_id="med.name.v1"),
        )
    else:
        med_status: FieldState = "uncertain" if (row_ocr_conf is not None and row_ocr_conf < 0.45) else "extracted"
        med_name_field = ExtractedField(
            field_name="medication_name",
            raw_text=med_raw,
            normalized_value=med_raw,
            status=med_status,
            ocr_confidence=row_ocr_conf,
            extraction_confidence=0.55 if med_status == "uncertain" else 0.9,
            extraction_method="deterministic_row_head",
            ambiguity_reasons=(["low_ocr_confidence"] if med_status == "uncertain" else []),
            evidence=_make_evidence([first_line], raw_text=med_raw, rule_id="med.name.v1"),
        )

    strength_field = _extract_multi_candidate_field(
        "strength",
        list(_STRENGTH_RE.finditer(full_text)),
        row.lines,
        rule_id="med.strength.v1",
        row_ocr_conf=row_ocr_conf,
    )
    form_field = _extract_multi_candidate_field(
        "dosage_form",
        list(_FORM_RE.finditer(full_text)),
        row.lines,
        rule_id="med.dosage_form.v1",
        normalizer=_FORM_MAP,
        row_ocr_conf=row_ocr_conf,
    )
    dose_field = _extract_multi_candidate_field(
        "dose",
        list(_DOSE_RE.finditer(full_text)),
        row.lines,
        rule_id="med.dose.v1",
        row_ocr_conf=row_ocr_conf,
    )
    freq_matches = list(_FREQ_RE.finditer(full_text))
    if not freq_matches and _UNREADABLE_RE.search(full_text) and re.search(r"freq|frequency", full_text, re.IGNORECASE):
        freq_field = ExtractedField(
            field_name="frequency",
            raw_text=full_text,
            normalized_value=None,
            status="unreadable",
            ocr_confidence=row_ocr_conf,
            extraction_confidence=0.25,
            extraction_method="deterministic_rule",
            ambiguity_reasons=["frequency_marked_unreadable"],
            evidence=_make_evidence(row.lines, raw_text=full_text, rule_id="med.frequency.v1"),
        )
    else:
        freq_field = _extract_multi_candidate_field(
            "frequency",
            freq_matches,
            row.lines,
            rule_id="med.frequency.v1",
            row_ocr_conf=row_ocr_conf,
        )
        if row.association_ambiguous and freq_field.status == "extracted":
            freq_field = freq_field.model_copy(
                update={
                    "status": "uncertain",
                    "extraction_confidence": 0.45,
                    "ambiguity_reasons": [*freq_field.ambiguity_reasons, "ambiguous_instruction_row_association"],
                }
            )

    route_field = _extract_multi_candidate_field(
        "route",
        list(_ROUTE_RE.finditer(full_text)),
        row.lines,
        rule_id="med.route.v1",
        normalizer=_ROUTE_MAP,
        row_ocr_conf=row_ocr_conf,
    )
    duration_field = _extract_multi_candidate_field(
        "duration",
        list(_DURATION_RE.finditer(full_text)),
        row.lines,
        rule_id="med.duration.v1",
        row_ocr_conf=row_ocr_conf,
    )
    quantity_field = _extract_multi_candidate_field(
        "quantity",
        list(_QUANTITY_RE.finditer(full_text)),
        row.lines,
        rule_id="med.quantity.v1",
        row_ocr_conf=row_ocr_conf,
    )

    instr_matches = list(_INSTR_TRAIL_RE.finditer(full_text))
    if instr_matches:
        instr_raw = "; ".join(m.group(0).strip() for m in instr_matches)
        instr_field = ExtractedField(
            field_name="instructions",
            raw_text=instr_raw,
            normalized_value=instr_raw,
            status="extracted",
            ocr_confidence=row_ocr_conf,
            extraction_confidence=0.85,
            extraction_method="deterministic_rule",
            evidence=_make_evidence(row.lines, raw_text=instr_raw, rule_id="med.instructions.v1"),
        )
    elif len(row.lines) > 1:
        instr_lines = row.lines[1:]
        instr_txt = " ".join(ln.text for ln in instr_lines)
        instr_field = ExtractedField(
            field_name="instructions",
            raw_text=instr_txt,
            normalized_value=instr_txt,
            status="uncertain" if row.association_ambiguous else "extracted",
            ocr_confidence=row_ocr_conf,
            extraction_confidence=0.45 if row.association_ambiguous else 0.8,
            extraction_method="deterministic_subline",
            ambiguity_reasons=(["ambiguous_instruction_row_association"] if row.association_ambiguous else []),
            evidence=_make_evidence(instr_lines, raw_text=instr_txt, rule_id="med.instructions.v1"),
        )
    else:
        instr_field = _missing_field("instructions")

    fields: dict[str, ExtractedField] = {
        "medication_name": med_name_field,
        "generic_name": generic_field,
        "strength": strength_field,
        "dosage_form": form_field,
        "dose": dose_field,
        "frequency": freq_field,
        "route": route_field,
        "duration": duration_field,
        "quantity": quantity_field,
        "instructions": instr_field,
    }
    ext_confs = [f.extraction_confidence for f in fields.values() if f.extraction_confidence is not None and f.status != "missing"]
    row_ext_conf = round(sum(ext_confs) / len(ext_confs), 4) if ext_confs else 0.5

    return MedicationRowDraft(
        row_id=row.row_id,
        page_number=row.page_number,
        line_index=row.line_index,
        raw_line_text=full_text,
        source_block_ids=row.source_block_ids,
        continuation_from_previous_page=row.continuation_from_previous_page,
        association_ambiguous=row.association_ambiguous,
        competing_instruction_block_ids=row.competing_instruction_block_ids,
        fields=fields,
        ocr_confidence=row_ocr_conf,
        extraction_confidence=row_ext_conf,
        bounding_boxes=row.bounding_boxes,
    )
