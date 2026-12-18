"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Send } from "lucide-react";
import { pharmacyApi } from "@/lib/pharmacy-api";
import { useAuth } from "@/lib/auth-context";
import { useToast } from "@/components/feedback/toast-provider";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui";

export function AlertEscalationPanel({
  alertId,
  alertVersion,
  members: _members,
}: {
  alertId: string;
  alertVersion?: number;
  members: Array<{ user_id: string; display_name?: string | null; email?: string | null; role_name?: string | null }>;
}) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const { user, activePermissions } = useAuth();
  const canEscalate = activePermissions.includes("alert.review");
  const canRespondAsClinician = activePermissions.includes("assessment.run");
  const isSupervisor =
    activePermissions.includes("organization.manage") ||
    activePermissions.includes("platform.manage");

  const [reason, setReason] = useState("");
  const [summary, setSummary] = useState("");
  const [clinicianId, setClinicianId] = useState("");
  const [responseNotes, setResponseNotes] = useState<Record<string, string>>({});

  const cliniciansQ = useQuery({
    queryKey: ["alerts", "assignable-clinicians"],
    queryFn: () => pharmacyApi.listAssignableClinicians(),
    enabled: canEscalate,
  });

  const eligibleClinicians = cliniciansQ.data ?? [];

  const escalationsQ = useQuery({
    queryKey: ["alerts", "escalations", alertId],
    queryFn: () => pharmacyApi.listAlertEscalations(alertId),
    enabled: Boolean(alertId),
  });

  const createMut = useMutation({
    mutationFn: () =>
      pharmacyApi.createAlertEscalation(alertId, {
        reason: reason.trim(),
        clinical_summary: summary.trim() || null,
        assigned_clinician_user_id: clinicianId || null,
        expected_alert_version: alertVersion,
      }),
    onSuccess: () => {
      setReason("");
      setSummary("");
      void qc.invalidateQueries({ queryKey: ["alerts", "escalations", alertId] });
      void qc.invalidateQueries({ queryKey: ["alerts", "detail", alertId] });
      void qc.invalidateQueries({ queryKey: ["pharmacy-escalations"] });
      void qc.invalidateQueries({ queryKey: ["pharmacy-summary"] });
      toast({ tone: "success", title: "Clinical escalation recorded" });
    },
    onError: (err) => {
      toast({ tone: "error", title: "Escalation failed", description: (err as Error).message });
    },
  });

  const respondMut = useMutation({
    mutationFn: ({
      escalationId,
      action,
      response_note,
      expected_version,
    }: {
      escalationId: string;
      action: "acknowledge" | "respond" | "close";
      response_note?: string | null;
      expected_version?: number;
    }) =>
      pharmacyApi.respondToEscalation(escalationId, {
        action,
        response_note,
        expected_version,
        idempotency_key:
          typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
            ? crypto.randomUUID()
            : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["alerts", "escalations", alertId] });
      void qc.invalidateQueries({ queryKey: ["pharmacy-escalations"] });
      toast({ tone: "success", title: "Escalation updated" });
    },
    onError: (err) => {
      toast({ tone: "error", title: "Update failed", description: (err as Error).message });
    },
  });

  const escalations = escalationsQ.data ?? [];

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <AlertTriangle className="h-4 w-4 text-[var(--warning)]" />
          Clinician Escalation &amp; Handoff ({escalations.length})
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {!canRespondAsClinician && canEscalate && (
          <p className="rounded-lg border border-[var(--border)] bg-[var(--surface-1)] p-2.5 text-xs text-[var(--foreground-muted)]">
            Medically clearing (resolving or dismissing) an alert requires clinician authority (<code>assessment.run</code>). Escalate unresolved concerns to a clinician below.
          </p>
        )}

        {canEscalate && (
          <div className="space-y-2 rounded-lg border border-[var(--border)] p-3">
            <div className="text-xs font-semibold">Escalate to Clinician</div>
            <Input
              aria-label="Escalation reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Reason for clinician escalation (required)"
            />
            <Input
              aria-label="Clinical summary"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="Optional clinical context / medication summary"
            />
            <select
              aria-label="Assign clinician"
              value={clinicianId}
              disabled={cliniciansQ.isLoading || Boolean(cliniciansQ.error)}
              onChange={(e) => setClinicianId(e.target.value)}
              className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs disabled:opacity-60"
            >
              <option value="">
                {cliniciansQ.isLoading
                  ? "Loading eligible clinicians…"
                  : cliniciansQ.error
                    ? "Could not load eligible clinicians (unassigned only)"
                    : "Any authorized clinician (unassigned)"}
              </option>
              {eligibleClinicians.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.display_name || m.email || m.user_id}
                  {m.role ? ` (${m.role})` : ""}
                </option>
              ))}
            </select>
            {cliniciansQ.error && (
              <div className="flex items-center justify-between text-[11px] text-[var(--severity-high-fg)]">
                <span>Eligible clinician list unavailable; you can still escalate unassigned or retry.</span>
                <button
                  type="button"
                  onClick={() => void cliniciansQ.refetch()}
                  className="underline hover:no-underline"
                >
                  Retry
                </button>
              </div>
            )}
            <Button
              type="button"
              size="sm"
              disabled={createMut.isPending || reason.trim().length < 3}
              onClick={() => createMut.mutate()}
            >
              <Send className="h-3.5 w-3.5" />
              {createMut.isPending ? "Escalating…" : "Create Escalation"}
            </Button>
          </div>
        )}

        {escalations.length === 0 ? (
          <p className="text-xs text-[var(--foreground-muted)]">No escalations recorded for this alert.</p>
        ) : (
          <div className="space-y-2">
            {escalations.map((esc) => {
              const isAssignedClinician =
                !esc.assigned_clinician_user_id ||
                esc.assigned_clinician_user_id === user?.id;
              const canRespondToThis =
                canRespondAsClinician && (isAssignedClinician || isSupervisor);

              return (
              <div key={esc.id} className="space-y-2 rounded-lg border border-[var(--border)] p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold">
                    Escalated by {esc.escalated_by_name}
                    {" · "}
                    Owner: {esc.assigned_clinician_name || "Any authorized clinician"}
                  </span>
                  <Badge variant={esc.status === "closed" || esc.status === "responded" ? "success" : "info"}>
                    {esc.status}
                  </Badge>
                </div>
                <p>{esc.reason}</p>
                {esc.clinical_summary && (
                  <p className="text-[var(--foreground-muted)]">Summary: {esc.clinical_summary}</p>
                )}
                {esc.clinician_response && (
                  <div className="rounded bg-[var(--status-active-bg)] p-2 text-[var(--status-active-fg)]">
                    <CheckCircle2 className="mr-1 inline h-3 w-3" />
                    Clinician response ({esc.responded_by_name || "Clinician"}): {esc.clinician_response}
                  </div>
                )}
                {canRespondAsClinician && esc.status !== "closed" && !canRespondToThis && (
                  <p className="rounded border border-[var(--border)] bg-[var(--surface-1)] p-2 text-[var(--foreground-muted)]">
                    Assigned to {esc.assigned_clinician_name || "another clinician"}. Only the assigned clinician or an organization supervisor can respond.
                  </p>
                )}
                {canRespondToThis && esc.status !== "closed" && (
                  <div className="space-y-2 border-t border-[var(--border)] pt-2">
                    {!isAssignedClinician && isSupervisor && (
                      <Badge variant="warning">Supervisor override</Badge>
                    )}
                    <Input
                      aria-label="Clinician response note"
                      value={responseNotes[esc.id] ?? ""}
                      onChange={(e) =>
                        setResponseNotes((prev) => ({ ...prev, [esc.id]: e.target.value }))
                      }
                      placeholder="Clinician response or outcome note"
                    />
                    <div className="flex flex-wrap gap-1.5">
                      {esc.status === "open" && (
                        <Button
                          type="button"
                          size="sm"
                          variant="secondary"
                          disabled={respondMut.isPending}
                          onClick={() =>
                            respondMut.mutate({
                              escalationId: esc.id,
                              action: "acknowledge",
                              expected_version: esc.version,
                            })
                          }
                        >
                          Acknowledge
                        </Button>
                      )}
                      {(esc.status === "open" || esc.status === "acknowledged") && (
                        <Button
                          type="button"
                          size="sm"
                          disabled={respondMut.isPending || !(responseNotes[esc.id] ?? "").trim()}
                          onClick={() =>
                            respondMut.mutate({
                              escalationId: esc.id,
                              action: "respond",
                              response_note: (responseNotes[esc.id] ?? "").trim(),
                              expected_version: esc.version,
                            })
                          }
                        >
                          Record Response
                        </Button>
                      )}
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={respondMut.isPending}
                        onClick={() =>
                          respondMut.mutate({
                            escalationId: esc.id,
                            action: "close",
                            response_note: (responseNotes[esc.id] ?? "").trim() || null,
                            expected_version: esc.version,
                          })
                        }
                      >
                        Close Escalation
                      </Button>
                    </div>
                  </div>
                )}
              </div>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
