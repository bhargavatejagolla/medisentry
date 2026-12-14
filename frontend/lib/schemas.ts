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
  "allergy",
  "pregnancy",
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
  polypharmacy_intelligence: z
    .object({
      active_medication_count: z.number(),
      therapeutic_class_count: z.number(),
      is_polypharmacy: z.boolean(),
      is_hyper_polypharmacy: z.boolean(),
      age_at_risk: z.boolean(),
      monitoring_requirements: z.array(
        z.object({
          monitoring_focus: z.string(),
          medications: z.array(z.string()),
          guidance: z.string(),
        })
      ),
      reasoning_chain: z.array(z.string()),
      disclaimer: z.string(),
    })
    .optional(),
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

export const AlertEvidenceRecordSchema = z.object({
  id: z.string(),
  evidence_type: z.string(),
  source_name: z.string(),
  source_version: z.string().nullable().optional(),
  locator: z.string().nullable().optional(),
  summary_text: z.string(),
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
  version: z.number().optional(),
  assigned_to_user_id: z.string().nullable().optional(),
  evidence_records: z.array(AlertEvidenceRecordSchema).optional(),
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

export const ClinicalContextSnapshotSchema = z.object({
  demographics: z.object({
    age: z.number().nullable(),
    weight_kg: z.number().nullable(),
    egfr: z.number().nullable(),
    pregnant: z.boolean(),
    pregnancy_status: z.string(),
  }),
  allergy_status: z.string(),
  active_diagnoses: z.array(z.string()),
  data_quality: z.object({
    missing_context: z.array(z.string()),
    stale_observations: z.array(z.string()),
    contradictory_information: z.array(z.string()),
  }),
  context_built_at: z.string(),
});

export const AssessmentSchema = z.object({
  id: z.string(),
  patient_id: z.string(),
  reference_version: z.string(),
  summary: AssessmentSummarySchema,
  clinical_context: ClinicalContextSnapshotSchema.nullable().optional(),
  assessment_completeness: z.string().optional(),
  incomplete_reasons: z.array(z.string()).optional(),
  failed_evaluators: z
    .array(
      z.object({
        rule_code: z.string(),
        domain: z.string(),
        error: z.string().nullable().optional(),
      })
    )
    .optional(),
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
  operational_metrics: z
    .object({
      review_status_counts: z.record(z.number()),
      resolution_rate_pct: z.number(),
      closure_rate_pct: z.number().optional(),
      avg_review_hours: z.number().nullable(),
      assigned_to_me: z.number(),
      unassigned_active: z.number(),
    })
    .optional(),
  reassessment_queue: z
    .array(
      z.object({
        patient_id: z.string(),
        display_name: z.string(),
        reason: z.string(),
        latest_change_at: z.string(),
        last_assessed_at: z.string().nullable(),
      })
    )
    .optional(),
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

export const ClinicalSourceSchema = z.object({
  source_id: z.string(),
  source_code: z.string(),
  organization: z.string(),
  source_name: z.string(),
  source_type: z.string(),
  source_url: z.string().nullable(),
  publication_version: z.string().nullable(),
  license_name: z.string().nullable(),
  review_status: z.string(),
});

export const ClinicalEvidenceSchema = z.object({
  evidence_id: z.string(),
  evidence_code: z.string(),
  source_id: z.string(),
  source_name: z.string(),
  locator: z.string(),
  summary_text: z.string(),
  evidence_quality: z.string(),
  applicable_concepts: z.array(z.string()),
  limitations: z.string(),
  effective_date: z.string().nullable(),
  review_status: z.string(),
  source_version: z.string().nullable().optional(),
  expires_at: z.string().nullable().optional(),
  freshness_status: z.string().optional(),
});

export const ExpandedMedicationSchema = z.object({
  entry_index: z.number(),
  patient_medication_id: z.string().nullable(),
  original_name: z.string(),
  status: z.string(),
  concept_id: z.string().nullable(),
  product_id: z.string().nullable(),
  ingredients: z.array(z.string()),
  identity_confidence: z.number(),
  is_unresolved: z.boolean(),
  is_ambiguous: z.boolean(),
  resolution_method: z.string(),
});

export const InteractionFindingSchema = z.object({
  rule_id: z.string(),
  rule_code: z.string(),
  rule_version: z.string(),
  ingredient_a: z.string(),
  ingredient_b: z.string(),
  additional_ingredients: z.array(z.string()),
  involved_medication_names: z.array(z.string()),
  involved_medication_ids: z.array(z.string()),
  severity: SeveritySchema,
  clinical_significance: z.string(),
  mechanism: z.string().nullable(),
  evidence_quality: z.string(),
  identity_confidence: z.number(),
  uncertainty: z.boolean(),
  has_conflicting_evidence: z.boolean(),
  suggested_action: z.string(),
  limitations: z.string(),
  explanation: z.string(),
  evidence_records: z.array(ClinicalEvidenceSchema),
});

export const InteractionEvaluationResponseSchema = z.object({
  expanded_medications: z.array(ExpandedMedicationSchema),
  findings: z.array(InteractionFindingSchema),
  disclaimer: z.string(),
});

export const DuplicateTherapyFindingSchema = z.object({
  finding_id: z.string(),
  duplicate_category: z.string(),
  severity: SeveritySchema,
  rule_code: z.string(),
  rule_version: z.string(),
  shared_ingredient: z.string().nullable(),
  shared_class: z.string().nullable(),
  involved_medication_names: z.array(z.string()),
  involved_medication_ids: z.array(z.string()),
  prescribers: z.array(z.string()),
  sources: z.array(z.string()),
  strengths_detected: z.array(z.string()),
  is_intentional_combination_candidate: z.boolean(),
  intentional_rationale: z.string().nullable(),
  estimated_total_daily_mg: z.number().nullable(),
  daily_limit_mg: z.number().nullable(),
  identity_confidence: z.number(),
  uncertainty: z.boolean(),
  suggested_action: z.string(),
  limitations: z.string(),
  explanation: z.string(),
  evidence_records: z.array(ClinicalEvidenceSchema),
});

export const DuplicateEvaluationResponseSchema = z.object({
  expanded_medications: z.array(ExpandedMedicationSchema),
  findings: z.array(DuplicateTherapyFindingSchema),
  disclaimer: z.string(),
});

export const RenalDoseFindingSchema = z.object({
  finding_id: z.string(),
  renal_category: z.string(),
  severity: SeveritySchema,
  rule_code: z.string(),
  rule_version: z.string(),
  ingredient: z.string(),
  medication_name: z.string(),
  medication_id: z.string(),
  patient_egfr: z.number().nullable(),
  egfr_threshold: z.number().nullable(),
  egfr_is_stale: z.boolean(),
  estimated_daily_mg: z.number().nullable(),
  recommended_max_daily_mg: z.number().nullable(),
  identity_confidence: z.number(),
  uncertainty: z.boolean(),
  suggested_action: z.string(),
  limitations: z.string(),
  explanation: z.string(),
  evidence_records: z.array(ClinicalEvidenceSchema),
});

export const RenalEvaluationResponseSchema = z.object({
  expanded_medications: z.array(ExpandedMedicationSchema),
  findings: z.array(RenalDoseFindingSchema),
  disclaimer: z.string(),
});

export const AlertReviewHistoryItemSchema = z.object({
  id: z.string(),
  alert_id: z.string(),
  reviewer_id: z.string().nullable().optional(),
  reviewer_role: z.string().nullable().optional(),
  decision: z.string(),
  previous_status: z.string().nullable().optional(),
  new_status: z.string().nullable().optional(),
  reason: z.string().nullable().optional(),
  note: z.string().nullable().optional(),
  occurred_at: z.string().nullable().optional(),
});

export const AlertMedicationProvenanceSchema = z.object({
  id: z.string(),
  patient_medication_id: z.string().nullable(),
  original_name: z.string(),
  resolved_med_id: z.string().nullable(),
  match_confidence: z.number().nullable(),
  status: z.string(),
  resolution_method: z.string().nullable().optional(),
  resolution_status: z.string().nullable().optional(),
  resolution_ambiguity: z.boolean().optional(),
  catalogue_version_id: z.string().nullable().optional(),
});

export const AlertTimelineEventSchema = z.object({
  id: z.string(),
  event_type: z.enum(["review", "assignment", "audit"]),
  action: z.string(),
  actor_id: z.string().nullable().optional(),
  actor_name: z.string().nullable().optional(),
  actor_role: z.string().nullable().optional(),
  summary: z.string(),
  reason: z.string().nullable().optional(),
  note: z.string().nullable().optional(),
  occurred_at: z.string().nullable().optional(),
});

export const AssignableMemberSchema = z.object({
  user_id: z.string(),
  display_name: z.string(),
  email: z.string().nullable().optional(),
  role: z.string(),
});

export const AlertDetailSchema = AlertSchema.extend({
  assigned_to_name: z.string().nullable().optional(),
  assessment_id: z.string(),
  patient_id: z.string(),
  patient_summary: z
    .object({
      id: z.string(),
      display_name: z.string().nullable().optional(),
      preferred_name: z.string().nullable().optional(),
      age: z.number().nullable().optional(),
      egfr: z.number().nullable().optional(),
      pregnant: z.boolean().optional(),
      pregnancy_status: z.string().nullable().optional(),
    })
    .nullable()
    .optional(),
  assessment_summary: z
    .object({
      id: z.string(),
      created_at: z.string().nullable().optional(),
      reference_version: z.string(),
      assessment_completeness: z.string(),
      incomplete_reasons: z.array(z.string()),
      failed_evaluators: z.array(z.string()),
      catalogue_version_id: z.string().nullable().optional(),
    })
    .nullable()
    .optional(),
  medication_provenance: z.array(AlertMedicationProvenanceSchema),
  rule_intelligence: z
    .object({
      rule_id: z.string(),
      rule_code: z.string(),
      version: z.string(),
      rule_type: z.string(),
      title: z.string(),
      status: z.string(),
      clinical_significance: z.string(),
      is_retired: z.boolean(),
      is_draft: z.boolean(),
    })
    .nullable()
    .optional(),
  evidence_intelligence: z.array(
    z.object({
      id: z.string(),
      evidence_type: z.string(),
      source_name: z.string(),
      source_version: z.string().nullable().optional(),
      locator: z.string().nullable().optional(),
      summary_text: z.string(),
      payload: z.record(z.unknown()).optional(),
      evidence_code: z.string().nullable().optional(),
      evidence_quality: z.string().nullable().optional(),
      registry_status: z.string().nullable().optional(),
      effective_date: z.string().nullable().optional(),
      expires_at: z.string().nullable().optional(),
      freshness_status: z.string(),
      limitations: z.string().optional(),
    })
  ),
  reviews: z.array(AlertReviewHistoryItemSchema),
  timeline: z.array(AlertTimelineEventSchema).optional(),
});

export const WorkqueueAlertItemSchema = z.object({
  id: z.string(),
  assessment_id: z.string(),
  patient_id: z.string(),
  patient_display_name: z.string(),
  title: z.string(),
  severity: SeveritySchema,
  issue_type: IssueTypeSchema,
  rule_id: z.string(),
  med_names: z.array(z.string()),
  score: z.number(),
  review_status: z.string(),
  assigned_to_user_id: z.string().nullable().optional(),
  assigned_to_name: z.string().nullable().optional(),
  version: z.number(),
  uncertainty: z.boolean(),
  created_at: z.string().nullable().optional(),
});

export const WorkqueueGroupSchema = z.object({
  group_key: z.string(),
  group_label: z.string(),
  count: z.number(),
  highest_severity: SeveritySchema,
  top_score: z.number(),
  alerts: z.array(WorkqueueAlertItemSchema),
});

export const WorkqueueResponseSchema = z.object({
  total_matching: z.number(),
  total_groups: z.number().optional(),
  limit: z.number().optional(),
  offset: z.number().optional(),
  group_by: z.string(),
  fatigue_metrics: z.object({
    raw_active_alerts: z.number(),
    patient_rule_cluster_count: z.number(),
    potential_consolidation_pct: z.number(),
    repeated_patient_rule_clusters: z.number(),
    assigned_to_me_count: z.number(),
    unassigned_active_count: z.number(),
  }),
  items: z.array(WorkqueueAlertItemSchema),
  groups: z.array(WorkqueueGroupSchema),
});

export const AssessmentComparisonSchema = z.object({
  baseline_id: z.string(),
  current_id: z.string(),
  patient_id: z.string(),
  is_incomplete_comparison: z.boolean().optional(),
  baseline_completeness: z.string().optional(),
  current_completeness: z.string().optional(),
  new_findings: z.array(AlertSchema),
  resolved_findings: z.array(AlertSchema),
  disappeared_findings: z
    .array(
      z.object({
        alert: AlertSchema,
        resolution_classification: z.string(),
        reason: z.string(),
      })
    )
    .optional(),
  persistent_findings: z.array(AlertSchema),
  context_diff: z
    .array(
      z.object({
        field: z.string(),
        baseline_value: z.unknown(),
        current_value: z.unknown(),
      })
    )
    .optional(),
  medications_changed: z
    .array(
      z.object({
        name: z.string(),
        baseline_status: z.string(),
        current_status: z.string(),
        baseline_resolved_id: z.string().nullable().optional(),
        current_resolved_id: z.string().nullable().optional(),
      })
    )
    .optional(),
  medications_added: z.array(z.string()),
  medications_removed: z.array(z.string()),
});

export const PatientTimelineEventSchema = z.object({
  event_id: z.string(),
  event_type: z.string(),
  subtype: z.string(),
  title: z.string(),
  effective_at: z.string().nullable(),
  recorded_at: z.string().nullable(),
  actor_id: z.string().nullable().optional(),
  actor_name: z.string().nullable().optional(),
  source: z.string().nullable().optional(),
  previous_state: z.record(z.unknown()).nullable().optional(),
  new_state: z.record(z.unknown()).nullable().optional(),
  reason: z.string().nullable().optional(),
  reference_id: z.string().nullable().optional(),
});

export const PatientTimelinePageSchema = z.object({
  items: z.array(PatientTimelineEventSchema),
  next_cursor: z.string().nullable().optional(),
  has_more: z.boolean(),
});

export const PatientTrendsSchema = z.object({
  patient_id: z.string(),
  assessment_points: z.array(
    z.object({
      assessment_id: z.string(),
      assessed_at: z.string().nullable(),
      completeness_status: z.string(),
      medication_count: z.number(),
      unresolved_med_count: z.number(),
      total_alerts: z.number(),
      open_alert_count: z.number(),
      high_count: z.number(),
      moderate_count: z.number(),
      interaction_count: z.number(),
      duplicate_count: z.number(),
      renal_count: z.number(),
      contraindication_count: z.number(),
    })
  ),
  egfr_series: z.array(
    z.object({
      observed_at: z.string().nullable(),
      value: z.number(),
      unit: z.string().nullable().optional(),
    })
  ),
});

export const MonitoringOverviewSchema = z.object({
  counts: z.object({
    pending_requests: z.number(),
    active_schedules: z.number(),
    overdue_schedules: z.number(),
  }),
  worker_status: z
    .object({
      state: z.string().optional(),
      running: z.boolean(),
      interval_seconds: z.number(),
      total_runs: z.number(),
      total_created_requests: z.number(),
      skipped_lock_busy_count: z.number().optional(),
      consecutive_failures: z.number(),
      last_heartbeat_at: z.string().nullable().optional(),
      last_run_at: z.string().nullable(),
      last_success_at: z.string().nullable(),
      last_error_code: z.string().nullable().optional(),
      last_error_message: z.string().nullable().optional(),
    })
    .optional(),
  pending_requests: z.array(
    z.object({
      id: z.string(),
      patient_id: z.string(),
      patient_display_name: z.string(),
      trigger_type: z.string(),
      reason: z.string(),
      status: z.string(),
      due_at: z.string().nullable(),
      created_at: z.string().nullable(),
    })
  ),
  schedules: z.array(
    z.object({
      id: z.string(),
      patient_id: z.string(),
      patient_display_name: z.string(),
      cadence_days: z.number(),
      status: z.string(),
      is_overdue: z.boolean(),
      last_assessed_at: z.string().nullable(),
      next_due_at: z.string().nullable(),
    })
  ),
});

export type ClinicalSource = z.infer<typeof ClinicalSourceSchema>;
export type ClinicalEvidence = z.infer<typeof ClinicalEvidenceSchema>;
export type ExpandedMedication = z.infer<typeof ExpandedMedicationSchema>;
export type InteractionFinding = z.infer<typeof InteractionFindingSchema>;
export type InteractionEvaluationResponse = z.infer<typeof InteractionEvaluationResponseSchema>;
export type DuplicateTherapyFinding = z.infer<typeof DuplicateTherapyFindingSchema>;
export type DuplicateEvaluationResponse = z.infer<typeof DuplicateEvaluationResponseSchema>;
export type RenalDoseFinding = z.infer<typeof RenalDoseFindingSchema>;
export type RenalEvaluationResponse = z.infer<typeof RenalEvaluationResponseSchema>;
export type CatalogueSearchResponse = z.infer<typeof CatalogueSearchResponseSchema>;
export type CatalogueResolutionResponse = z.infer<typeof CatalogueResolutionResponseSchema>;
export type Severity = z.infer<typeof SeveritySchema>;
export type IssueType = z.infer<typeof IssueTypeSchema>;
export type Patient = z.infer<typeof PatientSchema>;
export type Alert = z.infer<typeof AlertSchema>;
export type AlertDetail = z.infer<typeof AlertDetailSchema>;
export type WorkqueueResponse = z.infer<typeof WorkqueueResponseSchema>;
export type WorkqueueAlertItem = z.infer<typeof WorkqueueAlertItemSchema>;
export type Assessment = z.infer<typeof AssessmentSchema>;
export type AssessmentHistoryItem = z.infer<typeof AssessmentHistoryItemSchema>;
export type PatientCreate = z.input<typeof PatientCreateSchema>;
export type PolypharmacyReview = z.infer<typeof PolypharmacyReviewSchema>;
