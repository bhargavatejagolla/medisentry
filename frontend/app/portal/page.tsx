"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { z } from "zod";
import { FileText, MessageSquarePlus, Pill, ShieldCheck, UploadCloud } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { ErrorPanel } from "@/components/feedback/error-panel";

const LinkedPatientSchema = z.object({
  link_id: z.string(),
  patient_id: z.string(),
  display_name: z.string(),
  organization_id: z.string(),
  organization_name: z.string(),
  verified_at: z.string().nullable().optional(),
});

const PortalRecordSchema = z.object({
  patient: z.object({
    id: z.string(),
    display_name: z.string(),
    age: z.number().nullable().optional(),
    egfr: z.number().nullable().optional(),
  }),
  medications: z.array(
    z.object({
      id: z.string(),
      name: z.string(),
      raw_name: z.string(),
      dose_text: z.string().nullable().optional(),
      frequency: z.string().nullable().optional(),
      status: z.string(),
      source: z.string().nullable().optional(),
    })
  ),
  documents: z.array(
    z.object({
      id: z.string(),
      filename: z.string(),
      uploaded_at: z.string().nullable().optional(),
      prescriber_name: z.string().nullable().optional(),
      prescriber_specialty: z.string().nullable().optional(),
      facility_name: z.string().nullable().optional(),
      prescription_date: z.string().nullable().optional(),
      job_id: z.string().nullable().optional(),
      processing_status: z.string(),
    })
  ),
  reviewed_safety_notices: z.array(
    z.object({
      id: z.string(),
      title: z.string(),
      severity: z.string(),
      status: z.string(),
      recommended_action: z.string().nullable().optional(),
    })
  ),
  safeguard_notice: z.string(),
});

type LinkedPatient = z.infer<typeof LinkedPatientSchema>;
type PortalRecord = z.infer<typeof PortalRecordSchema>;

