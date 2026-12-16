"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { z } from "zod";
import { FileText, MessageSquarePlus, Pill, ShieldCheck, UploadCloud } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { PatientHealthRecords } from "@/components/patient-health-records";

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
    preferred_name: z.string().nullable().optional(),
    date_of_birth: z.string().nullable().optional(),
    age: z.number().nullable().optional(),
    egfr: z.number().nullable().optional(),
    weight_kg: z.number().nullable().optional(),
    allergy_status: z.string().nullable().optional(),
    pregnancy_status: z.string().nullable().optional(),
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

const OnboardingOrgSchema = z.object({
  id: z.string(),
  name: z.string(),
  slug: z.string(),
});

const AccessRequestSchema = z.object({
  id: z.string(),
  organization_id: z.string(),
  organization_name: z.string(),
  request_type: z.string(),
  status: z.string(),
  patient_display_name: z.string().nullable().optional(),
  note: z.string().nullable().optional(),
  review_note: z.string().nullable().optional(),
  created_at: z.string().nullable().optional(),
});

type LinkedPatient = z.infer<typeof LinkedPatientSchema>;
type PortalRecord = z.infer<typeof PortalRecordSchema>;
type OnboardingOrg = z.infer<typeof OnboardingOrgSchema>;
type AccessRequestItem = z.infer<typeof AccessRequestSchema>;

