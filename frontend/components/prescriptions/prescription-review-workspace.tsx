"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { queryKeys } from "@/lib/query/keys";
import { prescriptionReviewApi } from "@/lib/prescription-review-api";
import type { PrescriptionExplanationOutput } from "@/lib/prescription-review-schemas";
import { Badge, Button, Skeleton } from "@/components/ui";
import { useToast } from "@/components/feedback/toast-provider";
import { AiExplanationPanel } from "./ai-explanation-panel";
import { DocumentViewer } from "./document-viewer";
import { MedicationDraftCard } from "./medication-draft-card";
import { ReconciliationFindings } from "./reconciliation-findings";
import { ReviewHistory } from "./review-history";
import { VerificationFooter } from "./verification-footer";

export function PrescriptionReviewWorkspace({
  patientId,
  jobId,
}: {
  patientId: string;
  jobId: string;
}) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const qk = queryKeys.prescriptions.review(patientId, jobId);

  const [activePage, setActivePage] = useState(1);
  const [highlightBox, setHighlightBox] = useState<{
    x_min: number;
    y_min: number;
    x_max: number;
    y_max: number;
    approximate?: boolean;
  } | null>(null);
  const [highlightText, setHighlightText] = useState<string | null>(null);
  const [aiExplanation, setAiExplanation] = useState<PrescriptionExplanationOutput | null>(null);

  const aiMut = useMutation({
    mutationFn: () => prescriptionReviewApi.generateAiExplanation(patientId, jobId),
    onSuccess: (res) => {
      setAiExplanation(res);
      toast({ tone: "success", title: "Explanation draft ready" });
    },
    onError: (err) => toast({ tone: "error", title: "Explanation failed", description: (err as Error).message }),
  });

  const workspace = useQuery({
    queryKey: qk,
    queryFn: () => prescriptionReviewApi.getReviewWorkspace(patientId, jobId),
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: qk });
  const latestExtractionVersion =
    workspace.data?.extractions && workspace.data.extractions.length > 0
      ? workspace.data.extractions[workspace.data.extractions.length - 1].extraction_version
      : undefined;

  const newIdempotencyKey = () =>
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

  const fieldMut = useMutation({
    mutationFn: (vars: { draftId: string; fieldName: string; payload: { state: string; value?: string | null; reason?: string | null } }) =>
      prescriptionReviewApi.reviewField(patientId, jobId, vars.draftId, vars.fieldName, {
        ...vars.payload,
        expected_event_version: workspace.data?.current_event_version,
        expected_extraction_version: latestExtractionVersion,
        idempotency_key: newIdempotencyKey(),
      }),
    onSuccess: (updated) => {
      qc.setQueryData(qk, updated);
      toast({ tone: "success", title: "Field review saved" });
    },
    onError: (err) => {
      void invalidate();
      toast({ tone: "error", title: "Field update failed", description: (err as Error).message });
    },
  });

  const candMut = useMutation({
    mutationFn: (vars: { draftId: string; payload: { action: "select" | "reject" | "mark_unresolved"; target_type?: string; target_id?: string; reason?: string } }) =>
      prescriptionReviewApi.reviewCandidate(patientId, jobId, vars.draftId, {
        ...vars.payload,
        expected_event_version: workspace.data?.current_event_version,
        expected_extraction_version: latestExtractionVersion,
        idempotency_key: newIdempotencyKey(),
      }),
    onSuccess: (updated) => {
      qc.setQueryData(qk, updated);
      toast({ tone: "success", title: "Candidate decision saved" });
    },
    onError: (err) => {
      void invalidate();
      toast({ tone: "error", title: "Candidate update failed", description: (err as Error).message });
    },
  });

  const decisionMut = useMutation({
    mutationFn: (vars: { draftId: string; payload: { decision: "approved" | "rejected" | "needs_clarification" | "unresolved"; reason?: string; override_incomplete?: boolean } }) =>
      prescriptionReviewApi.decideDraft(patientId, jobId, vars.draftId, {
        ...vars.payload,
        expected_event_version: workspace.data?.current_event_version,
        expected_extraction_version: latestExtractionVersion,
        idempotency_key: newIdempotencyKey(),
      }),
    onSuccess: (updated) => {
      qc.setQueryData(qk, updated);
      toast({ tone: "success", title: "Medication row decision saved" });
    },
    onError: (err) => {
      void invalidate();
      toast({ tone: "error", title: "Decision failed", description: (err as Error).message });
    },
  });

  const verifyMut = useMutation({
    mutationFn: (payload: { decision: "approved" | "rejected" | "needs_reupload"; patient_identity_confirmed: boolean; notes?: string }) =>
      prescriptionReviewApi.submitVerification(patientId, jobId, {
        ...payload,
        apply_reconciliation: payload.decision === "approved",
        expected_event_version: workspace.data?.current_event_version,
        expected_extraction_version: latestExtractionVersion,
        idempotency_key: newIdempotencyKey(),
      }),
    onSuccess: (updated) => {
      qc.setQueryData(qk, updated);
      void qc.invalidateQueries({ queryKey: ["pharmacy-summary"] });
      void qc.invalidateQueries({ queryKey: ["pharmacy-prescription-queue"] });
      void qc.invalidateQueries({ queryKey: ["pharmacy-unresolved-identities"] });
      toast({ tone: "success", title: "Prescription verification recorded" });
    },
    onError: (err) => {
      void invalidate();
      toast({ tone: "error", title: "Verification failed", description: (err as Error).message });
    },
  });

  const reconMut = useMutation({
    mutationFn: () => prescriptionReviewApi.runReconciliationAnalysis(patientId, jobId),
    onSuccess: () => {
      void invalidate();
      toast({ tone: "success", title: "Reconciliation analysis updated" });
    },
    onError: (err) => toast({ tone: "error", title: "Analysis failed", description: (err as Error).message }),
  });

  if (workspace.isLoading) {
    return <Skeleton className="h-[520px] w-full" />;
  }

  if (workspace.error || !workspace.data) {
    return (
      <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-6">
        <p role="alert" className="text-sm text-[var(--severity-high-fg)]">
          Unable to load prescription review workspace: {(workspace.error as Error)?.message ?? "Not found"}
        </p>
        <Link href={`/patients/${patientId}`} className="mt-3 inline-flex items-center text-sm underline">
          <ArrowLeft className="mr-1.5 h-4 w-4" /> Back to patient chart
        </Link>
      </div>
    );
  }

  const data = workspace.data;

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-3 text-xs text-[var(--foreground-muted)]">
            <Link href="/pharmacy" className="inline-flex items-center hover:underline">
              <ArrowLeft className="mr-1 h-3.5 w-3.5" /> Pharmacist Command Center
            </Link>
            <span>·</span>
            <Link href={`/patients/${patientId}`} className="hover:underline">
              Open Patient 360°
            </Link>
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="type-h1">Prescription Verification Workspace</h1>
            <Badge variant="neutral">Job: {data.job.status}</Badge>
            <Badge variant="neutral">Event v{data.current_event_version}</Badge>
            {latestExtractionVersion != null && (
              <Badge variant="neutral">Extract v{latestExtractionVersion}</Badge>
            )}
            {data.reconciliation && (
              <Badge variant="success">Applied to Patient Record</Badge>
            )}
          </div>
        </div>
        <Button type="button" size="sm" variant="secondary" onClick={() => void invalidate()}>
          Refresh Workspace
        </Button>
      </header>

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="lg:col-span-5">
          {data.document && (
            <DocumentViewer
              patientId={patientId}
              documentId={data.document.id}
              filename={data.document.filename}
              contentType={data.document.content_type}
              pages={data.pages}
              activePage={activePage}
              onPageChange={setActivePage}
              highlightBox={highlightBox}
              highlightText={highlightText}
            />
          )}
        </div>

        <div className="space-y-4 lg:col-span-7">
          {data.drafts.length === 0 ? (
            <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4 text-sm text-[var(--foreground-muted)]">
              No extracted medication drafts yet. Current job status: <strong>{data.job.status}</strong>.
            </div>
          ) : (
            data.drafts.map((draft) => (
              <MedicationDraftCard
                key={draft.id}
                draft={draft}
                onFocusSource={(page, box, rawText) => {
                  setActivePage(page);
                  setHighlightBox(box);
                  setHighlightText(rawText);
                }}
                onFieldReview={(draftId, fieldName, payload) =>
                  fieldMut.mutate({ draftId, fieldName, payload })
                }
                onCandidateAction={(draftId, payload) =>
                  candMut.mutate({ draftId, payload })
                }
                onDecision={(draftId, payload) =>
                  decisionMut.mutate({ draftId, payload })
                }
              />
            ))
          )}

          <ReconciliationFindings
            analysis={data.reconciliation_analysis}
            isRunning={reconMut.isPending}
            onRunAnalysis={() => reconMut.mutate()}
          />

          <AiExplanationPanel
            explanation={aiExplanation}
            isGenerating={aiMut.isPending}
            onGenerate={() => aiMut.mutate()}
          />

          <VerificationFooter
            jobStatus={data.job.status}
            approvalBlockers={data.approval_blockers}
            isSubmitting={verifyMut.isPending}
            onSubmit={(payload) => verifyMut.mutate(payload)}
          />

          <ReviewHistory events={data.review_history} />
        </div>
      </div>
    </div>
  );
}
