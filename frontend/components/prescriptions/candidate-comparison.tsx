"use client";

import { Badge, Button } from "@/components/ui";

type CandidateItem = {
  rank: number;
  target_type: string;
  target_id: string;
  canonical_name: string;
  ingredients?: string[];
  dosage_form?: string | null;
  route?: string | null;
  release_characteristic?: string | null;
  match_method: string;
  differences?: string[];
  missing_attributes?: string[];
  confidence_breakdown?: { calibrated_confidence?: number };
  dimensions?: Record<string, string>;
};

export function CandidateComparison({
  candidates,
  selectedProductId,
  selectedConceptId,
  catalogueVersionId,
  disabled,
  onAction,
}: {
  candidates: CandidateItem[];
  selectedProductId?: string | null;
  selectedConceptId?: string | null;
  catalogueVersionId?: string | null;
  disabled?: boolean;
  onAction: (payload: { action: "select" | "reject" | "mark_unresolved"; target_type?: string; target_id?: string; reason?: string }) => void;
}) {
  return (
    <div className="space-y-2 rounded border border-[var(--border)] bg-[var(--surface-muted)] p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-[var(--foreground-muted)]">
          Identity Candidates {catalogueVersionId ? `· Cat ${catalogueVersionId.slice(0, 8)}` : ""}
        </span>
        {!disabled && (
          <div className="flex gap-1.5">
            <Button type="button" size="sm" variant="ghost" onClick={() => onAction({ action: "mark_unresolved", reason: "Clinician marked unresolved" })}>
              Mark Unresolved
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => onAction({ action: "reject", reason: "Clinician rejected candidates" })}>
              Reject All
            </Button>
          </div>
        )}
      </div>

      {candidates.length === 0 ? (
        <p className="text-xs text-[var(--foreground-muted)]">No catalogue candidates available for this row.</p>
      ) : (
        <ul className="space-y-2">
          {candidates.map((c) => {
            const isSelected =
              (selectedProductId && c.target_type === "product" && selectedProductId === c.target_id) ||
              (selectedConceptId && c.target_type === "concept" && selectedConceptId === c.target_id);
            const conf = c.confidence_breakdown?.calibrated_confidence;

            return (
              <li
                key={`${c.target_type}-${c.target_id}`}
                className={`rounded border p-2.5 text-xs ${isSelected ? "border-emerald-600 bg-emerald-500/10" : "border-[var(--border)] bg-[var(--background)]"}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-semibold">
                      #{c.rank} {c.canonical_name}
                    </span>{" "}
                    <Badge variant="neutral">{c.target_type}</Badge>{" "}
                    <Badge variant="neutral">{c.match_method}</Badge>
                    {conf != null && <span className="ml-2 text-[var(--foreground-muted)]">Match {(conf * 100).toFixed(0)}%</span>}
                  </div>
                  {!disabled && (
                    <Button
                      type="button"
                      size="sm"
                      variant={isSelected ? "secondary" : "primary"}
                      onClick={() =>
                        onAction({
                          action: "select",
                          target_type: c.target_type,
                          target_id: c.target_id,
                          reason: "Clinician selected candidate",
                        })
                      }
                    >
                      {isSelected ? "Selected" : "Select Candidate"}
                    </Button>
                  )}
                </div>

                <div className="mt-1.5 flex flex-wrap gap-1.5 text-[var(--foreground-muted)]">
                  {c.ingredients && c.ingredients.length > 0 && <span>Ingredients: {c.ingredients.join(", ")}</span>}
                  {c.dosage_form && <span>· Form: {c.dosage_form}</span>}
                  {c.route && <span>· Route: {c.route}</span>}
                  {c.release_characteristic && <span>· Release: {c.release_characteristic}</span>}
                </div>

                {c.differences && c.differences.length > 0 && (
                  <p className="mt-1 text-amber-600 dark:text-amber-400">Differences: {c.differences.join(" | ")}</p>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
