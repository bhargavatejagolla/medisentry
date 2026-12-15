from __future__ import annotations

import re
from dataclasses import dataclass, field

from .schemas import BoundingBox, LayoutRegion, NormalizedOCRBlock, RegionType


@dataclass(slots=True)
class PageLine:
    line_id: str
    page_number: int
    blocks: list[NormalizedOCRBlock]
    text: str
    bounding_box: BoundingBox
    column_index: int = 0
    region_type: RegionType = "unknown"
    reasons: list[str] = field(default_factory=list)


@dataclass(slots=True)
class PageLayoutResult:
    page_number: int
    lines: list[PageLine]
    regions: list[LayoutRegion]
    is_two_column: bool
    is_table_like: bool


_DATE_RE = re.compile(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2}|date\s*:)\b", re.IGNORECASE)
_PATIENT_RE = re.compile(r"\b(?:patient(?:\s*name|\s*id)?|mrn|uhid|age\s*/\s*sex)\s*:", re.IGNORECASE)
_PRESCRIBER_RE = re.compile(r"\b(?:dr\.?|doctor|prescriber|reg\.?\s*no\.?|mci|license)\b", re.IGNORECASE)
_FACILITY_RE = re.compile(r"\b(?:clinic|hospital|medical\s+centre|medical\s+center|pharmacy|prescription)\b", re.IGNORECASE)
_SIGNATURE_RE = re.compile(r"\b(?:signature|signed|stamp|seal)\b", re.IGNORECASE)
_FOOTER_RE = re.compile(r"\b(?:page\s+\d+\s+of\s+\d+|follow\s*up|emergency|disclaimer|valid\s+for)\b", re.IGNORECASE)
_MED_HINT_RE = re.compile(
    r"(?:^\s*\d+[\.\)]\s+|\b(?:tab(?:let)?|cap(?:sule)?|syr(?:up)?|inj(?:ection)?|susp(?:ension)?|drops?|cream|ointment|gel|rx)\b|\b\d+(?:\.\d+)?\s*(?:mg|mcg|ml|g|iu|%)\b)",
    re.IGNORECASE,
)
_INSTR_HINT_RE = re.compile(
    r"\b(?:take|apply|inhale|instill|before\s+meals?|after\s+meals?|with\s+food|at\s+bedtime|twice\s+daily|once\s+daily|thrice\s+daily|od|bd|tds|qid|hs|sos|prn|unclear|unreadable)\b",
    re.IGNORECASE,
)


def _merge_boxes(boxes: list[BoundingBox]) -> BoundingBox:
    return BoundingBox(
        x_min=min(b.x_min for b in boxes),
        y_min=min(b.y_min for b in boxes),
        x_max=max(b.x_max for b in boxes),
        y_max=max(b.y_max for b in boxes),
        coordinate_space=boxes[0].coordinate_space,
        approximate=any(b.approximate for b in boxes),
    )


def _vertical_overlap_ratio(a: BoundingBox, b: BoundingBox) -> float:
    inter = min(a.y_max, b.y_max) - max(a.y_min, b.y_min)
    if inter <= 0:
        return 0.0
    min_h = max(1, min(a.y_max - a.y_min, b.y_max - b.y_min))
    return inter / float(min_h)


def _group_blocks_into_lines(blocks: list[NormalizedOCRBlock], *, page_number: int) -> list[PageLine]:
    if not blocks:
        return []
    ordered = sorted(blocks, key=lambda b: (b.bounding_box.y_min, b.bounding_box.x_min, b.reading_order))
    groups: list[list[NormalizedOCRBlock]] = []
    for blk in ordered:
        placed = False
        for grp in groups:
            ref_box = _merge_boxes([g.bounding_box for g in grp])
            # Same visual line if strong vertical overlap OR near-identical baseline center,
            # AND not separated into far-apart columns on the same y-band if we want column separation later.
            cy_blk = (blk.bounding_box.y_min + blk.bounding_box.y_max) / 2.0
            cy_ref = (ref_box.y_min + ref_box.y_max) / 2.0
            ref_h = max(10, ref_box.y_max - ref_box.y_min)
            if _vertical_overlap_ratio(blk.bounding_box, ref_box) >= 0.45 or abs(cy_blk - cy_ref) <= 0.35 * ref_h:
                grp.append(blk)
                placed = True
                break
        if not placed:
            groups.append([blk])

    lines: list[PageLine] = []
    for idx, grp in enumerate(groups):
        grp_sorted = sorted(grp, key=lambda b: b.bounding_box.x_min)
        lines.append(
            PageLine(
                line_id=f"page-{page_number}-line-{idx:03d}",
                page_number=page_number,
                blocks=grp_sorted,
                text=" ".join(b.normalized_text for b in grp_sorted),
                bounding_box=_merge_boxes([b.bounding_box for b in grp_sorted]),
            )
        )
    return lines


