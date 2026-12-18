"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  Activity, AlertTriangle, ArrowRight, CheckCircle2, Clock3, Play,
  RefreshCw, Search, ShieldCheck, Stethoscope, Users,
} from "lucide-react";
import { api } from "@/lib/api";
import { pharmacyApi } from "@/lib/pharmacy-api";
import { useAuth } from "@/lib/auth-context";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { EmptyState } from "@/components/empty-state";
import { SeverityBadge } from "@/components/severity-badge";
import { useToast } from "@/components/feedback/toast-provider";
import { Badge, Button, ClinicalLoader, Skeleton } from "@/components/ui";
import type { Severity } from "@/lib/schemas";

type QueueFilter = "all" | "high" | "moderate" | "unassigned";

const FILTERS: { value: QueueFilter; label: string }[] = [
  { value: "all", label: "All active" },
  { value: "high", label: "High severity" },
  { value: "moderate", label: "Moderate" },
  { value: "unassigned", label: "Unassigned" },
];

export default function ClinicalWorkspacePage() {
  const { activeOrganization, hasPermission, loading: authLoading } = useAuth();
  const router = useRouter();
  const qc = useQueryClient();
  const { toast } = useToast();
  const [patientSearch, setPatientSearch] = useState("");
  const [queueFilter, setQueueFilter] = useState<QueueFilter>("all");

  const canReadPatients = hasPermission("patient.read");
  const canReadAlerts = hasPermission("alert.read");
  const canRunAssessment = hasPermission("assessment.run");
  const canOpenWorkspace = canReadPatients || canReadAlerts || canRunAssessment;

  const patientsQ = useQuery({
    queryKey: ["clinical-patients", activeOrganization?.id ?? "none"],
    queryFn: () => api.listPatients(),
    enabled: Boolean(activeOrganization) && canReadPatients,
    staleTime: 15_000,
    refetchInterval: 60_000,
  });
  const workqueueQ = useQuery({
    queryKey: ["clinical-workqueue", activeOrganization?.id ?? "none"],
    queryFn: () => api.getWorkqueue({ status: "active", limit: 50 }),
    enabled: Boolean(activeOrganization) && canReadAlerts,
    staleTime: 10_000,
    refetchInterval: 30_000,
  });
  const activeEscalationsQ = useQuery({
    queryKey: ["clinical-escalations-active", activeOrganization?.id ?? "none"],
    queryFn: () => pharmacyApi.getEscalations("active", 20),
    enabled: Boolean(activeOrganization) && canReadAlerts,
    staleTime: 15_000,
    refetchInterval: 30_000,
  });
  const completedEscalationsQ = useQuery({
    queryKey: ["clinical-escalations-completed", activeOrganization?.id ?? "none"],
    queryFn: () => pharmacyApi.getEscalations("completed", 20),
    enabled: Boolean(activeOrganization) && canReadAlerts,
    staleTime: 15_000,
    refetchInterval: 30_000,
  });
  const runCheck = useMutation({
    mutationFn: (patientId: string) => api.runAssessment(patientId),
    onSuccess: (assessment) => {
      void qc.invalidateQueries({ queryKey: ["clinical-workqueue", activeOrganization?.id ?? "none"] });
      void qc.invalidateQueries({ queryKey: ["dashboard", "summary", activeOrganization?.id ?? "none"] });
      toast({
        tone: "success",
        title: "Safety assessment complete",
        description: `${assessment.summary.total_alerts} finding(s) generated. Review the result before making a clinical decision.`,
      });
      router.push(`/assessments/${assessment.id}`);
    },
    onError: (err) => toast({
      tone: "error",
      title: "Assessment failed",
      description: (err as Error).message || "The assessment could not be completed.",
    }),
  });

  const patients = useMemo(() => patientsQ.data ?? [], [patientsQ.data]);
  const alerts = useMemo(() => workqueueQ.data?.items ?? [], [workqueueQ.data?.items]);
  const filteredPatients = useMemo(() => {
    const q = patientSearch.trim().toLowerCase();
    if (!q) return patients;
    return patients.filter((patient) =>
      (patient.display_name ?? patient.preferred_name ?? "").toLowerCase().includes(q)
      || patient.id.toLowerCase().includes(q)
      || patient.diagnoses.some((diagnosis) => diagnosis.toLowerCase().includes(q))
    );
  }, [patients, patientSearch]);
  const filteredAlerts = useMemo(() => alerts.filter((alert) => {
    if (queueFilter === "high") return alert.severity === "high";
    if (queueFilter === "moderate") return alert.severity === "moderate";
    if (queueFilter === "unassigned") return !alert.assigned_to_user_id;
    return true;
  }), [alerts, queueFilter]);

  const totalMatchingAlerts = workqueueQ.data?.total_matching ?? 0;
  const isQueueTruncated = totalMatchingAlerts > alerts.length;
  const loadedScopeLabel = isQueueTruncated
    ? `In loaded ${alerts.length} of ${totalMatchingAlerts}`
    : "In active queue";
  const highCount = alerts.filter((alert) => alert.severity === "high").length;
  const moderateCount = alerts.filter((alert) => alert.severity === "moderate").length;
  const unassignedCount = alerts.filter((alert) => !alert.assigned_to_user_id).length;

  const activeEscalations = activeEscalationsQ.data ?? [];
  const completedEscalations = completedEscalationsQ.data ?? [];
  const openEscCount = activeEscalations.filter((e) => e.status === "open").length;
  const ackEscCount = activeEscalations.filter((e) => e.status === "acknowledged").length;
  const respondedEscCount = completedEscalations.filter((e) => e.status === "responded").length;
  const closedEscCount = completedEscalations.filter((e) => e.status === "closed").length;

  if (authLoading) {
    return <div className="mx-auto max-w-7xl space-y-5 p-4 sm:p-6">
      <ClinicalLoader label="Loading Clinician Workspace…" sublabel="Fetching authorized patients, safety findings, and escalations" />
      <div className="grid gap-3 sm:grid-cols-3">{[1, 2, 3].map((item) => <Skeleton key={item} className="h-24 rounded-xl" />)}</div>
      <Skeleton className="h-80 w-full rounded-xl" />
    </div>;
  }

  if (!canOpenWorkspace) {
    return <EmptyState
      title="Clinical workspace access required"
      hint="Your current organization role does not include patient, alert, or assessment access. Contact an organization administrator if you believe this is incorrect."
    />;
  }

  return (
    <main className="mx-auto max-w-7xl space-y-6 p-4 sm:p-6">
      <section className="overflow-hidden rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)]/90 p-5 shadow-[var(--shadow-sm)] sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-[var(--primary)]">
              <Stethoscope className="h-4 w-4" /> Clinician workspace
            </div>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">Clinical decision support</h1>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-[var(--foreground-muted)]">
              Review authorized patient records, prioritize active safety findings, and run deterministic medication safety assessments when your role permits.
            </p>
            {activeOrganization && <p className="mt-2 text-xs text-[var(--foreground-subtle)]">Organization · {activeOrganization.name}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            {canReadPatients && <Button asChild size="sm" variant="secondary"><Link href="/patients"><Users className="h-3.5 w-3.5" /> Patient registry</Link></Button>}
            <Button asChild size="sm" variant="secondary"><Link href="/safety"><ShieldCheck className="h-3.5 w-3.5" /> Safety &amp; evidence</Link></Button>
            <Button size="sm" variant="ghost" onClick={() => {
              if (canReadPatients) void patientsQ.refetch();
              if (canReadAlerts) {
                void workqueueQ.refetch();
                void activeEscalationsQ.refetch();
                void completedEscalationsQ.refetch();
              }
            }} disabled={patientsQ.isFetching || workqueueQ.isFetching || activeEscalationsQ.isFetching || completedEscalationsQ.isFetching}>
              <RefreshCw className={`h-3.5 w-3.5 ${(patientsQ.isFetching || workqueueQ.isFetching || activeEscalationsQ.isFetching || completedEscalationsQ.isFetching) ? "animate-spin" : ""}`} /> Refresh
            </Button>
          </div>
        </div>
      </section>

      <div className="flex items-start gap-2.5 rounded-xl border border-[var(--border)] bg-[var(--surface-raised)] p-3.5 text-xs leading-5 text-[var(--foreground-muted)]">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[var(--primary)]" />
        <span><strong className="text-[var(--foreground)]">Decision support only · clinician decides.</strong> No issue found in the available data does not prove a medication list is safe. Histories may be incomplete, self-reported, or awaiting verification.</span>
      </div>

      {canReadAlerts && (
        <section aria-label="Active safety queue metrics" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Metric icon={<Activity className="h-4 w-4" />} label="Active findings" value={workqueueQ.error ? "—" : (workqueueQ.data?.total_matching ?? (workqueueQ.isLoading ? "…" : "—"))} detail="Server-side total in queue" />
          <Metric icon={<AlertTriangle className="h-4 w-4" />} label="High severity (loaded)" value={workqueueQ.error ? "—" : (workqueueQ.isLoading ? "…" : highCount)} detail={loadedScopeLabel} />
          <Metric icon={<Clock3 className="h-4 w-4" />} label="Moderate severity (loaded)" value={workqueueQ.error ? "—" : (workqueueQ.isLoading ? "…" : moderateCount)} detail={loadedScopeLabel} />
          <Metric icon={<Users className="h-4 w-4" />} label="Unassigned (loaded)" value={workqueueQ.error ? "—" : (workqueueQ.isLoading ? "…" : unassignedCount)} detail={loadedScopeLabel} />
        </section>
      )}

      <div className="grid gap-5 xl:grid-cols-[1.05fr_1.35fr]">
        {canReadPatients && (
          <section className="min-w-0 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold">Authorized patients</h2>
                <p className="mt-1 text-xs text-[var(--foreground-muted)]">{patientsQ.data?.length ?? 0} active patient record(s)</p>
              </div>
              <Badge variant="neutral">Organization-scoped</Badge>
            </div>
            <label className="mt-4 flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3">
              <Search className="h-4 w-4 text-[var(--foreground-subtle)]" />
              <input value={patientSearch} onChange={(event) => setPatientSearch(event.target.value)} placeholder="Search name, patient ID, diagnosis…" className="h-10 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-[var(--foreground-subtle)]" aria-label="Search authorized patients" />
              {patientSearch && <button type="button" onClick={() => setPatientSearch("")} className="text-xs text-[var(--foreground-muted)] hover:text-[var(--foreground)]">Clear</button>}
            </label>
            {patientsQ.isLoading ? (
              <div className="mt-4 space-y-2">{[1, 2, 3].map((n) => <Skeleton key={n} className="h-16 w-full rounded-lg" />)}</div>
            ) : patientsQ.error ? (
              <div className="mt-4"><ErrorPanel error={patientsQ.error} onRetry={() => void patientsQ.refetch()} /></div>
            ) : filteredPatients.length === 0 ? (
              <div className="mt-4"><EmptyState title={patientSearch ? "No matching patients" : "No authorized patients"} hint={patientSearch ? "Try another name, identifier, or diagnosis." : "Patients appear here only when your account has authorized access."} /></div>
            ) : (
              <div className="mt-3 max-h-[34rem] space-y-2 overflow-y-auto pr-1">
                {filteredPatients.map((patient) => (
                  <article key={patient.id} className="rounded-lg border border-[var(--border)] p-3 transition-colors hover:border-[var(--primary)]/40">
                    <div className="flex items-start justify-between gap-3">
                      <Link href={`/patients/${patient.id}`} className="min-w-0 flex-1">
                        <div className="truncate text-sm font-semibold hover:text-[var(--primary)]">{patient.display_name ?? patient.preferred_name ?? "Unnamed patient"}</div>
                        <div className="mt-1 text-xs text-[var(--foreground-muted)]">Age {patient.age ?? "Not recorded"} · eGFR {patient.egfr ?? "Not recorded"} · {patient.medications.length} medication(s)</div>
                        <div className="mt-1 text-[11px] text-[var(--foreground-subtle)]">ID · {patient.id}</div>
                      </Link>
                      <div className="flex shrink-0 flex-col items-end gap-2">
                        {patient.clinical_summary?.allergy_status && <Badge variant={patient.clinical_summary.allergy_status === "known" ? "warning" : "neutral"}>Allergies: {patient.clinical_summary.allergy_status}</Badge>}
                        {canRunAssessment && <Button type="button" size="sm" variant="secondary" disabled={runCheck.isPending} onClick={() => runCheck.mutate(patient.id)}><Play className="h-3 w-3" /> Assess</Button>}
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
            {runCheck.isPending && <p role="status" className="mt-3 text-xs text-[var(--foreground-muted)]">Running the safety assessment…</p>}
          </section>
        )}

        {canReadAlerts && (
          <section className="min-w-0 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold">Safety findings requiring review</h2>
                <p className="mt-1 text-xs text-[var(--foreground-muted)]">Live queue · refreshes periodically</p>
              </div>
              <Button asChild size="sm" variant="ghost"><Link href="/workqueue">Full review queue <ArrowRight className="h-3.5 w-3.5" /></Link></Button>
            </div>
            <div className="mt-4 flex flex-wrap gap-1.5" role="group" aria-label="Filter safety findings">
              {FILTERS.map((filter) => <button key={filter.value} type="button" onClick={() => setQueueFilter(filter.value)} aria-pressed={queueFilter === filter.value} className={`rounded-full border px-3 py-1.5 text-xs transition-colors ${queueFilter === filter.value ? "border-[var(--primary)] bg-[var(--primary)]/10 text-[var(--primary)]" : "border-[var(--border)] text-[var(--foreground-muted)] hover:bg-[var(--surface-raised)]"}`}>{filter.label}</button>)}
            </div>
            {workqueueQ.isLoading ? (
              <div className="mt-4 space-y-2">{[1, 2, 3].map((n) => <Skeleton key={n} className="h-20 w-full rounded-lg" />)}</div>
            ) : workqueueQ.error ? (
              <div className="mt-4"><ErrorPanel error={workqueueQ.error} onRetry={() => void workqueueQ.refetch()} /></div>
            ) : filteredAlerts.length === 0 ? (
              <div className="mt-4"><EmptyState title="No findings in this view" hint={alerts.length === 0 ? "No active findings were returned for the patients you can access. This is not a declaration that their medication lists are safe." : "Try another queue filter to see other active findings."} /></div>
            ) : (
              <div className="mt-3 space-y-2">
                {filteredAlerts.map((alert) => (
                  <Link key={alert.id} href={`/alerts/${alert.id}`} className="block rounded-lg border border-[var(--border)] p-3 transition-colors hover:border-[var(--primary)]/50 hover:bg-[var(--surface-raised)]">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="line-clamp-2 text-sm font-semibold">{alert.title}</div>
                        <div className="mt-1 text-xs text-[var(--foreground-muted)]">{alert.patient_display_name} · {alert.issue_type.replaceAll("_", " ")}</div>
                      </div>
                      <SeverityBadge severity={alert.severity as Severity} />
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-[var(--foreground-subtle)]">
                      <span>Status · {alert.review_status.replaceAll("_", " ")}</span>
                      <span>·</span><span>{alert.assigned_to_name || (alert.assigned_to_user_id ? "Assigned" : "Unassigned")}</span>
                      {alert.uncertainty && <Badge variant="warning">Uncertainty present</Badge>}
                    </div>
                  </Link>
                ))}
              </div>
            )}
            <div className="mt-3 flex items-center justify-between border-t border-[var(--border)] pt-3 text-xs text-[var(--foreground-subtle)]">
              <span>Showing {filteredAlerts.length} of {workqueueQ.data?.total_matching ?? 0} returned findings</span>
              <span>Updated {workqueueQ.dataUpdatedAt ? new Date(workqueueQ.dataUpdatedAt).toLocaleTimeString() : "—"}</span>
            </div>
          </section>
        )}
      </div>

      {canReadAlerts && (
        <div className="grid gap-5 lg:grid-cols-2">
          <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3" aria-label="Active pharmacist escalations">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <AlertTriangle className="h-4 w-4 text-[var(--warning)]" />
                  Active Escalations Requiring Clinician Review ({activeEscalationsQ.error || activeEscalationsQ.isLoading ? "—" : activeEscalations.length})
                </div>
                {!activeEscalationsQ.isLoading && !activeEscalationsQ.error && (
                  <p className="mt-0.5 text-[11px] text-[var(--foreground-muted)]">
                    Open: {openEscCount} · Acknowledged: {ackEscCount}
                  </p>
                )}
              </div>
              <Link href="/workqueue" className="text-xs font-medium text-[var(--link)] hover:underline">
                Open review queue →
              </Link>
            </div>
            {activeEscalationsQ.error ? (
              <ErrorPanel error={activeEscalationsQ.error} onRetry={() => activeEscalationsQ.refetch()} />
            ) : activeEscalationsQ.isLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-14 w-full" />
                <Skeleton className="h-14 w-full" />
              </div>
            ) : activeEscalations.length === 0 ? (
              <p className="text-sm text-[var(--foreground-muted)]">No open or acknowledged escalations requiring review.</p>
            ) : (
              <div className="space-y-2">
                {activeEscalations.map((esc) => (
                  <Link
                    key={esc.id}
                    href={`/alerts/${esc.alert_id}`}
                    className="flex items-center justify-between gap-3 rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
                  >
                    <div className="min-w-0">
                      <div className="truncate font-medium">
                        {esc.patient_display_name || "Patient"} · {esc.alert_title || "Safety Alert"}
                      </div>
                      <div className="truncate text-xs text-[var(--foreground-muted)]">
                        {esc.reason} · Escalated by {esc.escalated_by_name}
                        {esc.assigned_clinician_name ? ` → ${esc.assigned_clinician_name}` : " (Unassigned)"}
                      </div>
                    </div>
                    <Badge variant="info">{esc.status}</Badge>
                  </Link>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3" aria-label="Completed escalation history">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <CheckCircle2 className="h-4 w-4 text-[var(--primary)]" />
                  Completed Escalation History ({completedEscalationsQ.error || completedEscalationsQ.isLoading ? "—" : completedEscalations.length})
                </div>
                {!completedEscalationsQ.isLoading && !completedEscalationsQ.error && (
                  <p className="mt-0.5 text-[11px] text-[var(--foreground-muted)]">
                    Responded: {respondedEscCount} · Closed: {closedEscCount}
                  </p>
                )}
              </div>
            </div>
            {completedEscalationsQ.error ? (
              <ErrorPanel error={completedEscalationsQ.error} onRetry={() => completedEscalationsQ.refetch()} />
            ) : completedEscalationsQ.isLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-14 w-full" />
              </div>
            ) : completedEscalations.length === 0 ? (
              <p className="text-sm text-[var(--foreground-muted)]">No completed escalations yet.</p>
            ) : (
              <div className="space-y-2">
                {completedEscalations.map((esc) => (
                  <Link
                    key={esc.id}
                    href={`/alerts/${esc.alert_id}`}
                    className="flex items-center justify-between gap-3 rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
                  >
                    <div className="min-w-0">
                      <div className="truncate font-medium">
                        {esc.patient_display_name || "Patient"} · {esc.alert_title || "Safety Alert"}
                      </div>
                      <div className="truncate text-xs text-[var(--foreground-muted)]">
                        {esc.clinician_response || esc.reason}
                        {esc.responded_by_name ? ` · ${esc.responded_by_name}` : ""}
                      </div>
                    </div>
                    <Badge variant="success">{esc.status}</Badge>
                  </Link>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {!canReadPatients && !canReadAlerts && canRunAssessment && (
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <div className="flex items-center gap-2 font-semibold"><CheckCircle2 className="h-4 w-4 text-[var(--primary)]" /> Assessment permission available</div>
          <p className="mt-2 text-sm text-[var(--foreground-muted)]">Your role can run assessments, but does not currently have patient registry or alert queue read access. Ask an administrator to grant the minimum additional permissions needed for this workspace.</p>
        </section>
      )}
    </main>
  );
}

function Metric({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: string | number; detail: string }) {
  return <article className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
    <div className="flex items-center justify-between gap-2 text-xs text-[var(--foreground-muted)]"><span>{label}</span><span className="text-[var(--primary)]">{icon}</span></div>
    <div className="mt-2 text-2xl font-semibold tabular-nums">{value}</div>
    <div className="mt-1 text-[11px] text-[var(--foreground-subtle)]">{detail}</div>
  </article>;
}
