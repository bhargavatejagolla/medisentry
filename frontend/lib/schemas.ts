import { z } from "zod";

export const SeveritySchema = z.enum([
  "high",
  "moderate",
  "low",
  "review_recommended",
  "info",
]);

export const IssueTypeSchema = z.enum([
  "interaction",
  "duplicate",
  "renal",
  "contraindication",
  "polypharmacy",
]);

export const MedStatusSchema = z.enum([
  "active",
  "discontinued",
  "historical",
  "unknown",
]);

export const MedSourceSchema = z.enum([
  "patient",
  "clinician",
  "upload",
  "import",
]);

export const AssessmentSummarySchema = z.object({
  total_medications: z.number(),
  total_alerts: z.number(),
  high: z.number(),
  moderate: z.number(),
  low: z.number(),
  review_recommended: z.number(),
  unresolved_medications: z.number(),
});

export const PatientMedicationInputSchema = z.object({
  original_name: z.string(),
  strength: z.string().optional().nullable(),
  dose: z.string().optional().nullable(),
  route: z.string().optional().nullable(),
  frequency: z.string().optional().nullable(),
  status: MedStatusSchema.default("unknown"),
  source: MedSourceSchema.default("patient"),
  verified: z.boolean().default(false),
});

export const PatientCreateSchema = z.object({
  display_name: z.string().min(1).max(255),
  preferred_name: z.string().max(255).optional().nullable(),
  date_of_birth: z.string().optional().nullable(),
  identifiers: z.array(z.object({ type: z.string(), value: z.string() })).default([]),
  allow_possible_duplicate: z.boolean().default(false),
  age: z.number().optional().nullable(),
  weight_kg: z.number().optional().nullable(),
  egfr: z.number().optional().nullable(),
  pregnant: z.boolean().default(false),
  diagnoses: z.array(z.string()).default([]),
  medications: z.array(PatientMedicationInputSchema).default([]),
});

export const PatientMedicationSchema = z.object({
  id: z.string(),
  original_name: z.string(),
  strength: z.string().nullable(),
  status: z.string(),
  source: z.string(),
  verified: z.boolean(),
  resolved_med_id: z.string().nullable(),
  resolution_confidence: z.number().nullable(),
  resolution_method: z.string().nullable(),
  resolution_ambiguity: z.boolean(),
});

export const PatientSchema = z.object({
  id: z.string(),
  display_name: z.string().nullable().optional(),
  preferred_name: z.string().nullable().optional(),
  date_of_birth: z.string().nullable().optional(),
  status: z.enum(["active", "archived"]).optional(),
  archived_at: z.string().nullable().optional(),
  organization_id: z.string().nullable().optional(),
  created_by: z.string().nullable().optional(),
  identifiers: z.array(z.object({ id: z.string(), type: z.string(), value: z.string() })).optional(),
  age: z.number().nullable(),
  weight_kg: z.number().nullable(),
  egfr: z.number().nullable(),
  pregnant: z.boolean(),
  pregnancy_status: z.enum(["unknown", "pregnant", "not_pregnant", "not_applicable"]).optional(),
  diagnoses: z.array(z.string()),
  medications: z.array(PatientMedicationSchema),
  created_at: z.string().nullable(),
  clinical_summary: z.object({
    active_medications: z.number(), discontinued_medications: z.number(),
    active_allergies: z.number(), active_diagnoses: z.number(), encounters: z.number(),
    assessments: z.number(), open_alerts: z.number(), allergy_status: z.string(),
  }).optional(),
  clinical_context: z.object({
    conditions: z.array(z.object({ id: z.string(), name: z.string(), status: z.string(), verification_status: z.string(), recorded_at: z.string().nullable() })).optional(),
    allergies: z.array(z.object({ id: z.string(), substance: z.string(), reaction: z.string().nullable(), severity: z.string(), status: z.string(), verification_status: z.string() })).optional(),
    observations: z.array(z.object({ id: z.string(), type: z.string(), value_numeric: z.number().nullable(), value_text: z.string().nullable(), unit: z.string().nullable(), observed_at: z.string() })).optional(),
  }).optional(),
  assessment_history: z.array(z.object({ id: z.string(), created_at: z.string().nullable(), summary: AssessmentSummarySchema, reference_version: z.string() })).optional(),
  recent_activity: z.array(z.object({ type: z.string(), id: z.string(), occurred_at: z.string().nullable(), label: z.string() })).optional(),
});

export const AlertSchema = z.object({
  id: z.string(),
  issue_type: IssueTypeSchema,
  severity: SeveritySchema,
  rule_id: z.string(),
  reference_version: z.string(),
  med_ids: z.array(z.string()),
  med_names: z.array(z.string()),
  match_confidences: z.array(z.number()),
  uncertainty: z.boolean(),
  patient_context_used: z.record(z.unknown()),
  suggested_action: z.string(),
  limitations: z.string(),
  score: z.number(),
  title: z.string(),
  reasoning: z.record(z.unknown()),
  review_status: z.string(),
  review_reason: z.string().nullable(),
});

export const DeprescribingCandidateSchema = z.object({
  med_id: z.string(),
  generic_name: z.string(),
  category: z.enum(["duplicate_class", "renal_concern", "interaction_risk"]),
  evidence: z.string(),
  reference_ids: z.array(z.string()),
});

export const PolypharmacyReviewSchema = z.object({
  is_polypharmacy: z.boolean(),
  active_medication_count: z.number(),
  therapeutic_class_count: z.number(),
  age_at_risk: z.boolean(),
  duplicate_class_groups: z.array(
    z.object({
      drug_class: z.string(),
      medications: z.array(z.string()),
    })
  ),
  renal_concern_count: z.number(),
  interaction_alert_count: z.number(),
  deprescribing_candidates: z.array(DeprescribingCandidateSchema),
  reasoning_chain: z.array(z.string()),
  disclaimer: z.string(),
});

