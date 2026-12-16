import { z } from "zod";

export const BoundingBoxSchema = z.object({
  x_min: z.number(),
  y_min: z.number(),
  x_max: z.number(),
  y_max: z.number(),
  coordinate_space: z.string(),
  approximate: z.boolean().optional(),
});

export const PrescriptionJobSchema = z.object({
  id: z.string(),
  organization_id: z.string(),
  patient_id: z.string(),
  document_id: z.string(),
  requested_by: z.string(),
  status: z.string(),
  engine_name: z.string().nullable().optional(),
  engine_version: z.string().nullable().optional(),
  attempt_count: z.number(),
  error_code: z.string().nullable().optional(),
  error_message_sanitized: z.string().nullable().optional(),
  started_at: z.string().nullable().optional(),
  completed_at: z.string().nullable().optional(),
  created_at: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
});

export const OrganizationPrescriptionJobSchema = PrescriptionJobSchema.extend({
  patient_display_name: z.string(),
  filename: z.string(),
  prescriber_name: z.string().nullable().optional(),
  prescriber_specialty: z.string().nullable().optional(),
  facility_name: z.string().nullable().optional(),
  prescription_date: z.string().nullable().optional(),
});

export const PrescriptionPageSchema = z.object({
  id: z.string(),
  page_number: z.number(),
  width_px: z.number().nullable().optional(),
  height_px: z.number().nullable().optional(),
  dpi: z.number().nullable().optional(),
  rotation_deg: z.number(),
  preprocess_profile: z.string().nullable().optional(),
  page_ocr_confidence: z.number().nullable().optional(),
});

export const FieldReviewStateSchema = z.object({
  state: z.string(),
  value: z.string().nullable().optional(),
  reviewer_id: z.string().optional(),
  reason: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
});

export const PrescriptionDraftSchema = z.object({
  id: z.string(),
  extraction_id: z.string(),
  page_number: z.number(),
  line_index: z.number(),
  raw_line_text: z.string(),
  medication_name: z.string().nullable().optional(),
  strength: z.string().nullable().optional(),
  dosage_form: z.string().nullable().optional(),
  route: z.string().nullable().optional(),
  dose: z.string().nullable().optional(),
  frequency: z.string().nullable().optional(),
  duration: z.string().nullable().optional(),
  instructions: z.string().nullable().optional(),
  bbox: z.any().nullable().optional(),
  ocr_confidence: z.number().nullable().optional(),
  extraction_confidence: z.number().nullable().optional(),
  resolution_confidence: z.number().nullable().optional(),
  catalogue_version_id: z.string().nullable().optional(),
  resolution_outcome: z.string().nullable().optional(),
  resolved_concept_id: z.string().nullable().optional(),
  resolved_product_id: z.string().nullable().optional(),
  candidates: z.any().nullable().optional(),
  review_status: z.string(),
  final_medication_name: z.string().nullable().optional(),
  final_strength: z.string().nullable().optional(),
  final_dosage_form: z.string().nullable().optional(),
  final_route: z.string().nullable().optional(),
  final_dose: z.string().nullable().optional(),
  final_frequency: z.string().nullable().optional(),
  final_duration: z.string().nullable().optional(),
  final_instructions: z.string().nullable().optional(),
  reviewed_by: z.string().nullable().optional(),
  reviewed_at: z.string().nullable().optional(),
  field_reviews: z.record(z.string(), FieldReviewStateSchema).optional(),
});

export const PrescriptionReviewEventSchema = z.object({
  id: z.string(),
  job_id: z.string(),
  draft_id: z.string().nullable().optional(),
  reviewer_id: z.string(),
  event_type: z.string(),
  field_name: z.string().nullable().optional(),
  previous_value: z.any().nullable().optional(),
  new_value: z.any().nullable().optional(),
  reason: z.string().nullable().optional(),
  source_page: z.number().nullable().optional(),
  source_bbox: z.any().nullable().optional(),
  extraction_version: z.number().nullable().optional(),
  catalogue_version_id: z.string().nullable().optional(),
  event_version: z.number(),
  created_at: z.string().nullable().optional(),
});

export const ReconciliationFindingSchema = z.object({
  finding_id: z.string(),
  finding_type: z.string(),
  evidence_status: z.string(),
  clinical_significance: z.string(),
  review_status: z.string(),
  confidence: z.number().nullable().optional(),
  confidence_meaning: z.string(),
  prescription_draft_id: z.string().nullable().optional(),
  patient_medication_id: z.string().nullable().optional(),
  supporting_record_ids: z.array(z.string()),
  missing_information: z.array(z.string()),
  comparison_dimensions: z.record(z.string(), z.string()),
  rule_id: z.string(),
  rule_version: z.string(),
  explanation: z.string(),
  created_at: z.string(),
});

export const PrescriptionReviewWorkspaceSchema = z.object({
  job: PrescriptionJobSchema,
  document: z
    .object({
      id: z.string(),
      filename: z.string(),
      content_type: z.string(),
      size_bytes: z.number(),
    })
    .nullable()
    .optional(),
  pages: z.array(PrescriptionPageSchema),
  extractions: z.array(z.any()),
  drafts: z.array(PrescriptionDraftSchema),
  verifications: z.array(z.any()),
  reconciliation: z.any().nullable().optional(),
  current_event_version: z.number(),
  review_history: z.array(PrescriptionReviewEventSchema),
  reconciliation_analysis: z
    .object({
      analysis_version: z.number(),
      summary: z.any(),
      findings: z.array(ReconciliationFindingSchema),
      created_at: z.string().nullable().optional(),
    })
    .nullable()
    .optional(),
  approval_blockers: z.array(z.string()),
});

export const PrescriptionExplanationOutputSchema = z.object({
  summary: z.string(),
  established_findings: z.array(z.object({ finding_id: z.string(), explanation: z.string() })),
  uncertainties: z.array(z.string()),
  supporting_evidence_ids: z.array(z.string()),
  clinician_review_questions: z.array(z.string()),
  limitations: z.array(z.string()),
  references_used: z.array(z.any()),
  generated_at: z.string(),
  model_id: z.string(),
  prompt_version: z.string(),
  evidence_pack_version: z.string(),
  generation_mode: z.enum(["groq_ai", "deterministic_fallback"]),
  validation_passed: z.boolean(),
  fallback_reason: z.string().nullable().optional(),
  disclaimer: z.string(),
});

export type PrescriptionExplanationOutput = z.infer<typeof PrescriptionExplanationOutputSchema>;
export type PrescriptionJob = z.infer<typeof PrescriptionJobSchema>;
export type PrescriptionDraft = z.infer<typeof PrescriptionDraftSchema>;
export type PrescriptionReviewEvent = z.infer<typeof PrescriptionReviewEventSchema>;
export type ReconciliationFinding = z.infer<typeof ReconciliationFindingSchema>;
export type PrescriptionReviewWorkspace = z.infer<typeof PrescriptionReviewWorkspaceSchema>;
