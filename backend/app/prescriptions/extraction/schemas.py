from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FieldState = Literal[
    "extracted",
    "missing",
    "uncertain",
    "unreadable",
    "conflicting",
    "not_applicable",
]

CoordinateSpace = Literal["original_page_pixels", "processed_image_pixels"]

RegionType = Literal[
    "header",
    "patient_info",
    "prescriber_info",
    "date_info",
    "medications",
    "instructions",
    "table",
    "footer",
    "signature_stamp",
    "unknown",
]


class BoundingBox(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x_min: int = Field(ge=0)
    y_min: int = Field(ge=0)
    x_max: int = Field(ge=0)
    y_max: int = Field(ge=0)
    coordinate_space: CoordinateSpace
    approximate: bool = False


class NormalizedOCRBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    block_id: str
    page_number: int = Field(ge=1)
    raw_text: str
    normalized_text: str
    bounding_box: BoundingBox
    processed_bounding_box: BoundingBox | None = None
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    reading_order: int = Field(ge=0)
    source_engine: str
    engine_version: str
    model_version: str | None = None
    preprocessing_profile: str


class FieldEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_page: int = Field(ge=1)
    source_block_ids: list[str]
    raw_text: str
    bounding_boxes: list[BoundingBox]
    text_span: tuple[int, int] | None = None
    ocr_engine: str
    ocr_version: str
    preprocessing_profile: str
    rule_id: str
    rule_version: str = "8.3.0"


class ExtractedField(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_name: str
    raw_text: str | None = None
    normalized_value: str | None = None
    status: FieldState
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    extraction_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    extraction_method: str = "deterministic_rule"
    ambiguity_reasons: list[str] = Field(default_factory=list)
    conflicting_candidates: list[str] = Field(default_factory=list)
    evidence: list[FieldEvidence] = Field(default_factory=list)


class LayoutRegion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_id: str
    region_type: RegionType
    page_number: int = Field(ge=1)
    block_ids: list[str]
    bounding_box: BoundingBox
    confidence: float = Field(ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)


class PrescriptionHeaderExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_name: ExtractedField
    patient_identifier: ExtractedField
    prescription_date: ExtractedField
    prescriber_name: ExtractedField
    registration_number: ExtractedField
    facility: ExtractedField
    document_type: str = "prescription"
    page_count: int = Field(ge=1)
    signature_present: bool = False
    patient_identity_warning: str | None = None


class MedicationRowDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_id: str
    page_number: int = Field(ge=1)
    line_index: int = Field(ge=0)
    raw_line_text: str
    source_block_ids: list[str]
    continuation_from_previous_page: bool = False
    association_ambiguous: bool = False
    competing_instruction_block_ids: list[str] = Field(default_factory=list)
    fields: dict[str, ExtractedField]
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    extraction_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    bounding_boxes: list[BoundingBox] = Field(default_factory=list)


class StructuredPrescriptionExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "8.3.0"
    extraction_version: int = Field(default=1, ge=1)
    extractor_type: Literal["deterministic_layout"] = "deterministic_layout"
    header: PrescriptionHeaderExtraction
    regions: list[LayoutRegion]
    normalized_blocks: list[NormalizedOCRBlock]
    medication_rows: list[MedicationRowDraft]
    warnings: list[str] = Field(default_factory=list)