export default function PatientPortalPage() {
  const [links, setLinks] = useState<LinkedPatient[]>([]);
  const [record, setRecord] = useState<PortalRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiError | null>(null);
  const [medName, setMedName] = useState("");
  const [correctionMsg, setCorrectionMsg] = useState("");
  const [submitStatus, setSubmitStatus] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [rxPrescriber, setRxPrescriber] = useState("");
  const [rxSpecialty, setRxSpecialty] = useState("");
  const [rxFacility, setRxFacility] = useState("");
  const [rxDate, setRxDate] = useState("");
  const [uploadingRx, setUploadingRx] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  const loadPortal = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const myLinks = await apiRequest("/portal/me", z.array(LinkedPatientSchema));
      setLinks(myLinks);
      if (myLinks.length > 0) {
        const rec = await apiRequest(
          `/portal/patients/${encodeURIComponent(myLinks[0]!.patient_id)}`,
          PortalRecordSchema
        );
        setRecord(rec);
      } else {
        setRecord(null);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(500, "Failed to load patient portal."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPortal();
  }, [loadPortal]);

  async function uploadPrescription(file?: File) {
    if (!file || !record) return;
    if (file.size > 10 * 1024 * 1024) {
      setUploadMsg("Maximum document size is 10 MB.");
      return;
    }
    if (!["application/pdf", "image/jpeg", "image/png"].includes(file.type)) {
      setUploadMsg("Please choose a PDF, JPEG, or PNG prescription file.");
      return;
    }
    setUploadingRx(true);
    setUploadMsg(null);
    try {
      const body = new FormData();
      body.append("file", file);
      if (rxPrescriber.trim()) body.append("prescriber_name", rxPrescriber.trim());
      if (rxSpecialty.trim()) body.append("prescriber_specialty", rxSpecialty.trim());
      if (rxFacility.trim()) body.append("facility_name", rxFacility.trim());
      if (rxDate.trim()) body.append("prescription_date", rxDate.trim());
      await apiRequest(`/portal/patients/${encodeURIComponent(record.patient.id)}/documents`, z.any(), {
        method: "POST",
        body,
      });
      setRxPrescriber("");
      setRxSpecialty("");
      setRxFacility("");
      setRxDate("");
      if (fileInputRef.current) fileInputRef.current.value = "";
      setUploadMsg("Prescription uploaded and queued for pharmacist/OCR review.");
      await loadPortal();
    } catch (err) {
      setUploadMsg(err instanceof ApiError ? err.message : "Failed to upload prescription.");
    } finally {
      setUploadingRx(false);
    }
  }

  async function submitCorrection(e: React.FormEvent) {
    e.preventDefault();
    if (!record) return;
    setSubmitStatus(null);
    try {
      await apiRequest(`/portal/patients/${encodeURIComponent(record.patient.id)}/corrections`, z.any(), {
        method: "POST",
        body: JSON.stringify({ medication_name: medName.trim(), message: correctionMsg.trim() }),
      });
      setSubmitStatus("Correction request submitted for pharmacist/clinician review.");
      setMedName("");
      setCorrectionMsg("");
    } catch (err) {
      setSubmitStatus(err instanceof ApiError ? err.detail : "Failed to submit request.");
    }
  }

  if (error) {
    return (
      <div className="mx-auto max-w-4xl p-6">
        <ErrorPanel error={error} onRetry={() => void loadPortal()} />
      </div>
    );
  }

  if (loading) {
    return <div className="p-6 text-sm text-[var(--foreground-muted)]">Loading your patient portal…</div>;
  }

  if (links.length === 0 || !record) {
    return (
      <main className="mx-auto max-w-2xl p-6">
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6 text-center space-y-2">
          <h1 className="text-lg font-semibold">No Verified Patient Record Linked</h1>
          <p className="text-sm text-[var(--foreground-muted)]">
            Your account does not have a verified link to a patient record yet. Ask your clinic staff to link your email.
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-5xl space-y-6 p-6">
      <div className="rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)]/80 p-5 backdrop-blur-md">
        <div className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--primary)]">
          Patient Portal · {links[0]!.organization_name}
        </div>
        <h1 className="mt-1 text-2xl font-semibold">{record.patient.display_name}</h1>
        <p className="mt-1 text-xs text-[var(--foreground-muted)]">{record.safeguard_notice}</p>
      </div>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Pill className="h-4 w-4 text-[var(--primary)]" />
          My Medication History ({record.medications.length})
        </div>
        {record.medications.length === 0 ? (
          <p className="text-sm text-[var(--foreground-muted)]">No medications recorded yet.</p>
        ) : (
          <div className="space-y-2">
            {record.medications.map((m) => (
              <div key={m.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] p-3 text-sm">
                <div>
                  <span className="font-medium">{m.name}</span>
                  {m.dose_text && <span className="ml-2 text-xs text-[var(--foreground-muted)]">{m.dose_text}</span>}
                </div>
                <span className="rounded bg-[var(--surface-sunken)] px-2 py-0.5 text-xs">{m.status}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <FileText className="h-4 w-4 text-[var(--primary)]" />
              My Prescriptions ({record.documents.length})
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
              className="sr-only"
              aria-label="Upload prescription file"
              onChange={(e) => void uploadPrescription(e.target.files?.[0])}
            />
            <button
              type="button"
              disabled={uploadingRx}
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-60"
            >
              <UploadCloud className="h-3.5 w-3.5" />
              {uploadingRx ? "Uploading…" : "Upload Rx"}
            </button>
          </div>
          <div className="grid gap-2 rounded-lg border border-[var(--border)] bg-[var(--background)] p-2.5 sm:grid-cols-2">
            <input
              type="text"
              value={rxPrescriber}
              onChange={(e) => setRxPrescriber(e.target.value)}
              placeholder="Prescribing doctor (optional)"
              className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs"
            />
            <input
              type="text"
              value={rxSpecialty}
              onChange={(e) => setRxSpecialty(e.target.value)}
              placeholder="Specialty (e.g. Cardiology)"
              className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs"
            />
            <input
              type="text"
              value={rxFacility}
              onChange={(e) => setRxFacility(e.target.value)}
              placeholder="Clinic / Hospital"
              className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs"
            />
            <input
              type="date"
              value={rxDate}
              onChange={(e) => setRxDate(e.target.value)}
              aria-label="Prescription date"
              className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs"
            />
          </div>
          {uploadMsg && <p className="text-xs text-[var(--primary)]">{uploadMsg}</p>}
          {record.documents.length === 0 ? (
            <p className="text-sm text-[var(--foreground-muted)]">No prescription documents uploaded yet.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {record.documents.map((d) => (
                <li key={d.id} className="flex items-center justify-between gap-2 rounded border border-[var(--border)] p-2.5">
                  <div className="min-w-0">
                    <div className="truncate font-medium">{d.filename}</div>
                    {(d.prescriber_name || d.facility_name || d.prescription_date) && (
                      <div className="truncate text-xs text-[var(--foreground-muted)]">
                        {d.prescriber_name ?? "Prescriber unspecified"}
                        {d.prescriber_specialty ? ` (${d.prescriber_specialty})` : ""}
                        {d.facility_name ? ` · ${d.facility_name}` : ""}
                        {d.prescription_date ? ` · ${d.prescription_date}` : ""}
                      </div>
                    )}
                  </div>
                  <span className="shrink-0 rounded bg-[var(--surface-sunken)] px-2 py-0.5 text-xs text-[var(--foreground-muted)]">
                    {d.processing_status}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <ShieldCheck className="h-4 w-4 text-[var(--primary)]" />
            Reviewed Safety Notices ({record.reviewed_safety_notices.length})
          </div>
          {record.reviewed_safety_notices.length === 0 ? (
            <p className="text-sm text-[var(--foreground-muted)]">
              No reviewed safety notices to display. Remember: no issue found in what was seen does not mean a list is safe.
            </p>
          ) : (
            <ul className="space-y-2 text-sm">
              {record.reviewed_safety_notices.map((a) => (
                <li key={a.id} className="rounded border border-[var(--border)] p-2.5">
                  <div className="font-medium">{a.title} ({a.severity})</div>
                  {a.recommended_action && (
                    <div className="mt-1 text-xs text-[var(--foreground-muted)]">{a.recommended_action}</div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <MessageSquarePlus className="h-4 w-4 text-[var(--primary)]" />
          Request Medication Correction or Clarification
        </div>
        <form onSubmit={submitCorrection} className="space-y-3">
          <input
            required
            value={medName}
            onChange={(e) => setMedName(e.target.value)}
            placeholder="Medication name (e.g. Metformin 500 mg)"
            className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
          />
          <textarea
            required
            rows={2}
            value={correctionMsg}
            onChange={(e) => setCorrectionMsg(e.target.value)}
            placeholder="Describe what changed, stopped, or looks incorrect…"
            className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
          />
          {submitStatus && <p className="text-xs text-[var(--primary)]">{submitStatus}</p>}
          <button
            type="submit"
            className="rounded-lg bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white"
          >
            Submit for Staff Review
          </button>
        </form>
      </section>
    </main>
  );
}
