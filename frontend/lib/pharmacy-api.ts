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
};
