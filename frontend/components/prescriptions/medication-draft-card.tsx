"use client";

import { Badge, Button } from "@/components/ui";
import type { PrescriptionDraft } from "@/lib/prescription-review-schemas";
import { CandidateComparison } from "./candidate-comparison";
import { FieldReviewControl } from "./field-review-control";

const FIELD_META: Array<{ key: keyof PrescriptionDraft; label: string }> = [
  { key: "medication_name", label: "Medication Name" },
  { key: "strength", label: "Strength" },
  { key: "dosage_form", label: "Dosage Form" },
  { key: "dose", label: "Dose" },
  { key: "frequency", label: "Frequency" },
  { key: "route", label: "Route" },
  { key: "duration", label: "Duration" },
  { key: "instructions", label: "Instructions" },
];

export function MedicationDraftCard({
  draft,
  disabled,
  onFocusSource,
  onFieldReview,
  onCandidateAction,
  onDecision,
}: {
  draft: PrescriptionDraft;
  disabled?: boolean;
  onFocusSource: (page: number, box: { x_min: number; y_min: number; x_max: number; y_max: number; approximate?: boolean } | null, rawText: string) => void;
  onFieldReview: (draftId: string, fieldName: string, payload: { state: string; value?: string | null; reason?: string | null }) => void;
  onCandidateAction: (draftId: string, payload: { action: "select" | "reject" | "mark_unresolved"; target_type?: string; target_id?: string; reason?: string }) => void;
  onDecision: (draftId: string, payload: { decision: "approved" | "rejected" | "needs_clarification" | "unresolved"; reason?: string; override_incomplete?: boolean }) => void;
}) {
  const bboxContainer = draft.bbox as { bounding_boxes?: Array<{ x_min: number; y_min: number; x_max: number; y_max: number; approximate?: boolean }>; fields?: Record<string, { status?: string }> } | null;
  const firstBox = bboxContainer?.bounding_boxes?.[0] ?? null;
  const extractionFields = bboxContainer?.fields ?? {};
  const candidatesSnap = draft.candidates as { candidates?: Array<Record<string, unknown>> } | null;
  const candidatesList = Array.isArray(candidatesSnap?.candidates) ? candidatesSnap.candidates : [];

  return (
    <article className="space-y-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-2.5">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold uppercase text-[var(--foreground-muted)]">
              Page {draft.page_number} · Row {draft.line_index + 1}
            </span>
            <Badge variant="neutral">Review: {draft.review_status}</Badge>
            {draft.resolution_outcome && <Badge variant="neutral">Identity: {draft.resolution_outcome}</Badge>}
          </div>
          <p className="mt-1 text-xs text-[var(--foreground-muted)]">Raw OCR: {draft.raw_line_text}</p>
        </div>

        <div className="flex flex-wrap gap-2 text-xs text-[var(--foreground-muted)]">
          <span>OCR: {draft.ocr_confidence != null ? `${(draft.ocr_confidence * 100).toFixed(0)}%` : "N/A"}</span>
          <span>· Extract: {draft.extraction_confidence != null ? `${(draft.extraction_confidence * 100).toFixed(0)}%` : "N/A"}</span>
          <span>· Match: {draft.resolution_confidence != null ? `${(draft.resolution_confidence * 100).toFixed(0)}%` : "N/A"}</span>
        </div>
      </div>

      <div className="grid gap-2 md:grid-cols-2">
        {FIELD_META.map(({ key, label }) => {
          const finalKey = `final_${String(key)}` as keyof PrescriptionDraft;
          const fReview = draft.field_reviews?.[String(key)];
          return (
            <FieldReviewControl
              key={String(key)}
              fieldName={String(key)}
              label={label}
              extractedValue={(draft[key] as string | null | undefined) ?? null}
              finalValue={(draft[finalKey] as string | null | undefined) ?? null}
              reviewState={fReview?.state ?? "pending"}
              extractionStatus={extractionFields[String(key)]?.status}
              disabled={disabled}
              onFocusSource={() => onFocusSource(draft.page_number, firstBox, draft.raw_line_text)}
              onSubmit={(payload) => onFieldReview(draft.id, String(key), payload)}
            />
          );
        })}
      </div>

      <CandidateComparison
        candidates={candidatesList as never[]}
        selectedProductId={draft.resolved_product_id}
        selectedConceptId={draft.resolved_concept_id}
        catalogueVersionId={draft.catalogue_version_id}
        disabled={disabled}
        onAction={(payload) => onCandidateAction(draft.id, payload)}
      />

      {!disabled && (
        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[var(--border)] pt-2.5">
          <Button type="button" size="sm" variant="ghost" onClick={() => onDecision(draft.id, { decision: "needs_clarification", reason: "Needs prescriber clarification" })}>
            Needs Clarification
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => onDecision(draft.id, { decision: "rejected", reason: "Row rejected by clinician" })}>
            Reject Row
          </Button>
          <Button type="button" size="sm" variant="primary" onClick={() => onDecision(draft.id, { decision: "approved", reason: "Row verified by clinician" })}>
            Approve Medication Row
          </Button>
        </div>
      )}
    </article>
  );
}
