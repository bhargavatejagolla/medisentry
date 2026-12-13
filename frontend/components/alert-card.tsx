"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import type { Alert } from "@/lib/schemas";
import { SeverityBadge } from "./severity-badge";
import { useToast } from "@/components/feedback/toast-provider";
import {
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  Input,
  Label,
} from "@/components/ui";
import { cn } from "@/lib/utils";

const issueBadgeClass: Record<string, string> = {
  interaction: "bg-purple-700 text-white",
  renal: "bg-blue-600 text-white",
  contraindication: "bg-pink-700 text-white",
  allergy: "bg-red-700 text-white",
  pregnancy: "bg-purple-700 text-white",
  duplicate: "bg-green-700 text-white",
  polypharmacy: "bg-gray-700 text-white",
};

export function AlertCard({
  alert,
  assessmentId,
}: {
  alert: Alert;
  assessmentId: string;
}) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [dismissOpen, setDismissOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [historyItems, setHistoryItems] = useState<Array<{
    id: string;
    decision: string;
    previous_status?: string | null;
    new_status?: string | null;
    reason?: string | null;
    note?: string | null;
    reviewer_role?: string | null;
    occurred_at?: string | null;
  }> | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);

  const review = useMutation({
    mutationFn: (payload: {
      action: "acknowledge" | "investigate" | "escalate" | "dismiss" | "resolve" | "reopen";
      reason?: string;
    }) => api.reviewAlert(alert.id, payload.action, payload.reason, undefined, alert.version),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: queryKeys.assessments.detail(assessmentId) });
      qc.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      setDismissOpen(false);
      setReason("");
      setReasonError("");
      setHistoryItems(null);
      toast({
        tone: "success",
        title: `Alert ${res.review_status}`,
        description: `${alert.med_names.join(" + ")} (${alert.rule_id})`,
      });
    },
    onError: (err) => {
      toast({
        tone: "error",
        title: "Failed to record review",
        description: (err as Error).message,
      });
    },
  });

  const severityBorder =
    alert.severity === "high"
      ? "border-[var(--color-high)]"
      : alert.severity === "moderate"
        ? "border-[var(--color-moderate)]"
        : "border-[var(--color-border)]";

  const reviewed = alert.review_status !== "open" && alert.review_status !== "under_investigation";

  const submitDismiss = () => {
    const trimmed = reason.trim();
    if (!trimmed) {
      setReasonError("A clinical rationale is required to dismiss an alert.");
      return;
    }
    setReasonError("");
    review.mutate({ action: "dismiss", reason: trimmed });
  };

  return (
    <div
      className={cn(
        "mb-3 rounded-[var(--radius-lg)] border bg-[var(--surface)] p-4 shadow-[var(--shadow-sm)]",
        severityBorder,
        reviewed && "opacity-75"
      )}
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <SeverityBadge severity={alert.severity} />
        <span
          className={cn(
            "rounded px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide",
            issueBadgeClass[alert.issue_type] ?? "bg-gray-700 text-white"
          )}
        >
          {alert.issue_type}
        </span>
        <span className="text-sm font-medium">{alert.title}</span>
        {alert.uncertainty && (
          <span className="rounded border border-[var(--severity-moderate-border)] bg-[var(--severity-moderate-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--severity-moderate-fg)]">
            uncertain match
          </span>
        )}
        {reviewed && (
          <span className="ml-auto rounded-[var(--radius-pill)] border border-[var(--status-active-border)] bg-[var(--status-active-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--status-active-fg)]">
            {alert.review_status}
          </span>
        )}
      </div>
      <div className="space-y-1 text-sm text-[var(--foreground-muted)]">
        <div>
          <b className="text-[var(--foreground)]">Drugs:</b>{" "}
          {alert.med_names.join(" + ")}
        </div>
        <div>
          <b className="text-[var(--foreground)]">Rule:</b> {alert.rule_id} ·
          reference {alert.reference_version}
        </div>
        <div>
          <b className="text-[var(--foreground)]">Suggested action:</b>{" "}
          {alert.suggested_action}
        </div>
        <div>
          <b className="text-[var(--foreground)]">Confidence:</b>{" "}
          <span className="type-data">
            {alert.match_confidences.map((c) => c.toFixed(2)).join(", ")}
          </span>
        </div>
        {alert.limitations && (
          <div>
            <b className="text-[var(--foreground)]">Limitations:</b>{" "}
            {alert.limitations}
          </div>
        )}
        {alert.evidence_records && alert.evidence_records.length > 0 && (
          <div className="mt-2 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5">
            <div className="mb-1 text-xs font-medium text-[var(--foreground)]">
              Linked clinical evidence
            </div>
            <ul className="space-y-1 text-xs">
              {alert.evidence_records.map((ev) => (
                <li key={ev.id}>
                  <span className="font-medium text-[var(--foreground)]">
                    {ev.source_name}
                  </span>
                  {ev.locator ? ` (${ev.locator})` : ""}
                  {ev.source_version ? ` · v${ev.source_version}` : ""}:{" "}
                  {ev.summary_text}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {!reviewed ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="primary"
            onClick={() => review.mutate({ action: "acknowledge" })}
            disabled={review.isPending}
          >
            Acknowledge
          </Button>
          {alert.review_status !== "under_investigation" && (
            <Button
              size="sm"
              variant="secondary"
              onClick={() => review.mutate({ action: "investigate" })}
              disabled={review.isPending}
            >
              Investigate
            </Button>
          )}
          <Button
            size="sm"
            variant="secondary"
            onClick={() => review.mutate({ action: "escalate" })}
            disabled={review.isPending}
          >
            Escalate
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => review.mutate({ action: "resolve" })}
            disabled={review.isPending}
          >
            Resolve
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => setDismissOpen(true)}
            disabled={review.isPending}
          >
            Dismiss
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              const next = !expanded;
              setExpanded(next);
              if (next && historyItems === null && !historyLoading) {
                setHistoryLoading(true);
                api.getAlertReviewHistory(alert.id).then(setHistoryItems).catch(() => setHistoryItems([])).finally(() => setHistoryLoading(false));
              }
            }}
          >
            {expanded ? "Hide details" : "Explain & history"}
          </Button>
          <Button size="sm" variant="outline" asChild>
            <Link href={`/alerts/${alert.id}`}>Investigate</Link>
          </Button>
        </div>
      ) : (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => review.mutate({ action: "reopen" })}
            disabled={review.isPending}
          >
            Reopen
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              const next = !expanded;
              setExpanded(next);
              if (next && historyItems === null && !historyLoading) {
                setHistoryLoading(true);
                api.getAlertReviewHistory(alert.id).then(setHistoryItems).catch(() => setHistoryItems([])).finally(() => setHistoryLoading(false));
              }
            }}
          >
            {expanded ? "Hide details" : "Explain & history"}
          </Button>
          <Button size="sm" variant="outline" asChild>
            <Link href={`/alerts/${alert.id}`}>Investigate</Link>
          </Button>
        </div>
      )}

      {expanded && (
        <div className="mt-3 space-y-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3 text-xs text-[var(--foreground-muted)]">
          {typeof alert.reasoning?.summary === "string" && (
            <div>
              <strong className="text-[var(--foreground)]">Clinical reasoning:</strong>{" "}
              {alert.reasoning.summary}
            </div>
          )}
          {Boolean(alert.reasoning?.priority_dimensions) && (
            <div>
              <strong className="text-[var(--foreground)]">Priority policy:</strong>{" "}
              {String((alert.reasoning.priority_dimensions as Record<string, unknown>).priority_tier ?? "")} ·{" "}
              urgency {String((alert.reasoning.priority_dimensions as Record<string, unknown>).urgency ?? "")} ·{" "}
              {String((alert.reasoning.priority_dimensions as Record<string, unknown>).policy_rationale ?? "")}
            </div>
          )}
          <div>
            <strong className="text-[var(--foreground)]">Patient context snapshot:</strong>{" "}
            {JSON.stringify(alert.patient_context_used)}
          </div>
          <div>
            <strong className="text-[var(--foreground)]">Review history:</strong>{" "}
            {historyLoading ? (
              "Loading…"
            ) : !historyItems || historyItems.length === 0 ? (
              "No prior review transitions recorded."
            ) : (
              <ul className="mt-1 space-y-1">
                {historyItems.map((h) => (
                  <li key={h.id}>
                    <strong>{h.decision}</strong>
                    {h.previous_status && h.new_status ? ` (${h.previous_status} → ${h.new_status})` : ""}
                    {h.reviewer_role ? ` · ${h.reviewer_role}` : ""}
                    {h.reason ? ` · Reason: ${h.reason}` : ""}
                    {h.note ? ` · Note: ${h.note}` : ""} —{" "}
                    {h.occurred_at ? new Date(h.occurred_at).toLocaleString() : ""}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      <Dialog open={dismissOpen} onOpenChange={setDismissOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Dismiss safety alert</DialogTitle>
            <DialogDescription>
              Provide a clinical rationale for dismissing{" "}
              <strong className="text-[var(--foreground)]">
                {alert.med_names.join(" + ")}
              </strong>{" "}
              ({alert.rule_id}).
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor={`dismiss-reason-${alert.id}`}>
              Reason for dismissal (required)
            </Label>
            <Input
              id={`dismiss-reason-${alert.id}`}
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
                if (reasonError) setReasonError("");
              }}
              placeholder="e.g., Patient discontinued NSAID prior to visit"
              autoFocus
            />
            {reasonError && (
              <p className="text-xs text-[var(--danger)]">{reasonError}</p>
            )}
          </div>
          <DialogFooter>
            <Button
              variant="secondary"
              onClick={() => setDismissOpen(false)}
              disabled={review.isPending}
            >
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={submitDismiss}
              disabled={review.isPending}
            >
              {review.isPending ? "Saving…" : "Confirm dismissal"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
