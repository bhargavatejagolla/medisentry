import { z } from "zod";
import { apiRequest } from "./api";
import {
  OrganizationPrescriptionJobSchema,
  PrescriptionExplanationOutputSchema,
  PrescriptionJobSchema,
  PrescriptionReviewWorkspaceSchema,
} from "./prescription-review-schemas";

export const prescriptionReviewApi = {
  enqueueJob: (patientId: string, documentId: string, idempotencyKey?: string) =>
    apiRequest(
      `/patients/${patientId}/documents/${documentId}/prescription-jobs`,
      PrescriptionJobSchema,
      {
        method: "POST",
        body: JSON.stringify(idempotencyKey ? { idempotency_key: idempotencyKey } : {}),
      }
    ),

  listJobs: (patientId: string, documentId?: string) =>
    apiRequest(
      `/patients/${patientId}/prescription-jobs${documentId ? `?document_id=${encodeURIComponent(documentId)}` : ""}`,
      z.array(PrescriptionJobSchema)
    ),

  listOrganizationJobs: (statusFilter?: string, limit = 50) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (statusFilter) params.set("status", statusFilter);
    return apiRequest(`/prescription-jobs?${params.toString()}`, z.array(OrganizationPrescriptionJobSchema));
  },

  getReviewWorkspace: (patientId: string, jobId: string) =>
    apiRequest(
      `/patients/${patientId}/prescription-jobs/${jobId}/review`,
      PrescriptionReviewWorkspaceSchema
    ),

  reviewField: (
    patientId: string,
    jobId: string,
    draftId: string,
    fieldName: string,
    payload: {
      state: string;
      value?: string | null;
      reason?: string | null;
      expected_event_version?: number;
      expected_extraction_version?: number;
      idempotency_key?: string;
    }
  ) =>
    apiRequest(
      `/patients/${patientId}/prescription-jobs/${jobId}/drafts/${draftId}/fields/${fieldName}`,
      PrescriptionReviewWorkspaceSchema,
      { method: "PATCH", body: JSON.stringify(payload) }
    ),

  reviewCandidate: (
    patientId: string,
    jobId: string,
    draftId: string,
    payload: {
      action: "select" | "reject" | "mark_unresolved";
      target_type?: string | null;
      target_id?: string | null;
      reason?: string | null;
      expected_event_version?: number;
      expected_extraction_version?: number;
      idempotency_key?: string;
    }
  ) =>
    apiRequest(
      `/patients/${patientId}/prescription-jobs/${jobId}/drafts/${draftId}/candidate`,
      PrescriptionReviewWorkspaceSchema,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  decideDraft: (
    patientId: string,
    jobId: string,
    draftId: string,
    payload: {
      decision: "approved" | "rejected" | "needs_clarification" | "unresolved";
      reason?: string | null;
      override_incomplete?: boolean;
      expected_event_version?: number;
      expected_extraction_version?: number;
      idempotency_key?: string;
    }
  ) =>
    apiRequest(
      `/patients/${patientId}/prescription-jobs/${jobId}/drafts/${draftId}/decision`,
      PrescriptionReviewWorkspaceSchema,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  submitVerification: (
    patientId: string,
    jobId: string,
    payload: {
      decision: "approved" | "rejected" | "needs_reupload";
      patient_identity_confirmed: boolean;
      apply_reconciliation?: boolean;
      notes?: string | null;
      expected_event_version?: number;
      expected_extraction_version?: number;
      idempotency_key?: string;
    }
  ) =>
    apiRequest(
      `/patients/${patientId}/prescription-jobs/${jobId}/verification`,
      PrescriptionReviewWorkspaceSchema,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  runReconciliationAnalysis: (patientId: string, jobId: string) =>
    apiRequest(
      `/patients/${patientId}/prescription-jobs/${jobId}/reconciliation-analysis`,
      z.any(),
      { method: "POST" }
    ),

  generateAiExplanation: (patientId: string, jobId: string) =>
    apiRequest(
      `/patients/${patientId}/prescription-jobs/${jobId}/ai-explanation`,
      PrescriptionExplanationOutputSchema,
      { method: "POST" }
    ),
};
