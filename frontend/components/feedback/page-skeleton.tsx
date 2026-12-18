import { ClinicalLoader, Skeleton } from "@/components/ui";

export function TableSkeleton({ rows = 4, label = "Loading clinical records…" }: { rows?: number; label?: string }) {
  return (
    <div className="space-y-4" aria-label="Loading table">
      <ClinicalLoader label={label} />
      <div className="space-y-2 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4">
        <Skeleton className="h-9 w-full" />
        {Array.from({ length: rows }).map((_, i) => (
          <Skeleton key={i} className="h-11 w-full" />
        ))}
      </div>
    </div>
  );
}

export function DetailSkeleton({ label = "Loading clinical details…" }: { label?: string }) {
  return (
    <div className="space-y-6" aria-label="Loading record details">
      <ClinicalLoader label={label} />
      <div className="grid grid-cols-2 gap-3.5 md:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton key={i} className="h-24 w-full rounded-[var(--radius-lg)]" />
        ))}
      </div>
      <Skeleton className="h-56 w-full rounded-[var(--radius-lg)]" />
    </div>
  );
}
