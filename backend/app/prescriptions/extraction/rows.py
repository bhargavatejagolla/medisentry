from __future__ import annotations

import re
from dataclasses import dataclass, field

from .layout import PageLayoutResult, PageLine, _merge_boxes
from .schemas import BoundingBox

_NUMBERED_PREFIX_RE = re.compile(r"^\s*(?:rx\s*)?(\d{1,2})[\.\)]\s+\S", re.IGNORECASE)
_FORM_PREFIX_RE = re.compile(
    r"^\s*(?:tab(?:let)?s?|cap(?:sule)?s?|syr(?:up)?|inj(?:ection)?|susp(?:ension)?|drops?|cream|ointment|gel|inhaler)\b",
    re.IGNORECASE,
)
_STRENGTH_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ml|g|iu|%)\b", re.IGNORECASE)
_INSTRUCTION_ONLY_RE = re.compile(
    r"^\s*(?:take|apply|inhale|instill|use|before|after|with\s+food|at\s+bedtime|once|twice|thrice|od|bd|tds|qid|hs|sos|prn|\d+\s+(?:tablet|tab|capsule|cap|ml|drop|puff)s?\b)",
    re.IGNORECASE,
)

_NON_MED_REGIONS = {"header", "patient_info", "prescriber_info", "date_info", "footer", "signature_stamp"}


@dataclass(slots=True)
class SegmentedMedicationRow:
    row_id: str
    page_number: int
    line_index: int
    lines: list[PageLine]
    raw_line_text: str
    source_block_ids: list[str]
    bounding_boxes: list[BoundingBox]
    continuation_from_previous_page: bool = False
    association_ambiguous: bool = False
    competing_instruction_block_ids: list[str] = field(default_factory=list)


def _looks_like_medication_start(line: PageLine) -> bool:
    if line.region_type in _NON_MED_REGIONS:
        return False
    txt = line.text.strip()
    if not txt:
        return False
    if _NUMBERED_PREFIX_RE.match(txt):
        return True
    if _FORM_PREFIX_RE.match(txt):
        return True
    if line.region_type in {"medications", "table"} and not _INSTRUCTION_ONLY_RE.match(txt):
        return True
    if _STRENGTH_RE.search(txt) and not _INSTRUCTION_ONLY_RE.match(txt):
        return True
    return False


def _looks_like_instruction_line(line: PageLine) -> bool:
    if line.region_type in _NON_MED_REGIONS:
        return False
    if _NUMBERED_PREFIX_RE.match(line.text) or _FORM_PREFIX_RE.match(line.text):
        return False
    return line.region_type == "instructions" or bool(_INSTRUCTION_ONLY_RE.match(line.text))


def detect_medication_rows(page_layouts: list[PageLayoutResult]) -> list[SegmentedMedicationRow]:
    """Segment medication entries and attach instruction lines only when geometry & text support it."""
    rows: list[SegmentedMedicationRow] = []

    for layout in page_layouts:
        candidate_lines = [ln for ln in layout.lines if ln.region_type not in _NON_MED_REGIONS]
        i = 0
        page_row_idx = 0

        while i < len(candidate_lines):
            ln = candidate_lines[i]
            if _looks_like_medication_start(ln):
                row_lines = [ln]
                ambiguous = False
                competing_ids: list[str] = []
                j = i + 1
                while j < len(candidate_lines):
                    nxt = candidate_lines[j]
                    if nxt.column_index != ln.column_index:
                        break
                    if _looks_like_medication_start(nxt):
                        break
                    if _looks_like_instruction_line(nxt):
                        prev_box = row_lines[-1].bounding_box
                        line_h = max(12, prev_box.y_max - prev_box.y_min)
                        gap_above = max(0, nxt.bounding_box.y_min - prev_box.y_max)
                        # Check if a following medication row is comparably close to this instruction.
                        next_med_idx = next(
                            (k for k in range(j + 1, len(candidate_lines)) if _looks_like_medication_start(candidate_lines[k]) and candidate_lines[k].column_index == ln.column_index),
                            None,
                        )
                        if next_med_idx is not None:
                            gap_below = max(0, candidate_lines[next_med_idx].bounding_box.y_min - nxt.bounding_box.y_max)
                            if abs(gap_above - gap_below) <= 10 and gap_below <= 2.2 * line_h:
                                ambiguous = True
                                competing_ids.extend([b.block_id for b in nxt.blocks])
                        if gap_above <= 2.8 * line_h:
                            row_lines.append(nxt)
                            j += 1
                            continue
                    break

                all_blocks = [b for rl in row_lines for b in rl.blocks]
                rows.append(
                    SegmentedMedicationRow(
                        row_id=f"page-{layout.page_number}-med-{page_row_idx:03d}",
                        page_number=layout.page_number,
                        line_index=page_row_idx,
                        lines=row_lines,
                        raw_line_text="\n".join(rl.text for rl in row_lines),
                        source_block_ids=[b.block_id for b in all_blocks],
                        bounding_boxes=[_merge_boxes([b.bounding_box for b in rl.blocks]) for rl in row_lines],
                        association_ambiguous=ambiguous,
                        competing_instruction_block_ids=competing_ids,
                    )
                )
                page_row_idx += 1
                i = j
            elif _looks_like_instruction_line(ln) and i == 0 and rows and rows[-1].page_number == layout.page_number - 1:
                # Top-of-next-page orphan instruction: flag continuation uncertainty without merging silently.
                all_blocks = ln.blocks
                rows.append(
                    SegmentedMedicationRow(
                        row_id=f"page-{layout.page_number}-med-{page_row_idx:03d}",
                        page_number=layout.page_number,
                        line_index=page_row_idx,
                        lines=[ln],
                        raw_line_text=ln.text,
                        source_block_ids=[b.block_id for b in all_blocks],
                        bounding_boxes=[ln.bounding_box],
                        continuation_from_previous_page=True,
                        association_ambiguous=True,
                        competing_instruction_block_ids=[b.block_id for b in all_blocks],
                    )
                )
                page_row_idx += 1
                i += 1
            else:
                i += 1

    return rows
