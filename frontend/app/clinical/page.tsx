"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ShieldAlert, Stethoscope, Users } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { Button } from "@/components/ui";

export default function ClinicalWorkspacePage() {
  const { activeOrganization } = useAuth();
  const patientsQ = useQuery({
    queryKey: ["clinical-patients", activeOrganization?.id ?? "none"],
    queryFn: () => api.listPatients(),
  });
  const workqueueQ = useQuery({
    queryKey: ["clinical-workqueue", activeOrganization?.id ?? "none"],
    queryFn: () => api.getWorkqueue({ status: "active", limit: 20 }),
  });

  if (patientsQ.error) return <ErrorPanel error={patientsQ.error} onRetry={() => patientsQ.refetch()} />;

  const patients = patientsQ.data ?? [];
  const alerts = workqueueQ.data?.items ?? [];

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-6">
      <div className="rounded-2xl border border-[var(--glass-border)] bg-[var(--surface)]/80 p-5 backdrop-blur-md">
        <div className="text-xs font-semibold uppercase tracking-[0.14em] text-[var(--primary)]">
          Clinician Safety &amp; Decision Workspace
        </div>
        <h1 className="mt-1 text-2xl font-semibold">Clinical Decision Support</h1>
        <p className="mt-1 text-sm text-[var(--foreground-muted)]">
          Inspect consolidated multi-doctor medication histories, run safety assessments, and document clinical decisions.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button asChild size="sm">
            <Link href="/patients">
              <Users className="h-3.5 w-3.5" />
              Patient Registry ({patients.length})
            </Link>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <Link href="/safety">
              <Stethoscope className="h-3.5 w-3.5" />
              Safety &amp; Evidence Explorer
            </Link>
          </Button>
        </div>
      </div>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <ShieldAlert className="h-4 w-4 text-[var(--severity-high-dot)]" />
          Open Safety Findings Requiring Clinical Review ({alerts.length})
        </div>
        {alerts.length === 0 ? (
          <p className="text-sm text-[var(--foreground-muted)]">
            No open alerts found in what was seen. Verify incomplete patient histories before concluding safety.
          </p>
        ) : (
          <div className="space-y-2">
            {alerts.map((a) => (
              <Link
                key={a.id}
                href={`/alerts/${a.id}`}
                className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-sm hover:border-[var(--primary)]/50"
              >
                <div>
                  <div className="font-medium">{a.title}</div>
                  <div className="text-xs text-[var(--foreground-muted)]">
                    Patient: {a.patient_display_name} · Severity: {a.severity} · Status: {a.review_status}
                  </div>
                </div>
                <ArrowRight className="h-4 w-4 text-[var(--foreground-muted)]" />
              </Link>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
