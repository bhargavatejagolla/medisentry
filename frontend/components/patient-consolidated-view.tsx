"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, FileStack, MessageSquareWarning, ShieldCheck, Stethoscope } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, Card, CardContent } from "@/components/ui";

export function PatientConsolidatedView({ patientId }: { patientId: string }) {
  const q = useQuery({
    queryKey: ["patient-consolidated-view", patientId],
    queryFn: () => api.getConsolidatedView(patientId),
  });

  if (q.isLoading) {
    return (
      <Card>
        <CardContent className="p-5 text-sm text-[var(--foreground-muted)]">
          Loading multi-doctor consolidation summary…
        </CardContent>
      </Card>
    );
  }
  if (q.error || !q.data) return null;

  const data = q.data;

  return (
    <Card>
      <CardContent className="space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileStack className="h-4 w-4 text-[var(--primary)]" />
            <h2 className="type-h2">Consolidated Multi-Doctor Summary</h2>
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <Badge variant="info">{data.active_medication_count} active meds</Badge>
            <Badge variant="neutral">{data.multi_doctor_sources.length} prescription source(s)</Badge>
            {data.duplicate_generic_groups.length > 0 && (
              <Badge variant="warning">{data.duplicate_generic_groups.length} potential duplicate(s)</Badge>
            )}
          </div>
        </div>

        <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-raised)] p-3 text-xs text-[var(--foreground-muted)] flex items-start gap-2">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[var(--primary)]" />
          <span>{data.safeguard_notice}</span>
        </div>

        {data.completeness_gaps.length > 0 && (
          <div className="space-y-2 rounded-[var(--radius-md)] border border-[var(--severity-moderate-border)] bg-[var(--severity-moderate-bg)] p-3">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--severity-moderate-fg)]">
              <AlertTriangle className="h-3.5 w-3.5" />
              Confidence &amp; Completeness Limitations ({data.completeness_gaps.length})
            </div>
            <ul className="list-disc space-y-1 pl-5 text-xs text-[var(--severity-moderate-fg)]">
              {data.completeness_gaps.map((gap) => (
                <li key={gap.code}>{gap.label}</li>
              ))}
            </ul>
          </div>
        )}

        {data.duplicate_generic_groups.length > 0 && (
          <div className="space-y-2">
            <div className="text-xs font-semibold uppercase tracking-wide text-[var(--foreground-muted)]">
              Cross-Entry Duplicate Generic Signals
            </div>
            <div className="grid gap-2 md:grid-cols-2">
              {data.duplicate_generic_groups.map((grp) => (
                <div key={grp.generic_name} className="rounded-[var(--radius-md)] border border-[var(--border)] p-3 text-xs">
                  <div className="font-semibold capitalize">
                    {grp.generic_name} ({grp.count} active entries)
                  </div>
                  <ul className="mt-1 space-y-0.5 text-[var(--foreground-muted)]">
                    {grp.entries.map((e) => (
                      <li key={e.id}>
                        • {e.original_name} {e.dose ?? ""} {e.frequency ?? ""} ({e.source})
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        )}

        {data.multi_doctor_sources.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[var(--foreground-muted)]">
              <Stethoscope className="h-3.5 w-3.5" />
              Prescription Sources Across Prescribers
            </div>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {data.multi_doctor_sources.map((src) => (
                <div key={src.document_id} className="rounded-[var(--radius-md)] border border-[var(--border)] p-3 text-xs">
                  <div className="truncate font-medium">{src.filename}</div>
                  <div className="mt-1 text-[var(--foreground-muted)]">
                    {src.prescriber_name ?? "Prescriber unspecified"}
                    {src.prescriber_specialty ? ` (${src.prescriber_specialty})` : ""}
                  </div>
                  {(src.facility_name || src.prescription_date) && (
                    <div className="text-[var(--foreground-muted)]">
                      {src.facility_name ?? ""}
                      {src.facility_name && src.prescription_date ? " · " : ""}
                      {src.prescription_date ?? ""}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {data.patient_correction_requests.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[var(--primary)]">
              <MessageSquareWarning className="h-3.5 w-3.5" />
              Patient-Reported Medication Corrections ({data.patient_correction_requests.length})
            </div>
            <div className="space-y-2">
              {data.patient_correction_requests.map((req) => (
                <div key={req.id} className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)]/50 p-3 text-xs">
                  <div className="font-medium">{req.medication_name}</div>
                  <div className="mt-0.5 text-[var(--foreground-muted)]">{req.message}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
