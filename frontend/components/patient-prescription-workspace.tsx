"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { z } from "zod";
import { AlertCircle, CheckCircle2, Clock3, ExternalLink, FileText, Loader2, RefreshCw, RotateCcw, ShieldCheck, UploadCloud } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";

type PatientPrescriptionDocument = {
  id: string; filename: string; uploaded_at?: string | null; prescriber_name?: string | null;
  prescriber_specialty?: string | null; facility_name?: string | null; prescription_date?: string | null;
  job_id?: string | null; processing_status: string;
};

const JobDetailSchema = z.object({
  job: z.object({ id: z.string(), status: z.string(), attempt_count: z.number().optional(),
    created_at: z.string().nullable().optional(), updated_at: z.string().nullable().optional(),
    started_at: z.string().nullable().optional(), completed_at: z.string().nullable().optional(),
    error_code: z.string().nullable().optional(),
    error_message: z.string().nullable().optional(),
    retryable: z.boolean().optional() }),
  pages: z.array(z.object({ page_number: z.number(), confidence: z.number().nullable().optional() })),
  extractions: z.array(z.object({ version: z.number(), confidence: z.number().nullable().optional(), created_at: z.string().nullable().optional() })),
  medication_drafts: z.array(z.object({ id: z.string(), page_number: z.number(), medication_name: z.string().nullable(),
    strength: z.string().nullable(), dosage_form: z.string().nullable(), route: z.string().nullable(), dose: z.string().nullable(),
    frequency: z.string().nullable(), duration: z.string().nullable(), instructions: z.string().nullable(),
    ocr_confidence: z.number().nullable(), extraction_confidence: z.number().nullable(), review_status: z.string(),
    confirmed_fields: z.record(z.string(), z.string().nullable()).nullable() })),
  verification: z.object({ decision: z.string(), verified_at: z.string(), patient_identity_confirmed: z.boolean() }).nullable(),
});
type JobDetail = z.infer<typeof JobDetailSchema>;

const steps = [
  { key: "queued", label: "Received", detail: "Your document is safely received and waiting to be processed." },
  { key: "processing", label: "Processing", detail: "Text and prescription details are being extracted." },
  { key: "needs_review", label: "Care-team review", detail: "A pharmacist or clinician needs to review the extracted details." },
  { key: "verified", label: "Verified", detail: "Your care team has completed the verification step." },
  { key: "applied", label: "Added to record", detail: "The approved medication information has been reconciled into your record." },
];
const statusIndex = (status: string) => steps.findIndex((step) => step.key === status);
const prettyDate = (value?: string | null) => value ? new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Not available";
const percent = (value: number | null | undefined) => value == null ? "Not available" : `${Math.round(value * 100)}%`;

const DownloadResponseSchema = z.object({
  signed_url: z.string(),
  expires_in: z.number(),
  filename: z.string(),
});

const RetryResponseSchema = z.object({
  job_id: z.string(),
  status: z.string(),
  attempt_count: z.number(),
});

