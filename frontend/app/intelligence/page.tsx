"use client";

import { useCallback, useEffect, useState } from "react";
import { z } from "zod";
import { ApiError, apiRequest } from "@/lib/api";

const EvidenceSourceSchema = z.object({
  source_id: z.string(),
  source_type: z.string(),
  source_name: z.string(),
  publisher: z.string(),
  version: z.string(),
  effective_from: z.string().nullable().optional(),
  effective_until: z.string().nullable().optional(),
  jurisdiction: z.string(),
  applicable_population: z.string(),
  status: z.string(),
  superseded_by: z.string().nullable().optional(),
});

const FeedbackEventSchema = z.object({
  feedback_id: z.string(),
  query_text: z.string(),
  decision: z.string(),
  reason_code: z.string(),
  model_version: z.string(),
  catalogue_version: z.string(),
  approval_status: z.string(),
});

const ModelEntrySchema = z.object({
  model_id: z.string(),
  version: z.string(),
  algorithm: z.string(),
  status: z.string(),
  artifact_sha256: z.string(),
  approver_id: z.string().nullable().optional(),
  rollback_target: z.string().nullable().optional(),
});

const ModelsResponseSchema = z.object({
  deployed_model: z.string().nullable().optional(),
  total_models_registered: z.number(),
  counters: z.record(z.string(), z.number()),
  models: z.array(ModelEntrySchema).optional(),
});

const GraphQueryResponseSchema = z.object({
  graph_version: z.string(),
  node_count: z.number(),
  edge_count: z.number(),
  matches: z.array(
    z.object({
      edge_id: z.string(),
      source_node_id: z.string(),
      relation_type: z.string(),
      target_node_id: z.string(),
      evidence_ref: z.string(),
    })
  ),
});

const AnalyzeResponseSchema = z.object({
  raw_input: z.string(),
  component_status: z.record(z.string(), z.string()),
  fallback_reasons: z.array(z.string()),
  review_required: z.boolean(),
  ambiguity_status: z.string(),
  ambiguity_reason: z.string().nullable().optional(),
  resolver_ml_disagreement: z.boolean().optional(),
  catalogue_provenance: z.array(z.record(z.string(), z.string())).optional(),
  evidence_references: z.array(z.record(z.string(), z.string())),
  conflicts: z.array(
    z.object({
      attribute: z.string(),
      severity: z.string(),
      message: z.string(),
    })
  ),
});

type EvidenceSource = z.infer<typeof EvidenceSourceSchema>;
type FeedbackEvent = z.infer<typeof FeedbackEventSchema>;
type ModelsResponse = z.infer<typeof ModelsResponseSchema>;
type GraphQueryResponse = z.infer<typeof GraphQueryResponseSchema>;
type AnalyzeResponse = z.infer<typeof AnalyzeResponseSchema>;

