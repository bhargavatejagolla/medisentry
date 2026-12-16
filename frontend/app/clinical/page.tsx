"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { ArrowRight, Play, ShieldAlert, ShieldCheck, Stethoscope, Users } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { useToast } from "@/components/feedback/toast-provider";
import { Button } from "@/components/ui";

export default function ClinicalWorkspacePage() {
  const { activeOrganization } = useAuth();
  const router = useRouter();
  const qc = useQueryClient();
  const { toast } = useToast();
  const patientsQ = useQuery({
    queryKey: ["clinical-patients", activeOrganization?.id ?? "none"],
    queryFn: () => api.listPatients(),
  });
  const workqueueQ = useQuery({
    queryKey: ["clinical-workqueue", activeOrganization?.id ?? "none"],
    queryFn: () => api.getWorkqueue({ status: "active", limit: 20 }),
  });
  const runCheck = useMutation({
    mutationFn: (patientId: string) => api.runAssessment(patientId),
    onSuccess: (assessment) => {
      qc.invalidateQueries({ queryKey: ["clinical-workqueue", activeOrganization?.id ?? "none"] });
      toast({ tone: "success", title: "Safety assessment complete", description: `${assessment.summary.total_alerts} alert(s) generated.` });
      router.push(`/assessments/${assessment.id}`);
    },
    onError: (err) => toast({ tone: "error", title: "Assessment failed", description: (err as Error).message }),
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

      <div className="flex items-start gap-2.5 rounded-xl border border-[var(--border)] bg-[var(--surface-raised)] p-3.5 text-xs text-[var(--foreground-muted)]">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[var(--primary)]" />
        <span>
          Decision support only · clinician decides. No issue found in what was seen does not mean a patient&apos;s medication list is safe, because multi-doctor histories may still be incomplete.
        </span>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Users className="h-4 w-4 text-[var(--primary)]" />
            Authorized Patients &amp; Consolidated Safety Checks ({patients.length})
          </div>
          {patients.length === 0 ? (
            <p className="text-sm text-[var(--foreground-muted)]">No authorized patients in this organization.</p>
          ) : (
            <div className="space-y-2">
              {patients.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border)] p-3 text-sm"
                >
                  <Link href={`/patients/${p.id}`} className="min-w-0 flex-1 hover:underline">
                    <div className="truncate font-medium">{p.display_name}</div>
                    <div className="text-xs text-[var(--foreground-muted)]">
                      Age {p.age ?? "—"} · eGFR {p.egfr ?? "Not recorded"} · {p.medications.length} med(s)
                    </div>
                  </Link>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={runCheck.isPending}
                    onClick={() => runCheck.mutate(p.id)}
                  >
                    <Play className="h-3 w-3" />
                    Assess
                  </Button>
                </div>
              ))}
            </div>
          )}
        </section>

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
      </div>
    </main>
  );
}
