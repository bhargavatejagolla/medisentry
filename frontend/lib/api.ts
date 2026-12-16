import { z } from "zod";
import { createClient } from "@/lib/supabase/client";
import { getActiveOrganizationId } from "@/lib/active-organization";
import {
  AlertDetailSchema,
  AlertReviewHistoryItemSchema,
  AlertTimelineEventSchema,
  AssignableMemberSchema,
  MonitoringOverviewSchema,
  PatientTimelinePageSchema,
  PatientTrendsSchema,
  WorkqueueResponseSchema,
  AliasSuggestionSchema,
  AssessmentComparisonSchema,
  AssessmentHistoryItemSchema,
  AssessmentSchema,
  CatalogueResolutionResponseSchema,
  CatalogueSearchResponseSchema,
  CatalogueVersionSchema,
  ClinicalEvidenceSchema,
  ClinicalSourceSchema,
  DashboardSummarySchema,
  DuplicateEvaluationResponseSchema,
  IdentityReviewSchema,
  InteractionEvaluationResponseSchema,
  PatientCreate,
  PatientSchema,
  RenalEvaluationResponseSchema,
} from "./schemas";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  detail: string;
  isNetworkError: boolean;

  constructor(status: number, detail: string, isNetworkError = false) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.isNetworkError = isNetworkError;
  }

  get isNotFound(): boolean {
    return this.status === 404;
  }

  get isUnauthorized(): boolean {
    return this.status === 401 || this.status === 403;
  }
}

export type ApiRequestOptions = {
  /**
   * Allows explicitly scoped self-service endpoints (currently /portal/*) to run
   * before a user has an organization membership. The backend must authorize
   * these routes using the authenticated identity and resource-level checks.
   */
  organizationOptional?: boolean;
};

export async function apiRequest<T>(
  path: string,
  schema: z.ZodSchema<T>,
  init?: RequestInit,
  options?: ApiRequestOptions
): Promise<T> {
  return req(path, schema, init, options);
}

