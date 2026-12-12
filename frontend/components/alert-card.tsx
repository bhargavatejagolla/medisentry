"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import type { Alert } from "@/lib/schemas";
import { SeverityBadge } from "./severity-badge";
import { cn } from "@/lib/utils";

const issueBadgeClass: Record<string, string> = {
  interaction: "bg-purple-700 text-white",
  renal: "bg-blue-600 text-white",
  contraindication: "bg-pink-700 text-white",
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
  const review = useMutation({
    mutationFn: (payload: {
      action: "acknowledge" | "escalate" | "dismiss";
      reason?: string;
    }) => api.reviewAlert(alert.id, payload.action, payload.reason),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.assessments.detail(assessmentId) });
      qc.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
    },
  });

  const severityBorder =
    alert.severity === "high"
      ? "border-[var(--color-high)]"
      : alert.severity === "moderate"
        ? "border-[var(--color-moderate)]"
        : "border-[var(--color-border)]";

  const reviewed = alert.review_status !== "open";

  return (
    <div
      className={cn(
        "mb-3 rounded-xl border bg-[var(--color-panel)] p-4",
        severityBorder,
        reviewed && "opacity-70"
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
          <span className="ml-auto rounded bg-[var(--color-success)] px-2 py-0.5 text-[11px] text-white">
            {alert.review_status}
          </span>
        )}
      </div>
      <div className="space-y-1 text-sm text-[var(--color-muted)]">
        <div>
          <b className="text-[var(--color-text)]">Drugs:</b>{" "}
          {alert.med_names.join(" + ")}
        </div>
        <div>
          <b className="text-[var(--color-text)]">Rule:</b> {alert.rule_id} ·
          reference {alert.reference_version}
        </div>
        <div>
          <b className="text-[var(--color-text)]">Suggested action:</b>{" "}
          {alert.suggested_action}
        </div>
        <div>
          <b className="text-[var(--color-text)]">Confidence:</b>{" "}
          {alert.match_confidences.map((c) => c.toFixed(2)).join(", ")}
        </div>
        {alert.limitations && (
          <div>
            <b className="text-[var(--color-text)]">Limitations:</b>{" "}
            {alert.limitations}
          </div>
        )}
      </div>
      {!reviewed && (
        <div className="mt-3 flex gap-2">
          <button
            onClick={() => review.mutate({ action: "acknowledge" })}
            disabled={review.isPending}
            className="rounded bg-[var(--color-accent)] px-3 py-1 text-xs font-medium text-white disabled:opacity-50"
          >
            Acknowledge
          </button>
          <button
            onClick={() => review.mutate({ action: "escalate" })}
            disabled={review.isPending}
            className="rounded bg-[var(--color-panel)] px-3 py-1 text-xs font-medium text-[var(--color-text)] ring-1 ring-[var(--color-border)] disabled:opacity-50"
          >
            Escalate
          </button>
          <button
            onClick={() => {
              const reason = window.prompt("Reason for dismissal (required):");
              if (reason) review.mutate({ action: "dismiss", reason });
            }}
            disabled={review.isPending}
            className="rounded bg-[var(--color-panel)] px-3 py-1 text-xs font-medium text-[var(--color-text)] ring-1 ring-[var(--color-border)] disabled:opacity-50"
          >
            Dismiss
          </button>
        </div>
      )}
      {review.error && (
        <div className="mt-2 text-xs text-[var(--color-high)]">
          {(review.error as Error).message}
        </div>
      )}
    </div>
  );
}
