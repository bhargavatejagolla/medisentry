"use client";

import { Badge, Button } from "@/components/ui";
import type { ReconciliationFinding } from "@/lib/prescription-review-schemas";

export function ReconciliationFindings({
  analysis,
  isRunning,
  onRunAnalysis,
}: {
  analysis?: { analysis_version: number; findings: ReconciliationFinding[]; created_at?: string | null } | null;
  isRunning?: boolean;
  onRunAnalysis: () => void;
}) {
  return (
    <section className="space-y-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="type-h3">Reconciliation & Discrepancy Analysis</h3>
          <p className="type-small text-[var(--foreground-muted)]">
            {analysis
              ? `Version ${analysis.analysis_version} · ${analysis.findings.length} finding(s)`
              : "Run Phase 8.5 analysis to check completeness, contradictions, duplicates, and patient history."}
          </p>
        </div>
        <Button type="button" size="sm" variant="secondary" disabled={isRunning} onClick={onRunAnalysis}>
          {isRunning ? "Analyzing…" : "Run Reconciliation Analysis"}
        </Button>
      </div>

      {analysis && analysis.findings.length > 0 && (
        <ul className="space-y-2">
          {analysis.findings.map((f) => (
            <li key={f.finding_id} className="rounded border border-[var(--border)] bg-[var(--background)] p-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-semibold">{f.finding_type}</span>
                <Badge variant="neutral">{f.evidence_status}</Badge>
                <Badge variant="neutral">{f.review_status}</Badge>
                <span className="text-[var(--foreground-muted)]">Rule: {f.rule_id}</span>
              </div>
              <p className="mt-1">{f.explanation}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
