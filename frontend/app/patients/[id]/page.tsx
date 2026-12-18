"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Activity, Archive, ClipboardList, HeartPulse, Pill, RotateCcw, ShieldAlert, UserRound } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import { formatDate } from "@/lib/utils";
import { DetailSkeleton } from "@/components/feedback/page-skeleton";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { PatientDocuments } from "@/components/patient-documents";
import { PatientClinicalHistory } from "@/components/patient-clinical-history";
import { PatientContextManager } from "@/components/patient-context-manager";
import { PatientMedicationManager } from "@/components/patient-medication-manager";
import { PatientConsolidatedView } from "@/components/patient-consolidated-view";
import { PatientMedicationReconciliation } from "@/components/patient-medication-reconciliation";
import { PatientLongitudinalPanel } from "@/components/patient-longitudinal-panel";
import { useToast } from "@/components/feedback/toast-provider";
import { Badge, Button, Card, CardContent, Input, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";

function Metric({ label, value, icon: Icon }: { label: string; value: number | string; icon: typeof Pill }) {
  return <Card><CardContent className="flex items-center gap-3 p-4"><div className="rounded-[var(--radius-md)] bg-[var(--surface-raised)] p-2"><Icon className="h-4 w-4 text-[var(--primary)]" /></div><div><div className="type-data text-xl font-semibold">{value}</div><div className="type-small text-[var(--foreground-muted)]">{label}</div></div></CardContent></Card>;
}

export default function PatientDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { toast } = useToast();
  const id = params?.id;
  const [editingProfile, setEditingProfile] = useState(false);
  const [editName, setEditName] = useState("");
  const [editPreferredName, setEditPreferredName] = useState("");
  const [editDob, setEditDob] = useState("");

  const patient = useQuery({ queryKey: queryKeys.patients.detail(id ?? ""), queryFn: () => api.getPatient(id!), enabled: !!id });
  const history = useQuery({ queryKey: queryKeys.assessments.history(id ?? ""), queryFn: () => api.history(id!), enabled: !!id });

  useEffect(() => {
    if (!patient.data) return;
    const p = patient.data;
    void Promise.resolve().then(() => {
      setEditName(p.display_name ?? "");
      setEditPreferredName(p.preferred_name ?? "");
      setEditDob(p.date_of_birth ?? "");
    });
  }, [patient.data]);

  const run = useMutation({
    mutationFn: () => api.runAssessment(id!),
    onSuccess: (a) => {
      qc.invalidateQueries({ queryKey: queryKeys.assessments.history(id!) });
      qc.invalidateQueries({ queryKey: queryKeys.patients.detail(id!) });
      qc.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      toast({ tone: "success", title: "Safety assessment complete", description: `${a.summary.total_alerts} alert(s) generated.` });
      router.push(`/assessments/${a.id}`);
    },
    onError: (err) => toast({ tone: "error", title: "Assessment failed", description: (err as Error).message }),
  });

  const updateProfile = useMutation({
    mutationFn: () => api.updatePatient(id!, {
      display_name: editName.trim(),
      preferred_name: editPreferredName.trim() || null,
      date_of_birth: editDob || null,
    }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: queryKeys.patients.detail(id!) });
      await qc.invalidateQueries({ queryKey: queryKeys.patients.all });
      setEditingProfile(false);
      toast({ tone: "success", title: "Patient profile updated", description: "The demographic changes have been saved." });
    },
    onError: (err) => toast({ tone: "error", title: "Unable to update patient", description: (err as Error).message }),
  });

  const archive = useMutation({
    mutationFn: () => api.archivePatient(id!, "Archived from patient workspace"),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: queryKeys.patients.all }); await patient.refetch(); toast({ tone: "success", title: "Patient archived", description: "The clinical record is preserved and removed from the active registry." }); },
    onError: (err) => toast({ tone: "error", title: "Unable to archive patient", description: (err as Error).message }),
  });
  const restore = useMutation({
    mutationFn: () => api.restorePatient(id!),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: queryKeys.patients.all }); await patient.refetch(); toast({ tone: "success", title: "Patient restored", description: "The record is active in the patient registry again." }); },
    onError: (err) => toast({ tone: "error", title: "Unable to restore patient", description: (err as Error).message }),
  });

  if (patient.isLoading) return <DetailSkeleton />;
  if (patient.error) return <ErrorPanel error={patient.error} onRetry={() => patient.refetch()} backHref="/patients" backLabel="Back to patients" />;
  const p = patient.data!;
  const summary = p.clinical_summary;
  const context = p.clinical_context;
  const displayName = p.preferred_name || p.display_name || `Patient ${p.id.slice(0, 8)}`;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <Link href="/patients" className="text-xs text-[var(--foreground-muted)] hover:text-[var(--foreground)]">← Back to patient registry</Link>
          <div className="flex flex-wrap items-center gap-2"><h1 className="type-h1">{displayName}</h1><Badge variant={p.status === "archived" ? "neutral" : "success"}>{p.status ?? "active"}</Badge></div>
          {p.preferred_name && p.display_name && <p className="text-sm text-[var(--foreground-muted)]">Registered name: {p.display_name}</p>}
          <p className="type-small text-[var(--foreground-muted)]">{p.date_of_birth ? `Date of birth ${formatDate(p.date_of_birth)}` : `${p.age ?? "Age not recorded"}${p.age !== null ? " years" : ""}`} · Record {p.id.slice(0, 8)} · eGFR {p.egfr ?? "not recorded"}</p>
          {p.identifiers?.map((identifier) => <span key={identifier.id} className="mr-2 type-data text-xs text-[var(--foreground-muted)]">{identifier.type}: {identifier.value}</span>)}
        </div>
        <div className="flex flex-wrap gap-2">
          {p.status !== "archived" && <Button variant="secondary" onClick={() => setEditingProfile((value) => !value)}>{editingProfile ? "Close editor" : "Edit profile"}</Button>}
          {p.status === "archived" ? <Button variant="secondary" onClick={() => restore.mutate()} disabled={restore.isPending}><RotateCcw className="h-4 w-4" />{restore.isPending ? "Restoring…" : "Restore record"}</Button> : <>
            <Button variant="secondary" onClick={() => run.mutate()} disabled={run.isPending || !p.medications.some((m) => m.status === "active")}>{run.isPending ? "Running assessment…" : "Run safety assessment"}</Button>
            <Button variant="ghost" onClick={() => { if (window.confirm("Archive this patient record? The record and clinical history will be preserved.")) archive.mutate(); }} disabled={archive.isPending}><Archive className="h-4 w-4" />{archive.isPending ? "Archiving…" : "Archive"}</Button>
          </>}
        </div>
      </div>

      <nav aria-label="Patient workspace sections" className="sticky top-2 z-10 flex gap-2 overflow-x-auto rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)]/95 p-2 backdrop-blur">
        {[ ["overview", "Overview"], ["clinical-context", "Clinical context"], ["medications", "Medications"], ["reconciliation", "Reconciliation"], ["clinical-timeline", "Timeline"], ["clinical-documents", "Documents"], ["assessment-history", "Assessments"] ].map(([target, label]) => <a key={target} href={`#${target}`} className="shrink-0 rounded-md px-3 py-2 text-xs font-medium text-[var(--foreground-muted)] hover:bg-[var(--surface-raised)] hover:text-[var(--foreground)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--primary)]">{label}</a>)}
      </nav>

      {editingProfile && p.status !== "archived" && <Card><CardContent className="space-y-4 p-5">
        <div><h2 className="type-h2">Edit patient demographics</h2><p className="type-small mt-1 text-[var(--foreground-muted)]">Update identity details. Existing clinical history and identifiers are preserved.</p></div>
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={(event) => { event.preventDefault(); updateProfile.mutate(); }}>
          <label className="space-y-1 text-sm">Registered name <Input required maxLength={255} value={editName} onChange={(event) => setEditName(event.target.value)} /></label>
          <label className="space-y-1 text-sm">Preferred name <Input maxLength={255} value={editPreferredName} onChange={(event) => setEditPreferredName(event.target.value)} /></label>
          <label className="space-y-1 text-sm">Date of birth <Input type="date" max={new Date().toISOString().slice(0, 10)} value={editDob} onChange={(event) => setEditDob(event.target.value)} /></label>
          <div className="flex items-end justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setEditingProfile(false)}>Cancel</Button><Button type="submit" disabled={updateProfile.isPending || !editName.trim()}>{updateProfile.isPending ? "Saving…" : "Save profile"}</Button></div>
        </form>
      </CardContent></Card>}

      {run.error && <div className="rounded-[var(--radius-md)] border border-[var(--severity-high-border)] bg-[var(--severity-high-bg)] p-3 text-sm text-[var(--severity-high-fg)]">{(run.error as Error).message}</div>}
      {p.status === "archived" && <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-raised)] p-3 text-sm text-[var(--foreground-muted)]">This patient record is archived. Clinical history remains available for authorized review; restore it before making changes.</div>}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Active medications" value={summary?.active_medications ?? p.medications.filter((m) => m.status === "active").length} icon={Pill} />
        <Metric label="Active diagnoses" value={summary?.active_diagnoses ?? p.diagnoses.length} icon={ClipboardList} />
        <Metric label="Active allergies" value={summary?.active_allergies ?? "—"} icon={HeartPulse} />
        <Metric label="Open safety alerts" value={summary?.open_alerts ?? "—"} icon={ShieldAlert} />
      </div>

      <div id="overview" className="grid gap-4 xl:grid-cols-[1.3fr_0.7fr]">
        <Card><CardContent className="space-y-4 p-5">
          <div className="flex items-center justify-between"><h2 className="type-h2">Clinical overview</h2><UserRound className="h-5 w-5 text-[var(--foreground-subtle)]" /></div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div><div className="type-small text-[var(--foreground-muted)]">Weight</div><div className="type-data mt-1 text-base">{p.weight_kg != null ? `${p.weight_kg} kg` : "Not recorded"}</div></div>
            <div><div className="type-small text-[var(--foreground-muted)]">Renal function (eGFR)</div><div className="type-data mt-1 text-base">{p.egfr ?? "Not recorded"}</div></div>
            <div><div className="type-small text-[var(--foreground-muted)]">Pregnancy context</div><div className="type-data mt-1 text-base">{p.pregnancy_status?.replaceAll("_", " ") ?? (p.pregnant ? "Pregnant" : "Unknown / not recorded")}</div></div>
          </div>
          <div className="border-t border-[var(--border)] pt-3"><div className="type-small text-[var(--foreground-muted)]">Allergy knowledge state</div><div className="mt-1 text-sm font-medium">{summary?.allergy_status?.replaceAll("_", " ") ?? "Unknown"}</div><p className="type-small mt-1 text-[var(--foreground-muted)]">Unknown allergies must not be interpreted as no known allergies.</p></div>
          <div className="border-t border-[var(--border)] pt-3"><h3 className="type-label mb-2">Diagnoses and conditions</h3>{context?.conditions?.length ? <div className="flex flex-wrap gap-2">{context.conditions.map((condition) => <Badge key={condition.id} variant={condition.status === "active" ? "info" : "neutral"}>{condition.name} · {condition.status}</Badge>)}</div> : <p className="text-sm text-[var(--foreground-muted)]">{p.diagnoses.length ? p.diagnoses.join(", ") : "No structured diagnoses recorded."}</p>}</div>
          <div className="border-t border-[var(--border)] pt-3"><h3 className="type-label mb-2">Allergies</h3>{context?.allergies?.length ? <div className="space-y-2">{context.allergies.map((allergy) => <div key={allergy.id} className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] bg-[var(--surface-raised)] p-3"><div><div className="text-sm font-medium">{allergy.substance}</div><div className="type-small text-[var(--foreground-muted)]">{allergy.reaction || "Reaction not recorded"}</div></div><Badge variant={allergy.severity === "severe" ? "danger" : "warning"}>{allergy.severity}</Badge></div>)}</div> : <p className="text-sm text-[var(--foreground-muted)]">No active allergy records. Knowledge state: {summary?.allergy_status ?? "unknown"}.</p>}</div>
        </CardContent></Card>

        <Card><CardContent className="space-y-3 p-5">
          <div className="flex items-center justify-between"><h2 className="type-h2">Recent clinical activity</h2><Activity className="h-5 w-5 text-[var(--foreground-subtle)]" /></div>
          {p.recent_activity?.length ? <div className="space-y-3">{p.recent_activity.map((item) => <div key={`${item.type}-${item.id}`} className="flex gap-3"><div className="mt-1 h-2 w-2 rounded-full bg-[var(--primary)]" /><div className="min-w-0"><div className="text-sm font-medium">{item.label}</div><div className="type-small text-[var(--foreground-muted)]">{item.occurred_at ? formatDate(item.occurred_at) : "Date unavailable"}</div></div></div>)}</div> : <p className="text-sm text-[var(--foreground-muted)]">No encounters or assessments recorded yet.</p>}
        </CardContent></Card>
      </div>

      <Card><CardContent className="space-y-3 p-5">
        <div className="flex items-center justify-between"><h2 className="type-h2">Medication list</h2><span className="type-small text-[var(--foreground-muted)]">{p.medications.length} recorded</span></div>
        <Table><TableHeader><TableRow><TableHead>Medication as entered</TableHead><TableHead>Resolved identity</TableHead><TableHead>Confidence</TableHead><TableHead>Status</TableHead><TableHead>Source</TableHead></TableRow></TableHeader>
          <TableBody>{p.medications.map((m) => <TableRow key={m.id}><TableCell><div className="font-medium">{m.original_name}</div><div className="type-small text-[var(--foreground-muted)]">{m.strength ?? "Strength not recorded"}</div></TableCell><TableCell>{m.resolved_med_id ?? <span className="text-[var(--severity-high-fg)]">Unresolved</span>}</TableCell><TableCell className="type-data">{m.resolution_confidence !== null ? m.resolution_confidence.toFixed(2) : "—"}{m.resolution_ambiguity && <Badge className="ml-2" variant="warning">Ambiguous</Badge>}</TableCell><TableCell><Badge variant={m.status === "active" ? "success" : "neutral"}>{m.status}</Badge></TableCell><TableCell className="text-[var(--foreground-muted)]">{m.source}</TableCell></TableRow>)}</TableBody>
        </Table>
        {p.medications.length === 0 && <p className="text-sm text-[var(--foreground-muted)]">No medication statements recorded. The list is not confirmed complete.</p>}
      </CardContent></Card>

      {context?.observations?.length ? <Card><CardContent className="space-y-3 p-5"><h2 className="type-h2">Recent clinical observations</h2><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{context.observations.map((observation) => <div key={observation.id} className="rounded-[var(--radius-md)] bg-[var(--surface-raised)] p-3"><div className="type-small text-[var(--foreground-muted)]">{observation.type.replaceAll("_", " ")}</div><div className="type-data mt-1 text-lg font-semibold">{observation.value_numeric ?? observation.value_text ?? "—"} {observation.unit ?? ""}</div><div className="type-small mt-1 text-[var(--foreground-muted)]">{formatDate(observation.observed_at)}</div></div>)}</div></CardContent></Card> : null}

      <PatientMedicationManager patientId={id!} readOnly={p.status === "archived"} />
      <PatientConsolidatedView patientId={id!} />
      <PatientMedicationReconciliation patientId={id!} readOnly={p.status === "archived"} />
      <PatientContextManager patientId={id!} readOnly={p.status === "archived"} />
      <PatientClinicalHistory patientId={id!} readOnly={p.status === "archived"} />
      <PatientLongitudinalPanel patientId={id!} />
      <PatientDocuments patientId={id!} readOnly={p.status === "archived"} />
      <Card id="assessment-history"><CardContent className="space-y-3 p-5"><h2 className="type-h2">Assessment history</h2>{history.isLoading && <p className="type-small text-[var(--foreground-muted)]">Loading history…</p>}{history.error && <ErrorPanel error={history.error} title="Unable to load assessment history" onRetry={() => history.refetch()} />}{history.data?.length === 0 && <p className="text-sm text-[var(--foreground-muted)]">No assessments yet. Run a medication safety assessment when sufficient medication information is available.</p>}{history.data?.map((h) => <Link key={h.id} href={`/assessments/${h.id}`} className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border)] p-3 transition-colors hover:border-[var(--primary)]"><div><div className="text-sm font-medium">Assessment {h.id.slice(0, 8)}</div><div className="type-small text-[var(--foreground-muted)]">{formatDate(h.created_at)}</div></div><div className="type-data text-xs text-[var(--foreground-muted)]">{h.summary.high} high · {h.summary.moderate} moderate · {h.summary.review_recommended + h.summary.low} lower priority</div></Link>)}</CardContent></Card>
    </div>
  );
}
