import type { PolypharmacyReview } from "@/lib/schemas";

const categoryLabel: Record<string, string> = {
  duplicate_class: "Therapeutic duplication",
  renal_concern: "Renal concern",
  interaction_risk: "Interaction risk",
};

const categoryColor: Record<string, string> = {
  duplicate_class:
    "border border-[var(--status-active-border)] bg-[var(--status-active-bg)] text-[var(--status-active-fg)]",
  renal_concern:
    "border border-[var(--severity-low-border)] bg-[var(--severity-low-bg)] text-[var(--severity-low-fg)]",
  interaction_risk:
    "border border-[var(--severity-high-border)] bg-[var(--severity-high-bg)] text-[var(--severity-high-fg)]",
};

export function PolypharmacyPanel({ review }: { review: PolypharmacyReview }) {
  return (
    <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-panel)] p-5">
      <div className="mb-3 flex items-center gap-3">
        <h2 className="text-lg font-semibold">Polypharmacy review</h2>
        <span className="rounded bg-[var(--color-accent)] px-2 py-0.5 text-[11px] font-semibold uppercase text-white">
          review candidate
        </span>
      </div>

      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Active meds" value={review.active_medication_count} />
        <Stat label="Therapeutic classes" value={review.therapeutic_class_count} />
        <Stat label="Renal concerns" value={review.renal_concern_count} />
        <Stat label="Interaction alerts" value={review.interaction_alert_count} />
      </div>

      <div className="mb-4">
        <h3 className="mb-1 text-sm font-semibold">Reasoning chain</h3>
        <ol className="list-inside list-decimal space-y-1 text-sm text-[var(--color-muted)]">
          {review.reasoning_chain.map((step, i) => (
            <li key={i}>{step}</li>
          ))}
        </ol>
      </div>

      {review.deprescribing_candidates.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold">
            Deprescribing consideration list
          </h3>
          <div className="space-y-2">
            {review.deprescribing_candidates.map((c, i) => (
              <div
                key={i}
                className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg)] p-3"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${categoryColor[c.category]}`}
                  >
                    {categoryLabel[c.category]}
                  </span>
                  <span className="text-sm font-medium">{c.generic_name}</span>
                  {c.reference_ids.length > 0 && (
                    <span className="text-xs text-[var(--color-muted)]">
                      refs: {c.reference_ids.join(", ")}
                    </span>
                  )}
                </div>
                <div className="mt-1 text-sm text-[var(--color-muted)]">
                  {c.evidence}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="mt-4 rounded border border-[var(--color-border)] bg-[var(--color-bg)] p-3 text-xs text-[var(--color-muted)]">
        {review.disclaimer}
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg)] p-3">
      <div className="text-lg font-bold">{value}</div>
      <div className="text-[11px] uppercase text-[var(--color-muted)]">{label}</div>
    </div>
  );
}
