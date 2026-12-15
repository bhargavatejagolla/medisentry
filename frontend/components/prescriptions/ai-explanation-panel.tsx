"use client";

import { useState } from "react";
import { Copy, Sparkles } from "lucide-react";
import { Badge, Button } from "@/components/ui";
import { useToast } from "@/components/feedback/toast-provider";
import type { PrescriptionExplanationOutput } from "@/lib/prescription-review-schemas";

export function AiExplanationPanel({
  explanation,
  isGenerating,
  onGenerate,
}: {
  explanation: PrescriptionExplanationOutput | null;
  isGenerating?: boolean;
  onGenerate: () => void;
}) {
  const { toast } = useToast();
  const [useful, setUseful] = useState<"yes" | "no" | null>(null);

  async function copySummary() {
    if (!explanation) return;
    try {
      await navigator.clipboard.writeText(explanation.summary);
      toast({ tone: "success", title: "Explanation copied" });
    } catch {
      toast({ tone: "error", title: "Clipboard unavailable" });
    }
  }

  return (
    <section className="space-y-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="type-h3 flex items-center gap-1.5">
            <Sparkles className="h-4 w-4" /> AI-Assisted Explanation Draft
          </h3>
          <p className="type-small text-[var(--foreground-muted)]">
            Evidence-grounded draft only; deterministic rules remain authoritative.
          </p>
        </div>
        <Button type="button" size="sm" variant="secondary" disabled={isGenerating} onClick={onGenerate}>
          {isGenerating ? "Generating…" : explanation ? "Regenerate Draft" : "Generate Explanation Draft"}
        </Button>
      </div>

      {explanation && (
        <div className="space-y-2.5 rounded border border-[var(--border)] bg-[var(--background)] p-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant="neutral">
                {explanation.generation_mode === "groq_ai" ? "AI-Generated Draft (Groq)" : "Deterministic Fallback"}
              </Badge>
              <Badge variant="neutral">{explanation.model_id}</Badge>
              <span className="text-[var(--foreground-muted)]">{explanation.prompt_version}</span>
            </div>
            <Button type="button" size="sm" variant="ghost" onClick={() => void copySummary()}>
              <Copy className="mr-1 h-3.5 w-3.5" /> Copy
            </Button>
          </div>

          <p className="text-sm">{explanation.summary}</p>

          {explanation.uncertainties.length > 0 && (
            <div>
              <span className="font-semibold">Preserved Uncertainties:</span>
              <ul className="mt-1 list-disc pl-5 text-amber-600 dark:text-amber-400">
                {explanation.uncertainties.map((u) => (
                  <li key={u}>{u}</li>
                ))}
              </ul>
            </div>
          )}

          {explanation.clinician_review_questions.length > 0 && (
            <div>
              <span className="font-semibold">Clinician Review Questions:</span>
              <ul className="mt-1 list-disc pl-5">
                {explanation.clinician_review_questions.map((q) => (
                  <li key={q}>{q}</li>
                ))}
              </ul>
            </div>
          )}

          <p className="text-[var(--foreground-muted)]">{explanation.disclaimer}</p>

          <div className="flex items-center gap-2 pt-1">
            <span className="text-[var(--foreground-muted)]">Draft helpful?</span>
            <Button type="button" size="sm" variant={useful === "yes" ? "secondary" : "ghost"} onClick={() => setUseful("yes")}>
              Useful
            </Button>
            <Button type="button" size="sm" variant={useful === "no" ? "secondary" : "ghost"} onClick={() => setUseful("no")}>
              Not useful
            </Button>
          </div>
        </div>
      )}
    </section>
  );
}