async function req<T>(
  path: string,
  schema: z.ZodSchema<T>,
  init?: RequestInit,
  options?: ApiRequestOptions
): Promise<T> {
  const supabase = createClient();
  const { data: initial, error: sessionError } = await supabase.auth.getSession();
  if (sessionError || !initial.session?.access_token) {
    throw new ApiError(401, "Your session has expired. Please sign in again.");
  }

  if (options?.organizationOptional && !path.startsWith("/portal/")) {
    throw new ApiError(400, "Organization-free requests are restricted to authenticated patient portal endpoints.");
  }

  const organizationId = getActiveOrganizationId();
  if (!organizationId && !options?.organizationOptional) {
    throw new ApiError(403, "No active organization selected. Ask your organization administrator for access.");
  }

  const send = (token: string) => fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      ...(typeof FormData !== "undefined" && init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      Authorization: `Bearer ${token}`,
      ...(organizationId ? { "X-Organization-ID": organizationId } : {}),
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });

  let res: Response;
  try {
    res = await send(initial.session.access_token);
    if (res.status === 401) {
      // A token can expire or be revoked between getSession() and the API request.
      const { data: refreshed, error } = await supabase.auth.refreshSession();
      if (!error && refreshed.session?.access_token) {
        res = await send(refreshed.session.access_token);
      }
    }
  } catch {
    throw new ApiError(
      0,
      `Cannot connect to MediSentry backend at ${BASE}. Make sure FastAPI is running.`,
      true
    );
  }

  if (!res.ok) {
    let detail = res.statusText || `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (typeof errBody?.detail === "string") {
        detail = errBody.detail;
      } else if (Array.isArray(errBody?.detail)) {
        detail = errBody.detail
          .map((d: { msg?: string }) => d?.msg ?? JSON.stringify(d))
          .join("; ");
      } else if (errBody?.detail !== undefined) {
        detail = JSON.stringify(errBody.detail);
      }
    } catch {
      const responseText = await res.text().catch(() => "");
      if (responseText) detail = responseText;
    }
    throw new ApiError(res.status, detail);
  }

  const json = await res.json();
  return schema.parse(json);
}

export const api = {
  getDashboardSummary: () =>
    req("/dashboard/summary", DashboardSummarySchema),

  listPatients: (q?: string, status: "active" | "archived" | "all" = "active") => {
    const params = new URLSearchParams();
    if (q?.trim()) params.set("q", q.trim());
    params.set("status", status);
    return req(`/patients?${params.toString()}`, z.array(PatientSchema));
  },

  getPatient: (id: string) => req(`/patients/${id}`, PatientSchema),

  updatePatient: (id: string, payload: Record<string, unknown>) =>
    req(`/patients/${id}`, PatientSchema, { method: "PATCH", body: JSON.stringify(payload) }),

  archivePatient: (id: string, reason?: string) =>
    req(`/patients/${id}/archive`, PatientSchema, { method: "POST", body: JSON.stringify({ reason }) }),

  restorePatient: (id: string) =>
    req(`/patients/${id}/restore`, PatientSchema, { method: "POST" }),

  createPatient: (payload: PatientCreate) =>
    req("/patients", PatientSchema, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listPatientMedications: (patientId: string) =>
    req(`/patients/${patientId}/medications`, z.array(z.record(z.unknown()))),
  createPatientMedication: (patientId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/medications`, z.record(z.unknown()), { method: "POST", body: JSON.stringify(payload) }),
  updatePatientMedication: (patientId: string, medicationId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/medications/${medicationId}`, z.record(z.unknown()), { method: "PATCH", body: JSON.stringify(payload) }),
  discontinuePatientMedication: (patientId: string, medicationId: string, reason: string) =>
    req(`/patients/${patientId}/medications/${medicationId}/discontinue?reason=${encodeURIComponent(reason)}`, z.record(z.unknown()), { method: "POST" }),
  getPatientMedicationHistory: (patientId: string, medicationId: string) =>
    req(`/patients/${patientId}/medications/${medicationId}/history`, z.array(z.record(z.unknown()))),
  listMedicationReconciliations: (patientId: string) =>
    req(`/patients/${patientId}/reconciliations`, z.array(z.record(z.unknown()))),
  createMedicationReconciliation: (patientId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/reconciliations`, z.record(z.unknown()), { method: "POST", body: JSON.stringify(payload) }),
  getMedicationReconciliation: (patientId: string, sessionId: string) =>
    req(`/patients/${patientId}/reconciliations/${sessionId}`, z.record(z.unknown())),
  updateMedicationReconciliation: (patientId: string, sessionId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/reconciliations/${sessionId}`, z.record(z.unknown()), { method: "PATCH", body: JSON.stringify(payload) }),
  addMedicationReconciliationItem: (patientId: string, sessionId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/reconciliations/${sessionId}/items`, z.record(z.unknown()), { method: "POST", body: JSON.stringify(payload) }),
  importMedicationReconciliationItems: (patientId: string, sessionId: string, items: Record<string, unknown>[]) =>
    req(`/patients/${patientId}/reconciliations/${sessionId}/items/import`, z.array(z.record(z.unknown())), { method: "POST", body: JSON.stringify({ items }) }),
  reviewMedicationReconciliationItem: (patientId: string, sessionId: string, itemId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/reconciliations/${sessionId}/items/${itemId}`, z.record(z.unknown()), { method: "PATCH", body: JSON.stringify(payload) }),
  completeMedicationReconciliation: (patientId: string, sessionId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/reconciliations/${sessionId}/complete`, z.record(z.unknown()), { method: "POST", body: JSON.stringify(payload) }),

  getPatientClinicalContext: (patientId: string) =>
    req(`/patients/${patientId}/clinical-context`, z.object({
      patient_id: z.string(), allergy_knowledge_status: z.string(),
      conditions: z.array(z.record(z.unknown())), allergies: z.array(z.record(z.unknown())),
      observations: z.array(z.record(z.unknown())), context_completeness: z.record(z.boolean()),
    })),

  createPatientCondition: (patientId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/conditions`, z.record(z.unknown()), { method: "POST", body: JSON.stringify(payload) }),
  updatePatientCondition: (patientId: string, conditionId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/conditions/${conditionId}`, z.record(z.unknown()), { method: "PATCH", body: JSON.stringify(payload) }),
  createPatientAllergy: (patientId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/allergies`, z.record(z.unknown()), { method: "POST", body: JSON.stringify(payload) }),
  updatePatientAllergy: (patientId: string, allergyId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/allergies/${allergyId}`, z.record(z.unknown()), { method: "PATCH", body: JSON.stringify(payload) }),
  createPatientObservation: (patientId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/observations`, z.record(z.unknown()), { method: "POST", body: JSON.stringify(payload) }),

  getPatientTimeline: (patientId: string) =>
    req(`/patients/${patientId}/timeline`, z.object({
      patient_id: z.string(), events: z.array(z.object({
        id: z.string(), type: z.string(), occurred_at: z.string(), title: z.string(),
        description: z.string().nullable().optional(), status: z.string().optional(),
        verification_status: z.string().optional(), source: z.string().optional(),
      })), total_returned: z.number(), chronology: z.string(),
    })),

  createPatientEncounter: (patientId: string, payload: Record<string, unknown>) =>
    req(`/patients/${patientId}/encounters`, z.object({
      id: z.string(), encounter_type: z.string(), started_at: z.string(), ended_at: z.string().nullable(),
      clinician_id: z.string().nullable(), encounter_status: z.string(), reason: z.string().nullable(),
      summary: z.string().nullable(), recorded_by: z.string().nullable(), recorded_at: z.string(),
    }), { method: "POST", body: JSON.stringify(payload) }),

  runAssessment: (patientId: string) =>
    req(`/assessments/patients/${patientId}`, AssessmentSchema, {
      method: "POST",
    }),

  getAssessment: (id: string) => req(`/assessments/${id}`, AssessmentSchema),

  history: (patientId: string) =>
    req(
      `/assessments/patients/${patientId}/history`,
      z.array(AssessmentHistoryItemSchema)
    ),

  listPatientDocuments: (patientId: string) =>
    req(`/patients/${patientId}/documents`, z.array(z.object({
      id: z.string(), filename: z.string(), content_type: z.string(),
      size_bytes: z.number(),
      prescriber_name: z.string().nullable().optional(),
      prescriber_specialty: z.string().nullable().optional(),
      facility_name: z.string().nullable().optional(),
      prescription_date: z.string().nullable().optional(),
      created_at: z.string(),
    }))),

  uploadPatientDocument: (
    patientId: string,
    file: File,
    meta?: {
      prescriber_name?: string;
      prescriber_specialty?: string;
      facility_name?: string;
      prescription_date?: string;
    }
  ) => {
    const body = new FormData();
    body.append("file", file);
    if (meta?.prescriber_name?.trim()) body.append("prescriber_name", meta.prescriber_name.trim());
    if (meta?.prescriber_specialty?.trim()) body.append("prescriber_specialty", meta.prescriber_specialty.trim());
    if (meta?.facility_name?.trim()) body.append("facility_name", meta.facility_name.trim());
    if (meta?.prescription_date?.trim()) body.append("prescription_date", meta.prescription_date.trim());
    return req(`/patients/${patientId}/documents`, z.object({
      id: z.string(), patient_id: z.string(), filename: z.string(),
      content_type: z.string(), size_bytes: z.number(),
      prescriber_name: z.string().nullable().optional(),
      prescriber_specialty: z.string().nullable().optional(),
      facility_name: z.string().nullable().optional(),
      prescription_date: z.string().nullable().optional(),
      created_at: z.string().nullable(),
    }), { method: "POST", body });
  },

  getPatientDocumentDownload: (patientId: string, documentId: string) =>
    req(`/patients/${patientId}/documents/${documentId}/download`, z.object({
      signed_url: z.string(), expires_in: z.number(), filename: z.string(),
    })),

  getConsolidatedView: (patientId: string) =>
    req(
      `/patients/${patientId}/consolidated-view`,
      z.object({
        patient_id: z.string(),
        display_name: z.string(),
        age: z.number().nullable().optional(),
        egfr: z.number().nullable().optional(),
        weight_kg: z.number().nullable().optional(),
        pregnant: z.boolean().nullable().optional(),
        active_medication_count: z.number(),
        total_medication_count: z.number(),
        multi_doctor_sources: z.array(
          z.object({
            document_id: z.string(),
            filename: z.string(),
            prescriber_name: z.string().nullable().optional(),
            prescriber_specialty: z.string().nullable().optional(),
            facility_name: z.string().nullable().optional(),
            prescription_date: z.string().nullable().optional(),
            uploaded_at: z.string().nullable().optional(),
          })
        ),
        duplicate_generic_groups: z.array(
          z.object({
            generic_name: z.string(),
            count: z.number(),
            entries: z.array(
              z.object({
                id: z.string(),
                original_name: z.string(),
                dose: z.string().nullable().optional(),
                frequency: z.string().nullable().optional(),
                source: z.string(),
              })
            ),
          })
        ),
        completeness_gaps: z.array(
          z.object({
            code: z.string(),
            label: z.string(),
          })
        ),
        patient_correction_requests: z.array(
          z.object({
            id: z.string(),
            medication_name: z.string(),
            message: z.string(),
            requires_staff_review: z.boolean(),
            created_at: z.string().nullable().optional(),
          })
        ),
        safeguard_notice: z.string(),
      })
    ),

  reviewAlert: (
    alertId: string,
    action: "acknowledge" | "investigate" | "escalate" | "dismiss" | "resolve" | "reopen",
    reason?: string,
    note?: string,
    expectedVersion?: number
  ) =>
    req(
      `/alerts/${alertId}/review`,
      z.object({
        id: z.string(),
        previous_status: z.string().optional(),
        review_status: z.string(),
        review_reason: z.string().nullable(),
        version: z.number().optional(),
        reviewed_at: z.string().nullable(),
      }),
      {
        method: "POST",
        body: JSON.stringify({
          action,
          reason,
          note,
          expected_version: expectedVersion,
        }),
      }
    ),

  listAssignableMembers: () =>
    req(`/alerts/assignable-members`, z.array(AssignableMemberSchema)),

  assignAlert: (
    alertId: string,
    assignedToUserId: string | null,
    reason?: string,
    expectedVersion?: number
  ) =>
    req(
      `/alerts/${encodeURIComponent(alertId)}/assign`,
      z.object({
        id: z.string(),
        assigned_to_user_id: z.string().nullable(),
        assigned_to_name: z.string().nullable().optional(),
        previous_assignee_id: z.string().nullable().optional(),
        version: z.number(),
        assigned_at: z.string(),
      }),
      {
        method: "POST",
        body: JSON.stringify({
          assigned_to_user_id: assignedToUserId,
          reason,
          expected_version: expectedVersion,
        }),
      }
    ),

  getAlertTimeline: (alertId: string) =>
    req(
      `/alerts/${encodeURIComponent(alertId)}/timeline`,
      z.array(AlertTimelineEventSchema)
    ),

  getAlertDetail: (alertId: string) =>
    req(`/alerts/${encodeURIComponent(alertId)}`, AlertDetailSchema),

  getPatientLongitudinalTimeline: (
    patientId: string,
    eventType?: string,
    before?: string,
    limit = 50
  ) => {
    const qs = new URLSearchParams();
    if (eventType) qs.set("event_type", eventType);
    if (before) qs.set("before", before);
    qs.set("limit", String(limit));
    return req(
      `/patients/${encodeURIComponent(patientId)}/longitudinal-timeline?${qs.toString()}`,
      PatientTimelinePageSchema
    );
  },

  getPatientTrends: (patientId: string) =>
    req(
      `/patients/${encodeURIComponent(patientId)}/trends`,
      PatientTrendsSchema
    ),

  getMonitoringOverview: () =>
    req(`/monitoring/overview`, MonitoringOverviewSchema),

  setMonitoringSchedule: (
    patientId: string,
    cadenceDays: number,
    status: "active" | "paused" = "active"
  ) =>
    req(
      `/monitoring/patients/${encodeURIComponent(patientId)}/schedule`,
      z.object({
        id: z.string(),
        patient_id: z.string(),
        cadence_days: z.number(),
        status: z.string(),
        last_assessed_at: z.string().nullable(),
        next_due_at: z.string().nullable(),
      }),
      {
        method: "POST",
        body: JSON.stringify({ cadence_days: cadenceDays, status }),
      }
    ),

  createReassessmentRequest: (
    patientId: string,
    reason: string,
    triggerType: "manual" | "medication_change" | "observation_change" | "condition_change" | "scheduled_due" = "manual"
  ) =>
    req(
      `/monitoring/patients/${encodeURIComponent(patientId)}/reassess-request`,
      z.object({
        id: z.string(),
        patient_id: z.string(),
        trigger_type: z.string(),
        reason: z.string(),
        status: z.string(),
        due_at: z.string().nullable(),
        idempotent_reused: z.boolean().optional(),
      }),
      {
        method: "POST",
        body: JSON.stringify({ trigger_type: triggerType, reason }),
      }
    ),

  dismissReassessmentRequest: (requestId: string) =>
    req(
      `/monitoring/requests/${encodeURIComponent(requestId)}/dismiss`,
      z.object({ id: z.string(), status: z.string() }),
      { method: "POST" }
    ),

  processDueMonitoringSchedules: () =>
    req(
      `/monitoring/process-due`,
      z.object({
        processed_schedules: z.number(),
        created_requests: z.number(),
        reused_requests: z.number(),
      }),
      { method: "POST" }
    ),

  getWorkqueue: (params?: {
    status?: string;
    severity?: string;
    issue_type?: string;
    assigned_to?: string;
    patient_id?: string;
    group_by?: "none" | "rule" | "patient" | "issue_type";
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.severity) qs.set("severity", params.severity);
    if (params?.issue_type) qs.set("issue_type", params.issue_type);
    if (params?.assigned_to) qs.set("assigned_to", params.assigned_to);
    if (params?.patient_id) qs.set("patient_id", params.patient_id);
    if (params?.group_by) qs.set("group_by", params.group_by);
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.offset) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return req(`/workqueue${suffix}`, WorkqueueResponseSchema);
  },

  getAlertReviewHistory: (alertId: string) =>
    req(`/alerts/${alertId}/reviews`, z.array(AlertReviewHistoryItemSchema)),

  compareAssessments: (baselineId: string, currentId: string) =>
    req(
      `/assessments/compare?baseline_id=${encodeURIComponent(baselineId)}&current_id=${encodeURIComponent(currentId)}`,
      AssessmentComparisonSchema
    ),

  searchCatalogueMedications: (
    q: string,
    limit = 20,
    includeLiveLookup = false,
    catalogueVersionId?: string
  ) => {
    const versionParam = catalogueVersionId
      ? `&catalogue_version_id=${encodeURIComponent(catalogueVersionId)}`
      : "";
    return req(
      `/medications/search?q=${encodeURIComponent(q)}&limit=${limit}&include_live_lookup=${includeLiveLookup}${versionParam}`,
      CatalogueSearchResponseSchema
    );
  },

  getCatalogueMedication: (productId: string) =>
    req(`/medications/${encodeURIComponent(productId)}`, z.record(z.unknown())),

  listCatalogueVersions: () =>
    req(`/medications/governance/versions`, z.array(CatalogueVersionSchema)),

  listAliasSuggestions: (reviewStatus = "pending") =>
    req(
      `/medications/aliases/suggestions?review_status=${encodeURIComponent(reviewStatus)}`,
      z.array(AliasSuggestionSchema)
    ),

  approveAliasSuggestion: (suggestionId: string, catalogueVersionId?: string) =>
    req(
      `/medications/aliases/suggestions/${encodeURIComponent(suggestionId)}/approve${catalogueVersionId ? `?catalogue_version_id=${encodeURIComponent(catalogueVersionId)}` : ""}`,
      z.record(z.unknown()),
      { method: "POST" }
    ),

  rejectAliasSuggestion: (suggestionId: string, rejectionReason: string) =>
    req(
      `/medications/aliases/suggestions/${encodeURIComponent(suggestionId)}/reject`,
      z.record(z.unknown()),
      { method: "POST", body: JSON.stringify({ rejection_reason: rejectionReason }) }
    ),

  submitIdentityReview: (payload: {
    raw_input: string;
    decision: "confirmed" | "rejected" | "needs_review";
    target_type?: "product" | "concept" | "ingredient";
    target_id?: string;
    catalogue_version_id?: string | null;
    patient_id?: string;
    patient_medication_id?: string;
    resolver_outcome?: string;
    confidence?: number;
    reason?: string;
  }) =>
    req(`/medications/reviews`, z.record(z.unknown()), {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listIdentityReviews: (patientId?: string) =>
    req(
      `/medications/reviews${patientId ? `?patient_id=${encodeURIComponent(patientId)}` : ""}`,
      z.array(IdentityReviewSchema)
    ),

  resolveCatalogueMedication: (medicationName: string, catalogueVersionId?: string) =>
    req(`/medications/resolve`, CatalogueResolutionResponseSchema, {
      method: "POST",
      body: JSON.stringify({
        medication_name: medicationName,
        catalogue_version_id: catalogueVersionId ?? null,
      }),
    }),

  compareCatalogueProducts: (productIdA: string, productIdB: string) =>
    req(
      `/medications/compare`,
      z.object({
        product_id_a: z.string(),
        product_id_b: z.string(),
        outcome: z.string(),
        therapeutically_interchangeable: z.boolean(),
        differences: z.array(z.string()),
        missing_attributes: z.array(z.string()),
      }),
      {
        method: "POST",
        body: JSON.stringify({ product_id_a: productIdA, product_id_b: productIdB }),
      }
    ),

  listClinicalSources: () =>
    req(`/clinical/sources`, z.array(ClinicalSourceSchema)),

  listClinicalEvidence: (params?: { review_status?: string; q?: string; limit?: number }) => {
    const sp = new URLSearchParams();
    if (params?.review_status) sp.set("review_status", params.review_status);
    if (params?.q) sp.set("q", params.q);
    if (params?.limit) sp.set("limit", String(params.limit));
    const qs = sp.toString();
    return req(`/clinical/evidence${qs ? `?${qs}` : ""}`, z.array(ClinicalEvidenceSchema));
  },

  approveClinicalEvidence: (evidenceId: string) =>
    req(`/clinical/evidence/${encodeURIComponent(evidenceId)}/approve`, ClinicalEvidenceSchema, {
      method: "POST",
    }),

  evaluateInteractions: (
    medications: Array<{ name: string; ingredients?: string[] }>,
    catalogueVersionId?: string | null
  ) =>
    req(`/clinical/interactions/evaluate`, InteractionEvaluationResponseSchema, {
      method: "POST",
      body: JSON.stringify({
        medications,
        catalogue_version_id: catalogueVersionId ?? null,
      }),
    }),

  evaluateDuplicates: (
    medications: Array<{ name: string; ingredients?: string[] }>,
    catalogueVersionId?: string | null
  ) =>
    req(`/clinical/duplicates/evaluate`, DuplicateEvaluationResponseSchema, {
      method: "POST",
      body: JSON.stringify({
        medications,
        catalogue_version_id: catalogueVersionId ?? null,
      }),
    }),

  evaluateRenalSafety: (
    medications: Array<{ name: string; ingredients?: string[] }>,
    options?: { egfr?: number | null; egfr_is_stale?: boolean; age?: number | null; catalogueVersionId?: string | null }
  ) =>
    req(`/clinical/renal/evaluate`, RenalEvaluationResponseSchema, {
      method: "POST",
      body: JSON.stringify({
        medications,
        egfr: options?.egfr ?? null,
        egfr_is_stale: options?.egfr_is_stale ?? false,
        age: options?.age ?? null,
        catalogue_version_id: options?.catalogueVersionId ?? null,
      }),
    }),
};
