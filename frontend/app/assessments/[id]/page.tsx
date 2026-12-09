"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { AlertCard } from "@/components/alert-card";
import { MetricCard } from "@/components/metric-card";
import { EmptyState } from "@/components/empty-state";
import { PolypharmacyPanel } from "@/components/polypharmacy-panel";

export default function AssessmentPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;

  const q = useQuery({
    queryKey: ["assessment", id],
    queryFn: () => api.getAssessment(id!),
    enabled: !!id,
  });

  if (q.isLoading) return <div>Loading…</div>;
  if (q.error)
    return (
      <EmptyState
        title="Cannot load assessment"
        hint={(q.error as Error).message}
      />
    );

  const a = q.data!;
  const s = a.summary;

  return (
    <div className="space-y-6">
      <div>
        <Link
          href={`/patients/${a.patient_id}`}
          className="text-xs text-[var(--color-muted)] hover:text-[var(--color-text)]"
        >
          ← Back to patient
        </Link>
        <h1 className="mt-1 text-2xl font-semibold">
          Assessment {a.id.slice(0, 8)}
        </h1>
        <div className="text-sm text-[var(--color-muted)]">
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

      <div className="rounded border border-[var(--color-border)] bg-[var(--color-panel)] p-3 text-xs text-[var(--color-muted)]">
        {a.disclaimer}
      </div>

      <div>
        <h2 className="mb-2 text-lg font-semibold">Prioritized alerts</h2>
        {a.alerts.length === 0 ? (
          <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-panel)] p-8 text-center">
            <div className="text-sm text-[var(--color-text)]">
              {a.no_issue_statement}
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