export function PatientPrescriptionWorkspace({ patientId, documents, onUpload, uploading, uploadMessage }: {
  patientId: string; documents: PatientPrescriptionDocument[]; onUpload: () => void; uploading: boolean; uploadMessage: string | null;
}) {
  const [details, setDetails] = useState<Record<string, JobDetail>>({});
  const [expanded, setExpanded] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [loadErrors, setLoadErrors] = useState<Record<string, string>>({});
  const [actionErrors, setActionErrors] = useState<Record<string, string>>({});
  const [downloadingDocId, setDownloadingDocId] = useState<string | null>(null);
  const [retryingJobId, setRetryingJobId] = useState<string | null>(null);

  const jobDocs = useMemo(() => documents.filter((doc) => doc.job_id), [documents]);
  const refresh = useCallback(async () => {
    setRefreshing(true);
    const results = await Promise.all(jobDocs.map(async (doc) => {
      try {
        const detail = await apiRequest(`/portal/patients/${encodeURIComponent(patientId)}/prescription-jobs/${encodeURIComponent(doc.job_id!)}`, JobDetailSchema, undefined, { organizationOptional: true });
        return { id: doc.job_id!, detail, error: null };
      } catch (error) {
        return { id: doc.job_id!, detail: null, error: error instanceof ApiError ? error.detail : "Could not load prescription details." };
      }
    }));
    const next: Record<string, JobDetail> = {};
    const errors: Record<string, string> = {};
    for (const result of results) { if (result.detail) next[result.id] = result.detail; else if (result.error) errors[result.id] = result.error; }
    setDetails(next); setLoadErrors(errors); setRefreshing(false);
  }, [jobDocs, patientId]);

  const handleViewDocument = useCallback(async (documentId: string) => {
    setDownloadingDocId(documentId);
    setActionErrors((prev) => ({ ...prev, [documentId]: "" }));
    try {
      const res = await apiRequest(
        `/portal/patients/${encodeURIComponent(patientId)}/documents/${encodeURIComponent(documentId)}/download`,
        DownloadResponseSchema,
        undefined,
        { organizationOptional: true },
      );
      window.open(res.signed_url, "_blank", "noopener,noreferrer");
    } catch (error) {
      setActionErrors((prev) => ({
        ...prev,
        [documentId]: error instanceof ApiError ? error.detail : "Unable to open document.",
      }));
    } finally {
      setDownloadingDocId(null);
    }
  }, [patientId]);

  const handleRetryJob = useCallback(async (documentId: string, jobId: string) => {
    setRetryingJobId(jobId);
    setActionErrors((prev) => ({ ...prev, [documentId]: "" }));
    try {
      await apiRequest(
        `/portal/patients/${encodeURIComponent(patientId)}/prescription-jobs/${encodeURIComponent(jobId)}/retry`,
        RetryResponseSchema,
        { method: "POST" },
        { organizationOptional: true },
      );
      await refresh();
    } catch (error) {
      setActionErrors((prev) => ({
        ...prev,
        [documentId]: error instanceof ApiError ? error.detail : "Could not retry processing.",
      }));
    } finally {
      setRetryingJobId(null);
    }
  }, [patientId, refresh]);

  useEffect(() => { void refresh(); const timer = window.setInterval(() => void refresh(), 12000); return () => window.clearInterval(timer); }, [refresh]);

  return (
    <section className="space-y-4 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5" aria-labelledby="patient-prescriptions-heading">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2"><FileText className="h-5 w-5 text-[var(--primary)]" /><div><h2 id="patient-prescriptions-heading" className="text-base font-semibold">My Prescriptions</h2><p className="text-xs text-[var(--foreground-muted)]">Secure uploads, processing updates and care-team review.</p></div></div>
        <div className="flex items-center gap-2"><button type="button" onClick={() => void refresh()} disabled={refreshing} className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-2 text-xs font-medium disabled:opacity-60"><RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />Refresh</button><button type="button" onClick={onUpload} disabled={uploading} className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 py-2 text-xs font-semibold text-white disabled:opacity-60"><UploadCloud className="h-3.5 w-3.5" />{uploading ? "Uploading…" : "Upload prescription"}</button></div>
      </div>
      <div className="grid gap-3 rounded-xl border border-[var(--border)] bg-[var(--background)] p-3 sm:grid-cols-3">
        <div><p className="text-xs font-semibold">Accepted files</p><p className="mt-1 text-xs text-[var(--foreground-muted)]">PDF, JPG or PNG · up to 10 MB</p></div>
        <div><p className="text-xs font-semibold">For best results</p><p className="mt-1 text-xs text-[var(--foreground-muted)]">Upload every page, keep text clear and avoid glare or cropped edges.</p></div>
        <div><p className="text-xs font-semibold">Your safety</p><p className="mt-1 text-xs text-[var(--foreground-muted)]">Extracted information is not a verified medication list until reviewed.</p></div>
      </div>
      {uploadMessage && <p role="status" className="rounded-lg bg-[var(--surface-sunken)] p-3 text-xs text-[var(--foreground-muted)]">{uploadMessage}</p>}
      {documents.length === 0 ? <div className="rounded-xl border border-dashed border-[var(--border)] p-8 text-center"><FileText className="mx-auto h-8 w-8 text-[var(--foreground-subtle)]" /><p className="mt-2 text-sm font-medium">No prescriptions uploaded yet</p><p className="mt-1 text-xs text-[var(--foreground-muted)]">Upload a prescription to share it securely with your care team.</p></div> :
        <div className="space-y-3">{documents.map((doc) => {
          const detail = doc.job_id ? details[doc.job_id] : undefined;
          const status = detail?.job.status ?? doc.processing_status;
          const failed = status === "failed" || status === "rejected";
          const index = statusIndex(status);
          const isExpanded = expanded === doc.id;
          return <article key={doc.id} className="overflow-hidden rounded-xl border border-[var(--border)]">
            <div className="flex flex-wrap items-start justify-between gap-3 p-4"><div className="min-w-0"><p className="truncate text-sm font-semibold">{doc.filename}</p><p className="mt-1 text-xs text-[var(--foreground-muted)]">Uploaded {prettyDate(doc.uploaded_at)}</p><p className="mt-1 text-xs text-[var(--foreground-subtle)]">{[doc.prescriber_name, doc.prescriber_specialty, doc.facility_name, doc.prescription_date].filter(Boolean).join(" · ") || "Prescription details not supplied"}</p></div><div className="flex items-center gap-2"><button type="button" onClick={() => void handleViewDocument(doc.id)} disabled={downloadingDocId === doc.id} className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] px-2.5 py-1 text-[11px] font-medium hover:border-[var(--primary)]/50 disabled:opacity-60"><ExternalLink className="h-3 w-3" />{downloadingDocId === doc.id ? "Opening…" : "View document"}</button><span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${failed ? "bg-[var(--severity-high-bg)] text-[var(--severity-high-fg)]" : status === "verified" || status === "applied" ? "bg-[var(--status-active-bg)] text-[var(--status-active-fg)]" : "bg-[var(--surface-sunken)] text-[var(--foreground-muted)]"}`}>{status.replaceAll("_", " ")}</span></div></div>
            {actionErrors[doc.id] && <p className="border-t border-[var(--border)] px-4 py-2 text-xs text-[var(--danger)]">{actionErrors[doc.id]}</p>}
            {doc.job_id && <div className="border-t border-[var(--border)] px-4 py-3">
              {failed ? <div className="flex flex-wrap items-start justify-between gap-2 text-xs"><div className="flex items-start gap-2"><AlertCircle className="h-4 w-4 shrink-0 text-[var(--danger)]" /><div><p className="font-semibold">This upload needs attention</p><p className="mt-1 text-[var(--foreground-muted)]">{detail?.job.error_message || "Processing could not be completed. Please contact your care team or upload a clearer copy if requested."}</p></div></div>{status === "failed" && detail?.job.retryable !== false && <button type="button" onClick={() => void handleRetryJob(doc.id, doc.job_id!)} disabled={retryingJobId === doc.job_id} className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] px-2.5 py-1 text-[11px] font-semibold hover:border-[var(--primary)]/50 disabled:opacity-60"><RotateCcw className="h-3 w-3" />{retryingJobId === doc.job_id ? "Retrying…" : "Retry processing"}</button>}</div> : <><div className="grid grid-cols-4 gap-1">{steps.slice(0, 4).map((step, i) => <div key={step.key} className="space-y-1"><div className={`h-1.5 rounded-full ${index >= i ? "bg-[var(--primary)]" : "bg-[var(--surface-sunken)]"}`} /><p className={`text-[10px] ${index >= i ? "font-semibold text-[var(--foreground)]" : "text-[var(--foreground-subtle)]"}`}>{step.label}</p></div>)}</div><p className="mt-2 text-xs text-[var(--foreground-muted)]">{steps[Math.max(0, index)]?.detail ?? "Your upload has been received. Its processing status will appear here."}</p></>}
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2"><p className="text-[10px] text-[var(--foreground-subtle)]">{detail?.job.completed_at ? `Updated ${prettyDate(detail.job.completed_at)}` : detail?.job.updated_at ? `Last update ${prettyDate(detail.job.updated_at)}` : "Waiting for processing updates"}</p><button type="button" onClick={() => setExpanded(isExpanded ? null : doc.id)} className="text-xs font-semibold text-[var(--primary)]">{isExpanded ? "Hide details" : "View details"}</button></div>
              {isExpanded && <div className="mt-3 space-y-3 rounded-lg bg-[var(--background)] p-3">{loadErrors[doc.job_id] && <p className="text-xs text-[var(--danger)]">{loadErrors[doc.job_id]}</p>}
                <div className="grid gap-2 text-xs sm:grid-cols-3"><div><span className="text-[var(--foreground-subtle)]">Started</span><p className="font-medium">{prettyDate(detail?.job.started_at)}</p></div><div><span className="text-[var(--foreground-subtle)]">Completed</span><p className="font-medium">{prettyDate(detail?.job.completed_at)}</p></div><div><span className="text-[var(--foreground-subtle)]">Pages detected</span><p className="font-medium">{detail?.pages.length ?? "—"}</p></div></div>
                {detail && detail.medication_drafts.length > 0 && <div className="space-y-2"><div className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-[var(--primary)]" /><p className="text-xs font-semibold">Prescription information extracted</p></div><p className="text-[11px] text-[var(--foreground-muted)]">These are preliminary OCR results, not prescribing instructions or verified medications.</p>{detail.medication_drafts.map((draft) => <div key={draft.id} className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3"><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-xs font-semibold">{draft.medication_name || "Medication name not readable"}</p><span className="rounded bg-[var(--surface-sunken)] px-2 py-1 text-[10px]">{draft.review_status === "confirmed" || draft.review_status === "edited" ? "Staff reviewed" : "OCR extracted · unverified"}</span></div><div className="mt-2 grid gap-2 text-xs sm:grid-cols-2">{([["Strength", draft.strength], ["Form", draft.dosage_form], ["Route", draft.route], ["Dose", draft.dose], ["Frequency", draft.frequency], ["Duration", draft.duration], ["Instructions", draft.instructions]] as const).map(([label, value]) => <div key={label}><span className="text-[var(--foreground-subtle)]">{label}</span><p>{value || <span className="italic text-[var(--foreground-subtle)]">Not detected / unavailable</span>}</p></div>)}</div><p className="mt-2 text-[10px] text-[var(--foreground-subtle)]">OCR confidence: {percent(draft.ocr_confidence)} · Extraction confidence: {percent(draft.extraction_confidence)} · Page {draft.page_number}</p>{draft.confirmed_fields && <div className="mt-3 rounded-lg border border-[var(--status-active-border)] bg-[var(--status-active-bg)] p-3"><p className="text-[11px] font-semibold text-[var(--status-active-fg)]">Staff-confirmed information</p><div className="mt-2 grid gap-2 sm:grid-cols-2">{Object.entries(draft.confirmed_fields).filter(([, value]) => value).map(([field, value]) => <div key={field} className="text-xs"><span className="text-[var(--foreground-subtle)]">{field.replaceAll("_", " ")}</span><p className="font-medium text-[var(--status-active-fg)]">{value}</p></div>)}</div><p className="mt-2 text-[10px] text-[var(--status-active-fg)]">These values were confirmed or edited during staff review. The original OCR extraction above remains unchanged.</p></div>}</div>)}</div>}
                {detail && detail.medication_drafts.length === 0 && <p className="text-xs text-[var(--foreground-muted)]">No medication lines are available yet. Some details may be unreadable or processing may still be underway.</p>}
                {detail?.verification && <p className="rounded-lg bg-[var(--status-active-bg)] p-2 text-xs text-[var(--status-active-fg)]"><CheckCircle2 className="mr-1 inline h-3.5 w-3.5" />Review decision: {detail.verification.decision.replaceAll("_", " ")} · {prettyDate(detail.verification.verified_at)}</p>}
                {!detail && !loadErrors[doc.job_id] && <p className="text-xs text-[var(--foreground-muted)]"><Loader2 className="mr-1 inline h-3.5 w-3.5 animate-spin" />Loading secure prescription details…</p>}
              </div>}
            </div>}
            {!doc.job_id && <p className="border-t border-[var(--border)] px-4 py-3 text-xs text-[var(--foreground-muted)]"><Clock3 className="mr-1 inline h-3.5 w-3.5" />Document received. Processing job information is not available yet.</p>}
          </article>;
        })}</div>}
      <p className="text-[11px] leading-5 text-[var(--foreground-subtle)]">MediSentry provides decision support only. Do not start, stop or change a medicine based on OCR output. Contact your prescribing clinician or pharmacist if anything looks incorrect.</p>
    </section>
  );
}
