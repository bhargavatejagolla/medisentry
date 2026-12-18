"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { z } from "zod";
import {
  Activity, AlertCircle, CheckCircle2, ClipboardList,
  HeartPulse, Plus, ShieldCheck, UserRound, X,
} from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";

const HealthContextSchema = z.object({
  patient_id: z.string(),
  allergy_knowledge_status: z.string(),
  conditions: z.array(z.object({
    id: z.string(), name: z.string(), clinical_status: z.string(),
    verification_status: z.string(), source: z.string().nullable().optional(),
    onset_at: z.string().nullable().optional(), recorded_at: z.string(), notes: z.string().nullable().optional(),
  })),
  allergies: z.array(z.object({
    id: z.string(), substance: z.string(), reaction: z.string().nullable().optional(),
    severity: z.string(), clinical_status: z.string(), verification_status: z.string(),
    source: z.string().nullable().optional(), recorded_at: z.string(), notes: z.string().nullable().optional(),
  })),
  observations: z.array(z.object({
    id: z.string(), observation_type: z.string(), value_numeric: z.number().nullable().optional(),
    value_text: z.string().nullable().optional(), unit: z.string().nullable().optional(),
    observed_at: z.string(), verification_status: z.string(), source: z.string().nullable().optional(),
    notes: z.string().nullable().optional(),
  })),
  safeguard_notice: z.string(),
});

type HealthContext = z.infer<typeof HealthContextSchema>;
type PatientProfile = {
  id: string; display_name: string; preferred_name?: string | null;
  date_of_birth?: string | null; age?: number | null; egfr?: number | null;
  weight_kg?: number | null; allergy_status?: string | null; pregnancy_status?: string | null;
};
type EntryKind = "condition" | "allergy" | "observation";

