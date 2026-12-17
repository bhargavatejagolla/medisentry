import { z } from "zod";
import { apiRequest } from "./api";
import { OrganizationPrescriptionJobSchema } from "./prescription-review-schemas";

export const PharmacySummarySchema = z.object({
  counts: z.object({
    pending_reviews: z.number().nullable(),
    processing_jobs: z.number().nullable(),
    failed_jobs: z.number().nullable(),
    completed_reviews: z.number().nullable(),
    pending_reconciliations: z.number().nullable(),
    unresolved_identities: z.number().nullable(),
    active_safety_alerts: z.number().nullable(),
    assigned_alerts_to_me: z.number().nullable(),
    authorized_patients_total: z.number().nullable(),
  }),
  recent_review_activity: z
    .array(
      z.object({
        id: z.string(),
        job_id: z.string(),
        patient_id: z.string(),
        patient_display_name: z.string(),
        event_type: z.string(),
        field_name: z.string().nullable().optional(),
        reviewer_id: z.string(),
        reviewer_name: z.string(),
        reason: z.string().nullable().optional(),
        created_at: z.string().nullable().optional(),
      })
    )
    .nullable(),
  worker_status: z
    .object({
      enabled: z.boolean().optional(),
      running: z.boolean().optional(),
      last_cycle_at: z.string().nullable().optional(),
      last_error_code: z.string().nullable().optional(),
      processed_jobs: z.number().optional(),
    })
    .nullable(),
});

export const PharmacyQueueItemSchema = OrganizationPrescriptionJobSchema.extend({
  draft_count: z.number(),
  pending_draft_count: z.number(),
  unresolved_draft_count: z.number(),
  latest_reviewer_name: z.string().nullable().optional(),
  reconciliation_applied: z.boolean(),
});

export const PharmacyQueueResponseSchema = z.object({
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
  items: z.array(PharmacyQueueItemSchema),
});

export const UnresolvedIdentityItemSchema = z.object({
  id: z.string(),
  patient_id: z.string(),
  patient_display_name: z.string(),
  original_name: z.string(),
  normalized_name: z.string().nullable().optional(),
  strength: z.string().nullable().optional(),
  dose: z.string().nullable().optional(),
  resolution_status: z.string(),
  resolution_ambiguity: z.boolean(),
  verification_status: z.string(),
  verified: z.boolean(),
  source: z.string(),
});

export const UnresolvedIdentityResponseSchema = z.object({
  total: z.number(),
  limit: z.number(),
  items: z.array(UnresolvedIdentityItemSchema),
});

export const ClinicalEscalationSchema = z.object({
  id: z.string(),
  patient_id: z.string(),
  patient_display_name: z.string().optional(),
  alert_id: z.string(),
  alert_title: z.string().optional(),
  alert_severity: z.string().optional(),
  alert_review_status: z.string().optional(),
  escalated_by_user_id: z.string(),
  escalated_by_name: z.string(),
  assigned_clinician_user_id: z.string().nullable().optional(),
  assigned_clinician_name: z.string().nullable().optional(),
  reason: z.string(),
  clinical_summary: z.string().nullable().optional(),
  status: z.string(),
  version: z.number().optional(),
  clinician_response: z.string().nullable().optional(),
  responded_by_name: z.string().nullable().optional(),
  responded_at: z.string().nullable().optional(),
  closed_at: z.string().nullable().optional(),
  created_at: z.string().nullable().optional(),
});

