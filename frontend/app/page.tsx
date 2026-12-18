"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  ClipboardCheck,
  FileWarning,
  Pill,
  RefreshCw,
  ShieldAlert,
  Users,
} from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { queryKeys } from "@/lib/query/keys";
import {
  AnimatedCounter,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ClinicalLoader,
  Skeleton,
  StaggerGrid,
  StaggerItem,
} from "@/components/ui";
import { SeverityBadge } from "@/components/severity-badge";
import { SampleLoader } from "@/components/sample-loader";
import { EmptyState } from "@/components/empty-state";
import { ErrorPanel } from "@/components/feedback/error-panel";
import type { Severity } from "@/lib/schemas";

const SEVERITY_ROWS: { key: Severity; label: string; dot: string }[] = [
  { key: "high", label: "High", dot: "bg-[var(--severity-high-dot)]" },
  { key: "moderate", label: "Moderate", dot: "bg-[var(--severity-moderate-dot)]" },
  { key: "low", label: "Low", dot: "bg-[var(--severity-low-dot)]" },
  {
    key: "review_recommended",
    label: "Review recommended",
    dot: "bg-[var(--severity-review-dot)]",
  },
  { key: "info", label: "Info", dot: "bg-[var(--severity-info-dot)]" },
];

export default function DashboardPage() {
  const router = useRouter();
  const { activeOrganization, activeRoles, hasPermission, loading: authLoading } = useAuth();
  const isStaffDashboardAllowed = Boolean(activeOrganization) && hasPermission("dashboard.read");

  useEffect(() => {
    if (authLoading) return;
    if (!activeOrganization || (!isStaffDashboardAllowed && hasPermission("patient.own.read"))) {
      router.replace("/portal");
    }
  }, [authLoading, activeOrganization, isStaffDashboardAllowed, hasPermission, router]);

  const summary = useQuery({
    queryKey: [...queryKeys.dashboard.summary, activeOrganization?.id ?? "none"],
    queryFn: api.getDashboardSummary,
    enabled: isStaffDashboardAllowed,
  });

  if (authLoading || !isStaffDashboardAllowed) {
    return (
      <div className="space-y-6" aria-label="Routing to your authorized workspace">
        <ClinicalLoader
          label="Routing to your authorized workspace…"
          sublabel="Verifying role permissions and organization context"
        />
        <Skeleton className="h-32 w-full rounded-[var(--radius-lg)]" />
      </div>
    );
  }

  if (summary.isLoading) {
    return (
      <div className="space-y-6" aria-label="Loading clinical command centre">
        <ClinicalLoader
          label="Loading Clinical Command Centre…"
          sublabel="Aggregating live patients, medications, and open safety alerts"
        />
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full rounded-[var(--radius-lg)]" />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-2">
          <Skeleton className="h-64 w-full rounded-[var(--radius-lg)]" />
          <Skeleton className="h-64 w-full rounded-[var(--radius-lg)]" />
        </div>
      </div>
    );
  }

  if (summary.error) {
    return (
      <ErrorPanel
        error={summary.error}
        onRetry={() => summary.refetch()}
      />
    );
  }

  const data = summary.data!;
  const { counts, severity_distribution, assessment_activity } = data;

  if (counts.patients === 0) {
    return (
      <div className="space-y-6">
        <div>
          <p className="type-overline text-[var(--primary)]">
            Clinical Command Centre
          </p>
          <h1 className="type-h1 mt-1">Overview</h1>
          <p className="type-small mt-1 text-[var(--foreground-muted)]">
            No patient records in the database yet. Load sample patients to
            exercise the live safety engine.
          </p>
        </div>
        <EmptyState
          title="Database is empty"
          hint="All dashboard metrics, activity charts, and review queues are computed strictly from persisted database records."
        >
          {process.env.NODE_ENV === "development" ? <SampleLoader /> : null}
        </EmptyState>
      </div>
    );
  }

  const maxActivity = Math.max(1, ...assessment_activity.map((d) => d.count));
  const totalOpen = Math.max(1, counts.open_alerts);

  const kpis = [
    { label: "Patients", value: counts.patients, icon: Users, tone: "default" },
    { label: "Medications", value: counts.medications, icon: Pill, tone: "default" },
    {
      label: "Assessments",
      value: counts.assessments,
      icon: ClipboardCheck,
      tone: "default",
    },
    {
      label: "Open Alerts",
      value: counts.open_alerts,
      icon: Activity,
      tone: counts.open_alerts > 0 ? "moderate" : "default",
    },
    {
      label: "High Open",
      value: counts.high_open_alerts,
      icon: ShieldAlert,
      tone: counts.high_open_alerts > 0 ? "high" : "default",
    },
    {
      label: "Unresolved Meds",
      value: counts.unresolved_medications,
      icon: FileWarning,
      tone: counts.unresolved_medications > 0 ? "moderate" : "default",
    },
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="type-overline text-[var(--primary)]">
            Clinical Command Centre
          </p>
          <h1 className="type-h1 mt-1">Safety Overview</h1>
          <p className="type-small mt-1 text-[var(--foreground-muted)]">
            Live database aggregation across persisted patients, medication
            resolutions, and clinician alert reviews.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => summary.refetch()}
            disabled={summary.isFetching}
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${summary.isFetching ? "animate-spin" : ""}`}
            />
            Refresh
          </Button>
          <Button asChild size="sm">
            <Link href="/patients">
              View all patients
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </Button>
        </div>
      </div>

      {/* Role-Oriented Command Strip */}
      <div className="relative overflow-hidden rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)] p-4 shadow-[var(--shadow-sm)]">
        <div
          className="absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-[#22C7C0] via-[#69D9F0] to-[#A99BFF]"
          aria-hidden="true"
        />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-[var(--primary)]">
              <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-[var(--primary)]" aria-hidden="true" />
              <span>{activeOrganization?.name ?? "Active Workspace"}</span>
              {activeRoles.length > 0 && (
                <Badge variant="neutral">{activeRoles.join(" · ")}</Badge>
              )}
            </div>
            <p className="mt-1 text-sm text-[var(--foreground-muted)]">
              Decision support only · clinician decides. Select a priority workflow below based on your authorized role.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {(hasPermission("alert.review") || hasPermission("alert.read")) && (
              <Button asChild size="sm" variant={counts.open_alerts > 0 ? "primary" : "secondary"}>
                <Link href="/workqueue">
                  Review Queue ({counts.open_alerts} open)
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
            )}
            {hasPermission("patient.read") && (
              <Button asChild size="sm" variant="secondary">
                <Link href="/medications">Catalogue &amp; Resolution</Link>
              </Button>
            )}
            {(hasPermission("organization.manage") || hasPermission("audit.read")) && (
              <Button asChild size="sm" variant="secondary">
                <Link href="/intelligence">Intelligence &amp; Governance</Link>
              </Button>
            )}
            {hasPermission("membership.read") && (
              <Button asChild size="sm" variant="secondary">
                <Link href="/settings">Administration</Link>
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* 6 KPI Cards */}
      <StaggerGrid className="grid grid-cols-2 gap-3.5 md:grid-cols-3 lg:grid-cols-6">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          const valColor =
            kpi.tone === "high"
              ? "text-[var(--severity-high-dot)]"
              : kpi.tone === "moderate"
                ? "text-[var(--severity-moderate-dot)]"
                : "text-[var(--foreground)]";
          return (
            <StaggerItem key={kpi.label}>
              <Card className="h-full">
                <CardContent className="p-4">
                  <div className="flex items-center justify-between text-[var(--foreground-subtle)]">
                    <span className="type-overline">{kpi.label}</span>
                    <Icon className="h-3.5 w-3.5" />
                  </div>
                  <div className={`type-data mt-2 text-2xl font-bold ${valColor}`}>
                    <AnimatedCounter value={kpi.value} />
                  </div>
                </CardContent>
              </Card>
            </StaggerItem>
          );
        })}
      </StaggerGrid>

      {/* Charts Row: 7-Day Activity + Open Safety Workload */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>7-Day Assessment Activity</CardTitle>
            <CardDescription>
              Daily persisted safety assessments (zero-activity days shown
              honestly).
            </CardDescription>
          </CardHeader>
          <CardContent>
            {counts.assessments === 0 ? (
              <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-6 text-center text-sm text-[var(--foreground-muted)]">
                No assessments run yet. Open a patient record and click{" "}
                <strong className="text-[var(--foreground)]">Run assessment</strong>.
              </div>
            ) : (
              <div className="flex h-40 items-end gap-2.5 pt-4">
                {assessment_activity.map((pt) => {
                  const pct = Math.round((pt.count / maxActivity) * 100);
                  const shortDate = pt.date.slice(5);
                  return (
                    <div
                      key={pt.date}
                      className="flex flex-1 flex-col items-center gap-1.5"
                    >
                      <span className="type-data text-[11px] font-medium text-[var(--foreground-muted)]">
                        {pt.count}
                      </span>
                      <div className="flex h-24 w-full items-end rounded-[var(--radius-sm)] bg-[var(--surface-sunken)] p-1">
                        <motion.div
                          initial={{ scaleY: 0 }}
                          animate={{ scaleY: 1 }}
                          transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
                          className="w-full origin-bottom rounded-[var(--radius-xs)] bg-[var(--primary)]"
                          style={{
                            height: pt.count === 0 ? "2px" : `${Math.max(12, pct)}%`,
                            opacity: pt.count === 0 ? 0.3 : 1,
                          }}
                        />
                      </div>
                      <span className="type-data text-[10px] text-[var(--foreground-subtle)]">
                        {shortDate}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Open Safety Workload</CardTitle>
            <CardDescription>
              Severity distribution of open/escalated alerts (excludes
              acknowledged and dismissed).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {SEVERITY_ROWS.map((row) => {
              const count = severity_distribution[row.key] ?? 0;
              const widthPct =
                counts.open_alerts === 0 ? 0 : Math.round((count / totalOpen) * 100);
              return (
                <div key={row.key} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="flex items-center gap-2 text-[var(--foreground)]">
                      <span className={`h-2 w-2 rounded-full ${row.dot}`} />
                      {row.label}
                    </span>
                    <span className="type-data font-medium text-[var(--foreground-muted)]">
                      {count}
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-sunken)]">
                    <motion.div
                      initial={{ width: 0 }}
                      animate={{ width: `${widthPct}%` }}
                      transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
                      className={`h-full rounded-full ${row.dot}`}
                    />
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      </div>

      {/* Clinical Follow-up Queues */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Open Alert Review Queue */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Open Alert Queue</CardTitle>
            <CardDescription>
              Highest-priority unreviewed or escalated alerts.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {data.recent_alerts.length === 0 ? (
              <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-4 text-center text-xs text-[var(--foreground-muted)]">
                No open alerts in queue.
              </div>
            ) : (
              data.recent_alerts.map((a) => (
                <Link
                  key={a.id}
                  href={`/assessments/${a.assessment_id}`}
                  className="block rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-raised)] p-3 transition-colors hover:border-[var(--primary)]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <SeverityBadge severity={a.severity} />
                    <span className="type-data text-[10px] text-[var(--foreground-subtle)]">
                      {a.rule_id}
                    </span>
                  </div>
                  <div className="mt-1.5 truncate text-sm font-medium text-[var(--foreground)]">
                    {a.med_names.join(" + ")}
                  </div>
                  <div className="mt-0.5 text-xs text-[var(--foreground-muted)]">
                    Patient {a.patient_id.slice(0, 8)} · {a.review_status}
                  </div>
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        {/* Unresolved / Ambiguous Medications */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Medication Identity Queue</CardTitle>
            <CardDescription>
              Unresolved or ambiguous brand/generic matches.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {data.unresolved_queue.length === 0 ? (
              <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-4 text-center text-xs text-[var(--foreground-muted)]">
                All recorded medications resolved cleanly.
              </div>
            ) : (
              data.unresolved_queue.map((m) => (
                <Link
                  key={m.id}
                  href={`/patients/${m.patient_id}`}
                  className="block rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-raised)] p-3 transition-colors hover:border-[var(--primary)]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium text-[var(--foreground)]">
                      {m.original_name}
                    </span>
                    <Badge variant={m.resolved_med_id ? "warning" : "danger"}>
                      {m.resolved_med_id ? "Ambiguous" : "Unresolved"}
                    </Badge>
                  </div>
                  <div className="mt-1 text-xs text-[var(--foreground-muted)]">
                    Patient {m.patient_id.slice(0, 8)} ·{" "}
                    {m.resolved_med_id
                      ? `Matched ${m.resolved_med_id} (${(m.resolution_confidence ?? 0).toFixed(2)})`
                      : "Requires manual verification"}
                  </div>
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        {/* Recent Patients */}
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Recent Patient Records</CardTitle>
            <CardDescription>
              Click a record to inspect medications or run assessments.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {data.recent_patients.map((p) => (
              <Link
                key={p.id}
                href={`/patients/${p.id}`}
                className="flex items-center justify-between rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-raised)] p-3 transition-colors hover:border-[var(--primary)]"
              >
                <div>
                  <div className="text-sm font-medium text-[var(--foreground)]">
                    Patient {p.id.slice(0, 8)} · {p.age ?? "?"}y
                    {p.pregnant ? " · Pregnant" : ""}
                  </div>
                  <div className="type-data mt-0.5 text-xs text-[var(--foreground-muted)]">
                    eGFR {p.egfr ?? "—"} · {p.medication_count} meds
                  </div>
                </div>
                <ArrowRight className="h-4 w-4 text-[var(--foreground-subtle)]" />
              </Link>
            ))}
          </CardContent>
        </Card>
      </div>

      {/* Phase 6.8–6.9 Operational Review & Continuous Reassessment */}
      {(data.operational_metrics || (data.reassessment_queue && data.reassessment_queue.length > 0)) && (
        <div className="grid gap-6 lg:grid-cols-2">
          {data.operational_metrics && (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <CardTitle>Review Operations</CardTitle>
                    <CardDescription>
                      Live alert resolution rate, turnaround, and queue ownership.
                    </CardDescription>
                  </div>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/workqueue">Open queue</Link>
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-3">
                  <div className="text-[var(--foreground-muted)]">Resolution Rate</div>
                  <div className="mt-1 text-lg font-bold text-[var(--foreground)]">
                    {data.operational_metrics.resolution_rate_pct}%
                  </div>
                </div>
                <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-3">
                  <div className="text-[var(--foreground-muted)]">Avg Turnaround</div>
                  <div className="mt-1 text-lg font-bold text-[var(--foreground)]">
                    {data.operational_metrics.avg_review_hours !== null
                      ? `${data.operational_metrics.avg_review_hours}h`
                      : "—"}
                  </div>
                </div>
                <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-3">
                  <div className="text-[var(--foreground-muted)]">Assigned to Me</div>
                  <div className="mt-1 text-lg font-bold text-[var(--foreground)]">
                    {data.operational_metrics.assigned_to_me}
                  </div>
                </div>
                <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-3">
                  <div className="text-[var(--foreground-muted)]">Unassigned Active</div>
                  <div className="mt-1 text-lg font-bold text-[var(--foreground)]">
                    {data.operational_metrics.unassigned_active}
                  </div>
                </div>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle>Reassessment Needed</CardTitle>
              <CardDescription>
                Patients with clinical or medication changes since their last safety assessment.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {!data.reassessment_queue || data.reassessment_queue.length === 0 ? (
                <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)] p-4 text-center text-xs text-[var(--foreground-muted)]">
                  All assessed patients are up to date with their latest clinical changes.
                </div>
              ) : (
                data.reassessment_queue.map((item) => (
                  <Link
                    key={item.patient_id}
                    href={`/patients/${item.patient_id}`}
                    className="flex items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-raised)] p-3 transition-colors hover:border-[var(--primary)]"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium text-[var(--foreground)]">
                        {item.display_name}
                      </div>
                      <div className="mt-0.5 truncate text-xs text-[var(--foreground-muted)]">
                        {item.reason}
                      </div>
                    </div>
                    <Badge variant="warning">Reassess</Badge>
                  </Link>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </motion.div>
  );
}
