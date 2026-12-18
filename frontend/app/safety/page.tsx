"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldAlert, Trash2, BookOpen, CheckCircle2, Search } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type {
  DuplicateEvaluationResponse,
  InteractionEvaluationResponse,
  RenalEvaluationResponse,
} from "@/lib/schemas";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui";
import { SeverityBadge } from "@/components/severity-badge";
import { useToast } from "@/components/feedback/toast-provider";

interface MedicationDraft {
  id: string;
  name: string;
  ingredientsText: string;
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  return error instanceof Error ? error.message : "Request failed.";
}

export default function SafetyIntelligencePage() {
  const qc = useQueryClient();
  const { toast } = useToast();

  // Interactive Interaction Intelligence state
  const [medications, setMedications] = useState<MedicationDraft[]>([
    { id: "m1", name: "Warfarin 5mg", ingredientsText: "" },
    { id: "m2", name: "Ibuprofen 400mg", ingredientsText: "" },
  ]);
  const [egfrInput, setEgfrInput] = useState<string>("");
  const [evaluation, setEvaluation] = useState<InteractionEvaluationResponse | null>(null);
  const [dupEvaluation, setDupEvaluation] = useState<DuplicateEvaluationResponse | null>(null);
  const [renalEvaluation, setRenalEvaluation] = useState<RenalEvaluationResponse | null>(null);

  // Evidence Explorer filters
  const [evidenceSearch, setEvidenceSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("");

  const sourcesQuery = useQuery({
    queryKey: ["clinical-sources"],
    queryFn: () => api.listClinicalSources(),
  });

  const evidenceQuery = useQuery({
    queryKey: ["clinical-evidence", statusFilter, evidenceSearch],
    queryFn: () =>
      api.listClinicalEvidence({
        review_status: statusFilter || undefined,
        q: evidenceSearch.trim() || undefined,
        limit: 100,
      }),
  });

  const evaluateMutation = useMutation({
    mutationFn: async () => {
      const payload = medications
        .map((m) => ({
          name: m.name.trim(),
          ingredients: m.ingredientsText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }))
        .filter((m) => m.name.length > 0);
      const parsedEgfr = egfrInput.trim() ? Number(egfrInput.trim()) : null;
      const [interactions, duplicates, renal] = await Promise.all([
        api.evaluateInteractions(payload),
        api.evaluateDuplicates(payload),
        api.evaluateRenalSafety(payload, {
          egfr: parsedEgfr !== null && !Number.isNaN(parsedEgfr) ? parsedEgfr : null,
        }),
      ]);
      return { interactions, duplicates, renal };
    },
    onSuccess: ({ interactions, duplicates, renal }) => {
      setEvaluation(interactions);
      setDupEvaluation(duplicates);
      setRenalEvaluation(renal);
      toast({
        tone: "success",
        title: "Safety evaluation complete",
        description: `${interactions.findings.length} interaction, ${duplicates.findings.length} duplicate, and ${renal.findings.length} renal finding(s) across ${interactions.expanded_medications.length} medication entries.`,
      });
    },
    onError: (err) => {
      toast({
        tone: "error",
        title: "Evaluation failed",
        description: errorMessage(err),
      });
    },
  });

  const approveMutation = useMutation({
    mutationFn: (evidenceId: string) => api.approveClinicalEvidence(evidenceId),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ["clinical-evidence"] });
      toast({
        tone: "success",
        title: "Evidence approved",
        description: `${updated.evidence_code} is now active for clinical rules.`,
      });
    },
    onError: (err) => {
      toast({
        tone: "error",
        title: "Could not approve evidence",
        description: errorMessage(err),
      });
    },
  });

  const addMedication = () => {
    setMedications((prev) => [
      ...prev,
      { id: `m-${Date.now()}`, name: "", ingredientsText: "" },
    ]);
  };

  const removeMedication = (id: string) => {
    setMedications((prev) => (prev.length > 1 ? prev.filter((m) => m.id !== id) : prev));
  };

  const updateMedication = (id: string, field: "name" | "ingredientsText", value: string) => {
    setMedications((prev) =>
      prev.map((m) => (m.id === id ? { ...m, [field]: value } : m))
    );
  };

  const hasValidInput = medications.some((m) => m.name.trim().length > 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-[var(--primary)]">
            <ShieldAlert className="h-3.5 w-3.5" />
            Phase 5 · Clinical Safety Intelligence
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--foreground)]">
            Interaction & Evidence Intelligence
          </h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Ingredient-aware drug–drug interaction evaluation backed by governed clinical sources and reviewable evidence records.
          </p>
        </div>
      </div>

      {/* Section 1: Ingredient-Aware Interaction Evaluator */}
      <Card>
        <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>Ingredient-Aware Interaction Evaluator</CardTitle>
            <p className="mt-1 text-xs text-[var(--muted)]">
              Enter brand names, generic names, or combination products. Ingredients are expanded per entry; same-product components never self-interact.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button type="button" variant="outline" size="sm" onClick={addMedication}>
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              Add medication
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={!hasValidInput || evaluateMutation.isPending}
              onClick={() => evaluateMutation.mutate()}
            >
              {evaluateMutation.isPending ? "Evaluating…" : "Evaluate interactions"}
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3">
            <label
              htmlFor="safety-egfr-input"
              className="text-xs font-medium text-[var(--foreground)]"
            >
              Optional Patient eGFR (mL/min/1.73m²):
            </label>
            <Input
              id="safety-egfr-input"
              type="number"
              min={0}
              max={250}
              className="w-40"
              value={egfrInput}
              onChange={(e) => setEgfrInput(e.target.value)}
              placeholder="Leave blank if unknown"
            />
          </div>
          <div className="space-y-2.5">
            {medications.map((med, idx) => (
              <div
                key={med.id}
                className="grid grid-cols-1 gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3 sm:grid-cols-12 sm:items-center"
              >
                <div className="sm:col-span-5">
                  <label className="mb-1 block text-[11px] font-medium text-[var(--muted)]">
                    Medication #{idx + 1} (brand or generic)
                  </label>
                  <Input
                    value={med.name}
                    onChange={(e) => updateMedication(med.id, "name", e.target.value)}
                    placeholder="e.g., Augmentin 625, Warfarin 5mg, Ecosprin"
                  />
                </div>
                <div className="sm:col-span-6">
                  <label className="mb-1 block text-[11px] font-medium text-[var(--muted)]">
                    Optional explicit ingredients (comma-separated override)
                  </label>
                  <Input
                    value={med.ingredientsText}
                    onChange={(e) => updateMedication(med.id, "ingredientsText", e.target.value)}
                    placeholder="Leave blank to resolve from catalogue (e.g., amoxicillin, clavulanic acid)"
                  />
                </div>
                <div className="flex justify-end sm:col-span-1 sm:pt-5">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={medications.length <= 1}
                    onClick={() => removeMedication(med.id)}
                    aria-label={`Remove medication ${idx + 1}`}
                  >
                    <Trash2 className="h-4 w-4 text-[var(--muted)]" />
                  </Button>
                </div>
              </div>
            ))}
          </div>

          {evaluation && (
            <div className="space-y-4 border-t border-[var(--border)] pt-4">
              <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3 text-xs text-[var(--muted)]">
                <strong className="text-[var(--foreground)]">Clinical safeguard:</strong>{" "}
                {evaluation.disclaimer}
              </div>

              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--muted)]">
                  Expanded Active Ingredients ({evaluation.expanded_medications.length})
                </h3>
                <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                  {evaluation.expanded_medications.map((exp) => (
                    <div
                      key={`${exp.entry_index}-${exp.original_name}`}
                      className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-2)] p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-[var(--foreground)]">
                          {exp.original_name}
                        </span>
                        <Badge
                          variant={
                            exp.is_unresolved ||
                            exp.is_ambiguous ||
                            exp.resolution_method === "user_supplied_unverified"
                              ? "warning"
                              : "success"
                          }
                        >
                          {exp.is_unresolved
                            ? "Unresolved"
                            : exp.resolution_method === "user_supplied_unverified"
                              ? "Unverified (user-supplied)"
                              : `Confidence ${exp.identity_confidence.toFixed(2)}`}
                        </Badge>
                      </div>
                      <div className="mt-1.5 text-[var(--muted)]">
                        Ingredients:{" "}
                        {exp.ingredients.length > 0 ? (
                          <span className="font-medium text-[var(--foreground)]">
                            {exp.ingredients.join(", ")}
                          </span>
                        ) : (
                          <span>None resolved ({exp.resolution_method})</span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--muted)]">
                  Supported Interaction Findings ({evaluation.findings.length})
                </h3>
                {evaluation.findings.length === 0 ? (
                  <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-4 text-sm text-[var(--muted)]">
                    No supported drug–drug interaction rules matched the evaluated ingredients.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {evaluation.findings.map((f, idx) => (
                      <div
                        key={`${f.rule_id}-${f.ingredient_a}-${f.ingredient_b}-${idx}`}
                        className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-2)] p-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <SeverityBadge severity={f.severity} />
                            <span className="font-semibold text-[var(--foreground)]">
                              {f.involved_medication_names.join(" + ")} ({f.ingredient_a} + {f.ingredient_b})
                            </span>
                          </div>
                          <div className="flex items-center gap-2 text-xs text-[var(--muted)]">
                            <span>Rule {f.rule_code}</span>
                            {f.uncertainty && <Badge variant="warning">Identity uncertainty</Badge>}
                          </div>
                        </div>

                        <div className="mt-3 grid grid-cols-1 gap-2 text-xs text-[var(--muted)] md:grid-cols-2">
                          <div>
                            <strong className="text-[var(--foreground)]">Clinical rationale:</strong>{" "}
                            {f.explanation}
                          </div>
                          {f.mechanism && (
                            <div>
                              <strong className="text-[var(--foreground)]">Mechanism:</strong>{" "}
                              {f.mechanism}
                            </div>
                          )}
                          <div>
                            <strong className="text-[var(--foreground)]">Suggested action:</strong>{" "}
                            {f.suggested_action}
                          </div>
                          <div>
                            <strong className="text-[var(--foreground)]">Limitations:</strong>{" "}
                            {f.limitations}
                          </div>
                        </div>

                        {f.evidence_records.length > 0 && (
                          <div className="mt-3 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-1)] p-2.5 text-xs">
                            <div className="mb-1 font-medium text-[var(--foreground)]">
                              Governed evidence
                            </div>
                            <ul className="space-y-1 text-[var(--muted)]">
                              {f.evidence_records.map((ev) => (
                                <li key={ev.evidence_id}>
                                  <strong className="text-[var(--foreground)]">{ev.source_name}</strong>{" "}
                                  ({ev.locator}, {ev.evidence_quality}): {ev.summary_text}
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--muted)]">
                  Duplicate Therapy & Dose Review Findings ({dupEvaluation?.findings.length ?? 0})
                </h3>
                {!dupEvaluation || dupEvaluation.findings.length === 0 ? (
                  <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-4 text-sm text-[var(--muted)]">
                    No duplicate ingredient, combination overlap, or therapeutic class duplication detected.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {dupEvaluation.findings.map((d) => (
                      <div
                        key={d.finding_id}
                        className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-2)] p-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <SeverityBadge severity={d.severity} />
                            <span className="font-semibold text-[var(--foreground)]">
                              {d.involved_medication_names.join(" + ")}
                            </span>
                            <Badge variant="neutral">
                              {d.duplicate_category.replaceAll("_", " ")}
                            </Badge>
                            {d.is_intentional_combination_candidate && (
                              <Badge variant="success">Intentional combination candidate</Badge>
                            )}
                          </div>
                          <div className="flex items-center gap-2 text-xs text-[var(--muted)]">
                            <span>Rule {d.rule_code}</span>
                            {d.uncertainty && <Badge variant="warning">Identity uncertainty</Badge>}
                          </div>
                        </div>

                        <div className="mt-3 grid grid-cols-1 gap-2 text-xs text-[var(--muted)] md:grid-cols-2">
                          <div>
                            <strong className="text-[var(--foreground)]">Clinical rationale:</strong>{" "}
                            {d.explanation}
                          </div>
                          <div>
                            <strong className="text-[var(--foreground)]">Suggested action:</strong>{" "}
                            {d.suggested_action}
                          </div>
                          {d.strengths_detected.length > 0 && (
                            <div>
                              <strong className="text-[var(--foreground)]">Strengths detected:</strong>{" "}
                              {d.strengths_detected.join(", ")}
                            </div>
                          )}
                          {d.estimated_total_daily_mg !== null && d.daily_limit_mg !== null && (
                            <div>
                              <strong className="text-[var(--foreground)]">Estimated daily dose:</strong>{" "}
                              {d.estimated_total_daily_mg} mg/day (ceiling {d.daily_limit_mg} mg/day)
                            </div>
                          )}
                          <div>
                            <strong className="text-[var(--foreground)]">Limitations:</strong>{" "}
                            {d.limitations}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--muted)]">
                  Renal & Dose Safety Findings ({renalEvaluation?.findings.length ?? 0})
                </h3>
                {!renalEvaluation || renalEvaluation.findings.length === 0 ? (
                  <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-4 text-sm text-[var(--muted)]">
                    No renal contraindication or dose adjustment findings for the provided eGFR and ingredients.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {renalEvaluation.findings.map((r) => (
                      <div
                        key={r.finding_id}
                        className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-2)] p-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <SeverityBadge severity={r.severity} />
                            <span className="font-semibold text-[var(--foreground)]">
                              {r.medication_name} ({r.ingredient})
                            </span>
                            <Badge variant="neutral">
                              {r.renal_category.replaceAll("_", " ")}
                            </Badge>
                            {r.egfr_is_stale && (
                              <Badge variant="warning">Stale eGFR</Badge>
                            )}
                          </div>
                          <div className="flex items-center gap-2 text-xs text-[var(--muted)]">
                            <span>Rule {r.rule_code}</span>
                            {r.uncertainty && <Badge variant="warning">Uncertainty</Badge>}
                          </div>
                        </div>

                        <div className="mt-3 grid grid-cols-1 gap-2 text-xs text-[var(--muted)] md:grid-cols-2">
                          <div>
                            <strong className="text-[var(--foreground)]">Clinical rationale:</strong>{" "}
                            {r.explanation}
                          </div>
                          <div>
                            <strong className="text-[var(--foreground)]">Suggested action:</strong>{" "}
                            {r.suggested_action}
                          </div>
                          <div>
                            <strong className="text-[var(--foreground)]">Limitations:</strong>{" "}
                            {r.limitations}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Section 2: Clinical Sources & Evidence Explorer */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <BookOpen className="h-4 w-4 text-[var(--accent)]" />
              Clinical Sources
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {sourcesQuery.isLoading && (
              <p className="text-xs text-[var(--muted)]">Loading clinical sources…</p>
            )}
            {sourcesQuery.isError && (
              <p className="text-xs text-[var(--danger)]">
                {errorMessage(sourcesQuery.error)}
              </p>
            )}
            {sourcesQuery.data?.map((src) => (
              <div
                key={src.source_id}
                className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[var(--foreground)]">
                    {src.source_name}
                  </span>
                  <Badge variant={src.review_status === "approved" ? "success" : "warning"}>
                    {src.review_status}
                  </Badge>
                </div>
                <div className="mt-1 text-[var(--muted)]">
                  {src.organization} · {src.source_type}
                  {src.publication_version ? ` · v${src.publication_version}` : ""}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <CardTitle>Governed Evidence Registry</CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative w-48">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[var(--muted)]" />
                <Input
                  className="pl-8"
                  value={evidenceSearch}
                  onChange={(e) => setEvidenceSearch(e.target.value)}
                  placeholder="Search evidence…"
                />
              </div>
              <select
                aria-label="Filter evidence by review status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="h-9 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] px-2.5 text-xs text-[var(--foreground)]"
              >
                <option value="">All statuses</option>
                <option value="approved">Approved</option>
                <option value="draft">Draft</option>
                <option value="retired">Retired</option>
              </select>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {evidenceQuery.isLoading && (
              <p className="text-xs text-[var(--muted)]">Loading evidence records…</p>
            )}
            {evidenceQuery.isError && (
              <p className="text-xs text-[var(--danger)]">
                {errorMessage(evidenceQuery.error)}
              </p>
            )}
            {evidenceQuery.data && evidenceQuery.data.length === 0 && (
              <p className="text-xs text-[var(--muted)]">
                No evidence records matched your filter.
              </p>
            )}
            {evidenceQuery.data?.map((ev) => (
              <div
                key={ev.evidence_id}
                className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-[var(--foreground)]">
                      {ev.evidence_code}
                    </span>
                    <Badge
                      variant={
                        ev.review_status === "approved"
                          ? "success"
                          : ev.review_status === "draft"
                            ? "warning"
                            : "neutral"
                      }
                    >
                      {ev.review_status}
                    </Badge>
                    <Badge variant="neutral">{ev.evidence_quality}</Badge>
                    {ev.freshness_status && (
                      <Badge
                        variant={
                          ev.freshness_status === "current"
                            ? "success"
                            : ev.freshness_status === "expired" ||
                                ev.freshness_status === "retired"
                              ? "danger"
                              : "warning"
                        }
                      >
                        {ev.freshness_status.replace("_", " ")}
                      </Badge>
                    )}
                  </div>
                  {ev.review_status === "draft" && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={approveMutation.isPending}
                      onClick={() => approveMutation.mutate(ev.evidence_id)}
                    >
                      <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
                      Approve
                    </Button>
                  )}
                </div>

                <p className="mt-2 text-[var(--foreground)]">{ev.summary_text}</p>
                <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[var(--muted)]">
                  <span>
                    <strong className="text-[var(--foreground)]">Source:</strong>{" "}
                    {ev.source_name} ({ev.locator})
                  </span>
                  {ev.applicable_concepts.length > 0 && (
                    <span>
                      <strong className="text-[var(--foreground)]">Concepts:</strong>{" "}
                      {ev.applicable_concepts.join(", ")}
                    </span>
                  )}
                </div>
                {ev.limitations && (
                  <div className="mt-1 text-[var(--muted)]">
                    <strong className="text-[var(--foreground)]">Limitations:</strong>{" "}
                    {ev.limitations}
                  </div>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
