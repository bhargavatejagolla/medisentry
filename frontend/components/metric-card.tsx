export function MetricCard({
  label,
  value,
  tone = "default",
}: {
  label: string;
  value: number | string;
  tone?: "default" | "high" | "moderate" | "muted";
}) {
  const color =
    tone === "high"
      ? "text-[var(--color-high)]"
      : tone === "moderate"
        ? "text-[var(--color-moderate)]"
        : tone === "muted"
          ? "text-[var(--color-muted)]"
          : "text-[var(--color-text)]";
  return (
    <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-panel)] p-4">
      <div className={`text-2xl font-bold ${color}`}>{value}</div>
      <div className="mt-1 text-xs uppercase tracking-wide text-[var(--color-muted)]">
        {label}
      </div>
    </div>
  );
}
