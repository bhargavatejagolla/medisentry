"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Filter,
  Layers,
  ShieldAlert,
  UserCheck,
  Users,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { WorkqueueAlertItem } from "@/lib/schemas";
import { queryKeys } from "@/lib/query/keys";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ClinicalLoader,
  Skeleton,
} from "@/components/ui";
import { SeverityBadge } from "@/components/severity-badge";
import { EmptyState } from "@/components/empty-state";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { useToast } from "@/components/feedback/toast-provider";

type GroupMode = "none" | "rule" | "patient" | "issue_type";

export default function WorkqueuePage() {
  const qc = useQueryClient();
  const { toast } = useToast();

  const [statusFilter, setStatusFilter] = useState<string>("active");
  const [severityFilter, setSeverityFilter] = useState<string>("");
  const [assignedFilter, setAssignedFilter] = useState<string>("");
  const [groupBy, setGroupBy] = useState<GroupMode>("none");

  const queueQuery = useQuery({
    queryKey: [
      "workqueue",
      statusFilter,
      severityFilter,
      assignedFilter,
      groupBy,
    ],
    queryFn: () =>
      api.getWorkqueue({
        status: statusFilter || undefined,
        severity: severityFilter || undefined,
        assigned_to: assignedFilter || undefined,
        group_by: groupBy,
        limit: 100,
      }),
  });

  const membersQuery = useQuery({
    queryKey: ["alerts", "assignable-members"],
    queryFn: () => api.listAssignableMembers(),
  });

  const quickReview = useMutation({
    mutationFn: (payload: {
      alertId: string;
      action: "acknowledge" | "investigate" | "escalate";
      version: number;
    }) =>
      api.reviewAlert(
        payload.alertId,
        payload.action,
        undefined,
        undefined,
        payload.version
      ),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["workqueue"] });
      qc.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      toast({
        tone: "success",
        title: `Alert ${res.review_status}`,
      });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      toast({
        tone: "error",
        title: "Review failed",
        description: msg,
      });
    },
  });

  const quickAssign = useMutation({
    mutationFn: (payload: {
      alertId: string;
      userId: string | null;
      version: number;
    }) => api.assignAlert(payload.alertId, payload.userId, undefined, payload.version),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["workqueue"] });
      toast({
        tone: "success",
        title: res.assigned_to_name
          ? `Assigned to ${res.assigned_to_name}`
          : "Returned to unassigned queue",
      });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      toast({
        tone: "error",
        title: "Assignment failed",
        description: msg,
      });
    },
  });

  const applyPreset = (preset: "active" | "high" | "mine" | "unassigned") => {
    if (preset === "active") {
      setStatusFilter("active");
      setSeverityFilter("");
      setAssignedFilter("");
    } else if (preset === "high") {
      setStatusFilter("active");
      setSeverityFilter("high");
      setAssignedFilter("");
    } else if (preset === "mine") {
      setStatusFilter("active");
      setSeverityFilter("");
      setAssignedFilter("me");
    } else {
      setStatusFilter("active");
      setSeverityFilter("");
      setAssignedFilter("unassigned");
    }
  };

  if (queueQuery.isLoading) {
    return (
      <div className="space-y-4">
        <ClinicalLoader label="Loading Clinical Review Queue…" sublabel="Synchronizing prioritized safety alerts and clinician assignments" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full rounded-[var(--radius-lg)]" />
          ))}
        </div>
        <Skeleton className="h-64 w-full rounded-[var(--radius-lg)]" />
      </div>
    );
  }

  if (queueQuery.error) {
    return (
      <ErrorPanel
        error={queueQuery.error}
        onRetry={() => queueQuery.refetch()}
      />
    );
  }

  const data = queueQuery.data!;
  const fatigue = data.fatigue_metrics;

  const renderAlertRow = (item: WorkqueueAlertItem) => {
    const isOpenOrInvestigating =
      item.review_status === "open" ||
      item.review_status === "under_investigation";

    return (
      <div
        key={item.id}
        className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-raised)] p-3.5 transition-colors hover:border-[var(--border-strong)] md:flex-row md:items-center md:justify-between"
      >
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={item.severity} />
            <Badge variant="neutral">{item.issue_type}</Badge>
            <Badge
              variant={
                item.review_status === "escalated"
                  ? "danger"
                  : item.review_status === "open" ||
                      item.review_status === "under_investigation"
                    ? "warning"
                    : "success"
              }
            >
              {item.review_status}
            </Badge>
            <span className="text-xs text-[var(--muted)]">
              Rule {item.rule_id} · Score {item.score}
            </span>
          </div>
          <div className="font-semibold text-[var(--foreground)]">
            {item.title}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--muted)]">
            <Link
              href={`/patients/${item.patient_id}`}
              className="font-medium text-[var(--primary)] hover:underline"
            >
              {item.patient_display_name}
            </Link>
            <span>·</span>
            <span>{item.med_names.join(" + ") || "Medications"}</span>
            {item.created_at && (
              <>
                <span>·</span>
                <span>{new Date(item.created_at).toLocaleDateString()}</span>
              </>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label={`Assign alert ${item.title}`}
            value={item.assigned_to_user_id ?? ""}
            disabled={quickAssign.isPending}
            onChange={(e) =>
              quickAssign.mutate({
                alertId: item.id,
                userId: e.target.value || null,
                version: item.version,
              })
            }
            className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1.5 text-xs text-[var(--foreground)]"
          >
            <option value="">Unassigned</option>
            {(membersQuery.data ?? []).map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {m.display_name}
              </option>
            ))}
          </select>

          {isOpenOrInvestigating && (
            <>
              <Button
                size="sm"
                variant="primary"
                disabled={quickReview.isPending}
                onClick={() =>
                  quickReview.mutate({
                    alertId: item.id,
                    action: "acknowledge",
                    version: item.version,
                  })
                }
              >
                Acknowledge
              </Button>
              {item.review_status !== "under_investigation" && (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={quickReview.isPending}
                  onClick={() =>
                    quickReview.mutate({
                      alertId: item.id,
                      action: "investigate",
                      version: item.version,
                    })
                  }
                >
                  Investigate
                </Button>
              )}
            </>
          )}
          <Button size="sm" variant="outline" asChild>
            <Link href={`/alerts/${item.id}`}>Open case</Link>
          </Button>
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="type-overline text-[var(--primary)]">
          Human-in-the-Loop Operations
        </p>
        <h1 className="type-h1 mt-1">Clinical Review Queue</h1>
        <p className="type-small mt-1 text-[var(--foreground-muted)]">
          Prioritized medication safety alerts across your authorized patients
          with reversible grouping and clinician assignment.
        </p>
      </div>

      {/* Alert Fatigue Intelligence */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between text-xs text-[var(--muted)]">
              <span>Active Alerts</span>
              <ShieldAlert className="h-4 w-4 text-[var(--primary)]" />
            </div>
            <div className="mt-2 text-2xl font-bold text-[var(--foreground)]">
              {fatigue.raw_active_alerts}
            </div>
            <div className="mt-1 text-xs text-[var(--muted)]">
              Across {fatigue.patient_rule_cluster_count} patient + rule clusters
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between text-xs text-[var(--muted)]">
              <span>Potential Grouping</span>
              <Layers className="h-4 w-4 text-[var(--primary)]" />
            </div>
            <div className="mt-2 text-2xl font-bold text-[var(--foreground)]">
              {fatigue.potential_consolidation_pct}%
            </div>
            <div className="mt-1 text-xs text-[var(--muted)]">
              {fatigue.repeated_patient_rule_clusters} repeated patient + rule groups · display only
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between text-xs text-[var(--muted)]">
              <span>Assigned to Me</span>
              <UserCheck className="h-4 w-4 text-[var(--primary)]" />
            </div>
            <div className="mt-2 text-2xl font-bold text-[var(--foreground)]">
              {fatigue.assigned_to_me_count}
            </div>
            <div className="mt-1 text-xs text-[var(--muted)]">
              Active alerts in your queue
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between text-xs text-[var(--muted)]">
              <span>Unassigned Active</span>
              <Users className="h-4 w-4 text-[var(--primary)]" />
            </div>
            <div className="mt-2 text-2xl font-bold text-[var(--foreground)]">
              {fatigue.unassigned_active_count}
            </div>
            <div className="mt-1 text-xs text-[var(--muted)]">
              Available for clinician triage
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Presets & Filters */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Filter className="h-4 w-4 text-[var(--primary)]" />
            Queue Filters & Reversible Grouping
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant={
                statusFilter === "active" && !severityFilter && !assignedFilter
                  ? "primary"
                  : "outline"
              }
              onClick={() => applyPreset("active")}
            >
              All Active
            </Button>
            <Button
              size="sm"
              variant={severityFilter === "high" ? "primary" : "outline"}
              onClick={() => applyPreset("high")}
            >
              High Severity
            </Button>
            <Button
              size="sm"
              variant={assignedFilter === "me" ? "primary" : "outline"}
              onClick={() => applyPreset("mine")}
            >
              Assigned to Me
            </Button>
            <Button
              size="sm"
              variant={assignedFilter === "unassigned" ? "primary" : "outline"}
              onClick={() => applyPreset("unassigned")}
            >
              Unassigned
            </Button>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] px-3 py-2 text-xs text-[var(--foreground)]"
            >
              <option value="active">Active (Open / Investigating / Escalated)</option>
              <option value="">All Statuses</option>
              <option value="open">Open</option>
              <option value="under_investigation">Under Investigation</option>
              <option value="escalated">Escalated</option>
              <option value="acknowledged">Acknowledged</option>
              <option value="resolved">Resolved</option>
              <option value="dismissed">Dismissed</option>
            </select>

            <select
              aria-label="Filter by severity"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] px-3 py-2 text-xs text-[var(--foreground)]"
            >
              <option value="">All Severities</option>
              <option value="high">High</option>
              <option value="moderate">Moderate</option>
              <option value="review_recommended">Review Recommended</option>
              <option value="low">Low</option>
              <option value="info">Info</option>
            </select>

            <select
              aria-label="Filter by assignee"
              value={assignedFilter}
              onChange={(e) => setAssignedFilter(e.target.value)}
              className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] px-3 py-2 text-xs text-[var(--foreground)]"
            >
              <option value="">Any Assignee</option>
              <option value="me">Assigned to Me</option>
              <option value="unassigned">Unassigned Only</option>
              {(membersQuery.data ?? []).map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.display_name}
                </option>
              ))}
            </select>

            <select
              aria-label="Group alerts by"
              value={groupBy}
              onChange={(e) => setGroupBy(e.target.value as GroupMode)}
              className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] px-3 py-2 text-xs text-[var(--foreground)]"
            >
              <option value="none">Flat List (No Grouping)</option>
              <option value="rule">Group by Clinical Rule</option>
              <option value="patient">Group by Patient</option>
              <option value="issue_type">Group by Issue Type</option>
            </select>
          </div>
        </CardContent>
      </Card>

      {/* Queue List */}
      {data.items.length === 0 ? (
        <EmptyState
          title="No alerts match the current filters"
          hint="Adjust your status, severity, or assignee filters above, or run a patient safety assessment."
        >
          <Button variant="outline" size="sm" onClick={() => applyPreset("active")}>
            <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
            Reset to All Active
          </Button>
        </EmptyState>
      ) : groupBy !== "none" ? (
        <div className="space-y-4">
          {data.groups.map((grp) => (
            <Card key={grp.group_key}>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <SeverityBadge severity={grp.highest_severity} />
                    <span>{grp.group_label}</span>
                  </CardTitle>
                  <Badge variant="neutral">{grp.count} alerts</Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-2">
                {grp.alerts.map(renderAlertRow)}
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <div className="space-y-2">{data.items.map(renderAlertRow)}</div>
      )}
    </div>
  );
}
