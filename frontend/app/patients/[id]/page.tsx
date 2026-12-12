"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { EmptyState } from "@/components/empty-state";
import { formatDate } from "@/lib/utils";

export default function PatientDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const id = params?.id;

  const patient = useQuery({
    queryKey: ["patient", id],
    queryFn: () => api.getPatient(id!),
    enabled: !!id,
  });

  const history = useQuery({
    queryKey: ["history", id],
    queryFn: () => api.history(id!),
    enabled: !!id,
  });

  const run = useMutation({
    mutationFn: () => api.runAssessment(id!),
    onSuccess: (a) => {
      qc.invalidateQueries({ queryKey: ["history", id] });
      router.push(`/assessments/${a.id}`);
    },
  });

  if (patient.isLoading) return <div>Loading…</div>;
  if (patient.error)
    return (
      <EmptyState
        title="Cannot load patient"
        hint={(patient.error as Error).message}
      />
    );
  const p = patient.data!;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <Link
            href="/patients"
            className="text-xs text-[var(--color-muted)] hover:text-[var(--color-text)]"
          >
            ← Back to patients
          </Link>
          <h1 className="mt-1 text-2xl font-semibold">
            Patient · {p.age ?? "?"}y
            {p.pregnant && " · pregnant"}
          </h1>
          <div className="text-sm text-[var(--color-muted)]">
            eGFR {p.egfr ?? "—"} · weight {p.weight_kg ?? "—"} kg ·{" "}
            {p.diagnoses.join(", ") || "no diagnoses on file"}
          </div>
        </div>
        <button
          onClick={() => run.mutate()}
          disabled={run.isPending}
          className="rounded bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--color-accent-hover)] disabled:opacity-50"
        >
          {run.isPending ? "Running assessment…" : "Run assessment"}
        </button>
      </div>

      {run.error && (
        <div className="rounded border border-[var(--severity-high-border)] bg-[var(--severity-high-bg)] p-3 text-sm text-[var(--severity-high-fg)]">
          {(run.error as Error).message}
        </div>
      )}

      <div>
        <h2 className="mb-2 text-lg font-semibold">Medications</h2>
        <div className="overflow-hidden rounded-xl border border-[var(--color-border)]">
          <table className="w-full text-sm">
            <thead className="bg-[var(--color-panel)] text-left text-xs uppercase tracking-wide text-[var(--color-muted)]">
              <tr>
                <th className="px-4 py-2">As entered</th>
                <th className="px-4 py-2">Resolved to</th>
                <th className="px-4 py-2">Confidence</th>
                <th className="px-4 py-2">Method</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2">Source</th>
              </tr>
            </thead>
            <tbody>
              {p.medications.map((m) => (
                <tr key={m.id} className="border-t border-[var(--color-border)]">
                  <td className="px-4 py-2">{m.original_name}</td>
                  <td className="px-4 py-2">
                    {m.resolved_med_id ? (
                      <span className="text-[var(--color-text)]">
                        {m.resolved_med_id}
                      </span>
                    ) : (
                      <span className="text-[var(--color-high)]">unresolved</span>
                    )}
                  </td>
                  <td className="px-4 py-2">
                    {m.resolution_confidence !== null
                      ? m.resolution_confidence.toFixed(2)
                      : "—"}
                    {m.resolution_ambiguity && (
                      <span className="ml-2 rounded border border-[var(--severity-moderate-border)] bg-[var(--severity-moderate-bg)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--severity-moderate-fg)]">
                        ambiguous
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2 text-[var(--color-muted)]">
                    {m.resolution_method ?? "—"}
                  </td>
                  <td className="px-4 py-2">{m.status}</td>
                  <td className="px-4 py-2 text-[var(--color-muted)]">{m.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div>
        <h2 className="mb-2 text-lg font-semibold">Assessment history</h2>
        {history.isLoading && <div>Loading…</div>}
        {history.data && history.data.length === 0 && (
          <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-panel)] p-6 text-sm text-[var(--color-muted)]">
            No assessments yet. Click Run assessment above.
          </div>
        )}
        {history.data && history.data.length > 0 && (
          <div className="space-y-2">
            {history.data.map((h) => (
              <Link
                key={h.id}
                href={`/assessments/${h.id}`}
                className="block rounded-lg border border-[var(--color-border)] bg-[var(--color-panel)] p-3 hover:border-[var(--color-accent)]"
              >
                <div className="flex items-center justify-between">
                  <div className="text-sm">
                    Assessment {h.id.slice(0, 8)} · {formatDate(h.created_at)}
                  </div>
                  <div className="text-xs text-[var(--color-muted)]">
                    {h.summary.high} high · {h.summary.moderate} moderate ·{" "}
                    {h.summary.review_recommended + h.summary.low} low
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
