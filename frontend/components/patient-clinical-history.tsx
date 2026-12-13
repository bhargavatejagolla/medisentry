"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, CalendarPlus, Clock3 } from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "@/components/feedback/toast-provider";
import { Badge, Button, Card, CardContent } from "@/components/ui";
import { formatDate } from "@/lib/utils";

const timelineKey = (id: string) => ["patients", id, "timeline"];

export function PatientClinicalHistory({ patientId, readOnly = false }: { patientId: string; readOnly?: boolean }) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [showForm, setShowForm] = useState(false);
  const [kind, setKind] = useState("outpatient");
  const [startedAt, setStartedAt] = useState(() => new Date().toISOString().slice(0, 16));
  const [reason, setReason] = useState("");
  const [summary, setSummary] = useState("");
  const timeline = useQuery({ queryKey: timelineKey(patientId), queryFn: () => api.getPatientTimeline(patientId) });
  const create = useMutation({
    mutationFn: () => api.createPatientEncounter(patientId, {
      encounter_type: kind, started_at: new Date(startedAt).toISOString(),
      encounter_status: "completed", reason: reason.trim() || null, summary: summary.trim() || null,
    }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: timelineKey(patientId) });
      await qc.invalidateQueries({ queryKey: ["patient", patientId] });
      setShowForm(false); setReason(""); setSummary("");
      toast({ tone: "success", title: "Encounter recorded", description: "The patient timeline has been updated." });
    },
    onError: (error) => toast({ tone: "error", title: "Unable to record encounter", description: (error as Error).message }),
  });

  return <Card id="clinical-timeline"><CardContent className="space-y-4 p-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><div className="flex items-center gap-2"><Activity className="h-5 w-5 text-[var(--primary)]"/><h2 className="type-h2">Clinical timeline</h2></div><p className="type-small mt-1 text-[var(--foreground-muted)]">A chronological view of encounters, clinical context, medication records and assessments.</p></div>
      {!readOnly && <Button variant="secondary" onClick={() => setShowForm((v) => !v)}><CalendarPlus className="h-4 w-4"/>{showForm ? "Close" : "Record encounter"}</Button>}
    </div>
    {showForm && <form className="grid gap-3 rounded-[var(--radius-md)] border border-[var(--border)] p-4 sm:grid-cols-2" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
      <label className="space-y-1 text-sm"><span className="type-label">Encounter type</span><select className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={kind} onChange={(e) => setKind(e.target.value)}><option value="outpatient">Outpatient</option><option value="inpatient">Inpatient</option><option value="emergency">Emergency</option><option value="telehealth">Telehealth</option><option value="pharmacy_review">Pharmacy review</option><option value="medication_review">Medication review</option><option value="other">Other</option></select></label>
      <label className="space-y-1 text-sm"><span className="type-label">Encounter date and time</span><input required type="datetime-local" className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={startedAt} onChange={(e) => setStartedAt(e.target.value)}/></label>
      <label className="space-y-1 text-sm sm:col-span-2"><span className="type-label">Reason for encounter</span><input maxLength={2000} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason or presenting concern"/></label>
      <label className="space-y-1 text-sm sm:col-span-2"><span className="type-label">Clinical summary</span><textarea maxLength={8000} rows={3} className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] p-2" value={summary} onChange={(e) => setSummary(e.target.value)} placeholder="Concise encounter summary"/></label>
      <div className="flex justify-end sm:col-span-2"><Button type="submit" disabled={create.isPending}>{create.isPending ? "Saving…" : "Save encounter"}</Button></div>
    </form>}
    {timeline.isLoading && <p className="type-small text-[var(--foreground-muted)]">Loading clinical timeline…</p>}
    {timeline.error && <div className="text-sm text-[var(--severity-high-fg)]">Unable to load timeline: {(timeline.error as Error).message}</div>}
    {timeline.data?.events.length === 0 && <div className="rounded-[var(--radius-md)] bg-[var(--surface-raised)] p-5 text-center"><Clock3 className="mx-auto h-5 w-5 text-[var(--foreground-muted)]"/><p className="mt-2 text-sm font-medium">No clinical history recorded yet</p><p className="type-small mt-1 text-[var(--foreground-muted)]">New encounters and verified clinical records will appear here.</p></div>}
    {timeline.data?.events.map((event) => <div key={`${event.type}-${event.id}`} className="flex gap-3 border-l border-[var(--border)] pl-4 pb-3 last:pb-0"><div className="-ml-[21px] mt-1 h-2.5 w-2.5 rounded-full border-2 border-[var(--primary)] bg-[var(--surface)]"/><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><span className="text-sm font-medium">{event.title}</span><Badge variant={event.type === "assessment" ? "info" : "neutral"}>{event.type.replaceAll("_", " ")}</Badge>{event.verification_status && <Badge variant={event.verification_status === "confirmed" ? "success" : "warning"}>{event.verification_status}</Badge>}</div>{event.description && <p className="mt-1 text-sm text-[var(--foreground-muted)]">{event.description}</p>}<p className="type-small mt-1 text-[var(--foreground-subtle)]">{formatDate(event.occurred_at)}{event.source ? ` · ${event.source}` : ""}{event.status ? ` · ${event.status}` : ""}</p></div></div>)}
  </CardContent></Card>;
}
