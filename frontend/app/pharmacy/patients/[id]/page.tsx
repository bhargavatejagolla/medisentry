"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  ClipboardList,
  FileText,
  History,
  Pill,
  ShieldAlert,
  Stethoscope,
} from "lucide-react";
import { pharmacyApi } from "@/lib/pharmacy-api";
import { useAuth } from "@/lib/auth-context";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { PatientMedicationReconciliation } from "@/components/patient-medication-reconciliation";
import { Badge, Button, Skeleton } from "@/components/ui";

function prettyDate(value?: string | null) {
  if (!value) return "—";
  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function allergyLabel(status: string) {
  if (status === "unknown") return "Unknown (not yet clinically assessed)";
  if (status === "none_known") return "No known allergies recorded";
  return status.replaceAll("_", " ");
}

export default function PharmacistPatientContextPage() {
  const params = useParams<{ id: string }>();
  const patientId = params?.id ?? "";
  const { loading: authLoading, activeOrganization, activePermissions } = useAuth();

  const canReadContext =
    Boolean(activeOrganization) &&
    (activePermissions.includes("patient.read") ||
      activePermissions.includes("prescription.review"));
  const canReconcile = activePermissions.includes("prescription.reconcile");

  const contextQ = useQuery({
    queryKey: ["pharmacy-patient-context", activeOrganization?.id ?? "none", patientId],
    queryFn: () => pharmacyApi.getPatientContext(patientId),
    enabled: Boolean(patientId) && canReadContext,
  });

  if (authLoading || contextQ.isLoading) {
    return (
      <main className="mx-auto max-w-7xl space-y-4 p-6">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-64 w-full" />
      </main>
    );
  }

  if (!canReadContext) {
    return (
      <main className="mx-auto max-w-2xl p-6">
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-3">
          <h1 className="text-base font-semibold text-[var(--severity-high-fg)]">
            Authorized Patient Context Access Required
          </h1>
          <p className="text-sm text-[var(--foreground-muted)]">
            You need <code>patient.read</code> or <code>prescription.review</code> within an active organization.
          </p>
          <Button asChild size="sm">
            <Link href="/pharmacy">Back to Pharmacist Command Center</Link>
          </Button>
        </div>
      </main>
    );
  }

  if (contextQ.error || !contextQ.data) {
    return (
      <main className="mx-auto max-w-5xl p-6 space-y-4">
        <Link href="/pharmacy" className="inline-flex items-center text-xs text-[var(--foreground-muted)] hover:underline">
          <ArrowLeft className="mr-1 h-3.5 w-3.5" /> Back to Pharmacist Command Center
        </Link>
        <ErrorPanel error={contextQ.error ?? new Error("Patient context unavailable")} onRetry={() => contextQ.refetch()} />
      </main>
    );
  }

  const ctx = contextQ.data;

  return (
    <main className="mx-auto max-w-7xl space-y-6 p-6">
      {/* Header & Baseline */}
      <section className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <Link href="/pharmacy" className="inline-flex items-center text-xs text-[var(--foreground-muted)] hover:underline">
              <ArrowLeft className="mr-1 h-3.5 w-3.5" /> Pharmacist Command Center
            </Link>
            <h1 className="mt-1 text-2xl font-semibold">
              {ctx.patient.preferred_name || ctx.patient.display_name}
            </h1>
            <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-[var(--foreground-muted)]">
              <span>Age: {ctx.patient.age ?? "—"}</span>
              <span>Weight: {ctx.patient.weight_kg != null ? `${ctx.patient.weight_kg} kg` : "—"}</span>
              <span>eGFR: {ctx.patient.egfr ?? "—"}</span>
              <span>Pregnancy: {ctx.patient.pregnancy_status ?? "unknown"}</span>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Badge variant={ctx.patient.allergy_status === "unknown" ? "warning" : "neutral"}>
              Allergies: {allergyLabel(ctx.patient.allergy_status)}
            </Badge>
            <Button asChild size="sm" variant="secondary">
              <Link href={`/patients/${patientId}`}>Open Full Patient 360°</Link>
            </Button>
          </div>
        </div>
      </section>

      {/* Verified vs Unconfirmed Medications */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Pill className="h-4 w-4 text-[var(--primary)]" />
              Verified Medications ({ctx.verified_medications.length})
            </div>
            <Badge variant="success">Clinically Verified</Badge>
          </div>
          {ctx.verified_medications.length === 0 ? (
            <p className="text-sm text-[var(--foreground-muted)]">No verified medications recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {ctx.verified_medications.map((m) => (
                <div key={m.id} className="rounded-lg border border-[var(--border)] p-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">{m.name}</span>
                    <Badge variant="neutral">{m.status}</Badge>
                  </div>
                  <div className="mt-1 text-xs text-[var(--foreground-muted)]">
                    {[m.strength, m.dose, m.route, m.frequency].filter(Boolean).join(" · ") || "Details unspecified"}
                    {" · "}Source: {m.source}
                    {m.verified_at ? ` · Verified ${prettyDate(m.verified_at)}` : ""}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <AlertTriangle className="h-4 w-4 text-[var(--warning)]" />
              Unconfirmed / Patient-Reported ({ctx.unconfirmed_medications.length})
            </div>
            <Badge variant="warning">Requires Verification</Badge>
          </div>
          {ctx.unconfirmed_medications.length === 0 ? (
            <p className="text-sm text-[var(--foreground-muted)]">No unconfirmed medication entries.</p>
          ) : (
            <div className="space-y-2">
              {ctx.unconfirmed_medications.map((m) => (
                <div key={m.id} className="rounded-lg border border-dashed border-[var(--border)] p-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">{m.original_name}</span>
                    <Badge variant="neutral">{m.verification_status}</Badge>
                  </div>
                  <div className="mt-1 text-xs text-[var(--foreground-muted)]">
                    Source: {m.source} · Identity: {m.resolution_status}
                    {m.resolution_ambiguity ? " (Ambiguous)" : ""}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Reconciliation Workspace (Phase 2.3) */}
      <PatientMedicationReconciliation patientId={patientId} readOnly={!canReconcile} />

      {/* Allergies, Conditions, Observations with Provenance */}
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <ShieldAlert className="h-4 w-4 text-[var(--primary)]" />
            Allergies ({ctx.allergies.length})
          </div>
          {ctx.allergies.length === 0 ? (
            <p className="text-xs text-[var(--foreground-muted)]">
              {ctx.patient.allergy_status === "unknown"
                ? "Allergy history is unknown and not yet confirmed."
                : "No allergy entries recorded."}
            </p>
          ) : (
            <div className="space-y-2">
              {ctx.allergies.map((a) => (
                <div key={a.id} className="rounded-lg border border-[var(--border)] p-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-sm">{a.substance}</span>
                    <Badge variant={a.verification_status === "verified" ? "success" : "warning"}>
                      {a.verification_status}
                    </Badge>
                  </div>
                  <div className="mt-1 text-[var(--foreground-muted)]">
                    {a.reaction || "Reaction unspecified"} · Source: {a.source}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Stethoscope className="h-4 w-4 text-[var(--primary)]" />
            Conditions ({ctx.conditions.length})
          </div>
          {ctx.conditions.length === 0 ? (
            <p className="text-xs text-[var(--foreground-muted)]">No conditions recorded.</p>
          ) : (
            <div className="space-y-2">
              {ctx.conditions.map((c) => (
                <div key={c.id} className="rounded-lg border border-[var(--border)] p-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-sm">{c.condition_name}</span>
                    <Badge variant={c.verification_status === "verified" ? "success" : "warning"}>
                      {c.verification_status}
                    </Badge>
                  </div>
                  <div className="mt-1 text-[var(--foreground-muted)]">
                    Status: {c.status} · Source: {c.source}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Activity className="h-4 w-4 text-[var(--primary)]" />
            Observations ({ctx.observations.length})
          </div>
          {ctx.observations.length === 0 ? (
            <p className="text-xs text-[var(--foreground-muted)]">No clinical observations recorded.</p>
          ) : (
            <div className="space-y-2">
              {ctx.observations.slice(0, 6).map((o) => (
                <div key={o.id} className="rounded-lg border border-[var(--border)] p-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium">
                      {o.observation_type}: {o.value_numeric ?? o.value_text ?? "—"} {o.unit ?? ""}
                    </span>
                    <Badge variant={o.verification_status === "verified" ? "success" : "warning"}>
                      {o.verification_status}
                    </Badge>
                  </div>
                  <div className="mt-1 text-[var(--foreground-muted)]">
                    Source: {o.source} · {prettyDate(o.observed_at)}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Documents, Safety Alerts & Escalations */}
      <div className="grid gap-6 lg:grid-cols-2">
        {ctx.documents && (
          <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <FileText className="h-4 w-4 text-[var(--primary)]" />
              Prescription Documents ({ctx.documents.length})
            </div>
            {ctx.documents.length === 0 ? (
              <p className="text-xs text-[var(--foreground-muted)]">No prescription documents uploaded.</p>
            ) : (
              <div className="space-y-2">
                {ctx.documents.map((d) => (
                  <div key={d.id} className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-xs">
                    <div className="min-w-0 pr-2">
                      <div className="truncate font-medium text-sm">{d.filename}</div>
                      <div className="text-[var(--foreground-muted)]">
                        {d.prescriber_name || "Prescriber unspecified"} · {prettyDate(d.created_at)}
                      </div>
                    </div>
                    {d.job_id && (
                      <Button asChild size="sm" variant="secondary">
                        <Link href={`/pharmacy/patients/${patientId}/prescriptions/${d.job_id}/review`}>
                          Review ({d.job_status})
                          <ArrowRight className="h-3 w-3" />
                        </Link>
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {ctx.safety_alerts && (
          <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <ShieldAlert className="h-4 w-4 text-[var(--primary)]" />
              Safety Alerts &amp; Escalations ({ctx.safety_alerts.length})
            </div>
            {ctx.safety_alerts.length === 0 ? (
              <p className="text-xs text-[var(--foreground-muted)]">No safety alerts recorded for this patient.</p>
            ) : (
              <div className="space-y-2">
                {ctx.safety_alerts.slice(0, 6).map((a) => (
                  <Link
                    key={a.id}
                    href={`/alerts/${a.id}`}
                    className="flex items-center justify-between rounded-lg border border-[var(--border)] p-3 text-xs hover:border-[var(--primary)]/50"
                  >
                    <div className="min-w-0 pr-2">
                      <div className="truncate font-medium text-sm">{a.title}</div>
                      <div className="text-[var(--foreground-muted)]">
                        {a.severity} · {a.review_status} · {a.issue_type}
                      </div>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-[var(--foreground-muted)]" />
                  </Link>
                ))}
              </div>
            )}
          </section>
        )}
      </div>

      {/* Medication Change History & Audit Trail */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <History className="h-4 w-4 text-[var(--primary)]" />
            Medication Change History ({ctx.medication_changes.length})
          </div>
          {ctx.medication_changes.length === 0 ? (
            <p className="text-xs text-[var(--foreground-muted)]">No medication changes recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {ctx.medication_changes.slice(0, 8).map((c) => (
                <div key={c.id} className="rounded-lg border border-[var(--border)] p-2.5 text-xs">
                  <div className="font-medium">{c.change_type.replaceAll("_", " ")}</div>
                  <div className="text-[var(--foreground-muted)]">Recorded {prettyDate(c.recorded_at)}</div>
                </div>
              ))}
            </div>
          )}
        </section>

        {ctx.audit_events && (
          <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <ClipboardList className="h-4 w-4 text-[var(--primary)]" />
              Authorized Audit Trail ({ctx.audit_events.length})
            </div>
            {ctx.audit_events.length === 0 ? (
              <p className="text-xs text-[var(--foreground-muted)]">No audit events recorded.</p>
            ) : (
              <div className="space-y-2">
                {ctx.audit_events.slice(0, 8).map((ev) => (
                  <div key={ev.id} className="rounded-lg border border-[var(--border)] p-2.5 text-xs">
                    <div className="font-medium">
                      {ev.action} · {ev.target_type}
                    </div>
                    <div className="text-[var(--foreground-muted)]">{prettyDate(ev.occurred_at)}</div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
