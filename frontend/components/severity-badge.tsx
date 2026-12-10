import type { Severity } from "@/lib/schemas";
import { cn } from "@/lib/utils";

const badgeClasses: Record<Severity, string> = {
  high: "severity-badge-high",
  moderate: "severity-badge-moderate",
  low: "severity-badge-low",
  review_recommended: "severity-badge-review_recommended",
  info: "severity-badge-info",
};

const dotColors: Record<Severity, string> = {
  high: "bg-[var(--severity-high-dot)]",
  moderate: "bg-[var(--severity-moderate-dot)]",
  low: "bg-[var(--severity-low-dot)]",
  review_recommended: "bg-[var(--severity-review-dot)]",
  info: "bg-[var(--severity-info-dot)]",
};

const labels: Record<Severity, string> = {
  high: "High",
  moderate: "Moderate",
  low: "Low",
  review_recommended: "Review recommended",
  info: "Info",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-[var(--radius-pill)] px-2.5 py-0.5 text-[11px] font-semibold tracking-wide",
        badgeClasses[severity]
      )}
    >
      <span
        aria-hidden="true"
        className={cn("h-1.5 w-1.5 rounded-full", dotColors[severity])}
      />
      <span>{labels[severity]}</span>
    </span>
  );
}
