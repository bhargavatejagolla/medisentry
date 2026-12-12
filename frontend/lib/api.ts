import { z } from "zod";
import {
  AssessmentHistoryItemSchema,
  AssessmentSchema,
  DashboardSummarySchema,
  PatientCreate,
  PatientSchema,
} from "./schemas";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function req<T>(path: string, schema: z.ZodSchema<T>, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }
  const json = await res.json();
  return schema.parse(json);
}

export const api = {
  getDashboardSummary: () =>
    req("/dashboard/summary", DashboardSummarySchema),

  listPatients: () =>
    req("/patients", z.array(PatientSchema)),

  getPatient: (id: string) =>
    req(`/patients/${id}`, PatientSchema),

  createPatient: (payload: PatientCreate) =>
    req("/patients", PatientSchema, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runAssessment: (patientId: string) =>
    req(`/assessments/patients/${patientId}`, AssessmentSchema, {
      method: "POST",
    }),

  getAssessment: (id: string) =>
    req(`/assessments/${id}`, AssessmentSchema),

  history: (patientId: string) =>
    req(
      `/assessments/patients/${patientId}/history`,
      z.array(AssessmentHistoryItemSchema)
    ),

  reviewAlert: (
    alertId: string,
    action: "acknowledge" | "escalate" | "dismiss",
    reason?: string
  ) =>
    req(
      `/alerts/${alertId}/review`,
      z.object({
        id: z.string(),
        review_status: z.string(),
        review_reason: z.string().nullable(),
        reviewed_at: z.string().nullable(),
      }),
      {
        method: "POST",
        body: JSON.stringify({ action, reason }),
      }
    ),
};
