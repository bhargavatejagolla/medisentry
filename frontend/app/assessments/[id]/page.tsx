"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import { AlertCard } from "@/components/alert-card";
import { MetricCard } from "@/components/metric-card";
import { PolypharmacyPanel } from "@/components/polypharmacy-panel";
import { RelationshipGraph } from "@/components/relationship-graph";
import { DetailSkeleton } from "@/components/feedback/page-skeleton";
import { ErrorPanel } from "@/components/feedback/error-panel";

export default function AssessmentPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const [compareBaselineId, setCompareBaselineId] = useState<string>("");

  const q = useQuery({
    queryKey: queryKeys.assessments.detail(id ?? ""),
    queryFn: () => api.getAssessment(id!),
    enabled: !!id,
  });

  const historyQ = useQuery({
    queryKey: ["patient-history-for-compare", q.data?.patient_id ?? ""],
    queryFn: () => api.history(q.data!.patient_id),
    enabled: !!q.data?.patient_id,
  });

  const compareQ = useQuery({
    queryKey: ["assessment-compare", compareBaselineId, id ?? ""],
    queryFn: () => api.compareAssessments(compareBaselineId, id!),
    enabled: !!compareBaselineId && !!id && compareBaselineId !== id,
  });

  if (q.isLoading) return <DetailSkeleton />;
  if (q.error) {
    return (
      <ErrorPanel
        error={q.error}
        onRetry={() => q.refetch()}
        backHref="/patients"
        backLabel="Back to patients"
      />
    );
  }

  const a = q.data!;
  const s = a.summary;

  return (
    <div className="space-y-6">
      <div>
        <Link
          href={`/patients/${a.patient_id}`}
          className="text-xs text-[var(--foreground-muted)] hover:text-[var(--foreground)]"
        >
          ← Back to patient
        </Link>
        <h1 className="type-h1 mt-1">Assessment {a.id.slice(0, 8)}</h1>
        <div className="type-small text-[var(--foreground-muted)]">
          Reference {a.reference_version} · {a.alerts.length} alerts
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
        <MetricCard label="Medications" value={s.total_medications} />
        <MetricCard label="High" value={s.high} tone="high" />
        <MetricCard label="Moderate" value={s.moderate} tone="moderate" />
        <MetricCard
          label="Low + Review"
          value={s.low + s.review_recommended}
          tone="muted"
        />
        <MetricCard
          label="Unresolved"
          value={s.unresolved_medications}
          tone="muted"
        />
      </div>

      <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] p-3 text-xs text-[var(--foreground-muted)]">
        {a.disclaimer}
      </div>

      {a.assessment_completeness === "partial_incomplete" && (
        <div
          role="alert"
          className="rounded-[var(--radius-lg)] border border-[var(--danger)] bg-[var(--surface)] p-4 text-xs"
        >
          <div className="font-semibold text-[var(--danger)]">
            Incomplete Assessment Warning — Not All Safety Evaluators Completed
          </div>
          <p className="mt-1 text-[var(--foreground-muted)]">
            One or more safety evaluators failed during this assessment. Do not interpret missing alerts as absence of clinical risk.
          </p>
          {a.failed_evaluators && a.failed_evaluators.length > 0 && (
            <ul className="mt-2 list-disc pl-4 text-[var(--foreground-muted)]">
              {a.failed_evaluators.map((fe) => (
                <li key={fe.rule_code}>
                  <strong className="text-[var(--foreground)]">{fe.domain}</strong> ({fe.rule_code})
                  {fe.error ? `: ${fe.error}` : ""}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {a.clinical_context && (
        <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4 text-xs">
          <div className="font-semibold text-[var(--foreground)]">
            Patient clinical context used at assessment time
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2 text-[var(--foreground-muted)] md:grid-cols-4">
            <div>
              <strong className="text-[var(--foreground)]">Age:</strong>{" "}
              {a.clinical_context.demographics.age ?? "Unknown"}
            </div>
            <div>
              <strong className="text-[var(--foreground)]">eGFR:</strong>{" "}
              {a.clinical_context.demographics.egfr ?? "Unknown"}
            </div>
            <div>
              <strong className="text-[var(--foreground)]">Pregnancy:</strong>{" "}
              {a.clinical_context.demographics.pregnancy_status.replaceAll("_", " ")}
            </div>
            <div>
              <strong className="text-[var(--foreground)]">Allergy status:</strong>{" "}
              {a.clinical_context.allergy_status.replaceAll("_", " ")}
            </div>
          </div>
          {a.clinical_context.active_diagnoses.length > 0 && (
            <div className="mt-2 text-[var(--foreground-muted)]">
              <strong className="text-[var(--foreground)]">Active diagnoses:</strong>{" "}
              {a.clinical_context.active_diagnoses.join(", ")}
            </div>
          )}
          {(a.clinical_context.data_quality.missing_context.length > 0 ||
            a.clinical_context.data_quality.stale_observations.length > 0 ||
            a.clinical_context.data_quality.contradictory_information.length > 0) && (
            <div className="mt-3 space-y-1 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5 text-[var(--foreground-muted)]">
              {a.clinical_context.data_quality.missing_context.length > 0 && (
                <div>
                  <strong className="text-[var(--foreground)]">Missing context:</strong>{" "}
                  {a.clinical_context.data_quality.missing_context.join(", ")}
                </div>
              )}
              {a.clinical_context.data_quality.stale_observations.length > 0 && (
                <div>
                  <strong className="text-[var(--foreground)]">Stale observations:</strong>{" "}
                  {a.clinical_context.data_quality.stale_observations.join("; ")}
                </div>
              )}
              {a.clinical_context.data_quality.contradictory_information.length > 0 && (
                <div>
                  <strong className="text-[var(--foreground)]">Contradictory data:</strong>{" "}
                  {a.clinical_context.data_quality.contradictory_information.join("; ")}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {a.summary.polypharmacy_intelligence && (
        <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-semibold text-[var(--foreground)]">
              Polypharmacy & monitoring intelligence
            </div>
            <div className="text-[var(--foreground-muted)]">
              {a.summary.polypharmacy_intelligence.active_medication_count} active meds ·{" "}
              {a.summary.polypharmacy_intelligence.therapeutic_class_count} classes
              {a.summary.polypharmacy_intelligence.is_hyper_polypharmacy
                ? " · Hyper-polypharmacy (>=8)"
                : a.summary.polypharmacy_intelligence.is_polypharmacy
                  ? " · Polypharmacy (>=5)"
                  : ""}
            </div>
          </div>
          {a.summary.polypharmacy_intelligence.monitoring_requirements.length > 0 && (
            <ul className="mt-2.5 space-y-1.5 text-[var(--foreground-muted)]">
              {a.summary.polypharmacy_intelligence.monitoring_requirements.map((m, idx) => (
                <li key={idx} className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2">
                  <strong className="text-[var(--foreground)]">{m.monitoring_focus}:</strong>{" "}
                  {m.guidance}{" "}
                  <span className="text-[var(--foreground)]">({m.medications.join(", ")})</span>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-2 text-[11px] text-[var(--foreground-muted)]">
            {a.summary.polypharmacy_intelligence.disclaimer}
          </div>
        </div>
      )}

      <RelationshipGraph alerts={a.alerts} />

      {historyQ.data && historyQ.data.filter((h) => h.id !== a.id).length > 0 && (
        <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-semibold text-[var(--foreground)]">
              Compare with prior assessment
            </div>
            <select
              aria-label="Select baseline assessment to compare"
              value={compareBaselineId}
              onChange={(e) => setCompareBaselineId(e.target.value)}
              className="h-8 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] px-2 text-xs text-[var(--foreground)]"
            >
              <option value="">Select prior assessment…</option>
              {historyQ.data
                .filter((h) => h.id !== a.id)
                .map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.id.slice(0, 8)} · {h.created_at ? new Date(h.created_at).toLocaleString() : "unknown date"} ({h.summary.total_alerts} alerts)
                  </option>
                ))}
            </select>
          </div>
          {compareQ.data && (
            <div className="mt-3 space-y-2">
              {compareQ.data.is_incomplete_comparison && (
                <div className="rounded-[var(--radius-sm)] border border-[var(--danger)] bg-[var(--surface-1)] p-2.5 text-[var(--danger)]">
                  Warning: At least one compared assessment is incomplete ({compareQ.data.baseline_completeness} vs {compareQ.data.current_completeness}); missing findings may reflect failed evaluators rather than resolved risks.
                </div>
              )}
              <div className="grid grid-cols-1 gap-2 text-[var(--foreground-muted)] md:grid-cols-3">
                <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5">
                  <strong className="text-[var(--foreground)]">New findings:</strong>{" "}
                  {compareQ.data.new_findings.length}
                  {compareQ.data.medications_added.length > 0 && (
                    <div className="mt-1">Meds added: {compareQ.data.medications_added.join(", ")}</div>
                  )}
                </div>
                <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5">
                  <strong className="text-[var(--foreground)]">Resolved findings:</strong>{" "}
                  {compareQ.data.resolved_findings.length}
                  {compareQ.data.medications_removed.length > 0 && (
                    <div className="mt-1">Meds removed: {compareQ.data.medications_removed.join(", ")}</div>
                  )}
                </div>
                <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5">
                  <strong className="text-[var(--foreground)]">Persistent findings:</strong>{" "}
                  {compareQ.data.persistent_findings.length}
                </div>
              </div>
              {compareQ.data.context_diff && compareQ.data.context_diff.length > 0 && (
                <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5 text-[var(--foreground-muted)]">
                  <strong className="text-[var(--foreground)]">Clinical context changes:</strong>{" "}
                  {compareQ.data.context_diff
                    .map((d) => `${d.field}: ${String(d.baseline_value ?? "—")} → ${String(d.current_value ?? "—")}`)
                    .join(" · ")}
                </div>
              )}
              {compareQ.data.medications_changed && compareQ.data.medications_changed.length > 0 && (
                <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5 text-[var(--foreground-muted)]">
                  <strong className="text-[var(--foreground)]">Medication state changes:</strong>{" "}
                  {compareQ.data.medications_changed
                    .map((m) => `${m.name} (${m.baseline_status} → ${m.current_status})`)
                    .join(", ")}
                </div>
              )}
              {compareQ.data.disappeared_findings && compareQ.data.disappeared_findings.length > 0 && (
                <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5 space-y-1 text-[var(--foreground-muted)]">
                  <div className="font-semibold text-[var(--foreground)]">
                    Disappeared findings breakdown
                  </div>
                  {compareQ.data.disappeared_findings.map((df, idx) => (
                    <div key={`${df.alert.id}-${idx}`}>
                      <strong className="text-[var(--foreground)]">{df.alert.title}</strong>{" "}
                      [{df.resolution_classification.replaceAll("_", " ")}] — {df.reason}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      <div>
        <h2 className="type-h2 mb-2">Prioritized alerts</h2>
        {a.alerts.length === 0 ? (
          <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-8 text-center">
            <div className="text-sm text-[var(--foreground)]">
              {a.assessment_completeness === "partial_incomplete"
                ? "Assessment incomplete — required safety evaluators did not finish; no safe-state claim can be made."
                : a.no_issue_statement}
            </div>
          </div>
        ) : (
          <div>
            {a.alerts.map((alert) => (
              <AlertCard key={alert.id} alert={alert} assessmentId={a.id} />
            ))}
          </div>
        )}
      </div>

      {a.polypharmacy_review && a.polypharmacy_review.is_polypharmacy && (
        <PolypharmacyPanel review={a.polypharmacy_review} />
      )}
    </div>
  );
}