function label(value: string) {
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}
function dateLabel(value?: string | null) {
  if (!value) return "Date not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Date not recorded" : new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(date);
}
function Verification({ value }: { value: string }) {
  const confirmed = value === "confirmed";
  return <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-1 text-[11px] font-medium ${confirmed ? "border-[var(--status-active-border)] bg-[var(--status-active-bg)] text-[var(--status-active-fg)]" : "border-[var(--severity-review-border)] bg-[var(--severity-review-bg)] text-[var(--foreground-muted)]"}`}>
    {confirmed ? <CheckCircle2 className="h-3 w-3"/> : <AlertCircle className="h-3 w-3"/>}
    {confirmed ? "Clinically verified" : "Awaiting care-team review"}
  </span>;
}

export function PatientHealthRecords({ patient }: { patient: PatientProfile }) {
  const [context, setContext] = useState<HealthContext | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [kind, setKind] = useState<EntryKind>("condition");
  const [formOpen, setFormOpen] = useState(false);
  const [name, setName] = useState("");
  const [reaction, setReaction] = useState("");
  const [severity, setSeverity] = useState("unknown");
  const [observationType, setObservationType] = useState("weight");
  const [value, setValue] = useState("");
  const [unit, setUnit] = useState("");
  const [observedAt, setObservedAt] = useState(() => new Date().toISOString().slice(0, 16));
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const result = await apiRequest(
        `/portal/patients/${encodeURIComponent(patient.id)}/health-context`,
        HealthContextSchema,
        undefined,
        { organizationOptional: true },
      );
      setContext(result);
    } catch (error) {
      setLoadError(error instanceof ApiError ? error.detail : "Unable to load your health records.");
    } finally {
      setLoading(false);
    }
  }, [patient.id]);

  useEffect(() => {
    void Promise.resolve().then(() => load());
  }, [load]);

  async function submitEntry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setFormError(null);
    setSuccess(null);
    try {
      let path = "";
      let payload: Record<string, unknown>;
      if (kind === "condition") {
        if (!name.trim()) throw new Error("Enter a condition or diagnosis name.");
        path = "conditions";
        payload = { name: name.trim(), notes: notes.trim() || null };
      } else if (kind === "allergy") {
        if (!name.trim()) throw new Error("Enter the allergen or substance.");
        path = "allergies";
        payload = { substance: name.trim(), reaction: reaction.trim() || null, severity, notes: notes.trim() || null };
      } else {
        if (!value.trim()) throw new Error("Enter the observation value.");
        path = "observations";
        const isText = observationType === "pregnancy_status" || observationType === "blood_pressure" || observationType === "other" && Number.isNaN(Number(value));
        const numeric = Number(value);
        if (!isText && !Number.isFinite(numeric)) throw new Error("Enter a valid numeric value.");
        payload = {
          observation_type: observationType,
          ...(isText ? { value_text: value.trim() } : { value_numeric: numeric }),
          unit: unit.trim() || null,
          observed_at: new Date(observedAt).toISOString(),
          notes: notes.trim() || null,
        };
      }
      await apiRequest(
        `/portal/patients/${encodeURIComponent(patient.id)}/health-context/${path}`,
        z.record(z.unknown()),
        { method: "POST", body: JSON.stringify(payload) },
        { organizationOptional: true },
      );
      setName(""); setReaction(""); setValue(""); setUnit(""); setNotes("");
      setFormOpen(false);
      setSuccess("Your information was added to your record and marked for care-team review.");
      await load();
    } catch (error) {
      setFormError(error instanceof ApiError ? error.detail : (error as Error).message || "Unable to save this information.");
    } finally {
      setSaving(false);
    }
  }

  const initials = (patient.preferred_name || patient.display_name).split(" ").filter(Boolean).slice(0, 2).map((part) => part[0]).join("").toUpperCase();

  return <section className="space-y-5" aria-label="Patient health profile and records">
    <div className="grid gap-4 xl:grid-cols-[0.95fr_1.45fr]">
      <section className="overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--surface)]">
        <div className="border-b border-[var(--border)] bg-[radial-gradient(ellipse_at_top_right,rgba(32,166,160,0.15),transparent_60%)] p-5">
          <div className="flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--glass-border)] bg-[var(--surface-raised)] text-sm font-semibold text-[var(--primary)]">{initials || <UserRound className="h-5 w-5"/>}</div>
            <div className="min-w-0"><p className="text-xs font-medium uppercase tracking-[0.12em] text-[var(--primary)]">Personal health profile</p><h2 className="mt-1 truncate text-lg font-semibold">{patient.preferred_name || patient.display_name}</h2><p className="text-xs text-[var(--foreground-muted)]">Linked clinical identity</p></div>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-3 p-5">
          <div className="rounded-xl bg-[var(--surface-raised)] p-3"><p className="text-[11px] text-[var(--foreground-muted)]">Date of birth</p><p className="mt-1 text-sm font-medium">{dateLabel(patient.date_of_birth)}</p></div>
          <div className="rounded-xl bg-[var(--surface-raised)] p-3"><p className="text-[11px] text-[var(--foreground-muted)]">Age on record</p><p className="mt-1 text-sm font-medium">{patient.age == null ? "Not recorded" : `${patient.age} years`}</p></div>
          <div className="rounded-xl bg-[var(--surface-raised)] p-3"><p className="text-[11px] text-[var(--foreground-muted)]">Recorded weight</p><p className="mt-1 text-sm font-medium">{patient.weight_kg == null ? "Not recorded" : `${patient.weight_kg} kg`}</p></div>
          <div className="rounded-xl bg-[var(--surface-raised)] p-3"><p className="text-[11px] text-[var(--foreground-muted)]">eGFR on record</p><p className="mt-1 text-sm font-medium">{patient.egfr == null ? "Not recorded" : `${patient.egfr} mL/min/1.73m²`}</p></div>
          <div className="rounded-xl bg-[var(--surface-raised)] p-3"><p className="text-[11px] text-[var(--foreground-muted)]">Allergy knowledge</p><p className="mt-1 text-sm font-medium">{label(patient.allergy_status || "unknown")}</p></div>
          <div className="rounded-xl bg-[var(--surface-raised)] p-3"><p className="text-[11px] text-[var(--foreground-muted)]">Pregnancy status</p><p className="mt-1 text-sm font-medium">{label(patient.pregnancy_status || "unknown")}</p></div>
        </div>
        <div className="mx-5 mb-5 rounded-xl border border-[var(--border)] p-3">
          <div className="flex items-center gap-2 text-xs font-semibold"><ShieldCheck className="h-4 w-4 text-[var(--primary)]"/>Record provenance matters</div>
          <p className="mt-1 text-xs leading-5 text-[var(--foreground-muted)]">Demographic and clinical values shown here come from your linked healthcare record. Contact your care team if something needs correction.</p>
        </div>
      </section>

      <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div><div className="flex items-center gap-2"><HeartPulse className="h-5 w-5 text-[var(--primary)]"/><h2 className="text-base font-semibold">Health information</h2></div><p className="mt-1 text-xs text-[var(--foreground-muted)]">Share conditions, allergies and measurements with your care team.</p></div>
          <button type="button" onClick={() => { setFormOpen((open) => !open); setFormError(null); }} className="inline-flex items-center gap-2 rounded-xl bg-[var(--primary)] px-3 py-2 text-xs font-semibold text-white hover:opacity-90">{formOpen ? <X className="h-4 w-4"/> : <Plus className="h-4 w-4"/>}{formOpen ? "Close" : "Add information"}</button>
        </div>
        {success && <p role="status" className="mt-4 rounded-lg border border-[var(--status-active-border)] bg-[var(--status-active-bg)] p-3 text-xs text-[var(--status-active-fg)]">{success}</p>}
        {formOpen && <form onSubmit={submitEntry} className="mt-4 space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface-raised)] p-4">
          <label className="block space-y-1 text-xs"><span className="font-semibold">Information type</span><select value={kind} onChange={(event) => { setKind(event.target.value as EntryKind); setFormError(null); }} className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"><option value="condition">Condition / diagnosis</option><option value="allergy">Allergy</option><option value="observation">Health measurement / observation</option></select></label>
          {kind !== "observation" ? <>
            <label className="block space-y-1 text-xs"><span className="font-semibold">{kind === "condition" ? "Condition or diagnosis" : "Allergen or substance"}</span><input required maxLength={255} value={name} onChange={(event) => setName(event.target.value)} placeholder={kind === "condition" ? "e.g. Asthma (as reported to you)" : "e.g. Penicillin"} className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"/></label>
            {kind === "allergy" && <div className="grid gap-3 sm:grid-cols-2"><label className="block space-y-1 text-xs"><span className="font-semibold">Reaction (if known)</span><input maxLength={1000} value={reaction} onChange={(event) => setReaction(event.target.value)} placeholder="e.g. Rash, swelling" className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"/></label><label className="block space-y-1 text-xs"><span className="font-semibold">Severity (if known)</span><select value={severity} onChange={(event) => setSeverity(event.target.value)} className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"><option value="unknown">Not sure</option><option value="mild">Mild</option><option value="moderate">Moderate</option><option value="severe">Severe</option></select></label></div>}
          </> : <>
            <div className="grid gap-3 sm:grid-cols-2"><label className="block space-y-1 text-xs"><span className="font-semibold">Measurement</span><select value={observationType} onChange={(event) => setObservationType(event.target.value)} className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"><option value="weight">Weight</option><option value="height">Height</option><option value="blood_pressure">Blood pressure</option><option value="heart_rate">Heart rate</option><option value="temperature">Temperature</option><option value="bmi">BMI</option><option value="pregnancy_status">Pregnancy status</option><option value="other">Other</option></select></label><label className="block space-y-1 text-xs"><span className="font-semibold">{observationType === "pregnancy_status" ? "Status" : "Value"}</span><input required type={observationType === "pregnancy_status" ? "text" : "text"} inputMode={observationType === "pregnancy_status" || observationType === "blood_pressure" || observationType === "other" ? "text" : "decimal"} value={value} onChange={(event) => setValue(event.target.value)} placeholder={observationType === "pregnancy_status" ? "e.g. Pregnant / not pregnant / unsure" : "Enter value"} className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"/></label></div>
            <div className="grid gap-3 sm:grid-cols-2"><label className="block space-y-1 text-xs"><span className="font-semibold">Unit (if applicable)</span><input maxLength={64} value={unit} onChange={(event) => setUnit(event.target.value)} placeholder="e.g. kg, cm, bpm, mmHg" className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"/></label><label className="block space-y-1 text-xs"><span className="font-semibold">Date measured</span><input required type="datetime-local" value={observedAt} onChange={(event) => setObservedAt(event.target.value)} className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"/></label></div>
          </>}
          <label className="block space-y-1 text-xs"><span className="font-semibold">Additional context (optional)</span><textarea rows={2} maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Anything your care team should know" className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"/></label>
          <div className="rounded-lg border border-[var(--severity-review-border)] bg-[var(--severity-review-bg)] p-3 text-xs leading-5 text-[var(--foreground-muted)]">This will be saved as patient-reported and unverified. It will not overwrite a clinician&apos;s record or change your medication safety assessment until reviewed.</div>
          {formError && <p role="alert" className="text-xs text-[var(--severity-high-fg)]">{formError}</p>}
          <div className="flex justify-end"><button type="submit" disabled={saving} className="rounded-lg bg-[var(--primary)] px-4 py-2 text-xs font-semibold text-white disabled:opacity-60">{saving ? "Submitting…" : "Submit for care-team review"}</button></div>
        </form>}
      </section>
    </div>

    <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5">
      <div className="flex flex-wrap items-center justify-between gap-2"><div><div className="flex items-center gap-2"><ClipboardList className="h-5 w-5 text-[var(--primary)]"/><h2 className="text-base font-semibold">My medical history</h2></div><p className="mt-1 text-xs text-[var(--foreground-muted)]">Information from your linked record and details you have submitted.</p></div><button type="button" onClick={() => void load()} disabled={loading} className="rounded-lg border border-[var(--border)] px-3 py-2 text-xs font-medium hover:bg-[var(--surface-raised)]">{loading ? "Refreshing…" : "Refresh records"}</button></div>
      {loading && <p className="mt-4 text-sm text-[var(--foreground-muted)]">Loading your health information…</p>}
      {loadError && <div role="alert" className="mt-4 rounded-lg border border-[var(--severity-high-border)] bg-[var(--severity-high-bg)] p-3 text-xs">{loadError} <button type="button" onClick={() => void load()} className="ml-2 underline">Try again</button></div>}
      {!loading && context && <>
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          <div className="rounded-xl bg-[var(--surface-raised)] p-4"><div className="flex items-center gap-2 text-xs font-semibold"><ClipboardList className="h-4 w-4 text-[var(--primary)]"/>Conditions</div><p className="mt-2 text-2xl font-semibold tabular-nums">{context.conditions.length}</p><p className="text-[11px] text-[var(--foreground-muted)]">Recorded entries</p></div>
          <div className="rounded-xl bg-[var(--surface-raised)] p-4"><div className="flex items-center gap-2 text-xs font-semibold"><HeartPulse className="h-4 w-4 text-[var(--primary)]"/>Allergy entries</div><p className="mt-2 text-2xl font-semibold tabular-nums">{context.allergies.length}</p><p className="text-[11px] text-[var(--foreground-muted)]">Knowledge: {label(context.allergy_knowledge_status)}</p></div>
          <div className="rounded-xl bg-[var(--surface-raised)] p-4"><div className="flex items-center gap-2 text-xs font-semibold"><Activity className="h-4 w-4 text-[var(--primary)]"/>Measurements</div><p className="mt-2 text-2xl font-semibold tabular-nums">{context.observations.length}</p><p className="text-[11px] text-[var(--foreground-muted)]">Recorded observations</p></div>
        </div>
        <div className="mt-4 grid gap-4 lg:grid-cols-3">
          <div className="space-y-2"><h3 className="text-xs font-semibold">Conditions & diagnoses</h3>{context.conditions.length ? context.conditions.map((item) => <article key={item.id} className="rounded-xl border border-[var(--border)] p-3"><p className="text-sm font-semibold">{item.name}</p><div className="mt-2 flex flex-wrap gap-1"><Verification value={item.verification_status}/><span className="rounded-full bg-[var(--surface-raised)] px-2 py-1 text-[10px]">{label(item.clinical_status)}</span></div><p className="mt-2 text-[11px] text-[var(--foreground-muted)]">{dateLabel(item.recorded_at)} · {label(item.source || "source unknown")}</p>{item.notes && <p className="mt-2 text-xs text-[var(--foreground-muted)]">{item.notes}</p>}</article>) : <p className="rounded-xl bg-[var(--surface-raised)] p-3 text-xs text-[var(--foreground-muted)]">No conditions are recorded.</p>}</div>
          <div className="space-y-2"><h3 className="text-xs font-semibold">Allergies</h3>{context.allergies.length ? context.allergies.map((item) => <article key={item.id} className="rounded-xl border border-[var(--border)] p-3"><p className="text-sm font-semibold">{item.substance}</p><p className="mt-1 text-xs text-[var(--foreground-muted)]">Reaction: {item.reaction || "Not recorded"}</p><div className="mt-2 flex flex-wrap gap-1"><Verification value={item.verification_status}/><span className="rounded-full bg-[var(--surface-raised)] px-2 py-1 text-[10px]">{label(item.severity)} severity</span></div><p className="mt-2 text-[11px] text-[var(--foreground-muted)]">{dateLabel(item.recorded_at)} · {label(item.source || "source unknown")}</p></article>) : <p className="rounded-xl bg-[var(--surface-raised)] p-3 text-xs text-[var(--foreground-muted)]">No allergy entries are recorded. An unknown allergy status does not mean no known allergies.</p>}</div>
          <div className="space-y-2"><h3 className="text-xs font-semibold">Measurements & observations</h3>{context.observations.length ? context.observations.slice(0, 12).map((item) => <article key={item.id} className="rounded-xl border border-[var(--border)] p-3"><p className="text-xs font-semibold">{label(item.observation_type)}</p><p className="mt-1 text-lg font-semibold">{item.value_text ?? item.value_numeric ?? "—"} <span className="text-xs font-normal text-[var(--foreground-muted)]">{item.unit || ""}</span></p><p className="mt-1 text-[11px] text-[var(--foreground-muted)]">{dateLabel(item.observed_at)} · {label(item.source || "source unknown")}</p><div className="mt-2"><Verification value={item.verification_status}/></div></article>) : <p className="rounded-xl bg-[var(--surface-raised)] p-3 text-xs text-[var(--foreground-muted)]">No measurements are recorded.</p>}</div>
        </div>
        <div className="mt-4 flex items-start gap-2 rounded-xl border border-[var(--severity-review-border)] bg-[var(--severity-review-bg)] p-3"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[var(--primary)]"/><p className="text-xs leading-5 text-[var(--foreground-muted)]">{context.safeguard_notice}</p></div>
      </>}
    </section>
  </section>;
}
