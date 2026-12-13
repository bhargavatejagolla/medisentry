"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ClipboardPlus, HeartPulse, Plus, Ruler } from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "@/components/feedback/toast-provider";
import { Badge, Button, Card, CardContent } from "@/components/ui";
import { formatDate } from "@/lib/utils";

const contextKey = (id: string) => ["patient", id, "clinical-context"];

type Mode = "condition" | "allergy" | "observation" | null;

export function PatientContextManager({ patientId, readOnly = false }: { patientId: string; readOnly?: boolean }) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [mode, setMode] = useState<Mode>(null);
  const [name, setName] = useState("");
  const [reaction, setReaction] = useState("");
  const [severity, setSeverity] = useState("unknown");
  const [value, setValue] = useState("");
  const [observationType, setObservationType] = useState("weight");
  const [unit, setUnit] = useState("");
  const [observedAt, setObservedAt] = useState(() => new Date().toISOString().slice(0, 16));
  const [source, setSource] = useState("clinician");
  const context = useQuery({ queryKey: contextKey(patientId), queryFn: () => api.getPatientClinicalContext(patientId) });
  const refresh = async () => { await qc.invalidateQueries({ queryKey: contextKey(patientId) }); await qc.invalidateQueries({ queryKey: ["patient", patientId] }); await qc.invalidateQueries({ queryKey: ["patients", patientId, "timeline"] }); };
  const allergyKnowledge = useMutation({
    mutationFn: (allergy_status: string) => api.updatePatient(patientId, { allergy_status }),
    onSuccess: async () => { await refresh(); toast({ tone: "success", title: "Allergy knowledge state updated" }); },
    onError: (error) => toast({ tone: "error", title: "Unable to update allergy state", description: (error as Error).message }),
  });
  const verification = useMutation({
    mutationFn: ({ type, id, status }: { type: "condition" | "allergy"; id: string; status: string }) =>
      type === "condition"
        ? api.updatePatientCondition(patientId, id, { verification_status: status })
        : api.updatePatientAllergy(patientId, id, { verification_status: status }),
    onSuccess: async () => { await refresh(); toast({ tone: "success", title: "Verification status updated" }); },
    onError: (error) => toast({ tone: "error", title: "Unable to update verification", description: (error as Error).message }),
  });
  const mutation = useMutation({
    mutationFn: async () => {
      if (mode === "condition") return api.createPatientCondition(patientId, { name: name.trim(), source, verification_status: "unconfirmed", clinical_status: "active" });
      if (mode === "allergy") return api.createPatientAllergy(patientId, { substance: name.trim(), reaction: reaction.trim() || null, severity, source, verification_status: "unconfirmed", clinical_status: "active" });
      if (mode === "observation") {
        const isPregnancy = observationType === "pregnancy_status";
        const numeric = Number(value);
        if (!value.trim() || (!isPregnancy && !Number.isFinite(numeric))) throw new Error("Enter a valid observation value.");
        return api.createPatientObservation(patientId, { observation_type: observationType, ...(isPregnancy ? { value_text: value.trim() } : { value_numeric: numeric }), unit: unit.trim() || null, observed_at: new Date(observedAt).toISOString(), source, verification_status: "unconfirmed" });
      }
      throw new Error("Choose a clinical record type.");
    },
    onSuccess: async () => { await refresh(); setMode(null); setName(""); setReaction(""); setValue(""); setUnit(""); toast({ tone: "success", title: "Clinical record added", description: "The record is saved with its source, timestamp and verification state." }); },
    onError: (error) => toast({ tone: "error", title: "Unable to save clinical record", description: (error as Error).message }),
  });

  const conditions = (context.data?.conditions ?? []) as Array<Record<string, unknown>>;
  const allergies = (context.data?.allergies ?? []) as Array<Record<string, unknown>>;
  const observations = (context.data?.observations ?? []) as Array<Record<string, unknown>>;
  return <Card id="clinical-context"><CardContent className="space-y-4 p-5">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="type-h2">Clinical context</h2><p className="type-small mt-1 text-[var(--foreground-muted)]">Structured diagnoses, allergies and observations with provenance and verification states.</p></div>
      {!readOnly && <div className="flex flex-wrap gap-2"><Button size="sm" variant="secondary" onClick={() => setMode(mode === "condition" ? null : "condition")}><Plus className="h-3.5 w-3.5"/>Diagnosis</Button><Button size="sm" variant="secondary" onClick={() => setMode(mode === "allergy" ? null : "allergy")}><Plus className="h-3.5 w-3.5"/>Allergy</Button><Button size="sm" variant="secondary" onClick={() => setMode(mode === "observation" ? null : "observation")}><Plus className="h-3.5 w-3.5"/>Observation</Button></div>}
    </div>
    {mode && <form className="grid gap-3 rounded-[var(--radius-md)] border border-[var(--border)] p-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); mutation.mutate(); }}>
      <div className="sm:col-span-2 text-sm font-semibold">Add {mode === "condition" ? "diagnosis / condition" : mode}</div>
      {mode !== "observation" ? <label className="space-y-1 text-sm sm:col-span-2"><span className="type-label">{mode === "condition" ? "Condition name" : "Allergen / substance"}</span><input required maxLength={255} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={name} onChange={(e) => setName(e.target.value)}/></label> : <>
        <label className="space-y-1 text-sm"><span className="type-label">Observation type</span><select className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={observationType} onChange={(e) => setObservationType(e.target.value)}><option value="weight">Weight</option><option value="egfr">eGFR</option><option value="serum_creatinine">Serum creatinine</option><option value="blood_pressure">Blood pressure</option><option value="heart_rate">Heart rate</option><option value="temperature">Temperature</option><option value="height">Height</option><option value="bmi">BMI</option><option value="pregnancy_status">Pregnancy status</option><option value="other">Other</option></select></label>
        <label className="space-y-1 text-sm"><span className="type-label">{observationType === "pregnancy_status" ? "Status (e.g. pregnant / not pregnant / unknown)" : "Numeric value"}</span><input required type={observationType === "pregnancy_status" ? "text" : "number"} step="any" className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={value} onChange={(e) => setValue(e.target.value)}/></label>
        <label className="space-y-1 text-sm"><span className="type-label">Unit</span><input maxLength={64} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="e.g. kg, mL/min/1.73m²"/></label>
        <label className="space-y-1 text-sm sm:col-span-2"><span className="type-label">Observed at</span><input required type="datetime-local" className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={observedAt} onChange={(e) => setObservedAt(e.target.value)}/></label>
      </>}
      {mode === "allergy" && <><label className="space-y-1 text-sm"><span className="type-label">Reaction</span><input maxLength={2000} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={reaction} onChange={(e) => setReaction(e.target.value)}/></label><label className="space-y-1 text-sm"><span className="type-label">Severity</span><select className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={severity} onChange={(e) => setSeverity(e.target.value)}><option value="unknown">Unknown</option><option value="mild">Mild</option><option value="moderate">Moderate</option><option value="severe">Severe</option></select></label></>}
      <label className="space-y-1 text-sm sm:col-span-2"><span className="type-label">Source</span><select className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={source} onChange={(e) => setSource(e.target.value)}><option value="clinician">Clinician</option><option value="patient">Patient reported</option><option value="caregiver">Caregiver reported</option><option value="external_record">External record</option></select></label>
      <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={() => setMode(null)}>Cancel</Button><Button type="submit" disabled={mutation.isPending}>{mutation.isPending ? "Saving…" : "Save as unconfirmed"}</Button></div>
    </form>}
    {context.isLoading && <p className="type-small text-[var(--foreground-muted)]">Loading clinical context…</p>}
    {context.error && <p className="text-sm text-[var(--severity-high-fg)]">Unable to load context: {(context.error as Error).message}</p>}
    <div className="grid gap-4 lg:grid-cols-3">
      <section className="space-y-2"><h3 className="flex items-center gap-2 type-label"><ClipboardPlus className="h-4 w-4"/>Diagnoses & conditions</h3>{conditions.length ? conditions.map((item) => <div key={String(item.id)} className="rounded-[var(--radius-md)] bg-[var(--surface-raised)] p-3"><div className="text-sm font-medium">{String(item.name ?? "Condition")}</div><div className="mt-1 flex flex-wrap gap-1"><Badge variant="neutral">{String(item.clinical_status)}</Badge><Badge variant={item.verification_status === "confirmed" ? "success" : "warning"}>{String(item.verification_status)}</Badge></div><p className="type-small mt-1 text-[var(--foreground-muted)]">{item.recorded_at ? formatDate(String(item.recorded_at)) : "Date not recorded"} · {String(item.source ?? "source unknown")}</p>{!readOnly && <select aria-label="Condition verification status" className="mt-2 w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-1.5 text-xs" value={String(item.verification_status ?? "unconfirmed")} disabled={verification.isPending} onChange={(e) => verification.mutate({ type: "condition", id: String(item.id), status: e.target.value })}><option value="unconfirmed">Unconfirmed</option><option value="confirmed">Confirmed</option><option value="refuted">Refuted</option></select>}</div>) : <p className="type-small text-[var(--foreground-muted)]">No structured conditions recorded.</p>}</section>
      <section className="space-y-2"><h3 className="flex items-center gap-2 type-label"><HeartPulse className="h-4 w-4"/>Allergies</h3><div className="flex flex-wrap items-center justify-between gap-2"><p className="type-small text-[var(--foreground-muted)]">Knowledge state: {String(context.data?.allergy_knowledge_status ?? "unknown").replaceAll("_", " ")}</p>{!readOnly && <select aria-label="Patient allergy knowledge state" className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-1.5 text-xs" value={String(context.data?.allergy_knowledge_status ?? "unknown")} disabled={allergyKnowledge.isPending} onChange={(e) => allergyKnowledge.mutate(e.target.value)}><option value="unknown">Unknown</option><option value="known_allergies">Known allergies</option><option value="no_known_allergies">No known allergies</option></select>}</div>{allergies.length ? allergies.map((item) => <div key={String(item.id)} className="rounded-[var(--radius-md)] bg-[var(--surface-raised)] p-3"><div className="text-sm font-medium">{String(item.substance)}</div><p className="type-small text-[var(--foreground-muted)]">{String(item.reaction ?? "Reaction not recorded")}</p><div className="mt-1 flex gap-1"><Badge variant={item.severity === "severe" ? "danger" : "warning"}>{String(item.severity)}</Badge><Badge variant={item.verification_status === "confirmed" ? "success" : "warning"}>{String(item.verification_status)}</Badge></div>{!readOnly && <select aria-label="Allergy verification status" className="mt-2 w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-1.5 text-xs" value={String(item.verification_status ?? "unconfirmed")} disabled={verification.isPending} onChange={(e) => verification.mutate({ type: "allergy", id: String(item.id), status: e.target.value })}><option value="unconfirmed">Unconfirmed</option><option value="confirmed">Confirmed</option><option value="refuted">Refuted</option></select>}</div>) : <p className="type-small text-[var(--foreground-muted)]">No allergy entries. Unknown is not equivalent to no known allergies.</p>}</section>
      <section className="space-y-2"><h3 className="flex items-center gap-2 type-label"><Ruler className="h-4 w-4"/>Observations</h3>{observations.length ? observations.slice(0, 8).map((item) => <div key={String(item.id)} className="rounded-[var(--radius-md)] bg-[var(--surface-raised)] p-3"><div className="text-sm font-medium">{String(item.observation_type).replaceAll("_", " ")}</div><div className="type-data mt-1 text-base">{String(item.value_numeric ?? item.value_text ?? "—")} {String(item.unit ?? "")}</div><p className="type-small mt-1 text-[var(--foreground-muted)]">{formatDate(String(item.observed_at))} · {String(item.verification_status)}</p></div>) : <p className="type-small text-[var(--foreground-muted)]">No observations recorded.</p>}</section>
    </div>
  </CardContent></Card>;
}
