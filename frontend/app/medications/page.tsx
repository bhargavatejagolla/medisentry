"use client";

import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, api } from "@/lib/api";
import type { CatalogueResolutionResponse, CatalogueSearchResponse } from "@/lib/schemas";

type UnknownRecord = Record<string, unknown>;

function text(value: unknown, fallback = "Not available"): string {
  return typeof value === "string" && value.trim() ? value : fallback;
}

function list(value: unknown): string[] {
  return Array.isArray(value) ? value.map((item) => typeof item === "string" ? item : "").filter(Boolean) : [];
}

function record(value: unknown): UnknownRecord {
  return value && typeof value === "object" && !Array.isArray(value) ? value as UnknownRecord : {};
}

function message(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

function OutcomePill({ outcome }: { outcome: string }) {
  const styles: Record<string, string> = {
    confirmed_automatically: "border-emerald-500/30 bg-emerald-500/10 text-emerald-700",
    candidate: "border-blue-500/30 bg-blue-500/10 text-blue-700",
    ambiguous: "border-amber-500/30 bg-amber-500/10 text-amber-700",
    unmatched: "border-slate-500/30 bg-slate-500/10 text-slate-600",
    rejected: "border-rose-500/30 bg-rose-500/10 text-rose-700",
  };
  return (
    <span className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold ${styles[outcome] ?? styles.unmatched}`}>
      {outcome.replaceAll("_", " ")}
    </span>
  );
}

export default function MedicationIntelligencePage() {
  const [query, setQuery] = useState("");
  const [versionId, setVersionId] = useState<string>("");
  const [versions, setVersions] = useState<Array<{ id: string; version_tag: string; status: string; is_active: boolean }>>([]);
  const [reviews, setReviews] = useState<Array<{ id: string; raw_input: string; decision: string; target_type: string | null; reviewed_at: string; reason: string | null }>>([]);
  const [aliasSuggestions, setAliasSuggestions] = useState<Array<{ id: string; proposed_alias: string; alias_type: string; target_type: string; suggestion_method: string; confidence: number }>>([]);
  const [reviewNote, setReviewNote] = useState<string | null>(null);
  const [search, setSearch] = useState<CatalogueSearchResponse | null>(null);
  const [resolution, setResolution] = useState<CatalogueResolutionResponse | null>(null);
  const [detail, setDetail] = useState<UnknownRecord | null>(null);
  const [comparison, setComparison] = useState<UnknownRecord | null>(null);
  const [selectedForCompare, setSelectedForCompare] = useState<string[]>([]);
  const [busy, setBusy] = useState<"search" | "resolve" | "detail" | "compare" | "review" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void Promise.allSettled([
      api.listCatalogueVersions().then((rows) => {
        setVersions(rows);
        const active = rows.find((r) => r.is_active);
        if (active) setVersionId(active.id);
      }),
      api.listIdentityReviews().then(setReviews),
      api.listAliasSuggestions("pending").then(setAliasSuggestions),
    ]);
  }, []);

  const candidates = resolution?.catalogue_resolution.candidates ?? [];
  const selectedCandidate = resolution?.catalogue_resolution.selected_candidate ?? null;
  const selectedProductIds = useMemo(
    () => selectedForCompare.slice(0, 2),
    [selectedForCompare]
  );

  async function runSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = query.trim();
    if (!value) return;
    setBusy("search");
    setError(null);
    setReviewNote(null);
    setDetail(null);
    setComparison(null);
    setResolution(null);
    try {
      const result = await api.searchCatalogueMedications(value, 20, false, versionId || undefined);
      setSearch(result);
    } catch (err) {
      setError(message(err));
      setSearch(null);
    } finally {
      setBusy(null);
    }
  }

  async function runResolve() {
    const value = query.trim();
    if (!value) return;
    setBusy("resolve");
    setError(null);
    setReviewNote(null);
    setDetail(null);
    setComparison(null);
    try {
      setResolution(await api.resolveCatalogueMedication(value, versionId || undefined));
    } catch (err) {
      setError(message(err));
      setResolution(null);
    } finally {
      setBusy(null);
    }
  }

  async function handleIdentityDecision(
    candidate: UnknownRecord,
    decision: "confirmed" | "rejected"
  ) {
    if (!resolution) return;
    const reason = decision === "rejected"
      ? window.prompt("Reason for rejecting this candidate identity:")?.trim()
      : "Clinician confirmed candidate identity from /medications workspace";
    if (decision === "rejected" && !reason) return;
    setBusy("review");
    setError(null);
    try {
      await api.submitIdentityReview({
        raw_input: resolution.raw_input,
        decision,
        target_type: (candidate.target_type as "product" | "concept" | "ingredient") ?? "product",
        target_id: typeof candidate.target_id === "string" ? candidate.target_id : undefined,
        catalogue_version_id: resolution.catalogue_resolution.catalogue_version_id,
        resolver_outcome: resolution.catalogue_resolution.outcome,
        confidence: typeof record(candidate.confidence).calibrated_confidence === "number"
          ? (record(candidate.confidence).calibrated_confidence as number)
          : undefined,
        reason: reason || undefined,
      });
      setReviewNote(`Saved ${decision} decision for "${text(candidate.canonical_name)}".`);
      setReviews(await api.listIdentityReviews());
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(null);
    }
  }

  async function handleAliasReview(suggestionId: string, action: "approve" | "reject") {
    setBusy("review");
    setError(null);
    try {
      if (action === "approve") {
        await api.approveAliasSuggestion(suggestionId, versionId || undefined);
      } else {
        const reason = window.prompt("Reason for rejecting alias suggestion:")?.trim();
        if (!reason) {
          setBusy(null);
          return;
        }
        await api.rejectAliasSuggestion(suggestionId, reason);
      }
      setAliasSuggestions(await api.listAliasSuggestions("pending"));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(null);
    }
  }

  async function openDetail(productId: string) {
    setBusy("detail");
    setError(null);
    setDetail(null);
    try {
      setDetail(await api.getCatalogueMedication(productId));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(null);
    }
  }

  async function compareSelected() {
    if (selectedProductIds.length !== 2) return;
    setBusy("compare");
    setError(null);
    try {
      setComparison(await api.compareCatalogueProducts(selectedProductIds[0], selectedProductIds[1]));
    } catch (err) {
      setError(message(err));
      setComparison(null);
    } finally {
      setBusy(null);
    }
  }

  function toggleCompare(productId: string) {
    setSelectedForCompare((current) =>
      current.includes(productId)
        ? current.filter((id) => id !== productId)
        : current.length < 2 ? [...current, productId] : [current[1], productId]
    );
  }

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 shadow-sm sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--brand-400)]">Medication Intelligence · Phase 4</p>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight">Medication catalogue</h1>
            <p className="mt-2 text-sm leading-6 text-[var(--foreground-muted)]">
              Search the catalogue, inspect canonical product details, resolve written medication names and compare candidate products.
              Automated identity results are decision support, not clinical confirmation.
            </p>
          </div>
          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-2 text-xs text-[var(--foreground-muted)]">
            Clinician review required when uncertain
          </div>
        </div>

        <form onSubmit={runSearch} className="mt-6 flex flex-col gap-3 sm:flex-row">
          <label className="sr-only" htmlFor="medication-query">Medication name</label>
          <input
            id="medication-query"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search brand, generic, ingredient or medication name…"
            maxLength={200}
            className="h-11 min-w-0 flex-1 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 text-sm outline-none transition focus:border-[var(--primary)] focus:ring-2 focus:ring-[var(--primary)]/20"
          />
          <label className="sr-only" htmlFor="catalogue-version">Catalogue version</label>
          <select
            id="catalogue-version"
            value={versionId}
            onChange={(event) => setVersionId(event.target.value)}
            className="h-11 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 text-sm"
          >
            <option value="">Active published snapshot</option>
            {versions.map((v) => (
              <option key={v.id} value={v.id}>
                {v.version_tag} ({v.status}{v.is_active ? " · active" : ""})
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={busy !== null || !query.trim()}
            className="h-11 rounded-lg bg-[var(--primary)] px-5 text-sm font-semibold text-[var(--primary-foreground)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy === "search" ? "Searching…" : "Search catalogue"}
          </button>
          <button
            type="button"
            onClick={runResolve}
            disabled={busy !== null || !query.trim()}
            className="h-11 rounded-lg border border-[var(--border)] px-5 text-sm font-semibold hover:bg-[var(--surface-raised)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy === "resolve" ? "Resolving…" : "Resolve identity"}
          </button>
        </form>
      </section>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-700">
          <p className="font-semibold">Request could not be completed</p>
          <p className="mt-1">{error}</p>
        </div>
      )}

      {search && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div>
              <h2 className="text-lg font-semibold">Catalogue search results</h2>
              <p className="text-sm text-[var(--foreground-muted)]">{search.total} catalogue product result(s) for “{search.query}”</p>
            </div>
            {selectedForCompare.length > 0 && (
              <button
                type="button"
                onClick={() => setSelectedForCompare([])}
                className="text-xs font-medium text-[var(--foreground-muted)] underline"
              >
                Clear comparison selection
              </button>
            )}
          </div>
          {search.items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[var(--border)] p-8 text-center">
              <p className="font-medium">No catalogue products found</p>
              <p className="mt-1 text-sm text-[var(--foreground-muted)]">Try another spelling or use Resolve identity to inspect possible matches.</p>
            </div>
          ) : (
            <div className="grid gap-3">
              {search.items.map((raw, index) => {
                const item = record(raw);
                const id = text(item.product_id, `result-${index}`);
                const ingredients = Array.isArray(item.ingredients) ? item.ingredients.map((x) => {
                  const ingredient = record(x);
                  return `${text(ingredient.ingredient_name)}${ingredient.raw_strength_text ? ` · ${String(ingredient.raw_strength_text)}` : ""}`;
                }) : [];
                const selected = selectedForCompare.includes(id);
                return (
                  <article key={id} className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
                    <div className="flex flex-col justify-between gap-3 sm:flex-row">
                      <div className="min-w-0">
                        <h3 className="font-semibold">{text(item.product_name)}</h3>
                        <p className="mt-1 text-xs text-[var(--foreground-muted)]">
                          {text(item.manufacturer, "Manufacturer not recorded")} · {text(item.matched_via, "Catalogue match")}
                        </p>
                        <p className="mt-2 text-sm text-[var(--foreground-muted)]">
                          {ingredients.length ? ingredients.join(" + ") : "Composition not available"}
                        </p>
                        <p className="mt-1 text-xs text-[var(--foreground-muted)]">
                          {[item.dosage_form, item.route, item.release_characteristic].filter((x) => typeof x === "string").join(" · ") || "Formulation attributes incomplete"}
                        </p>
                      </div>
                      <div className="flex shrink-0 flex-wrap items-center gap-2">
                        <button type="button" onClick={() => toggleCompare(id)} className={`rounded-lg border px-3 py-2 text-xs font-medium ${selected ? "border-[var(--primary)] bg-[var(--primary)]/10" : "border-[var(--border)]"}`}>
                          {selected ? "Selected" : "Compare"}
                        </button>
                        <button type="button" onClick={() => openDetail(id)} className="rounded-lg border border-[var(--border)] px-3 py-2 text-xs font-medium hover:bg-[var(--surface-raised)]">
                          {busy === "detail" ? "Loading…" : "Product details"}
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface-raised)] p-3">
            <p className="text-sm text-[var(--foreground-muted)]">{selectedForCompare.length}/2 products selected for comparison</p>
            <button type="button" disabled={selectedForCompare.length !== 2 || busy !== null} onClick={compareSelected} className="rounded-lg bg-[var(--primary)] px-4 py-2 text-sm font-semibold text-[var(--primary-foreground)] disabled:opacity-50">
              {busy === "compare" ? "Comparing…" : "Compare selected products"}
            </button>
          </div>
        </section>
      )}

      {resolution && (
        <section className="space-y-4">
          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-[var(--foreground-muted)]">Resolver outcome</p>
                <div className="mt-2"><OutcomePill outcome={resolution.catalogue_resolution.outcome} /></div>
              </div>
              <span className="text-xs text-[var(--foreground-muted)]">
                Catalogue version: {resolution.catalogue_resolution.catalogue_version_id ?? "Not selected"}
              </span>
            </div>
            <p className="mt-3 text-sm leading-6">{resolution.catalogue_resolution.explanation}</p>
            {resolution.catalogue_resolution.requires_clinician_review && (
              <p className="mt-3 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-amber-800">
                Clinician identity review is required. Do not treat this result as a confirmed medication.
              </p>
            )}
          </div>
          {selectedCandidate && (
            <CandidateCard candidate={record(selectedCandidate)} title="Selected candidate" />
          )}
          <div>
            <h2 className="mb-3 text-lg font-semibold">Ranked candidates ({candidates.length})</h2>
            <div className="grid gap-3">
              {candidates.map((candidate, index) => (
                <CandidateCard
                  key={`${text(record(candidate).target_type)}-${text(record(candidate).target_id, String(index))}`}
                  candidate={record(candidate)}
                  title={`Candidate ${index + 1}`}
                  onConfirm={() => void handleIdentityDecision(record(candidate), "confirmed")}
                  onReject={() => void handleIdentityDecision(record(candidate), "rejected")}
                  busy={busy === "review"}
                />
              ))}
            </div>
          </div>
          {reviewNote && (
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs font-medium text-emerald-700">
              {reviewNote}
            </div>
          )}
          <p className="text-xs leading-5 text-[var(--foreground-muted)]">{resolution.catalogue_resolution.disclaimer}</p>
        </section>
      )}

      {(aliasSuggestions.length > 0 || reviews.length > 0) && (
        <section className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
            <h2 className="text-base font-semibold">Pending alias review queue ({aliasSuggestions.length})</h2>
            <div className="mt-3 space-y-2">
              {aliasSuggestions.length === 0 ? (
                <p className="text-xs text-[var(--foreground-muted)]">No pending alias suggestions.</p>
              ) : (
                aliasSuggestions.slice(0, 6).map((s) => (
                  <div key={s.id} className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border)] p-2.5 text-xs">
                    <div>
                      <p className="font-semibold">{s.proposed_alias}</p>
                      <p className="text-[var(--foreground-muted)]">{s.alias_type} · {s.suggestion_method} · score {s.confidence.toFixed(2)}</p>
                    </div>
                    <div className="flex gap-1.5">
                      <button type="button" disabled={busy === "review"} onClick={() => void handleAliasReview(s.id, "approve")} className="rounded border border-emerald-500/40 px-2 py-1 text-emerald-700">Approve</button>
                      <button type="button" disabled={busy === "review"} onClick={() => void handleAliasReview(s.id, "reject")} className="rounded border border-rose-500/40 px-2 py-1 text-rose-700">Reject</button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
            <h2 className="text-base font-semibold">Recent clinician identity reviews ({reviews.length})</h2>
            <div className="mt-3 space-y-2">
              {reviews.length === 0 ? (
                <p className="text-xs text-[var(--foreground-muted)]">No identity reviews recorded yet.</p>
              ) : (
                reviews.slice(0, 6).map((r) => (
                  <div key={r.id} className="rounded-lg border border-[var(--border)] p-2.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{r.raw_input}</span>
                      <span className="font-semibold uppercase tracking-wider">{r.decision}</span>
                    </div>
                    {r.reason && <p className="mt-1 text-[var(--foreground-muted)]">{r.reason}</p>}
                  </div>
                ))
              )}
            </div>
          </div>
        </section>
      )}

      {detail && (
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">Product details</h2>
            <button type="button" onClick={() => setDetail(null)} className="text-xs underline">Close</button>
          </div>
          <pre className="mt-3 max-h-96 overflow-auto rounded-lg bg-[var(--surface-raised)] p-3 text-xs leading-5">{JSON.stringify(detail, null, 2)}</pre>
        </section>
      )}

      {comparison && (
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <h2 className="text-lg font-semibold">Product comparison</h2>
          <p className="mt-2 text-sm">Outcome: <strong>{text(comparison.outcome)}</strong></p>
          <p className="mt-1 text-sm">Therapeutically interchangeable: <strong>{comparison.therapeutically_interchangeable === true ? "Yes" : comparison.therapeutically_interchangeable === false ? "No" : "Not established"}</strong></p>
          <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
            {list(comparison.differences).map((difference) => <li key={difference}>{difference}</li>)}
            {list(comparison.missing_attributes).map((attribute) => <li key={attribute}>Missing attribute: {attribute}</li>)}
          </ul>
          <p className="mt-3 text-xs text-[var(--foreground-muted)]">Product comparison does not establish clinical interchangeability or authorize substitution.</p>
        </section>
      )}
    </div>
  );
}

function CandidateCard({
  candidate,
  title,
  onConfirm,
  onReject,
  busy,
}: {
  candidate: UnknownRecord;
  title: string;
  onConfirm?: () => void;
  onReject?: () => void;
  busy?: boolean;
}) {
  const evidence = record(candidate.evidence);
  const confidence = record(candidate.confidence);
  const ingredients = list(candidate.ingredients);
  return (
    <article className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--foreground-muted)]">{title} · Rank {String(candidate.rank ?? "—")}</p>
          <h3 className="mt-1 font-semibold">{text(candidate.canonical_name)}</h3>
          <p className="mt-1 text-xs text-[var(--foreground-muted)]">{text(candidate.target_type)} · {text(evidence.match_method)} · {text(evidence.source_name)}</p>
        </div>
        <div className="text-right">
          <p className="text-xs text-[var(--foreground-muted)]">Resolver score</p>
          <p className="text-lg font-semibold tabular-nums">{typeof candidate.ranking_score === "number" ? candidate.ranking_score.toFixed(3) : "—"}</p>
        </div>
      </div>
      <p className="mt-2 text-sm text-[var(--foreground-muted)]">{ingredients.length ? ingredients.join(" + ") : "Ingredient evidence incomplete"}</p>
      <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
        <Metric label="Strength" value={text(evidence.strength_match)} />
        <Metric label="Formulation" value={text(evidence.formulation_match)} />
        <Metric label="Route" value={text(candidate.route)} />
        <Metric label="Release" value={text(candidate.release_characteristic)} />
      </div>
      {list(evidence.differences).length > 0 && (
        <ul className="mt-3 list-disc pl-5 text-xs text-amber-700">{list(evidence.differences).map((item) => <li key={item}>{item}</li>)}</ul>
      )}
      <p className="mt-3 text-xs text-[var(--foreground-muted)]">
        Evidence completeness: {typeof confidence.evidence_completeness === "number" ? confidence.evidence_completeness.toFixed(2) : "—"} · Similarity is not a calibrated probability.
      </p>
      {(onConfirm || onReject) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {onConfirm && (
            <button
              type="button"
              disabled={busy}
              onClick={onConfirm}
              className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              Confirm identity
            </button>
          )}
          {onReject && (
            <button
              type="button"
              disabled={busy}
              onClick={onReject}
              className="rounded-lg border border-rose-500/40 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-500/10 disabled:opacity-50"
            >
              Reject candidate
            </button>
          )}
        </div>
      )}
    </article>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="rounded-lg bg-[var(--surface-raised)] p-2"><p className="text-[var(--foreground-muted)]">{label}</p><p className="mt-1 font-medium">{value}</p></div>;
}
