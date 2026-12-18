"use client";

import { AnimatedCounter } from "@/components/ui";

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
      ? "text-[var(--severity-high-dot)]"
      : tone === "moderate"
        ? "text-[var(--severity-moderate-dot)]"
        : tone === "muted"
          ? "text-[var(--foreground-muted)]"
          : "text-[var(--foreground)]";
  return (
    <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4 shadow-[var(--shadow-sm)] transition-colors hover:border-[var(--border-strong)]">
      <div className={`type-data text-2xl font-bold ${color}`}>
        {typeof value === "number" ? <AnimatedCounter value={value} /> : value}
      </div>
      <div className="type-overline mt-1 text-[var(--foreground-muted)]">
        {label}
      </div>
    </div>
  );
}