export default function IntelligencePage() {
  const [queryText, setQueryText] = useState("Augmentin 625 Tablet");
  const [jurisdiction, setJurisdiction] = useState("IN");
  const [population, setPopulation] = useState("general");
  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);
  const [analysisErr, setAnalysisErr] = useState<string | null>(null);

  const [graphTerm, setGraphTerm] = useState("amoxicillin");
  const [graphData, setGraphData] = useState<GraphQueryResponse | null>(null);
  const [graphErr, setGraphErr] = useState<string | null>(null);

  const [sources, setSources] = useState<EvidenceSource[]>([]);
  const [sourcesErr, setSourcesErr] = useState<string | null>(null);

  const [feedback, setFeedback] = useState<FeedbackEvent[]>([]);
  const [feedbackErr, setFeedbackErr] = useState<string | null>(null);

  const [modelsResp, setModelsResp] = useState<ModelsResponse | null>(null);
  const [modelsErr, setModelsErr] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const loadGovernance = useCallback(async () => {
    try {
      const s = await apiRequest("/medications/intelligence/evidence/sources", z.array(EvidenceSourceSchema));
      setSources(s);
      setSourcesErr(null);
    } catch (e) {
      setSourcesErr(e instanceof ApiError ? e.detail : "Failed to load evidence sources.");
    }

    try {
      const f = await apiRequest("/medications/intelligence/feedback", z.array(FeedbackEventSchema));
      setFeedback(f);
      setFeedbackErr(null);
    } catch (e) {
      setFeedbackErr(e instanceof ApiError ? e.detail : "Feedback audit requires audit.read permission.");
    }

    try {
      const m = await apiRequest("/medications/intelligence/models", ModelsResponseSchema);
      setModelsResp(m);
      setModelsErr(null);
    } catch (e) {
      setModelsErr(e instanceof ApiError ? e.detail : "Model governance requires audit.read permission.");
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => loadGovernance());
  }, [loadGovernance]);

  async function runAnalysis() {
    setAnalysisErr(null);
    try {
      const res = await apiRequest("/medications/intelligence/analyze", AnalyzeResponseSchema, {
        method: "POST",
        body: JSON.stringify({
          raw_text: queryText,
          jurisdiction,
          applicable_population: population,
        }),
      });
      setAnalysis(res);
    } catch (e) {
      setAnalysisErr(e instanceof ApiError ? e.detail : "Analysis failed.");
    }
  }

  async function runGraphQuery() {
    setGraphErr(null);
    try {
      const res = await apiRequest(
        `/medications/intelligence/graph/query?q=${encodeURIComponent(graphTerm)}`,
        GraphQueryResponseSchema
      );
      setGraphData(res);
    } catch (e) {
      setGraphErr(e instanceof ApiError ? e.detail : "Graph query failed.");
    }
  }

  async function handleFeedbackDecision(feedbackId: string, action: "approve" | "dispute") {
    setActionMsg(null);
    try {
      await apiRequest(`/medications/intelligence/feedback/${encodeURIComponent(feedbackId)}/${action}`, FeedbackEventSchema, {
        method: "POST",
        body: JSON.stringify({ reason: `Clinician ${action} via /intelligence workspace` }),
      });
      setActionMsg(`Feedback ${feedbackId} marked as ${action}d.`);
      await loadGovernance();
    } catch (e) {
      setActionMsg(e instanceof ApiError ? e.detail : `Failed to ${action} feedback.`);
    }
  }

  async function handleModelAction(modelId: string, version: string, action: "approve" | "deploy") {
    setActionMsg(null);
    try {
      await apiRequest(
        `/medications/intelligence/models/${encodeURIComponent(modelId)}/${encodeURIComponent(version)}/${action}`,
        ModelEntrySchema,
        { method: "POST" }
      );
      setActionMsg(`Model ${modelId}:${version} ${action}d.`);
      await loadGovernance();
    } catch (e) {
      setActionMsg(e instanceof ApiError ? e.detail : `Failed to ${action} model.`);
    }
  }

  async function handleRollback() {
    setActionMsg(null);
    try {
      const res = await apiRequest("/medications/intelligence/models/rollback", ModelEntrySchema, {
        method: "POST",
      });
      setActionMsg(`Rolled back deployed model to ${res.model_id}:${res.version}.`);
      await loadGovernance();
    } catch (e) {
      setActionMsg(e instanceof ApiError ? e.detail : "Rollback failed.");
    }
  }

  return (
    <main className="mx-auto max-w-7xl space-y-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Medication Intelligence & Governance</h1>
          <p className="text-sm text-[var(--color-muted)]">
            Evidence-grounded analysis, knowledge graph inspection, feedback review, and signed model governance.
          </p>
        </div>
        <button
          onClick={() => void loadGovernance()}
          className="rounded border border-[var(--color-border)] px-3 py-1.5 text-sm hover:bg-[var(--color-panel)]"
        >
          Refresh Governance State
        </button>
      </div>

      {actionMsg && (
        <div className="rounded border border-[var(--color-border)] bg-[var(--color-panel)] p-3 text-sm">
          {actionMsg}
        </div>
      )}

      <section className="rounded border border-[var(--color-border)] bg-[var(--color-panel)] p-4 space-y-3">
        <h2 className="text-lg font-medium">1. Unified Intelligence Analyzer</h2>
        <div className="flex flex-wrap gap-2">
          <input
            value={queryText}
            onChange={(e) => setQueryText(e.target.value)}
            placeholder="Medication text (e.g. Augmentin 625 Tablet)"
            className="min-w-[260px] flex-1 rounded border border-[var(--color-border)] bg-transparent px-3 py-1.5 text-sm"
          />
          <input
            value={jurisdiction}
            onChange={(e) => setJurisdiction(e.target.value)}
            placeholder="Jurisdiction (IN)"
            className="w-24 rounded border border-[var(--color-border)] bg-transparent px-3 py-1.5 text-sm"
          />
          <input
            value={population}
            onChange={(e) => setPopulation(e.target.value)}
            placeholder="Population (general)"
            className="w-32 rounded border border-[var(--color-border)] bg-transparent px-3 py-1.5 text-sm"
          />
          <button
            onClick={() => void runAnalysis()}
            className="rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700"
          >
            Analyze
          </button>
        </div>
        {analysisErr && <p className="text-sm text-red-400">{analysisErr}</p>}
        {analysis && (
          <div className="space-y-2 text-sm">
            <div className="flex flex-wrap gap-3">
              <span>Ambiguity: <strong>{analysis.ambiguity_status}</strong></span>
              <span>Review required: <strong>{analysis.review_required ? "Yes" : "No"}</strong></span>
              <span>Resolver/ML disagreement: <strong>{analysis.resolver_ml_disagreement ? "Yes" : "No"}</strong></span>
            </div>
            <div className="text-xs text-[var(--color-muted)]">
              Components: {Object.entries(analysis.component_status).map(([k, v]) => `${k}=${v}`).join(" · ")}
            </div>
            {analysis.fallback_reasons.length > 0 && (
              <div className="rounded border border-amber-500/40 bg-amber-500/10 p-2 text-xs">
                Fallbacks / Warnings: {analysis.fallback_reasons.join(" | ")}
              </div>
            )}
            <div className="grid gap-3 md:grid-cols-2">
              <div className="rounded border border-[var(--color-border)] p-2">
                <div className="font-medium mb-1">Clinical Evidence References ({analysis.evidence_references.length})</div>
                {analysis.evidence_references.length === 0 ? (
                  <p className="text-xs text-[var(--color-muted)]">No approved clinical evidence available for this query.</p>
                ) : (
                  <ul className="space-y-1 text-xs">
                    {analysis.evidence_references.map((ev, i) => (
                      <li key={i}>{ev.citation_label ?? ev.source_id} ({ev.source_id} v{ev.version})</li>
                    ))}
                  </ul>
                )}
              </div>
              <div className="rounded border border-[var(--color-border)] p-2">
                <div className="font-medium mb-1">Catalogue Provenance ({analysis.catalogue_provenance?.length ?? 0})</div>
                {!analysis.catalogue_provenance || analysis.catalogue_provenance.length === 0 ? (
                  <p className="text-xs text-[var(--color-muted)]">No catalogue provenance edges matched.</p>
                ) : (
                  <ul className="space-y-1 text-xs">
                    {analysis.catalogue_provenance.map((cp, i) => (
                      <li key={i}>{cp.relation_type}: {cp.evidence_ref}</li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
        )}
      </section>

      <section className="rounded border border-[var(--color-border)] bg-[var(--color-panel)] p-4 space-y-3">
        <h2 className="text-lg font-medium">2. Knowledge Graph & Relationship Inspection</h2>
        <div className="flex gap-2">
          <input
            value={graphTerm}
            onChange={(e) => setGraphTerm(e.target.value)}
            placeholder="Ingredient or concept term"
            className="flex-1 rounded border border-[var(--color-border)] bg-transparent px-3 py-1.5 text-sm"
          />
          <button
            onClick={() => void runGraphQuery()}
            className="rounded border border-[var(--color-border)] px-4 py-1.5 text-sm hover:bg-white/5"
          >
            Query Graph
          </button>
        </div>
        {graphErr && <p className="text-sm text-red-400">{graphErr}</p>}
        {graphData && (
          <div className="text-sm space-y-1">
            <div className="text-xs text-[var(--color-muted)]">
              Version: {graphData.graph_version} · Nodes: {graphData.node_count} · Edges: {graphData.edge_count}
            </div>
            {graphData.edge_count === 0 ? (
              <p className="text-xs text-amber-400">Catalogue graph is currently empty (0 edges). Seed catalogue data to populate relationships.</p>
            ) : graphData.matches.length === 0 ? (
              <p className="text-xs text-[var(--color-muted)]">No matching graph relationships found for &quot;{graphTerm}&quot;.</p>
            ) : (
              <ul className="space-y-1 text-xs">
                {graphData.matches.map((m) => (
                  <li key={m.edge_id}>{m.source_node_id} --[{m.relation_type}]--&gt; {m.target_node_id} ({m.evidence_ref})</li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>

      <section className="rounded border border-[var(--color-border)] bg-[var(--color-panel)] p-4 space-y-3">
        <h2 className="text-lg font-medium">3. Evidence Registry & Provenance</h2>
        {sourcesErr ? (
          <p className="text-sm text-red-400">{sourcesErr}</p>
        ) : sources.length === 0 ? (
          <p className="text-sm text-[var(--color-muted)]">No evidence sources registered yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--color-border)] text-[var(--color-muted)]">
                  <th className="py-1.5 pr-3">Source</th>
                  <th className="py-1.5 pr-3">Version</th>
                  <th className="py-1.5 pr-3">Jurisdiction / Pop</th>
                  <th className="py-1.5 pr-3">Effective / Expiry</th>
                  <th className="py-1.5">Status</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((s) => (
                  <tr key={`${s.source_id}:${s.version}`} className="border-b border-[var(--color-border)]/40">
                    <td className="py-1.5 pr-3 font-medium">{s.source_name} ({s.source_id})</td>
                    <td className="py-1.5 pr-3">{s.version}</td>
                    <td className="py-1.5 pr-3">{s.jurisdiction} / {s.applicable_population}</td>
                    <td className="py-1.5 pr-3">{s.effective_from ?? "none"} → {s.effective_until ?? "none"}</td>
                    <td className="py-1.5">{s.status}{s.superseded_by ? ` (→ ${s.superseded_by})` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="rounded border border-[var(--color-border)] bg-[var(--color-panel)] p-4 space-y-3">
        <h2 className="text-lg font-medium">4. Feedback Review & Governance</h2>
        {feedbackErr ? (
          <p className="text-sm text-amber-400">{feedbackErr}</p>
        ) : feedback.length === 0 ? (
          <p className="text-sm text-[var(--color-muted)]">No feedback events recorded for the active organization.</p>
        ) : (
          <div className="space-y-2">
            {feedback.map((f) => (
              <div key={f.feedback_id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--color-border)] p-2 text-xs">
                <div>
                  <span className="font-medium">{f.query_text}</span> → {f.decision} ({f.reason_code}) · status: <strong>{f.approval_status}</strong>
                </div>
                {f.approval_status === "pending" && (
                  <div className="flex gap-2">
                    <button
                      onClick={() => void handleFeedbackDecision(f.feedback_id, "approve")}
                      className="rounded bg-emerald-600 px-2 py-1 text-white"
                    >
                      Approve
                    </button>
                    <button
                      onClick={() => void handleFeedbackDecision(f.feedback_id, "dispute")}
                      className="rounded bg-red-600 px-2 py-1 text-white"
                    >
                      Dispute
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="rounded border border-[var(--color-border)] bg-[var(--color-panel)] p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-medium">5. Model Registry, Approval & Rollback</h2>
          <button
            onClick={() => void handleRollback()}
            className="rounded border border-amber-500/50 px-3 py-1 text-xs text-amber-300 hover:bg-amber-500/10"
          >
            Rollback Deployed Model
          </button>
        </div>
        {modelsErr ? (
          <p className="text-sm text-amber-400">{modelsErr}</p>
        ) : !modelsResp ? (
          <p className="text-sm text-[var(--color-muted)]">Model governance state unavailable.</p>
        ) : (
          <div className="space-y-2 text-xs">
            <div>
              Deployed: <strong>{modelsResp.deployed_model ?? "none (heuristic fallback)"}</strong> · Registered: {modelsResp.total_models_registered}
            </div>
            {(!modelsResp.models || modelsResp.models.length === 0) ? (
              <p className="text-[var(--color-muted)]">No models registered in database yet.</p>
            ) : (
              <div className="space-y-2">
                {modelsResp.models.map((m) => (
                  <div key={`${m.model_id}:${m.version}`} className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--color-border)] p-2">
                    <div>
                      <span className="font-medium">{m.model_id}:{m.version}</span> ({m.algorithm}) · status: <strong>{m.status}</strong> · sha256: {m.artifact_sha256.slice(0, 12)}…
                    </div>
                    <div className="flex gap-2">
                      {(m.status === "evaluated" || m.status === "pending_approval") && (
                        <button
                          onClick={() => void handleModelAction(m.model_id, m.version, "approve")}
                          className="rounded bg-blue-600 px-2 py-1 text-white"
                        >
                          Approve
                        </button>
                      )}
                      {m.status === "approved" && (
                        <button
                          onClick={() => void handleModelAction(m.model_id, m.version, "deploy")}
                          className="rounded bg-emerald-600 px-2 py-1 text-white"
                        >
                          Deploy
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    </main>
  );
}
