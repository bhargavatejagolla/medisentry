"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, AlertTriangle, CalendarClock, CheckCircle2, RefreshCw } from "lucide-react";
import { api, ApiError } from "@/lib/api";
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
import { EmptyState } from "@/components/empty-state";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { useToast } from "@/components/feedback/toast-provider";

export default function MonitoringPage() {
  const qc = useQueryClient();
  const { toast } = useToast();

  const overviewQ = useQuery({
    queryKey: ["monitoring-overview"],
    queryFn: () => api.getMonitoringOverview(),
  });

  const dismissMutation = useMutation({
    mutationFn: (requestId: string) => api.dismissReassessmentRequest(requestId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["monitoring-overview"] });
      toast({
        tone: "success",
        title: "Reassessment request dismissed",
      });
    },
    onError: (err) => {
      toast({
        tone: "error",
        title: "Failed to dismiss request",
        description: err instanceof ApiError ? err.detail : (err as Error).message,
      });
    },
  });

  const processDueMutation = useMutation({
    mutationFn: () => api.processDueMonitoringSchedules(),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["monitoring-overview"] });
      toast({
        tone: "success",
        title: "Due schedules processed",
        description: `${res.created_requests} new reassessment request(s) queued.`,
      });
    },
    onError: (err) => {
      toast({
        tone: "error",
        title: "Failed to process due schedules",
        description: err instanceof ApiError ? err.detail : (err as Error).message,
      });
    },
  });

  if (overviewQ.isLoading) {
    return (
      <div className="space-y-4">
        <ClinicalLoader label="Loading Medication Monitoring…" sublabel="Checking scheduled reassessments and overdue clinical reviews" />
        <div className="grid gap-4 sm:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full rounded-[var(--radius-lg)]" />
          ))}
        </div>
        <Skeleton className="h-64 w-full rounded-[var(--radius-lg)]" />
      </div>
    );
  }

  if (overviewQ.error) {
    return (
      <ErrorPanel
        error={overviewQ.error}
        onRetry={() => overviewQ.refetch()}
      />
    );
  }

  const data = overviewQ.data!;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="type-overline text-[var(--primary)]">
            Continuous Safety Surveillance
          </p>
          <h1 className="type-h1 mt-1">Medication Monitoring</h1>
          <p className="type-small mt-1 text-[var(--foreground-muted)]">
            Pending reassessment requests and configurable patient monitoring schedules across authorized records.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => processDueMutation.mutate()}
            disabled={processDueMutation.isPending}
          >
            Process due schedules
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => overviewQ.refetch()}
            disabled={overviewQ.isFetching}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${overviewQ.isFetching ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </div>

      {/* KPIs */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between text-xs text-[var(--muted)]">
              <span>Pending Reassessments</span>
              <Activity className="h-4 w-4 text-[var(--primary)]" />
            </div>
            <div className="mt-2 text-2xl font-bold text-[var(--foreground)]">
              {data.counts.pending_requests}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between text-xs text-[var(--muted)]">
              <span>Active Schedules</span>
              <CalendarClock className="h-4 w-4 text-[var(--primary)]" />
            </div>
            <div className="mt-2 text-2xl font-bold text-[var(--foreground)]">
              {data.counts.active_schedules}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-5">
            <div className="flex items-center justify-between text-xs text-[var(--muted)]">
              <span>Overdue Reassessments</span>
              <AlertTriangle className="h-4 w-4 text-[var(--severity-high-dot)]" />
            </div>
            <div className="mt-2 text-2xl font-bold text-[var(--foreground)]">
              {data.counts.overdue_schedules}
            </div>
          </CardContent>
        </Card>
      </div>

      {data.worker_status && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] px-3.5 py-2.5 text-xs text-[var(--muted)]">
          <div className="flex flex-wrap items-center gap-2">
            <Badge
              variant={
                data.worker_status.state === "failing"
                  ? "danger"
                  : data.worker_status.running
                    ? "success"
                    : "neutral"
              }
            >
              Worker {data.worker_status.state ?? (data.worker_status.running ? "running" : "idle")}
            </Badge>
            <span>Interval: {data.worker_status.interval_seconds}s</span>
            <span>·</span>
            <span>Runs: {data.worker_status.total_runs}</span>
            <span>·</span>
            <span>Queued: {data.worker_status.total_created_requests}</span>
          </div>
          <div>
            {data.worker_status.last_success_at
              ? `Last success: ${new Date(data.worker_status.last_success_at).toLocaleString()}`
              : "No background cycle run yet"}
            {data.worker_status.last_error_message &&
              ` · ${data.worker_status.last_error_message}`}
          </div>
        </div>
      )}

      {/* Pending Reassessment Requests */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            Pending Reassessment Requests ({data.pending_requests.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {data.pending_requests.length === 0 ? (
            <EmptyState
              title="No pending reassessment requests"
              hint="Requests are created when clinical changes occur or when a scheduled review is triggered."
            >
              <Button size="sm" variant="outline" asChild>
                <Link href="/patients">Browse patients</Link>
              </Button>
            </EmptyState>
          ) : (
            <div className="space-y-2.5">
              {data.pending_requests.map((req) => (
                <div
                  key={req.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3.5 text-xs"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <Link
                        href={`/patients/${req.patient_id}`}
                        className="text-sm font-semibold text-[var(--primary)] hover:underline"
                      >
                        {req.patient_display_name}
                      </Link>
                      <Badge variant="warning">{req.trigger_type.replace("_", " ")}</Badge>
                    </div>
                    <p className="mt-1 text-[var(--foreground)]">{req.reason}</p>
                    {req.created_at && (
                      <p className="mt-0.5 text-[var(--muted)]">
                        Requested: {new Date(req.created_at).toLocaleString()}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <Button size="sm" variant="primary" asChild>
                      <Link href={`/patients/${req.patient_id}`}>Open & Reassess</Link>
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={dismissMutation.isPending}
                      onClick={() => dismissMutation.mutate(req.id)}
                    >
                      Dismiss
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Configured Monitoring Schedules */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            Configured Patient Schedules ({data.schedules.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {data.schedules.length === 0 ? (
            <p className="text-xs text-[var(--muted)]">
              No monitoring schedules configured yet. Open any patient record to configure their reassessment cadence.
            </p>
          ) : (
            <div className="space-y-2.5">
              {data.schedules.map((s) => (
                <div
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3.5 text-xs"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <Link
                        href={`/patients/${s.patient_id}`}
                        className="text-sm font-semibold text-[var(--primary)] hover:underline"
                      >
                        {s.patient_display_name}
                      </Link>
                      <Badge variant={s.is_overdue ? "danger" : "success"}>
                        {s.is_overdue ? "Overdue" : s.status}
                      </Badge>
                      <Badge variant="neutral">Every {s.cadence_days}d</Badge>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-3 text-[var(--muted)]">
                      {s.last_assessed_at && (
                        <span>
                          Last assessed: {new Date(s.last_assessed_at).toLocaleDateString()}
                        </span>
                      )}
                      {s.next_due_at && (
                        <span>
                          Next due: {new Date(s.next_due_at).toLocaleDateString()}
                        </span>
                      )}
                    </div>
                  </div>
                  <Button size="sm" variant="outline" asChild>
                    <Link href={`/patients/${s.patient_id}`}>
                      <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
                      Inspect patient
                    </Link>
                  </Button>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
