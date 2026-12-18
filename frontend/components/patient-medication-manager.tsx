"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { History, Pill, Plus, X } from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "@/components/feedback/toast-provider";
import { Badge, Button, Card, CardContent } from "@/components/ui";
import { formatDate } from "@/lib/utils";

const key = (id: string) => ["patient", id, "medications"] as const;
type Med = Record<string, unknown>;

export function PatientMedicationManager({ patientId, readOnly = false }: { patientId: string; readOnly?: boolean }) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [strength, setStrength] = useState("");
  const [dose, setDose] = useState("");
  const [route, setRoute] = useState("");
  const [frequency, setFrequency] = useState("");
  const [kind, setKind] = useState("reported");
  const [source, setSource] = useState("patient_report");
  const [status, setStatus] = useState("unknown");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [verification, setVerification] = useState("unconfirmed");
  const [historyId, setHistoryId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editStrength, setEditStrength] = useState("");
  const [editDose, setEditDose] = useState("");
  const [editRoute, setEditRoute] = useState("");
  const [editFrequency, setEditFrequency] = useState("");
  const meds = useQuery({ queryKey: key(patientId), queryFn: () => api.listPatientMedications(patientId) });
  const history = useQuery({ queryKey: ["patient", patientId, "medication-history", historyId], queryFn: () => api.getPatientMedicationHistory(patientId, historyId!), enabled: !!historyId });
  const refresh = async () => { await qc.invalidateQueries({ queryKey: key(patientId) }); await qc.invalidateQueries({ queryKey: ["patient", patientId] }); await qc.invalidateQueries({ queryKey: ["patients"] }); };
  const create = useMutation({
    mutationFn: () => api.createPatientMedication(patientId, { original_name: name.trim(), strength: strength.trim() || null, dose: dose.trim() || null, route: route.trim() || null, frequency: frequency.trim() || null, medication_kind: kind, source_type: source, status, start_date: startDate || null, end_date: endDate || null, verification_status: verification }),
    onSuccess: async () => { await refresh(); setAdding(false); setName(""); setStrength(""); setDose(""); setRoute(""); setFrequency(""); setStartDate(""); setEndDate(""); toast({ tone: "success", title: "Medication recorded", description: "The medication and its initial history event were saved." }); },
    onError: (e) => toast({ tone: "error", title: "Unable to add medication", description: (e as Error).message }),
  });
  const update = useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: Record<string, unknown> }) => api.updatePatientMedication(patientId, id, patch),
    onSuccess: async () => { await refresh(); toast({ tone: "success", title: "Medication updated", description: "The previous medication state was retained in its history." }); },
    onError: (e) => toast({ tone: "error", title: "Unable to update medication", description: (e as Error).message }),
  });
  const discontinue = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => api.discontinuePatientMedication(patientId, id, reason),
    onSuccess: async () => { await refresh(); toast({ tone: "success", title: "Medication discontinued", description: "The record was preserved; no destructive deletion occurred." }); },
    onError: (e) => toast({ tone: "error", title: "Unable to discontinue medication", description: (e as Error).message }),
  });
  const rows = (meds.data ?? []) as Med[];
  return <Card id="medications"><CardContent className="space-y-4 p-5">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="type-h2 flex items-center gap-2"><Pill className="h-5 w-5"/>Medication management</h2><p className="type-small mt-1 text-[var(--foreground-muted)]">Prescribed and reported medication statements, lifecycle, provenance and immutable change history.</p></div>{!readOnly && <Button size="sm" onClick={() => setAdding((v) => !v)}><Plus className="h-4 w-4"/>Record medication</Button>}</div>
    {adding && <form className="grid gap-3 rounded-[var(--radius-md)] border border-[var(--border)] p-4 sm:grid-cols-2 lg:grid-cols-3" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
      <label className="space-y-1 text-sm sm:col-span-2"><span className="type-label">Medication name</span><input required maxLength={255} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={name} onChange={(e) => setName(e.target.value)}/></label>
      <label className="space-y-1 text-sm"><span className="type-label">Strength</span><input maxLength={64} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={strength} onChange={(e) => setStrength(e.target.value)} placeholder="e.g. 500 mg"/></label>
      <label className="space-y-1 text-sm"><span className="type-label">Dose</span><input maxLength={64} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={dose} onChange={(e) => setDose(e.target.value)} placeholder="e.g. 1 tablet"/></label>
      <label className="space-y-1 text-sm"><span className="type-label">Route</span><input maxLength={64} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={route} onChange={(e) => setRoute(e.target.value)} placeholder="e.g. oral"/></label>
      <label className="space-y-1 text-sm"><span className="type-label">Frequency</span><input maxLength={64} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={frequency} onChange={(e) => setFrequency(e.target.value)} placeholder="e.g. twice daily"/></label>
      <label className="space-y-1 text-sm"><span className="type-label">Record type</span><select className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={kind} onChange={(e) => setKind(e.target.value)}><option value="reported">Patient / caregiver reported</option><option value="prescribed">Prescribed</option><option value="administered">Administered</option><option value="unknown">Unknown</option></select></label>
      <label className="space-y-1 text-sm"><span className="type-label">Source</span><select className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={source} onChange={(e) => setSource(e.target.value)}><option value="patient_report">Patient report</option><option value="caregiver_report">Caregiver report</option><option value="prescription">Prescription</option><option value="discharge_summary">Discharge summary</option><option value="external_record">External record</option><option value="clinician_entry">Clinician entry</option></select></label>
      <label className="space-y-1 text-sm"><span className="type-label">Status</span><select className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={status} onChange={(e) => setStatus(e.target.value)}><option value="unknown">Unknown</option><option value="active">Active</option><option value="on_hold">On hold</option><option value="historical">Historical</option></select></label>
      <label className="space-y-1 text-sm"><span className="type-label">Verification</span><select className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={verification} onChange={(e) => setVerification(e.target.value)}><option value="unconfirmed">Unconfirmed</option><option value="unknown">Unknown</option><option value="verified">Verified by clinician</option></select></label>
      <label className="space-y-1 text-sm"><span className="type-label">Start date</span><input type="date" className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={startDate} onChange={(e) => setStartDate(e.target.value)}/></label>
      <label className="space-y-1 text-sm"><span className="type-label">End date</span><input type="date" className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={endDate} onChange={(e) => setEndDate(e.target.value)}/></label>
      <div className="flex justify-end gap-2 sm:col-span-2 lg:col-span-3"><Button type="button" variant="ghost" onClick={() => setAdding(false)}><X className="h-4 w-4"/>Cancel</Button><Button type="submit" disabled={create.isPending}>{create.isPending ? "Saving…" : "Save medication"}</Button></div>
    </form>}
    {meds.isLoading && <p className="type-small text-[var(--foreground-muted)]">Loading medication records…</p>}
    {meds.error && <p className="text-sm text-[var(--severity-high-fg)]">Unable to load medications: {(meds.error as Error).message}</p>}
    {rows.length === 0 && !meds.isLoading && <p className="text-sm text-[var(--foreground-muted)]">No medication statements recorded. This does not establish that the patient&apos;s medication list is complete.</p>}
    <div className="space-y-3">{rows.map((m) => { const id = String(m.id); const medStatus = String(m.status ?? "unknown"); return <div key={id} className="rounded-[var(--radius-md)] border border-[var(--border)] p-3"><div className="flex flex-wrap items-start justify-between gap-3"><div className="min-w-0"><div className="font-medium">{String(m.original_name)}</div><p className="type-small mt-1 text-[var(--foreground-muted)]">{[m.strength, m.dose, m.route, m.frequency].filter(Boolean).join(" · ") || "Dose instructions not fully recorded"}</p><p className="type-small mt-1 text-[var(--foreground-muted)]">{String(m.medication_kind ?? "reported")} · {String(m.source ?? "source unknown")} · {m.start_date ? `From ${formatDate(String(m.start_date))}` : "Start date unknown"}{m.end_date ? ` · Until ${formatDate(String(m.end_date))}` : ""}</p><div className="mt-2 flex flex-wrap gap-1"><Badge variant={medStatus === "active" ? "success" : medStatus === "on_hold" ? "warning" : "neutral"}>{medStatus.replaceAll("_", " ")}</Badge><Badge variant={m.verification_status === "verified" ? "success" : "warning"}>{String(m.verification_status ?? "unknown")}</Badge>{m.resolution_ambiguity ? <Badge variant="warning">Identity ambiguous</Badge> : null}</div></div><div className="flex flex-wrap gap-2">{!readOnly && medStatus !== "discontinued" && <><select aria-label={`Change ${String(m.original_name)} status`} className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-1.5 text-xs" value={medStatus} disabled={update.isPending} onChange={(e) => update.mutate({ id, patch: { status: e.target.value } })}><option value="active">Active</option><option value="on_hold">On hold</option><option value="unknown">Unknown</option><option value="historical">Historical</option></select><Button size="sm" variant="secondary" onClick={() => { const reason = window.prompt("Reason for discontinuing this medication:"); if (reason?.trim()) discontinue.mutate({ id, reason: reason.trim() }); }}>Discontinue</Button></>}{!readOnly && <Button size="sm" variant="secondary" onClick={() => { setEditingId(editingId === id ? null : id); setEditStrength(String(m.strength ?? "")); setEditDose(String(m.dose ?? "")); setEditRoute(String(m.route ?? "")); setEditFrequency(String(m.frequency ?? "")); }}>Edit details</Button>}<Button size="sm" variant="ghost" onClick={() => setHistoryId(historyId === id ? null : id)}><History className="h-3.5 w-3.5"/>History</Button></div></div>{editingId === id && <form className="mt-3 grid gap-2 border-t border-[var(--border)] pt-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); update.mutate({ id, patch: { strength: editStrength || null, dose: editDose || null, route: editRoute || null, frequency: editFrequency || null } }); setEditingId(null); }}><input aria-label="Strength" className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-2 text-sm" placeholder="Strength" value={editStrength} onChange={(e) => setEditStrength(e.target.value)}/><input aria-label="Dose" className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-2 text-sm" placeholder="Dose" value={editDose} onChange={(e) => setEditDose(e.target.value)}/><input aria-label="Route" className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-2 text-sm" placeholder="Route" value={editRoute} onChange={(e) => setEditRoute(e.target.value)}/><input aria-label="Frequency" className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-2 text-sm" placeholder="Frequency" value={editFrequency} onChange={(e) => setEditFrequency(e.target.value)}/><div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" size="sm" variant="ghost" onClick={() => setEditingId(null)}>Cancel</Button><Button type="submit" size="sm" disabled={update.isPending}>Save changes</Button></div></form>}{historyId === id && <div className="mt-3 border-t border-[var(--border)] pt-3"><p className="type-label mb-2">Medication change history</p>{history.isLoading && <p className="type-small">Loading history…</p>}{history.error && <p className="text-xs text-[var(--severity-high-fg)]">Unable to load history.</p>}{history.data?.map((event, index) => <div key={String(event.id ?? index)} className="mb-2 rounded-md bg-[var(--surface-raised)] p-2"><div className="flex justify-between gap-2 text-xs"><strong>{String(event.change_type).replaceAll("_", " ")}</strong><span className="text-[var(--foreground-muted)]">{formatDate(String(event.recorded_at))}</span></div><p className="type-small text-[var(--foreground-muted)]">Effective {formatDate(String(event.effective_at))} · Recorded by {String(event.changed_by ?? "unknown")}</p></div>)}</div>}</div>; })}</div>
  </CardContent></Card>;
}
