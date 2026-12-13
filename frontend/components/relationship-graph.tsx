"use client";

import { useMemo, useState } from "react";
import type { Alert } from "@/lib/schemas";
import { SeverityBadge } from "./severity-badge";
import { Badge } from "@/components/ui";

interface GraphNode {
  id: string;
  label: string;
  kind: "medication" | "context";
  x: number;
  y: number;
  confidence?: number;
}

interface GraphEdge {
  id: string;
  from: string;
  to: string;
  alert: Alert;
}

const SEVERITY_STROKE: Record<string, string> = {
  high: "#dc2626",
  moderate: "#d97706",
  low: "#0284c7",
};

export function RelationshipGraph({ alerts }: { alerts: Alert[] }) {
  const [selectedAlertId, setSelectedAlertId] = useState<string | null>(
    alerts[0]?.id ?? null
  );

  const { nodes, edges } = useMemo(() => {
    const medMap = new Map<string, { label: string; confidence?: number }>();
    const contextNodes = new Map<string, string>();
    const edgeList: Omit<GraphEdge, "id">[] = [];

    for (const al of alerts) {
      const meds = al.med_names.length > 0 ? al.med_names : ["Unknown medication"];
      meds.forEach((name, idx) => {
        const key = `med:${name.toLowerCase()}`;
        const conf = al.match_confidences[idx] ?? al.match_confidences[0];
        if (!medMap.has(key)) {
          medMap.set(key, { label: name, confidence: conf });
        }
      });

      if (meds.length >= 2) {
        edgeList.push({
          from: `med:${meds[0].toLowerCase()}`,
          to: `med:${meds[1].toLowerCase()}`,
          alert: al,
        });
      } else {
        const ctxKey = `ctx:${al.issue_type}`;
        const ctxLabel =
          al.issue_type === "renal"
            ? "Renal Function (eGFR)"
            : al.issue_type === "allergy"
              ? "Allergy Profile"
              : al.issue_type === "pregnancy"
                ? "Pregnancy Context"
                : "Patient Context";
        contextNodes.set(ctxKey, ctxLabel);
        edgeList.push({
          from: `med:${meds[0].toLowerCase()}`,
          to: ctxKey,
          alert: al,
        });
      }
    }

    const allEntries: Array<{ id: string; label: string; kind: "medication" | "context"; confidence?: number }> = [
      ...Array.from(medMap.entries()).map(([id, v]) => ({
        id,
        label: v.label,
        kind: "medication" as const,
        confidence: v.confidence,
      })),
      ...Array.from(contextNodes.entries()).map(([id, label]) => ({
        id,
        label,
        kind: "context" as const,
      })),
    ];

    const width = 680;
    const height = 280;
    const cx = width / 2;
    const cy = height / 2;
    const rx = 225;
    const ry = 95;

    const positioned: GraphNode[] = allEntries.map((item, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(allEntries.length, 1) - Math.PI / 2;
      return {
        ...item,
        x: Math.round(cx + rx * Math.cos(angle)),
        y: Math.round(cy + ry * Math.sin(angle)),
      };
    });

    return {
      nodes: positioned,
      edges: edgeList.map((e) => ({ ...e, id: e.alert.id })),
    };
  }, [alerts]);

  const nodeById = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const selectedAlert = useMemo(
    () => alerts.find((a) => a.id === selectedAlertId) ?? alerts[0] ?? null,
    [alerts, selectedAlertId]
  );

  if (alerts.length === 0) {
    return (
      <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4 text-xs text-[var(--foreground-muted)]">
        No supported medication or patient-context risk relationships to display for this assessment.
      </div>
    );
  }

  return (
    <section
      aria-label="Supported medication relationship graph"
      className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-[var(--foreground)]">
            Supported Medication & Risk Relationship Graph
          </h2>
          <p className="text-xs text-[var(--foreground-muted)]">
            Every edge maps directly to a triggered rule and its supporting evidence. Select any edge to inspect details.
          </p>
        </div>
        <span className="text-xs text-[var(--foreground-muted)]">
          {nodes.length} nodes · {edges.length} rule-backed edges
        </span>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="overflow-x-auto rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-2 lg:col-span-7">
          <svg
            viewBox="0 0 680 280"
            className="h-64 w-full min-w-[460px]"
            role="img"
            aria-label="Interactive graph of supported medication safety relationships"
          >
            {edges.map((edge) => {
              const a = nodeById.get(edge.from);
              const b = nodeById.get(edge.to);
              if (!a || !b) return null;
              const isSelected = selectedAlert?.id === edge.alert.id;
              const stroke = SEVERITY_STROKE[edge.alert.severity] ?? "#64748b";
              const mx = (a.x + b.x) / 2;
              const my = (a.y + b.y) / 2;
              return (
                <g
                  key={edge.id}
                  tabIndex={0}
                  role="button"
                  aria-label={`Inspect ${edge.alert.rule_id}: ${edge.alert.med_names.join(" and ")}`}
                  onClick={() => setSelectedAlertId(edge.alert.id)}
                  onKeyDown={(ev) => {
                    if (ev.key === "Enter" || ev.key === " ") {
                      ev.preventDefault();
                      setSelectedAlertId(edge.alert.id);
                    }
                  }}
                  className="cursor-pointer focus:outline-none"
                >
                  <line
                    x1={a.x}
                    y1={a.y}
                    x2={b.x}
                    y2={b.y}
                    stroke={stroke}
                    strokeWidth={isSelected ? 3.5 : 2}
                    strokeDasharray={edge.alert.uncertainty ? "6 4" : undefined}
                    opacity={isSelected ? 1 : 0.72}
                  />
                  <rect
                    x={mx - 44}
                    y={my - 10}
                    width={88}
                    height={20}
                    rx={6}
                    fill={isSelected ? stroke : "var(--surface)"}
                    stroke={stroke}
                    strokeWidth={1}
                  />
                  <text
                    x={mx}
                    y={my + 4}
                    textAnchor="middle"
                    fontSize={9}
                    fontWeight={600}
                    fill={isSelected ? "#ffffff" : "var(--foreground)"}
                  >
                    {edge.alert.rule_id.slice(0, 14)}
                  </text>
                </g>
              );
            })}

            {nodes.map((node) => (
              <g key={node.id}>
                <rect
                  x={node.x - 66}
                  y={node.y - 18}
                  width={132}
                  height={36}
                  rx={10}
                  fill={node.kind === "medication" ? "var(--surface)" : "var(--surface-2)"}
                  stroke={node.kind === "medication" ? "var(--accent)" : "var(--border)"}
                  strokeWidth={1.5}
                />
                <text
                  x={node.x}
                  y={node.y - 1}
                  textAnchor="middle"
                  fontSize={10}
                  fontWeight={600}
                  fill="var(--foreground)"
                >
                  {node.label.length > 18 ? `${node.label.slice(0, 17)}…` : node.label}
                </text>
                <text
                  x={node.x}
                  y={node.y + 11}
                  textAnchor="middle"
                  fontSize={8.5}
                  fill="var(--foreground-muted)"
                >
                  {node.kind === "medication" && node.confidence !== undefined
                    ? `Conf ${node.confidence.toFixed(2)}`
                    : "Clinical context"}
                </text>
              </g>
            ))}
          </svg>
        </div>

        <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3.5 text-xs lg:col-span-5">
          {selectedAlert ? (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <SeverityBadge severity={selectedAlert.severity} />
                <Badge variant="neutral">{selectedAlert.issue_type}</Badge>
                {selectedAlert.uncertainty && (
                  <Badge variant="warning">Uncertainty</Badge>
                )}
              </div>
              <div className="font-semibold text-[var(--foreground)]">
                {selectedAlert.title || selectedAlert.rule_id}
              </div>
              <div className="text-[var(--foreground-muted)]">
                <strong className="text-[var(--foreground)]">Rule:</strong>{" "}
                {selectedAlert.rule_id} · v{selectedAlert.reference_version}
              </div>
              <div className="text-[var(--foreground-muted)]">
                <strong className="text-[var(--foreground)]">Suggested action:</strong>{" "}
                {selectedAlert.suggested_action}
              </div>
              {selectedAlert.limitations && (
                <div className="text-[var(--foreground-muted)]">
                  <strong className="text-[var(--foreground)]">Limitations:</strong>{" "}
                  {selectedAlert.limitations}
                </div>
              )}
              {selectedAlert.evidence_records && selectedAlert.evidence_records.length > 0 && (
                <div className="border-t border-[var(--border)] pt-2">
                  <div className="font-medium text-[var(--foreground)]">
                    Evidence & explanations
                  </div>
                  <ul className="mt-1 space-y-1 text-[var(--foreground-muted)]">
                    {selectedAlert.evidence_records.map((ev) => (
                      <li key={ev.id}>
                        <span className="font-medium text-[var(--foreground)]">
                          {ev.source_name}
                        </span>{" "}
                        ({ev.evidence_type.replaceAll("_", " ")}): {ev.summary_text}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ) : (
            <p className="text-[var(--foreground-muted)]">Select an edge to inspect finding details.</p>
          )}
        </div>
      </div>
    </section>
  );
}
