"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  Clock,
  FileSearch,
  Pill,
  ShieldAlert,
  User,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Skeleton,
} from "@/components/ui";
import { SeverityBadge } from "@/components/severity-badge";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { useToast } from "@/components/feedback/toast-provider";
import { AlertEscalationPanel } from "@/components/alerts/alert-escalation-panel";

const FRESHNESS_BADGE: Record<
  string,
  { label: string; variant: "success" | "warning" | "danger" | "neutral" }
> = {
  current: { label: "Current", variant: "success" },
  expiring_soon: { label: "Expiring soon", variant: "warning" },
  expired: { label: "Expired", variant: "danger" },
  retired: { label: "Retired", variant: "danger" },
  unverified: { label: "Unverified / draft", variant: "warning" },
  not_yet_effective: { label: "Not yet effective", variant: "warning" },
};

export default function AlertInvestigationPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const { toast } = useToast();
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [assigneeId, setAssigneeId] = useState<string | undefined>(undefined);
  const [assignReason, setAssignReason] = useState("");

  const detail = useQuery({
    queryKey: ["alerts", "detail", id],
    queryFn: () => api.getAlertDetail(id),
    enabled: Boolean(id),
  });

  const members = useQuery({
    queryKey: ["alerts", "assignable-members"],
    queryFn: () => api.listAssignableMembers(),
  });

  const reviewMutation = useMutation({
    mutationFn: (payload: {
      action: "acknowledge" | "investigate" | "escalate" | "dismiss" | "resolve" | "reopen";
      reason?: string;
      note?: string;
    }) =>
      api.reviewAlert(
        id,
        payload.action,
        payload.reason,
        payload.note,
        detail.data?.version
      ),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["alerts", "detail", id] });
      if (detail.data?.assessment_id) {
        qc.invalidateQueries({
          queryKey: queryKeys.assessments.detail(detail.data.assessment_id),
        });
      }
      qc.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      setReason("");
      setNote("");
      toast({
        tone: "success",
        title: `Alert ${res.review_status}`,
        description: "Review decision recorded in append-only history.",
      });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      toast({
        tone: "error",
        title: "Review action failed",
        description: msg,
      });
    },
  });

  const assignMutation = useMutation({
    mutationFn: (payload: { userId: string | null; reason?: string }) =>
      api.assignAlert(id, payload.userId, payload.reason, detail.data?.version),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["alerts", "detail", id] });
      qc.invalidateQueries({ queryKey: ["workqueue"] });
      setAssignReason("");
      toast({
        tone: "success",
        title: res.assigned_to_user_id ? "Alert assigned" : "Alert unassigned",
        description: res.assigned_to_name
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

  if (detail.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-32 w-full rounded-[var(--radius-lg)]" />
        <Skeleton className="h-48 w-full rounded-[var(--radius-lg)]" />
      </div>
    );
  }

  if (detail.error) {
    return <ErrorPanel error={detail.error} onRetry={() => detail.refetch()} />;
  }

  const alert = detail.data;
  if (!alert) return null;

  const isOpen = alert.review_status === "open" || alert.review_status === "under_investigation";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--muted)]">
            <Link
              href={`/assessments/${alert.assessment_id}`}
              className="inline-flex items-center gap-1 hover:text-[var(--foreground)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to assessment
            </Link>
            {alert.patient_id && (
              <>
                <span>·</span>
                <Link
                  href={`/patients/${alert.patient_id}`}
                  className="hover:text-[var(--foreground)]"
                >
                  Patient workspace
                </Link>
              </>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <SeverityBadge severity={alert.severity} />
            <Badge variant="neutral">{alert.issue_type}</Badge>
            <Badge
              variant={
                alert.review_status === "escalated"
                  ? "danger"
                  : alert.review_status === "open"
                    ? "warning"
                    : "success"
              }
            >
              {alert.review_status}
            </Badge>
            <span className="text-xs text-[var(--muted)]">
              Rule {alert.rule_id} · Score {alert.score}
            </span>
          </div>
          <h1 className="type-h1 text-[var(--foreground)]">{alert.title}</h1>
        </div>
      </div>

      {/* Warning banners for retired/draft rules or incomplete assessments */}
      {(alert.rule_intelligence?.is_retired ||
        alert.rule_intelligence?.is_draft ||
        alert.assessment_summary?.assessment_completeness === "incomplete" ||
        alert.uncertainty) && (
        <div className="space-y-2">
          {alert.rule_intelligence?.is_retired && (
            <div className="flex items-start gap-2 rounded-[var(--radius-md)] border border-[var(--severity-high-border)] bg-[var(--severity-high-bg)] p-3 text-sm text-[var(--foreground)]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--severity-high-text)]" />
              <div>
                <strong>Retired Rule Notice:</strong> Rule{" "}
                <code>{alert.rule_intelligence.rule_code}</code> (v
                {alert.rule_intelligence.version}) is marked retired. Review
                linked evidence freshness before acting.
              </div>
            </div>
          )}
          {alert.assessment_summary?.assessment_completeness === "incomplete" && (
            <div className="flex items-start gap-2 rounded-[var(--radius-md)] border border-[var(--severity-moderate-border)] bg-[var(--severity-moderate-bg)] p-3 text-sm text-[var(--foreground)]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--severity-moderate-text)]" />
              <div>
                <strong>Incomplete Assessment Context:</strong>{" "}
                {alert.assessment_summary.incomplete_reasons.join("; ") ||
                  "One or more clinical context inputs were unavailable."}
              </div>
            </div>
          )}
          {alert.uncertainty && (
            <div className="flex items-start gap-2 rounded-[var(--radius-md)] border border-[var(--severity-moderate-border)] bg-[var(--severity-moderate-bg)] p-3 text-sm text-[var(--foreground)]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--severity-moderate-text)]" />
              <div>
                <strong>Medication Identity Uncertainty:</strong> At least one
                involved medication had low-confidence or ambiguous resolution.
                Verify exact drug product below.
              </div>
            </div>
          )}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          {/* Clinical Reasoning & Action */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <ShieldAlert className="h-4 w-4 text-[var(--primary)]" />
                Clinical Explanation & Suggested Action
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              {typeof alert.reasoning?.summary === "string" && (
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wide text-[var(--muted)]">
                    Reasoning Chain
                  </div>
                  <p className="mt-1 text-[var(--foreground)]">
                    {alert.reasoning.summary}
                  </p>
                </div>
              )}
              <div>
                <div className="text-xs font-semibold uppercase tracking-wide text-[var(--muted)]">
                  Suggested Next Step
                </div>
                <p className="mt-1 text-[var(--foreground)]">
                  {alert.suggested_action}
                </p>
              </div>
              {alert.limitations && (
                <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3 text-xs text-[var(--muted)]">
                  <strong className="text-[var(--foreground)]">
                    Limitations:
                  </strong>{" "}
                  {alert.limitations}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Medication Resolution Provenance */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Pill className="h-4 w-4 text-[var(--primary)]" />
                Involved Medications & Resolution Provenance
              </CardTitle>
            </CardHeader>
            <CardContent>
              {alert.medication_provenance.length === 0 ? (
                <p className="text-sm text-[var(--muted)]">
                  Medications flagged: {alert.med_names.join(", ") || "None listed"}.
                </p>
              ) : (
                <div className="space-y-2">
                  {alert.medication_provenance.map((med) => (
                    <div
                      key={med.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3 text-xs"
                    >
                      <div>
                        <div className="font-semibold text-[var(--foreground)]">
                          {med.original_name}
                        </div>
                        <div className="mt-0.5 text-[var(--muted)]">
                          Resolved ID: {med.resolved_med_id ?? "Unresolved"} ·
                          Method: {med.resolution_method ?? "snapshot"} · Status:{" "}
                          {med.status}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        {med.match_confidence !== null && (
                          <Badge variant="neutral">
                            Confidence {(med.match_confidence * 100).toFixed(0)}%
                          </Badge>
                        )}
                        {med.resolution_ambiguity && (
                          <Badge variant="warning">Ambiguous</Badge>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Evidence Intelligence */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <BookOpen className="h-4 w-4 text-[var(--primary)]" />
                Supporting Evidence & Freshness ({alert.evidence_intelligence.length})
              </CardTitle>
            </CardHeader>
            <CardContent>
              {alert.evidence_intelligence.length === 0 ? (
                <p className="text-sm text-[var(--muted)]">
                  No structured evidence records attached to this alert. Reference
                  version: {alert.reference_version}.
                </p>
              ) : (
                <div className="space-y-3">
                  {alert.evidence_intelligence.map((ev) => {
                    const badgeMeta =
                      FRESHNESS_BADGE[ev.freshness_status] ??
                      FRESHNESS_BADGE.unverified;
                    return (
                      <div
                        key={ev.id}
                        className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="font-semibold text-[var(--foreground)]">
                            {ev.source_name}
                            {ev.locator ? ` · ${ev.locator}` : ""}
                            {ev.source_version ? ` · v${ev.source_version}` : ""}
                          </div>
                          <div className="flex items-center gap-1.5">
                            {ev.evidence_quality && (
                              <Badge variant="neutral">
                                Quality: {ev.evidence_quality}
                              </Badge>
                            )}
                            <Badge variant={badgeMeta.variant}>
                              {badgeMeta.label}
                            </Badge>
                          </div>
                        </div>
                        <p className="mt-1.5 text-[var(--foreground)]">
                          {ev.summary_text}
                        </p>
                        {(ev.effective_date || ev.expires_at || ev.limitations) && (
                          <div className="mt-2 flex flex-wrap gap-3 text-[var(--muted)]">
                            {ev.effective_date && (
                              <span>Effective: {ev.effective_date}</span>
                            )}
                            {ev.expires_at && <span>Expires: {ev.expires_at}</span>}
                            {ev.limitations && (
                              <span>Limitations: {ev.limitations}</span>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Right column: Patient context, Assessment metadata, Review controls */}
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <User className="h-4 w-4 text-[var(--primary)]" />
                Triggering Patient Context
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {alert.patient_summary && (
                <div className="font-semibold text-[var(--foreground)]">
                  {alert.patient_summary.display_name ||
                    alert.patient_summary.preferred_name ||
                    alert.patient_summary.id}
                </div>
              )}
              <dl className="grid grid-cols-2 gap-2 text-[var(--muted)]">
                {Object.entries(alert.patient_context_used || {}).map(
                  ([k, v]) => (
                    <div
                      key={k}
                      className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2"
                    >
                      <dt className="text-[10px] uppercase">{k}</dt>
                      <dd className="font-medium text-[var(--foreground)]">
                        {Array.isArray(v) ? v.join(", ") || "None" : String(v ?? "—")}
                      </dd>
                    </div>
                  )
                )}
              </dl>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <FileSearch className="h-4 w-4 text-[var(--primary)]" />
                Rule & Assessment Provenance
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs text-[var(--muted)]">
              <div>
                <strong className="text-[var(--foreground)]">Rule ID:</strong>{" "}
                {alert.rule_id}
                {alert.rule_intelligence
                  ? ` (v${alert.rule_intelligence.version} · ${alert.rule_intelligence.status})`
                  : ""}
              </div>
              <div>
                <strong className="text-[var(--foreground)]">
                  Reference version:
                </strong>{" "}
                {alert.reference_version}
              </div>
              {alert.assessment_summary?.catalogue_version_id && (
                <div>
                  <strong className="text-[var(--foreground)]">
                    Catalogue version:
                  </strong>{" "}
                  {alert.assessment_summary.catalogue_version_id}
                </div>
              )}
              {alert.assessment_summary?.created_at && (
                <div>
                  <strong className="text-[var(--foreground)]">
                    Assessed at:
                  </strong>{" "}
                  {new Date(alert.assessment_summary.created_at).toLocaleString()}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <CheckCircle2 className="h-4 w-4 text-[var(--primary)]" />
                Clinician Decision
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="review-reason">Reason (required for dismiss)</Label>
                <Input
                  id="review-reason"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Clinical rationale or mitigation plan..."
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="review-note">Clinical note (optional)</Label>
                <Input
                  id="review-note"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Follow-up instructions..."
                />
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                {isOpen ? (
                  <>
                    <Button
                      size="sm"
                      variant="primary"
                      disabled={reviewMutation.isPending}
                      onClick={() =>
                        reviewMutation.mutate({
                          action: "acknowledge",
                          reason: reason.trim() || undefined,
                          note: note.trim() || undefined,
                        })
                      }
                    >
                      Acknowledge
                    </Button>
                    {alert.review_status !== "under_investigation" && (
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={reviewMutation.isPending}
                        onClick={() =>
                          reviewMutation.mutate({
                            action: "investigate",
                            reason: reason.trim() || undefined,
                            note: note.trim() || undefined,
                          })
                        }
                      >
                        Start investigation
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={reviewMutation.isPending}
                      onClick={() =>
                        reviewMutation.mutate({
                          action: "escalate",
                          reason: reason.trim() || undefined,
                          note: note.trim() || undefined,
                        })
                      }
                    >
                      Escalate
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={reviewMutation.isPending}
                      onClick={() =>
                        reviewMutation.mutate({
                          action: "resolve",
                          reason: reason.trim() || undefined,
                          note: note.trim() || undefined,
                        })
                      }
                    >
                      Resolve
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={reviewMutation.isPending || !reason.trim()}
                      onClick={() =>
                        reviewMutation.mutate({
                          action: "dismiss",
                          reason: reason.trim(),
                          note: note.trim() || undefined,
                        })
                      }
                    >
                      Dismiss
                    </Button>
                  </>
                ) : (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={reviewMutation.isPending}
                    onClick={() =>
                      reviewMutation.mutate({
                        action: "reopen",
                        reason: reason.trim() || undefined,
                        note: note.trim() || undefined,
                      })
                    }
                  >
                    Reopen alert
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <User className="h-4 w-4 text-[var(--primary)]" />
                Clinician Assignment
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="text-[var(--muted)]">
                Current assignee:{" "}
                <strong className="text-[var(--foreground)]">
                  {alert.assigned_to_name || "Unassigned"}
                </strong>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="assign-member">Assign or reassign to</Label>
                <select
                  id="assign-member"
                  value={assigneeId !== undefined ? assigneeId : (alert.assigned_to_user_id ?? "")}
                  onChange={(e) => setAssigneeId(e.target.value)}
                  className="w-full rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] px-2.5 py-2 text-xs text-[var(--foreground)]"
                >
                  <option value="">Unassigned</option>
                  {(members.data ?? []).map((m) => (
                    <option key={m.user_id} value={m.user_id}>
                      {m.display_name} ({m.role})
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="assign-reason">Handoff note (optional)</Label>
                <Input
                  id="assign-reason"
                  value={assignReason}
                  onChange={(e) => setAssignReason(e.target.value)}
                  placeholder="Reason for assignment..."
                />
              </div>
              <Button
                size="sm"
                variant="outline"
                disabled={assignMutation.isPending}
                onClick={() => {
                  const chosen =
                    assigneeId !== undefined
                      ? assigneeId
                      : (alert.assigned_to_user_id ?? "");
                  assignMutation.mutate({
                    userId: chosen || null,
                    reason: assignReason.trim() || undefined,
                  });
                }}
              >
                Save assignment
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Clock className="h-4 w-4 text-[var(--primary)]" />
                Audit & Review Timeline ({(alert.timeline ?? alert.reviews).length})
              </CardTitle>
            </CardHeader>
            <CardContent>
              {(alert.timeline ?? []).length === 0 && alert.reviews.length === 0 ? (
                <p className="text-xs text-[var(--muted)]">
                  No clinician review or assignment actions recorded yet.
                </p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {(alert.timeline ?? []).map((ev) => (
                    <li
                      key={ev.id}
                      className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[var(--foreground)]">
                          {ev.summary}
                        </span>
                        <Badge variant="neutral">{ev.event_type}</Badge>
                      </div>
                      {ev.reason && (
                        <div className="mt-0.5 text-[var(--muted)]">
                          Reason: {ev.reason}
                        </div>
                      )}
                      {ev.note && (
                        <div className="mt-0.5 text-[var(--muted)]">
                          Note: {ev.note}
                        </div>
                      )}
                      <div className="mt-1 text-[10px] text-[var(--muted)]">
                        {ev.actor_name || ev.actor_role || "System"} ·{" "}
                        {ev.occurred_at
                          ? new Date(ev.occurred_at).toLocaleString()
                          : ""}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <AlertEscalationPanel
            alertId={id}
            alertVersion={alert.version}
            members={members.data ?? []}
          />
        </div>
      </div>
    </div>
  );
}
