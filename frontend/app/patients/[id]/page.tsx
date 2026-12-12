"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import { formatDate } from "@/lib/utils";
import { DetailSkeleton } from "@/components/feedback/page-skeleton";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { PatientDocuments } from "@/components/patient-documents";
import { useToast } from "@/components/feedback/toast-provider";
import {
  Button,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui";

export default function PatientDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { toast } = useToast();
  const id = params?.id;

  const patient = useQuery({
    queryKey: queryKeys.patients.detail(id ?? ""),
    queryFn: () => api.getPatient(id!),
    enabled: !!id,
  });

  const history = useQuery({
    queryKey: queryKeys.assessments.history(id ?? ""),
    queryFn: () => api.history(id!),
    enabled: !!id,
  });

  const run = useMutation({
    mutationFn: () => api.runAssessment(id!),
    onSuccess: (a) => {
      qc.invalidateQueries({ queryKey: queryKeys.assessments.history(id!) });
      qc.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      toast({
        tone: "success",
        title: "Safety assessment complete",
        description: `${a.summary.total_alerts} alert(s) generated.`,
      });
      router.push(`/assessments/${a.id}`);
    },
    onError: (err) => {
      toast({
        tone: "error",
        title: "Assessment failed",
        description: (err as Error).message,
      });
    },
  });

  if (patient.isLoading) return <DetailSkeleton />;
  if (patient.error) {
    return (
      <ErrorPanel
        error={patient.error}
        onRetry={() => patient.refetch()}
        backHref="/patients"
        backLabel="Back to patients"
      />
    );
  }
  const p = patient.data!;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            href="/patients"
            className="text-xs text-[var(--foreground-muted)] hover:text-[var(--foreground)]"
          >
            ← Back to patients
          </Link>
          <h1 className="type-h1 mt-1">
            Patient · {p.age ?? "?"}y
            {p.pregnant && " · pregnant"}
          </h1>
          <div className="type-small text-[var(--foreground-muted)]">
            eGFR {p.egfr ?? "—"} · weight {p.weight_kg ?? "—"} kg ·{" "}
            {p.diagnoses.join(", ") || "no diagnoses on file"}
          </div>
        </div>
        <Button
          onClick={() => run.mutate()}
          disabled={run.isPending}
          variant="primary"
        >
          {run.isPending ? "Running assessment…" : "Run assessment"}
        </Button>
      </div>

      {run.error && (
        <div className="rounded-[var(--radius-md)] border border-[var(--severity-high-border)] bg-[var(--severity-high-bg)] p-3 text-sm text-[var(--severity-high-fg)]">
          {(run.error as Error).message}
        </div>
      )}

      <div>
        <h2 className="type-h2 mb-2">Medications</h2>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>As entered</TableHead>
              <TableHead>Resolved to</TableHead>
              <TableHead>Confidence</TableHead>
              <TableHead>Method</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Source</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {p.medications.map((m) => (
              <TableRow key={m.id}>
                <TableCell className="font-medium">{m.original_name}</TableCell>
                <TableCell>
                  {m.resolved_med_id ? (
                    <span className="type-data text-[var(--foreground)]">
                      {m.resolved_med_id}
                    </span>
                  ) : (
                    <span className="text-[var(--severity-high-fg)]">
                      unresolved
                    </span>
                  )}
                </TableCell>
                <TableCell className="type-data">
                  {m.resolution_confidence !== null
                    ? m.resolution_confidence.toFixed(2)
                    : "—"}
                  {m.resolution_ambiguity && (
                    <span className="ml-2 rounded border border-[var(--severity-moderate-border)] bg-[var(--severity-moderate-bg)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--severity-moderate-fg)]">
                      ambiguous
                    </span>
                  )}
                </TableCell>
                <TableCell className="text-[var(--foreground-muted)]">
                  {m.resolution_method ?? "—"}
                </TableCell>
                <TableCell>{m.status}</TableCell>
                <TableCell className="text-[var(--foreground-muted)]">
                  {m.source}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <PatientDocuments patientId={id!} />

      <div>
        <h2 className="type-h2 mb-2">Assessment history</h2>
        {history.isLoading && (
          <div className="type-small text-[var(--foreground-muted)]">
            Loading history…
          </div>
        )}
        {history.error && (
          <ErrorPanel
            error={history.error}
            title="Unable to load assessment history"
            onRetry={() => history.refetch()}
          />
        )}
        {history.data && history.data.length === 0 && (
          <div className="rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-6 text-sm text-[var(--foreground-muted)]">
            No assessments yet. Click Run assessment above.
          </div>
        )}
        {history.data && history.data.length > 0 && (
          <div className="space-y-2">
            {history.data.map((h) => (
              <Link
                key={h.id}
                href={`/assessments/${h.id}`}
                className="block rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] p-3.5 transition-colors hover:border-[var(--primary)]"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-sm font-medium">
                    Assessment {h.id.slice(0, 8)} · {formatDate(h.created_at)}
                  </div>
                  <div className="type-data text-xs text-[var(--foreground-muted)]">
                    {h.summary.high} high · {h.summary.moderate} moderate ·{" "}
                    {h.summary.review_recommended + h.summary.low} low
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