def _detect_two_column_split(blocks: list[NormalizedOCRBlock]) -> int | None:
    """Return x-gutter midpoint if blocks form two distinct horizontal columns, else None."""
    if len(blocks) < 4:
        return None
    max_x = max(b.bounding_box.x_max for b in blocks)
    min_x = min(b.bounding_box.x_min for b in blocks)
    span = max_x - min_x
    if span < 300:
        return None
    mid = min_x + span // 2
    left = [b for b in blocks if b.bounding_box.x_max <= mid + 15]
    right = [b for b in blocks if b.bounding_box.x_min >= mid - 15 and b not in left]
    if len(left) >= 2 and len(right) >= 2:
        # Verify vertical overlap between left and right bands (true side-by-side columns).
        left_y = (min(b.bounding_box.y_min for b in left), max(b.bounding_box.y_max for b in left))
        right_y = (min(b.bounding_box.y_min for b in right), max(b.bounding_box.y_max for b in right))
        if min(left_y[1], right_y[1]) - max(left_y[0], right_y[0]) > 40:
            return mid
    return None


def _classify_line(line: PageLine, *, page_height: int, is_table: bool) -> tuple[RegionType, list[str]]:
    txt = line.text
    y_rel = (line.bounding_box.y_min / float(page_height)) if page_height > 0 else 0.0

    if _SIGNATURE_RE.search(txt):
        return "signature_stamp", ["matched_signature_or_stamp_marker"]
    if _FOOTER_RE.search(txt) or (page_height > 0 and y_rel >= 0.88 and not _MED_HINT_RE.search(txt)):
        return "footer", ["bottom_margin_or_footer_keyword"]
    if _PATIENT_RE.search(txt):
        return "patient_info", ["matched_patient_metadata_label"]
    if _PRESCRIBER_RE.search(txt) and not _MED_HINT_RE.search(txt):
        return "prescriber_info", ["matched_prescriber_label"]
    if _DATE_RE.search(txt) and not _MED_HINT_RE.search(txt):
        return "date_info", ["matched_date_pattern"]
    if _FACILITY_RE.search(txt) and y_rel <= 0.25:
        return "header", ["top_region_facility_or_rx_heading"]
    if _MED_HINT_RE.search(txt):
        return ("table" if is_table else "medications"), ["matched_medication_or_list_pattern"]
    if _INSTR_HINT_RE.search(txt):
        return "instructions", ["matched_instruction_pattern"]
    if y_rel <= 0.18 and page_height > 0:
        return "header", ["top_page_band"]
    return "unknown", ["no_strong_region_signal"]


def analyze_page_layout(
    blocks: list[NormalizedOCRBlock],
    *,
    page_number: int,
    page_height: int = 0,
) -> PageLayoutResult:
    """Perform deterministic spatial layout analysis and reading-order grouping for one page."""
    if not blocks:
        return PageLayoutResult(page_number=page_number, lines=[], regions=[], is_two_column=False, is_table_like=False)

    inferred_h = page_height or max(b.bounding_box.y_max for b in blocks)
    gutter_x = _detect_two_column_split(blocks)
    is_two_column = gutter_x is not None

    if gutter_x is not None:
        left_blocks = [b for b in blocks if (b.bounding_box.x_min + b.bounding_box.x_max) / 2.0 <= gutter_x]
        right_blocks = [b for b in blocks if (b.bounding_box.x_min + b.bounding_box.x_max) / 2.0 > gutter_x]
        left_lines = _group_blocks_into_lines(left_blocks, page_number=page_number)
        right_lines = _group_blocks_into_lines(right_blocks, page_number=page_number)
        for ln in left_lines:
            ln.column_index = 0
        for ln in right_lines:
            ln.column_index = 1
        lines = left_lines + right_lines
        for idx, ln in enumerate(lines):
            ln.line_id = f"page-{page_number}-line-{idx:03d}"
    else:
        lines = _group_blocks_into_lines(blocks, page_number=page_number)

    # Table-like heuristic: >= 3 lines each containing >= 2 horizontally separated blocks.
    multi_cell_lines = sum(1 for ln in lines if len(ln.blocks) >= 2)
    is_table_like = (not is_two_column) and multi_cell_lines >= 3

    for ln in lines:
        rtype, reasons = _classify_line(ln, page_height=inferred_h, is_table=is_table_like)
        ln.region_type = rtype
        ln.reasons = reasons

    # Group contiguous lines of the same region_type & column into LayoutRegions.
    regions: list[LayoutRegion] = []
    if lines:
        curr_lines: list[PageLine] = [lines[0]]
        for ln in lines[1:]:
            if ln.region_type == curr_lines[-1].region_type and ln.column_index == curr_lines[-1].column_index:
                curr_lines.append(ln)
            else:
                regions.append(_build_region(page_number, len(regions), curr_lines))
                curr_lines = [ln]
        regions.append(_build_region(page_number, len(regions), curr_lines))

    return PageLayoutResult(
        page_number=page_number,
        lines=lines,
        regions=regions,
        is_two_column=is_two_column,
        is_table_like=is_table_like,
    )


def _build_region(page_number: int, idx: int, group: list[PageLine]) -> LayoutRegion:
    all_blocks = [b for ln in group for b in ln.blocks]
    reasons = sorted({r for ln in group for r in ln.reasons})
    rtype = group[0].region_type
    conf = 0.5 if rtype == "unknown" else 0.85
    return LayoutRegion(
        region_id=f"page-{page_number}-region-{idx:03d}",
        region_type=rtype,
        page_number=page_number,
        block_ids=[b.block_id for b in all_blocks],
        bounding_box=_merge_boxes([b.bounding_box for b in all_blocks]),
        confidence=conf,
        reasons=reasons,
    )
