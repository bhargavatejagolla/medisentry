import type { Severity } from "@/lib/schemas";
import { cn } from "@/lib/utils";

const styles: Record<Severity, string> = {
  high: "bg-[var(--color-high)] text-white",
  moderate: "bg-[var(--color-moderate)] text-black",
  low: "bg-[var(--color-low)] text-white",
  review_recommended: "bg-[var(--color-low)] text-white",
  info: "bg-gray-700 text-white",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={cn(
        "inline-block rounded px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide",
        styles[severity]
      )}
    >
      {severity.replace("_", " ")}
    </span>
  );
}
