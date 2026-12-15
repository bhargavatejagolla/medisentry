"use client";

import { Badge } from "@/components/ui";
import type { PrescriptionReviewEvent } from "@/lib/prescription-review-schemas";

export function ReviewHistory({ events }: { events: PrescriptionReviewEvent[] }) {
  return (
    <section className="space-y-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4">
      <h3 className="type-h3">Immutable Review Audit History</h3>
      {events.length === 0 ? (
        <p className="type-small text-[var(--foreground-muted)]">No clinician review actions recorded yet.</p>
      ) : (
        <ul className="divide-y divide-[var(--border)]">
          {events.map((ev) => (
            <li key={ev.id} className="py-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge variant="neutral">v{ev.event_version}</Badge>
                  <span className="font-semibold">{ev.event_type}</span>
                  {ev.field_name && <span>· {ev.field_name}</span>}
                </div>
                <span className="text-[var(--foreground-muted)]">
                  {ev.created_at ? new Date(ev.created_at).toLocaleString() : ""}
                </span>
              </div>
              {ev.reason && <p className="mt-1 text-[var(--foreground-muted)]">Reason: {ev.reason}</p>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
