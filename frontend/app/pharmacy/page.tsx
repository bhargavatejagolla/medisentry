"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CheckSquare, FileSearch, Pill, Users } from "lucide-react";
import { api } from "@/lib/api";
import { prescriptionReviewApi } from "@/lib/prescription-review-api";
import { useAuth } from "@/lib/auth-context";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { Button } from "@/components/ui";

export default function PharmacyWorkspacePage() {
  const { activeOrganization } = useAuth();
  const patientsQ = useQuery({
    queryKey: ["pharmacy-patients", activeOrganization?.id ?? "none"],
    queryFn: () => api.listPatients(),
  });
  const workqueueQ = useQuery({
    queryKey: ["pharmacy-workqueue", activeOrganization?.id ?? "none"],
    queryFn: () => api.getWorkqueue({ status: "active", limit: 20 }),
  });
  const rxJobsQ = useQuery({
    queryKey: ["pharmacy-prescription-jobs", activeOrganization?.id ?? "none"],
    queryFn: () => prescriptionReviewApi.listOrganizationJobs(undefined, 25),
  });

  if (patientsQ.error) return <ErrorPanel error={patientsQ.error} onRetry={() => patientsQ.refetch()} />;

  const patients = patientsQ.data ?? [];
  const alerts = workqueueQ.data?.items ?? [];
  const rxJobs = rxJobsQ.data ?? [];

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-6">
      <div className="rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)]/80 p-5 backdrop-blur-md">
        <div className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--primary)]">
          Pharmacist Verification &amp; Reconciliation Workspace
        </div>
        <h1 className="mt-1 text-2xl font-semibold">Medication Identity &amp; Reconciliation</h1>
        <p className="mt-1 text-sm text-[var(--foreground-muted)]">
          Verify uncertain OCR drafts, resolve brand/generic &amp; combination products, and escalate concerns to clinicians.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button asChild size="sm">
            <Link href="/medications">
              <Pill className="h-3.5 w-3.5" />
              Catalogue &amp; Identity Resolver
            </Link>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <Link href="/workqueue">
              <CheckSquare className="h-3.5 w-3.5" />
              Review Queue ({alerts.length})
            </Link>
          </Button>
        </div>
      </div>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <FileSearch className="h-4 w-4 text-[var(--primary)]" />
            Prescription OCR &amp; Verification Queue ({rxJobs.length})
          </div>
          {rxJobsQ.isLoading && <span className="text-xs text-[var(--foreground-muted)]">Loading queue…</span>}
        </div>
        {rxJobs.length === 0 ? (
          <p className="text-sm text-[var(--foreground-muted)]">
            No prescription OCR jobs in this organization yet. Upload a prescription in Patient 360° or the Patient Portal.
          </p>
        ) : (
          <div className="grid gap-2 md:grid-cols-2">
            {rxJobs.map((job) => (
              <Link
                key={job.id}
                href={`/pharmacy/patients/${job.patient_id}/prescriptions/${job.id}/review`}
                className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
              >
                <div className="min-w-0 pr-2">
                  <div className="truncate font-medium">
                    {job.patient_display_name} · {job.filename}
                  </div>
                  <div className="truncate text-xs text-[var(--foreground-muted)]">
                    {job.prescriber_name ? `${job.prescriber_name}` : "Prescriber unspecified"}
                    {job.prescriber_specialty ? ` (${job.prescriber_specialty})` : ""}
                    {job.facility_name ? ` · ${job.facility_name}` : ""}
                    {job.prescription_date ? ` · ${job.prescription_date}` : ""}
                  </div>
                </div>
                <span className="shrink-0 rounded bg-[var(--surface-sunken)] px-2 py-0.5 text-xs font-medium">
                  {job.status}
                </span>
              </Link>
            ))}
          </div>
        )}
      </section>

      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Users className="h-4 w-4 text-[var(--primary)]" />
            Authorized Patients for Reconciliation ({patients.length})
          </div>
          {patients.length === 0 ? (
            <p className="text-sm text-[var(--foreground-muted)]">No authorized patients found.</p>
          ) : (
            <div className="space-y-2">
              {patients.map((p) => (
                <Link
                  key={p.id}
                  href={`/patients/${p.id}`}
                  className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
                >
                  <div>
                    <div className="font-medium">{p.display_name}</div>
                    <div className="text-xs text-[var(--foreground-muted)]">
                      Open Patient 360° for prescription OCR &amp; reconciliation
                    </div>
                  </div>
                  <ArrowRight className="h-4 w-4 text-[var(--foreground-muted)]" />
                </Link>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <FileSearch className="h-4 w-4 text-[var(--primary)]" />
            Active Medication Safety Alerts ({alerts.length})
          </div>
          {alerts.length === 0 ? (
            <p className="text-sm text-[var(--foreground-muted)]">No open alerts in review queue.</p>
          ) : (
            <div className="space-y-2">
              {alerts.slice(0, 8).map((a) => (
                <Link
                  key={a.id}
                  href={`/alerts/${a.id}`}
                  className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
                >
                  <div className="min-w-0 pr-2">
                    <div className="truncate font-medium">{a.title}</div>
                    <div className="truncate text-xs text-[var(--foreground-muted)]">{a.patient_display_name} · {a.severity}</div>
                  </div>
                  <ArrowRight className="h-4 w-4 shrink-0 text-[var(--foreground-muted)]" />
                </Link>
              ))}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