function readableStatus(value: string): string {
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function processingHelp(value: string): string {
  const status = value.toLowerCase();
  if (["queued", "pending"].includes(status)) return "Received · waiting for secure processing";
  if (["processing", "running"].includes(status)) return "Being processed · staff verification may follow";
  if (["completed", "complete", "succeeded", "success"].includes(status)) return "Processing complete · check the verified medication list";
  if (["failed", "error"].includes(status)) return "Processing needs attention · contact your care team";
  return "Received · status will update when available";
}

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
  const [orgs, setOrgs] = useState<OnboardingOrg[]>([]);
  const [myRequests, setMyRequests] = useState<AccessRequestItem[]>([]);
  const [reqOrgId, setReqOrgId] = useState("");
  const [reqName, setReqName] = useState("");
  const [reqDob, setReqDob] = useState("");
  const [reqNote, setReqNote] = useState("");
  const [reqStatusMsg, setReqStatusMsg] = useState<string | null>(null);
  const [submittingReq, setSubmittingReq] = useState(false);

  const loadPortal = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [myLinks, availOrgs, requests] = await Promise.all([
        apiRequest("/portal/me", z.array(LinkedPatientSchema), undefined, { organizationOptional: true }),
        apiRequest("/portal/organizations", z.array(OnboardingOrgSchema), undefined, { organizationOptional: true }),
        apiRequest("/portal/access-requests", z.array(AccessRequestSchema), undefined, { organizationOptional: true }),
      ]);
      setLinks(myLinks);
      setOrgs(availOrgs);
      setMyRequests(requests);
      if (availOrgs.length > 0) {
        setReqOrgId((prev) => prev || availOrgs[0]!.id);
      }
      if (myLinks.length > 0) {
        const rec = await apiRequest(
          `/portal/patients/${encodeURIComponent(myLinks[0]!.patient_id)}`,
          PortalRecordSchema,
          undefined,
          { organizationOptional: true }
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
      }, { organizationOptional: true });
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
      }, { organizationOptional: true });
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

  async function submitOnboardingRequest(e: React.FormEvent) {
    e.preventDefault();
    if (!reqOrgId) return;
    setSubmittingReq(true);
    setReqStatusMsg(null);
    try {
      await apiRequest("/portal/access-requests", z.any(), {
        method: "POST",
        body: JSON.stringify({
          organization_id: reqOrgId,
          request_type: "patient_link",
          patient_display_name: reqName.trim() || null,
          patient_dob: reqDob || null,
          note: reqNote.trim() || null,
        }),
      }, { organizationOptional: true });
      setReqStatusMsg("Request submitted. The organization administrator has been notified.");
      setReqNote("");
      await loadPortal();
    } catch (err) {
      setReqStatusMsg(err instanceof ApiError ? err.detail : "Failed to submit request.");
    } finally {
      setSubmittingReq(false);
    }
  }

  if (links.length === 0 || !record) {
    return (
      <main className="mx-auto max-w-3xl space-y-6 p-6">
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-2">
          <div className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--primary)]">
            Patient-First Onboarding
          </div>
          <h1 className="text-xl font-semibold">Welcome to MediSentry</h1>
          <p className="text-sm leading-6 text-[var(--foreground-muted)]">
            New accounts start here. Request a secure link to your hospital record. The care team must verify your identity before any clinical information becomes available.
          </p>
        </div>

        <form onSubmit={submitOnboardingRequest} className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-[var(--primary)]" />
            <h2 className="text-sm font-semibold">Connect to your healthcare provider</h2>
          </div>
          <p className="text-sm text-[var(--foreground-muted)]">Choose your hospital and provide the details the care team can use to locate your record. Your information stays private until the link is verified.</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-xs">
              <span className="font-medium text-[var(--foreground-muted)]">Hospital / Organization</span>
              <select
                required
                disabled={orgs.length === 0}
                value={reqOrgId}
                onChange={(e) => setReqOrgId(e.target.value)}
                className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
              >
                {orgs.length === 0 ? (
                  <option value="">No active organizations available</option>
                ) : orgs.map((o) => (
                  <option key={o.id} value={o.id}>{o.name}</option>
                ))}
              </select>
              {orgs.length === 0 && <span className="block text-[var(--warning)]">Your hospital may need to activate its MediSentry workspace before you can request a link.</span>}
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
              <input
                type="text"
                required
                autoComplete="name"
                value={reqName}
                onChange={(e) => setReqName(e.target.value)}
                placeholder="Full name (for record matching)"
                className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
              />
              <input
                type="date"
                required
                value={reqDob}
                onChange={(e) => setReqDob(e.target.value)}
                aria-label="Date of birth"
                className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
              />
          </div>

          <textarea
            rows={2}
            value={reqNote}
            onChange={(e) => setReqNote(e.target.value)}
            placeholder="Optional note for the hospital administrator…"
            className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm"
          />

          {reqStatusMsg && <p className="text-xs text-[var(--primary)]">{reqStatusMsg}</p>}
          <button
            type="submit"
            disabled={submittingReq || !reqOrgId || !reqName.trim() || !reqDob}
            className="rounded-lg bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {submittingReq ? "Submitting…" : "Request secure record access"}
          </button>
        </form>

        {myRequests.length > 0 && (
          <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-3">
            <h2 className="text-sm font-semibold">Your Submitted Requests ({myRequests.length})</h2>
            <ul className="space-y-2 text-xs">
              {myRequests.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] p-3">
                  <div>
                    <div className="font-medium text-sm">{r.organization_name} · {r.request_type.replace("_", " ")}</div>
                    {r.review_note && <div className="text-[var(--foreground-muted)]">{r.review_note}</div>}
                  </div>
                  <span className="rounded bg-[var(--surface-sunken)] px-2.5 py-1 font-medium capitalize">
                    {r.status}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-5 sm:p-7">
      <div className="relative overflow-hidden rounded-3xl border border-[var(--glass-border)] bg-[radial-gradient(ellipse_at_top_right,rgba(32,166,160,0.18),transparent_48%),var(--surface)] p-6 shadow-[var(--shadow-md)] sm:p-8">
        <div className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--primary)]">
          Patient Portal · {links[0]!.organization_name}
        </div>
        <div className="mt-3 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight">Good to see you, {record.patient.display_name.split(" ")[0]}</h1>
            <p className="mt-2 text-sm text-[var(--foreground-muted)]">Your personal medication and care information, in one place.</p>
          </div>
          <div className="rounded-2xl border border-[var(--status-active-border)] bg-[var(--status-active-bg)] px-3 py-2 text-xs font-medium text-[var(--status-active-fg)]">
            <span className="mr-2 inline-block h-2 w-2 rounded-full bg-[var(--success)]" />Verified patient link
          </div>
        </div>
        <div className="mt-5 flex flex-wrap gap-x-5 gap-y-2 text-xs text-[var(--foreground-muted)]">
          {record.patient.age != null && <span>Age {record.patient.age}</span>}
          {record.patient.egfr != null && <span>Latest recorded eGFR: {record.patient.egfr}</span>}
          <span>{links[0]!.organization_name}</span>
        </div>
      </div>

      <PatientHealthRecords patient={record.patient} />

      <section className="grid gap-3 sm:grid-cols-3">
        {[
          { label: "Medications on record", value: record.medications.length, detail: "Current and historical entries", icon: Pill },
          { label: "Prescription documents", value: record.documents.length, detail: "Uploaded to your care record", icon: FileText },
          { label: "Reviewed safety notices", value: record.reviewed_safety_notices.length, detail: "Shared after staff review", icon: ShieldCheck },
        ].map((item) => (
          <div key={item.label} className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between text-[var(--foreground-muted)]"><span className="text-xs font-medium">{item.label}</span><item.icon className="h-4 w-4 text-[var(--primary)]" /></div>
            <div className="mt-3 text-3xl font-semibold tabular-nums">{item.value}</div>
            <p className="mt-1 text-xs text-[var(--foreground-subtle)]">{item.detail}</p>
          </div>
        ))}
      </section>

      <div className="rounded-2xl border border-[var(--severity-review-border)] bg-[var(--severity-review-bg)] p-4 text-sm">
        <div className="flex items-start gap-3"><ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[var(--primary)]" /><div><p className="font-semibold">A note about medication safety</p><p className="mt-1 text-xs leading-5 text-[var(--foreground-muted)]">{record.safeguard_notice}</p></div></div>
      </div>

      <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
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
                <div className="min-w-0">
                  <div className="font-medium">{m.name}</div>
                  <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-[var(--foreground-muted)]">
                    {m.dose_text && <span>{m.dose_text}</span>}
                    {m.frequency && <span>{m.frequency}</span>}
                    {m.source && <span>Source: {readableStatus(m.source)}</span>}
                  </div>
                </div>
                <span className="shrink-0 rounded-full border border-[var(--border)] bg-[var(--surface-sunken)] px-2.5 py-1 text-[11px] font-medium">{readableStatus(m.status)}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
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
                    <div className="mt-1 text-xs text-[var(--foreground-subtle)]">{processingHelp(d.processing_status)}</div>
                    {(d.prescriber_name || d.facility_name || d.prescription_date) && (
                      <div className="mt-1 truncate text-xs text-[var(--foreground-muted)]">
                        {d.prescriber_name ?? "Prescriber unspecified"}
                        {d.prescriber_specialty ? ` (${d.prescriber_specialty})` : ""}
                        {d.facility_name ? ` · ${d.facility_name}` : ""}
                        {d.prescription_date ? ` · ${d.prescription_date}` : ""}
                      </div>
                    )}
                  </div>
                  <span className="shrink-0 rounded bg-[var(--surface-sunken)] px-2 py-0.5 text-xs text-[var(--foreground-muted)]">
                    {readableStatus(d.processing_status)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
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
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-medium">{a.title}</div>
                    <span className="rounded-full border border-[var(--border)] px-2 py-0.5 text-[11px] capitalize">{a.severity} · {readableStatus(a.status)}</span>
                  </div>
                  {a.recommended_action && (
                    <div className="mt-1 text-xs text-[var(--foreground-muted)]">{a.recommended_action}</div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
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