export const PharmacistPatientContextSchema = z.object({
  patient: z.object({
    id: z.string(),
    display_name: z.string(),
    preferred_name: z.string().nullable().optional(),
    age: z.number().nullable().optional(),
    weight_kg: z.number().nullable().optional(),
    egfr: z.number().nullable().optional(),
    allergy_status: z.string(),
    pregnancy_status: z.string().nullable().optional(),
  }),
  verified_medications: z.array(
    z.object({
      id: z.string(),
      name: z.string(),
      original_name: z.string(),
      strength: z.string().nullable().optional(),
      dose: z.string().nullable().optional(),
      route: z.string().nullable().optional(),
      frequency: z.string().nullable().optional(),
      status: z.string(),
      source: z.string(),
      verification_status: z.string(),
      verified_at: z.string().nullable().optional(),
      resolution_status: z.string(),
    })
  ),
  unconfirmed_medications: z.array(
    z.object({
      id: z.string(),
      name: z.string(),
      original_name: z.string(),
      strength: z.string().nullable().optional(),
      dose: z.string().nullable().optional(),
      status: z.string(),
      source: z.string(),
      verification_status: z.string(),
      resolution_status: z.string(),
      resolution_ambiguity: z.boolean(),
    })
  ),
  medication_changes: z.array(
    z.object({
      id: z.string(),
      patient_medication_id: z.string(),
      change_type: z.string(),
      changed_by: z.string().nullable().optional(),
      effective_at: z.string(),
      recorded_at: z.string(),
    })
  ),
  allergies: z.array(
    z.object({
      id: z.string(),
      substance: z.string(),
      reaction: z.string().nullable().optional(),
      severity: z.string().nullable().optional(),
      status: z.string(),
      source: z.string(),
      verification_status: z.string(),
    })
  ),
  conditions: z.array(
    z.object({
      id: z.string(),
      condition_name: z.string(),
      status: z.string(),
      source: z.string(),
      verification_status: z.string(),
    })
  ),
  observations: z.array(
    z.object({
      id: z.string(),
      observation_type: z.string(),
      value_numeric: z.number().nullable().optional(),
      value_text: z.string().nullable().optional(),
      unit: z.string().nullable().optional(),
      source: z.string(),
      verification_status: z.string(),
      observed_at: z.string().nullable().optional(),
    })
  ),
  documents: z
    .array(
      z.object({
        id: z.string(),
        filename: z.string(),
        prescriber_name: z.string().nullable().optional(),
        facility_name: z.string().nullable().optional(),
        prescription_date: z.string().nullable().optional(),
        created_at: z.string().nullable().optional(),
        job_id: z.string().nullable().optional(),
        job_status: z.string().nullable().optional(),
      })
    )
    .nullable(),
  assessments: z
    .array(
      z.object({
        id: z.string(),
        risk_tier: z.string(),
        total_alerts: z.number(),
        created_at: z.string().nullable().optional(),
      })
    )
    .nullable(),
  prescription_review_history: z
    .array(
      z.object({
        id: z.string(),
        job_id: z.string(),
        event_type: z.string(),
        field_name: z.string().nullable().optional(),
        reason: z.string().nullable().optional(),
        reviewer_id: z.string(),
        created_at: z.string().nullable().optional(),
      })
    )
    .nullable(),
  reconciliation_sessions: z.array(
    z.object({
      id: z.string(),
      status: z.string(),
      source_label: z.string().nullable().optional(),
      created_at: z.string().nullable().optional(),
      completed_at: z.string().nullable().optional(),
    })
  ),
  safety_alerts: z
    .array(
      z.object({
        id: z.string(),
        title: z.string(),
        severity: z.string(),
        issue_type: z.string(),
        review_status: z.string(),
        suggested_action: z.string(),
      })
    )
    .nullable(),
  escalations: z
    .array(
      z.object({
        id: z.string(),
        alert_id: z.string(),
        status: z.string(),
        reason: z.string(),
        clinician_response: z.string().nullable().optional(),
        created_at: z.string().nullable().optional(),
      })
    )
    .nullable(),
  audit_events: z
    .array(
      z.object({
        id: z.string(),
        action: z.string(),
        target_type: z.string(),
        target_id: z.string().nullable().optional(),
        actor_user_id: z.string().nullable().optional(),
        occurred_at: z.string().nullable().optional(),
      })
    )
    .nullable(),
});

export type ClinicalEscalation = z.infer<typeof ClinicalEscalationSchema>;
export type PharmacistPatientContext = z.infer<typeof PharmacistPatientContextSchema>;

export type PharmacySummary = z.infer<typeof PharmacySummarySchema>;
export type PharmacyQueueResponse = z.infer<typeof PharmacyQueueResponseSchema>;
export type PharmacyQueueItem = z.infer<typeof PharmacyQueueItemSchema>;
export type UnresolvedIdentityItem = z.infer<typeof UnresolvedIdentityItemSchema>;
export type UnresolvedIdentityResponse = z.infer<typeof UnresolvedIdentityResponseSchema>;

export const pharmacyApi = {
  getSummary: () => apiRequest("/pharmacy/summary", PharmacySummarySchema),

  getPrescriptionQueue: (params?: {
    status?: string;
    q?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.q) qs.set("q", params.q);
    qs.set("limit", String(params?.limit ?? 15));
    qs.set("offset", String(params?.offset ?? 0));
    return apiRequest(`/pharmacy/prescription-queue?${qs.toString()}`, PharmacyQueueResponseSchema);
  },

  getUnresolvedIdentities: (limit = 12) =>
    apiRequest(
      `/pharmacy/unresolved-identities?limit=${limit}`,
      UnresolvedIdentityResponseSchema
    ),

  getEscalations: (status?: string, limit = 20) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (status) qs.set("status", status);
    return apiRequest(`/pharmacy/escalations?${qs.toString()}`, z.array(ClinicalEscalationSchema));
  },

  getPatientContext: (patientId: string) =>
    apiRequest(
      `/pharmacy/patients/${encodeURIComponent(patientId)}/context`,
      PharmacistPatientContextSchema
    ),

  listAlertEscalations: (alertId: string) =>
    apiRequest(
      `/alerts/${encodeURIComponent(alertId)}/escalations`,
      z.array(ClinicalEscalationSchema)
    ),

  listAssignableClinicians: () =>
    apiRequest(
      "/alerts/assignable-members?permission=assessment.run",
      z.array(
        z.object({
          user_id: z.string(),
          display_name: z.string().nullable().optional(),
          email: z.string().nullable().optional(),
          role: z.string().nullable().optional(),
        })
      )
    ),

  createAlertEscalation: (
    alertId: string,
    payload: {
      reason: string;
      clinical_summary?: string | null;
      assigned_clinician_user_id?: string | null;
      expected_alert_version?: number;
    }
  ) =>
    apiRequest(`/alerts/${encodeURIComponent(alertId)}/escalations`, ClinicalEscalationSchema, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  respondToEscalation: (
    escalationId: string,
    payload: {
      action: "acknowledge" | "respond" | "close";
      response_note?: string | null;
      expected_version?: number;
      idempotency_key?: string;
    }
  ) =>
    apiRequest(
      `/alerts/escalations/${encodeURIComponent(escalationId)}/respond`,
      ClinicalEscalationSchema,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
};