export const AssessmentSchema = z.object({
  id: z.string(),
  patient_id: z.string(),
  reference_version: z.string(),
  summary: AssessmentSummarySchema,
  unresolved_medications: z.array(z.unknown()),
  polypharmacy_review: PolypharmacyReviewSchema.nullable().optional(),
  created_at: z.string().nullable(),
  alerts: z.array(AlertSchema),
  disclaimer: z.string(),
  no_issue_statement: z.string(),
});

export const AssessmentHistoryItemSchema = z.object({
  id: z.string(),
  created_at: z.string().nullable(),
  summary: AssessmentSummarySchema,
});

export const DashboardCountsSchema = z.object({
  patients: z.number(),
  medications: z.number(),
  assessments: z.number(),
  open_alerts: z.number(),
  high_open_alerts: z.number(),
  unresolved_medications: z.number(),
  ambiguous_medications: z.number(),
});

export const DashboardActivityPointSchema = z.object({
  date: z.string(),
  count: z.number(),
});

export const DashboardAlertItemSchema = z.object({
  id: z.string(),
  assessment_id: z.string(),
  patient_id: z.string(),
  title: z.string(),
  severity: SeveritySchema,
  issue_type: IssueTypeSchema,
  rule_id: z.string(),
  med_names: z.array(z.string()),
  review_status: z.string(),
});

export const DashboardUnresolvedMedSchema = z.object({
  id: z.string(),
  patient_id: z.string(),
  original_name: z.string(),
  resolved_med_id: z.string().nullable(),
  resolution_confidence: z.number().nullable(),
  resolution_method: z.string().nullable(),
  resolution_ambiguity: z.boolean(),
});

export const DashboardRecentPatientSchema = z.object({
  id: z.string(),
  age: z.number().nullable(),
  egfr: z.number().nullable(),
  pregnant: z.boolean(),
  medication_count: z.number(),
  created_at: z.string().nullable(),
});

export const DashboardSummarySchema = z.object({
  counts: DashboardCountsSchema,
  severity_distribution: z.record(z.number()),
  assessment_activity: z.array(DashboardActivityPointSchema),
  recent_alerts: z.array(DashboardAlertItemSchema),
  unresolved_queue: z.array(DashboardUnresolvedMedSchema),
  recent_patients: z.array(DashboardRecentPatientSchema),
});

export type DashboardSummary = z.infer<typeof DashboardSummarySchema>;

export const CatalogueSearchResponseSchema = z.object({
  query: z.string(),
  normalized_query: z.string(),
  catalogue_version_id: z.string().nullable().optional(),
  total: z.number(),
  items: z.array(z.record(z.unknown())),
  concepts: z.array(z.record(z.unknown())).optional(),
  ingredients: z.array(z.record(z.unknown())).optional(),
  supplementary_matches: z.array(z.record(z.unknown())).optional(),
  live_lookup: z.record(z.unknown()).nullable().optional(),
});

export const CatalogueVersionSchema = z.object({
  id: z.string(),
  version_tag: z.string(),
  source_name: z.string(),
  source_release: z.string().nullable(),
  status: z.string(),
  is_active: z.boolean(),
});

export const IdentityReviewSchema = z.object({
  id: z.string(),
  patient_id: z.string().nullable(),
  patient_medication_id: z.string().nullable(),
  raw_input: z.string(),
  decision: z.string(),
  target_type: z.string().nullable(),
  target_id: z.string().nullable(),
  catalogue_version_id: z.string().nullable(),
  resolver_outcome: z.string().nullable(),
  confidence: z.number().nullable(),
  reason: z.string().nullable(),
  reviewed_by: z.string().nullable(),
  reviewed_at: z.string(),
});

export const AliasSuggestionSchema = z.object({
  id: z.string(),
  proposed_alias: z.string(),
  normalized_alias: z.string(),
  alias_type: z.string(),
  target_type: z.string(),
  target_id: z.string(),
  suggestion_method: z.string(),
  confidence: z.number(),
  review_status: z.string(),
});

export const CatalogueResolutionResponseSchema = z.object({
  raw_input: z.string(),
  parsed: z.object({
    normalized_name: z.string(),
    strength_text: z.string().nullable(),
    dosage_form_tokens: z.array(z.string()),
    release_tokens: z.array(z.string()),
  }),
  catalogue_resolution: z.object({
    outcome: z.string(),
    requires_clinician_review: z.boolean(),
    catalogue_version_id: z.string().nullable(),
    explanation: z.string(),
    disclaimer: z.string(),
    candidates: z.array(z.record(z.unknown())),
    selected_candidate: z.record(z.unknown()).nullable(),
  }),
});

export type CatalogueSearchResponse = z.infer<typeof CatalogueSearchResponseSchema>;
export type CatalogueResolutionResponse = z.infer<typeof CatalogueResolutionResponseSchema>;
export type Severity = z.infer<typeof SeveritySchema>;
export type IssueType = z.infer<typeof IssueTypeSchema>;
export type Patient = z.infer<typeof PatientSchema>;
export type Alert = z.infer<typeof AlertSchema>;
export type Assessment = z.infer<typeof AssessmentSchema>;
export type AssessmentHistoryItem = z.infer<typeof AssessmentHistoryItemSchema>;
export type PatientCreate = z.input<typeof PatientCreateSchema>;
export type PolypharmacyReview = z.infer<typeof PolypharmacyReviewSchema>;
