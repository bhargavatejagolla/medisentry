"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  CheckSquare,
  Clock,
  FileSearch,
  History,
  Pill,
  RefreshCw,
  Search,
  ShieldAlert,
  Users,
} from "lucide-react";
import { api } from "@/lib/api";
import { pharmacyApi } from "@/lib/pharmacy-api";
import { useAuth } from "@/lib/auth-context";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { Badge, Button, ClinicalLoader, Input, Skeleton } from "@/components/ui";

const STATUS_TABS = [
  { key: "active", label: "Active Queue" },
  { key: "needs_review", label: "Needs Review" },
  { key: "processing", label: "Processing" },
  { key: "failed", label: "Failed" },
  { key: "verified", label: "Verified" },
  { key: "applied", label: "Applied" },
  { key: "", label: "All Jobs" },
] as const;

const PAGE_SIZE = 15;

function prettyDate(value?: string | null) {
  if (!value) return "—";
  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function statusBadgeVariant(status: string): "success" | "neutral" | "info" | "danger" {
  if (status === "applied" || status === "verified") return "success";
  if (status === "failed" || status === "rejected") return "danger";
  if (status === "needs_review") return "info";
  return "neutral";
}

export default function PharmacyWorkspacePage() {
  const { loading: authLoading, activeOrganization, activePermissions } = useAuth();
  const [statusFilter, setStatusFilter] = useState<string>("active");
  const [searchInput, setSearchInput] = useState("");
  const [offset, setOffset] = useState(0);

  const has = (perm: string) => activePermissions.includes(perm);
  const canViewRxQueue =
    Boolean(activeOrganization) &&
    (has("prescription.review") || has("prescription.verify") || has("prescription.reconcile"));
  const canViewIdentities =
    Boolean(activeOrganization) && (has("prescription.review") || has("prescription.reconcile"));
  const canViewReviewHistory = Boolean(activeOrganization) && has("prescription.review");
  const canViewAlerts = Boolean(activeOrganization) && (has("alert.read") || has("alert.review"));
  const canViewPatients = Boolean(activeOrganization) && has("patient.read");
  const canAccessPharmacy = canViewRxQueue || (Boolean(activeOrganization) && has("alert.review"));
  const canViewAudit = has("audit.read");
  const orgKey = activeOrganization?.id ?? "none";

  const summaryQ = useQuery({
    queryKey: ["pharmacy-summary", orgKey],
    queryFn: () => pharmacyApi.getSummary(),
    enabled: canAccessPharmacy,
  });

  const queueQ = useQuery({
    queryKey: ["pharmacy-prescription-queue", orgKey, statusFilter, searchInput, offset],
    queryFn: () =>
      pharmacyApi.getPrescriptionQueue({
        status: statusFilter || undefined,
        q: searchInput.trim() || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    enabled: canViewRxQueue,
  });

  const unresolvedQ = useQuery({
    queryKey: ["pharmacy-unresolved-identities", orgKey],
    queryFn: () => pharmacyApi.getUnresolvedIdentities(12),
    enabled: canViewIdentities,
  });

  const workqueueQ = useQuery({
    queryKey: ["pharmacy-workqueue", orgKey],
    queryFn: () => api.getWorkqueue({ status: "active", limit: 12 }),
    enabled: canViewAlerts,
  });

  const patientsQ = useQuery({
    queryKey: ["pharmacy-patients", orgKey],
    queryFn: () => api.listPatients(),
    enabled: canViewPatients,
  });

  const escalationsQ = useQuery({
    queryKey: ["pharmacy-escalations", orgKey],
    queryFn: () => pharmacyApi.getEscalations(undefined, 10),
    enabled: canViewAlerts,
  });

  if (authLoading) {
    return (
      <main className="mx-auto max-w-7xl space-y-4 p-6">
        <ClinicalLoader label="Loading Pharmacist Command Center…" sublabel="Synchronizing prescription OCR queue, identity resolver, and alerts" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-64 w-full" />
      </main>
    );
  }

  if (!canAccessPharmacy) {
    return (
      <main className="mx-auto max-w-2xl p-6">
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-4">
          <div className="flex items-center gap-2 text-[var(--severity-high-fg)]">
            <ShieldAlert className="h-5 w-5" />
            <h1 className="text-base font-semibold">Pharmacist Workspace Access Denied</h1>
          </div>
          <p className="text-sm text-[var(--foreground-muted)]">
            You need an active organization role with prescription review, verification, reconciliation, or alert review permissions to access the Pharmacist Command Center.
          </p>
          <Button asChild size="sm">
            <Link href="/portal">Go to Patient Portal</Link>
          </Button>
        </div>
      </main>
    );
  }

  const refreshAll = () => {
    void summaryQ.refetch();
    if (canViewRxQueue) void queueQ.refetch();
    if (canViewIdentities) void unresolvedQ.refetch();
    if (canViewAlerts) {
      void workqueueQ.refetch();
      void escalationsQ.refetch();
    }
    if (canViewPatients) void patientsQ.refetch();
  };

  const counts = summaryQ.data?.counts;
  const worker = summaryQ.data?.worker_status;
  const activity = summaryQ.data?.recent_review_activity;
  const queueItems = queueQ.data?.items ?? [];
  const queueTotal = queueQ.data?.total;
  const alerts = workqueueQ.data?.items ?? [];
  const escalations = escalationsQ.data ?? [];
  const unresolvedItems = unresolvedQ.data?.items ?? [];
  const unresolvedTotal = unresolvedQ.data?.total;
  const patients = patientsQ.data ?? [];

  const formatMetric = (val: number | null | undefined) =>
    summaryQ.error || summaryQ.isLoading || val == null ? "—" : String(val);

  const kpiCards = [
    { label: "Pending Rx Reviews", value: counts?.pending_reviews, icon: FileSearch, visible: canViewRxQueue },
    { label: "Queued / Processing", value: counts?.processing_jobs, icon: Clock, visible: canViewRxQueue },
    { label: "Pending Reconciliations", value: counts?.pending_reconciliations, icon: CheckCircle2, visible: canViewRxQueue },
    { label: "Failed OCR Jobs", value: counts?.failed_jobs, icon: AlertTriangle, visible: canViewRxQueue },
    { label: "Unresolved Med Identities", value: counts?.unresolved_identities, icon: Pill, visible: canViewIdentities },
    { label: "Active Safety Alerts", value: counts?.active_safety_alerts, icon: ShieldAlert, visible: canViewAlerts },
  ].filter((c) => c.visible);

  return (
    <main className="mx-auto max-w-7xl space-y-6 p-6">
      {/* Header & Workspace Navigation */}
      <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--primary)]">
              Pharmacist Command Center · {activeOrganization?.name}
            </div>
            <h1 className="mt-1 text-2xl font-semibold">Medication Identity, Review &amp; Reconciliation</h1>
            <p className="mt-1 text-sm text-[var(--foreground-muted)]">
              Live operational queue for prescription OCR verification, canonical medication identity resolution, and safety escalation.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {worker && (
              <Badge variant={worker.running ? "success" : "neutral"}>
                <Activity className="mr-1 h-3 w-3" />
                OCR Worker: {worker.running ? "Running" : worker.enabled ? "Idle" : "Disabled"}
              </Badge>
            )}
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={refreshAll}
              disabled={summaryQ.isFetching || queueQ.isFetching}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${summaryQ.isFetching || queueQ.isFetching ? "animate-spin" : ""}`} />
              Refresh
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 border-t border-[var(--border)] pt-3">
          {canViewPatients && (
            <Button asChild size="sm">
              <Link href="/medications">
                <Pill className="h-3.5 w-3.5" />
                Catalogue &amp; Identity Resolver
              </Link>
            </Button>
          )}
          {canViewAlerts && (
            <Button asChild size="sm" variant="secondary">
              <Link href="/workqueue">
                <CheckSquare className="h-3.5 w-3.5" />
                Alert Review Queue ({formatMetric(counts?.active_safety_alerts)})
              </Link>
            </Button>
          )}
          {canViewPatients && (
            <Button asChild size="sm" variant="secondary">
              <Link href="/patients">
                <Users className="h-3.5 w-3.5" />
                Authorized Patients ({formatMetric(counts?.authorized_patients_total)})
              </Link>
            </Button>
          )}
          {canViewPatients && (
            <Button asChild size="sm" variant="secondary">
              <Link href="/safety">
                <ShieldAlert className="h-3.5 w-3.5" />
                Safety Intelligence
              </Link>
            </Button>
          )}
          {canViewAudit && (
            <Button asChild size="sm" variant="secondary">
              <Link href="/settings">
                <History className="h-3.5 w-3.5" />
                Audit &amp; Governance
              </Link>
            </Button>
          )}
        </div>
      </section>

      {/* A. Live Operational Overview */}
      {summaryQ.error ? (
        <ErrorPanel error={summaryQ.error} onRetry={() => summaryQ.refetch()} />
      ) : summaryQ.isLoading ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          {Array.from({ length: Math.max(1, kpiCards.length) }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full" />
          ))}
        </div>
      ) : (
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6" aria-label="Operational overview">
          {kpiCards.map((kpi) => {
            const Icon = kpi.icon;
            return (
              <div
                key={kpi.label}
                className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4"
              >
                <div className="flex items-center justify-between text-xs text-[var(--foreground-muted)]">
                  <span>{kpi.label}</span>
                  <Icon className="h-4 w-4 text-[var(--primary)]" />
                </div>
                <div className="mt-2 text-2xl font-semibold tabular-nums">
                  {formatMetric(kpi.value)}
                </div>
              </div>
            );
          })}
        </section>
      )}

      {/* B. Prescription Work Queue */}
      {canViewRxQueue && (
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">
                Prescription Verification Queue ({queueQ.error || queueQ.isLoading ? "—" : queueTotal})
              </h2>
              <p className="text-xs text-[var(--foreground-muted)]">
                Filter by processing state or search by patient, filename, prescriber, or facility.
              </p>
            </div>
            <div className="relative w-full sm:w-72">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[var(--foreground-subtle)]" />
              <Input
                aria-label="Search prescription queue"
                value={searchInput}
                onChange={(e) => {
                  setSearchInput(e.target.value);
                  setOffset(0);
                }}
                placeholder="Search patient, file, prescriber…"
                className="pl-9"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {STATUS_TABS.map((tab) => (
              <button
                key={tab.key || "all"}
                type="button"
                onClick={() => {
                  setStatusFilter(tab.key);
                  setOffset(0);
                }}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  statusFilter === tab.key
                    ? "bg-[var(--primary)] text-[var(--primary-foreground)]"
                    : "bg-[var(--surface-sunken)] text-[var(--foreground-muted)] hover:text-[var(--foreground)]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {queueQ.error ? (
            <ErrorPanel error={queueQ.error} onRetry={() => queueQ.refetch()} />
          ) : queueQ.isLoading ? (
            <div className="space-y-2">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </div>
          ) : queueItems.length === 0 ? (
            <div className="rounded-lg border border-dashed border-[var(--border)] p-8 text-center text-sm text-[var(--foreground-muted)]">
              No prescription jobs match the current filter.
            </div>
          ) : (
            <div className="space-y-2">
              {queueItems.map((job) => (
                <div
                  key={job.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border)] p-3.5 text-sm hover:border-[var(--primary)]/50"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold">{job.patient_display_name}</span>
                      <span className="text-xs text-[var(--foreground-muted)]">· {job.filename}</span>
                      <Badge variant={statusBadgeVariant(job.status)}>{job.status.replaceAll("_", " ")}</Badge>
                      {job.reconciliation_applied && (
                        <Badge variant="success">Reconciled</Badge>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-[var(--foreground-muted)]">
                      <span>Uploaded {prettyDate(job.created_at)}</span>
                      {job.prescriber_name && <span>Prescriber: {job.prescriber_name}</span>}
                      {job.facility_name && <span>Facility: {job.facility_name}</span>}
                      <span>
                        Drafts: {job.draft_count} ({job.pending_draft_count} pending, {job.unresolved_draft_count} unresolved)
                      </span>
                      {job.latest_reviewer_name && <span>Last reviewer: {job.latest_reviewer_name}</span>}
                    </div>
                  </div>
                  <Button asChild size="sm" variant="secondary">
                    <Link href={`/pharmacy/patients/${job.patient_id}/prescriptions/${job.id}/review`}>
                      Open Review
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </Button>
                </div>
              ))}
            </div>
          )}

          {queueTotal != null && queueTotal > PAGE_SIZE && (
            <div className="flex items-center justify-between border-t border-[var(--border)] pt-3 text-xs text-[var(--foreground-muted)]">
              <span>
                Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, queueTotal)} of {queueTotal}
              </span>
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                >
                  Previous
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={offset + PAGE_SIZE >= queueTotal}
                  onClick={() => setOffset(offset + PAGE_SIZE)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </section>
      )}

      {/* C. Safety Review Queue & Unresolved Medication Identities */}
      {(canViewAlerts || canViewIdentities) && (
        <div className="grid gap-6 lg:grid-cols-2">
          {canViewAlerts && (
            <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    <ShieldAlert className="h-4 w-4 text-[var(--primary)]" />
                    Active Safety Alerts ({formatMetric(counts?.active_safety_alerts)})
                  </div>
                  {!workqueueQ.isLoading && !workqueueQ.error && counts?.active_safety_alerts != null && (
                    <p className="text-[11px] text-[var(--foreground-muted)]">
                      Showing {alerts.length} of {counts.active_safety_alerts} active alerts
                    </p>
                  )}
                </div>
                <Link href="/workqueue" className="text-xs font-medium text-[var(--link)] hover:underline">
                  Full queue →
                </Link>
              </div>
              {workqueueQ.error ? (
                <ErrorPanel error={workqueueQ.error} onRetry={() => workqueueQ.refetch()} />
              ) : workqueueQ.isLoading ? (
                <Skeleton className="h-32 w-full" />
              ) : alerts.length === 0 ? (
                <p className="text-sm text-[var(--foreground-muted)]">No active safety alerts in review queue.</p>
              ) : (
                <div className="space-y-2">
                  {alerts.map((a) => (
                    <Link
                      key={a.id}
                      href={`/alerts/${a.id}`}
                      className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
                    >
                      <div className="min-w-0 pr-2">
                        <div className="truncate font-medium">{a.title}</div>
                        <div className="truncate text-xs text-[var(--foreground-muted)]">
                          {a.patient_display_name} · {a.severity} · {a.review_status}
                        </div>
                      </div>
                      <ArrowRight className="h-4 w-4 shrink-0 text-[var(--foreground-muted)]" />
                    </Link>
                  ))}
                </div>
              )}
            </section>
          )}

          {canViewIdentities && (
            <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    <Pill className="h-4 w-4 text-[var(--primary)]" />
                    Actionable Medication Identities ({unresolvedQ.error || unresolvedQ.isLoading ? "—" : unresolvedTotal})
                  </div>
                  {!unresolvedQ.isLoading && !unresolvedQ.error && unresolvedTotal != null && (
                    <p className="text-[11px] text-[var(--foreground-muted)]">
                      Showing {unresolvedItems.length} of {unresolvedTotal} unverified/unresolved entries
                    </p>
                  )}
                </div>
                <Link href="/medications" className="text-xs font-medium text-[var(--link)] hover:underline">
                  Identity resolver →
                </Link>
              </div>
              {unresolvedQ.error ? (
                <ErrorPanel error={unresolvedQ.error} onRetry={() => unresolvedQ.refetch()} />
              ) : unresolvedQ.isLoading ? (
                <Skeleton className="h-32 w-full" />
              ) : unresolvedItems.length === 0 ? (
                <p className="text-sm text-[var(--foreground-muted)]">
                  No unverified or unresolved medication identities pending action.
                </p>
              ) : (
                <div className="space-y-2">
                  {unresolvedItems.map((m) => (
                    <Link
                      key={m.id}
                      href={`/pharmacy/patients/${m.patient_id}`}
                      className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
                    >
                      <div className="min-w-0 pr-2">
                        <div className="truncate font-medium">{m.original_name}</div>
                        <div className="truncate text-xs text-[var(--foreground-muted)]">
                          {m.patient_display_name} · {m.resolution_status}
                          {m.resolution_ambiguity ? " · Ambiguous" : ""} · {m.verification_status}
                        </div>
                      </div>
                      <ArrowRight className="h-4 w-4 shrink-0 text-[var(--foreground-muted)]" />
                    </Link>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      )}

      {/* D. Recent Review Activity & Authorized Patients */}
      {(canViewReviewHistory || canViewPatients) && (
        <div className="grid gap-6 lg:grid-cols-2">
          {canViewReviewHistory && (
            <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <History className="h-4 w-4 text-[var(--primary)]" />
                Recent Prescription Review Activity ({summaryQ.error || summaryQ.isLoading || !activity ? "—" : activity.length})
              </div>
              {summaryQ.error ? (
                <ErrorPanel error={summaryQ.error} onRetry={() => summaryQ.refetch()} />
              ) : summaryQ.isLoading ? (
                <Skeleton className="h-32 w-full" />
              ) : !activity || activity.length === 0 ? (
                <p className="text-sm text-[var(--foreground-muted)]">No prescription review events recorded yet.</p>
              ) : (
                <div className="space-y-2">
                  {activity.slice(0, 8).map((ev) => (
                    <Link
                      key={ev.id}
                      href={`/pharmacy/patients/${ev.patient_id}/prescriptions/${ev.job_id}/review`}
                      className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-xs hover:border-[var(--primary)]/50"
                    >
                      <div className="min-w-0 pr-2">
                        <div className="font-medium text-sm">
                          {ev.patient_display_name} · {ev.event_type.replaceAll("_", " ")}
                          {ev.field_name ? ` (${ev.field_name})` : ""}
                        </div>
                        <div className="text-[var(--foreground-muted)]">
                          {ev.reviewer_name} · {prettyDate(ev.created_at)}
                          {ev.reason ? ` · ${ev.reason}` : ""}
                        </div>
                      </div>
                      <ArrowRight className="h-4 w-4 shrink-0 text-[var(--foreground-muted)]" />
                    </Link>
                  ))}
                </div>
              )}
            </section>
          )}

          {canViewPatients && (
            <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    <Users className="h-4 w-4 text-[var(--primary)]" />
                    Authorized Patients ({formatMetric(counts?.authorized_patients_total)})
                  </div>
                  {!patientsQ.isLoading && !patientsQ.error && counts?.authorized_patients_total != null && (
                    <p className="text-[11px] text-[var(--foreground-muted)]">
                      Showing {Math.min(patients.length, 8)} of {counts.authorized_patients_total} authorized patients
                    </p>
                  )}
                </div>
                <Link href="/patients" className="text-xs font-medium text-[var(--link)] hover:underline">
                  All patients →
                </Link>
              </div>
              {patientsQ.error ? (
                <ErrorPanel error={patientsQ.error} onRetry={() => patientsQ.refetch()} />
              ) : patientsQ.isLoading ? (
                <Skeleton className="h-32 w-full" />
              ) : patients.length === 0 ? (
                <p className="text-sm text-[var(--foreground-muted)]">No authorized patients found.</p>
              ) : (
                <div className="space-y-2">
                  {patients.slice(0, 8).map((p) => (
                    <Link
                      key={p.id}
                      href={`/pharmacy/patients/${p.id}`}
                      className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
                    >
                      <div>
                        <div className="font-medium">{p.display_name}</div>
                        <div className="text-xs text-[var(--foreground-muted)]">
                          Open Pharmacist Patient Context &amp; Reconciliation
                        </div>
                      </div>
                      <ArrowRight className="h-4 w-4 text-[var(--foreground-muted)]" />
                    </Link>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      )}

      {/* E. Clinician Escalations & Handoffs */}
      {canViewAlerts && (
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <AlertTriangle className="h-4 w-4 text-[var(--primary)]" />
              Clinician Escalations &amp; Handoffs ({escalationsQ.error || escalationsQ.isLoading ? "—" : escalations.length})
            </div>
            <Link href="/workqueue" className="text-xs font-medium text-[var(--link)] hover:underline">
              Review queue →
            </Link>
          </div>
          {escalationsQ.error ? (
            <ErrorPanel error={escalationsQ.error} onRetry={() => escalationsQ.refetch()} />
          ) : escalationsQ.isLoading ? (
            <Skeleton className="h-28 w-full" />
          ) : escalations.length === 0 ? (
            <p className="text-sm text-[var(--foreground-muted)]">No clinician escalations recorded yet.</p>
          ) : (
            <div className="grid gap-2 md:grid-cols-2">
              {escalations.map((esc) => (
                <Link
                  key={esc.id}
                  href={`/alerts/${esc.alert_id}`}
                  className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
                >
                  <div className="min-w-0 pr-2">
                    <div className="truncate font-medium">
                      {esc.patient_display_name || "Patient"} · {esc.alert_title || "Safety Alert"}
                    </div>
                    <div className="truncate text-xs text-[var(--foreground-muted)]">
                      Status: {esc.status} · Escalated by {esc.escalated_by_name}
                      {esc.assigned_clinician_name ? ` → ${esc.assigned_clinician_name}` : ""}
                    </div>
                  </div>
                  <Badge variant={esc.status === "closed" || esc.status === "responded" ? "success" : "info"}>
                    {esc.status}
                  </Badge>
                </Link>
              ))}
            </div>
          )}
        </section>
      )}
    </main>
  );
}
