"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, CalendarClock, Clock, TrendingUp } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
} from "@/components/ui";
import { useToast } from "@/components/feedback/toast-provider";

export function PatientLongitudinalPanel({ patientId }: { patientId: string }) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [eventFilter, setEventFilter] = useState<string>("");
  const [cadenceDays, setCadenceDays] = useState<string>("30");

  const timelineQ = useQuery({
    queryKey: ["patient-timeline", patientId, eventFilter],
    queryFn: () => api.getPatientLongitudinalTimeline(patientId, eventFilter || undefined),
  });

  const trendsQ = useQuery({
    queryKey: ["patient-trends", patientId],
    queryFn: () => api.getPatientTrends(patientId),
  });

  const scheduleMutation = useMutation({
    mutationFn: () => {
      const days = Math.max(1, Math.min(3650, Number(cadenceDays) || 30));
      return api.setMonitoringSchedule(patientId, days, "active");
    },
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["monitoring-overview"] });
      toast({
        tone: "success",
        title: "Monitoring schedule saved",
        description: `Reassessment cadence set to every ${res.cadence_days} day(s).`,
      });
    },
    onError: (err) => {
      toast({
        tone: "error",
        title: "Failed to save schedule",
        description: err instanceof ApiError ? err.detail : (err as Error).message,
      });
    },
  });

  const points = trendsQ.data?.assessment_points ?? [];
  const egfrSeries = trendsQ.data?.egfr_series ?? [];

  return (
    <div className="space-y-6">
      {/* Longitudinal Trends + Monitoring Cadence */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <TrendingUp className="h-4 w-4 text-[var(--primary)]" />
              Longitudinal Safety Trends & Monitoring Cadence
            </CardTitle>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <CalendarClock className="h-4 w-4 text-[var(--muted)]" />
              <span>Reassess every</span>
              <Input
                aria-label="Monitoring cadence days"
                type="number"
                min={1}
                max={3650}
                value={cadenceDays}
                onChange={(e) => setCadenceDays(e.target.value)}
                className="h-8 w-20"
              />
              <span>days</span>
              <Button
                size="sm"
                variant="outline"
                disabled={scheduleMutation.isPending}
                onClick={() => scheduleMutation.mutate()}
              >
                Save schedule
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {points.length === 0 ? (
            <p className="text-xs text-[var(--muted)]">
              No historical assessments recorded yet. Run an assessment to start tracking longitudinal safety trends.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border)] text-[var(--muted)]">
                    <th className="py-2 pr-3">Assessed</th>
                    <th className="py-2 pr-3">Context</th>
                    <th className="py-2 pr-3">Meds (Unresolved)</th>
                    <th className="py-2 pr-3">Alerts (Open)</th>
                    <th className="py-2 pr-3">High / Mod</th>
                    <th className="py-2 pr-3">DDI / Dup / Renal / Contra</th>
                  </tr>
                </thead>
                <tbody>
                  {points.map((pt) => (
                    <tr
                      key={pt.assessment_id}
                      className="border-b border-[var(--border)]/60"
                    >
                      <td className="py-2 pr-3">
                        <Link
                          href={`/assessments/${pt.assessment_id}`}
                          className="font-medium text-[var(--primary)] hover:underline"
                        >
                          {pt.assessed_at
                            ? new Date(pt.assessed_at).toLocaleString()
                            : pt.assessment_id.slice(0, 8)}
                        </Link>
                      </td>
                      <td className="py-2 pr-3">
                        <Badge
                          variant={
                            pt.completeness_status === "complete"
                              ? "success"
                              : "warning"
                          }
                        >
                          {pt.completeness_status}
                        </Badge>
                      </td>
                      <td className="py-2 pr-3">
                        {pt.medication_count} ({pt.unresolved_med_count})
                      </td>
                      <td className="py-2 pr-3">
                        {pt.total_alerts} ({pt.open_alert_count})
                      </td>
                      <td className="py-2 pr-3">
                        {pt.high_count} / {pt.moderate_count}
                      </td>
                      <td className="py-2 pr-3">
                        {pt.interaction_count} / {pt.duplicate_count} /{" "}
                        {pt.renal_count} / {pt.contraindication_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {egfrSeries.length > 0 && (
            <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3 text-xs">
              <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-[var(--foreground)]">
                <Activity className="h-3.5 w-3.5 text-[var(--primary)]" />
                eGFR Longitudinal Series
              </div>
              <div className="flex flex-wrap gap-3 text-[var(--muted)]">
                {egfrSeries.map((o, idx) => (
                  <span key={`${o.observed_at}-${idx}`}>
                    {o.observed_at
                      ? new Date(o.observed_at).toLocaleDateString()
                      : "—"}
                    : <strong className="text-[var(--foreground)]">{o.value}</strong>{" "}
                    {o.unit ?? ""}
                  </span>
                ))}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Bitemporal Medication & Clinical Timeline */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <Clock className="h-4 w-4 text-[var(--primary)]" />
              Bitemporal Medication & Clinical Timeline
            </CardTitle>
            <select
              aria-label="Filter timeline events"
              value={eventFilter}
              onChange={(e) => setEventFilter(e.target.value)}
              className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] px-2.5 py-1.5 text-xs text-[var(--foreground)]"
            >
              <option value="">All Events</option>
              <option value="medication">Medication Changes</option>
              <option value="observation">Clinical Observations</option>
              <option value="condition">Conditions</option>
              <option value="encounter">Encounters</option>
              <option value="assessment">Safety Assessments</option>
            </select>
          </div>
        </CardHeader>
        <CardContent>
          {(timelineQ.data?.items ?? []).length === 0 ? (
            <p className="text-xs text-[var(--muted)]">
              No longitudinal events recorded for this filter yet.
            </p>
          ) : (
            <ul className="space-y-2.5 text-xs">
              {(timelineQ.data?.items ?? []).map((ev) => (
                <li
                  key={ev.event_id}
                  className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-1)] p-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-[var(--foreground)]">
                      {ev.title}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <Badge variant="neutral">{ev.event_type}</Badge>
                      {ev.source && <Badge variant="neutral">{ev.source}</Badge>}
                    </div>
                  </div>
                  {ev.reason && (
                    <div className="mt-1 text-[var(--muted)]">
                      Note/Reason: {ev.reason}
                    </div>
                  )}
                  <div className="mt-1.5 flex flex-wrap gap-3 text-[11px] text-[var(--muted)]">
                    {ev.effective_at && (
                      <span>
                        Effective: {new Date(ev.effective_at).toLocaleString()}
                      </span>
                    )}
                    {ev.recorded_at && (
                      <span>
                        Recorded: {new Date(ev.recorded_at).toLocaleString()}
                      </span>
                    )}
                    {ev.actor_name && <span>Actor: {ev.actor_name}</span>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
