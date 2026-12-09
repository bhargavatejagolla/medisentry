"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api } from "@/lib/api";
import { MetricCard } from "@/components/metric-card";
import { EmptyState } from "@/components/empty-state";
import { SampleLoader } from "@/components/sample-loader";

export default function DashboardPage() {
  const patients = useQuery({
    queryKey: ["patients"],
    queryFn: api.listPatients,
  });

  if (patients.isLoading) {
    return <div className="text-[var(--color-muted)]">Loading patients…</div>;
  }

  if (patients.error) {
    return (
      <EmptyState
        title="Cannot reach backend"
        hint={(patients.error as Error).message}
      />
    );
  }

  const list = patients.data ?? [];
  const totalMeds = list.reduce((acc, p) => acc + p.medications.length, 0);

  if (list.length === 0) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold">Dashboard</h1>
          <p className="text-sm text-[var(--color-muted)]">
            No patients yet. Load samples to see the engine work.
          </p>
        </div>
        <EmptyState
          title="No patients in the database"
          hint="Load 3 sample patients to demo the full assessment flow."
        >
          <SampleLoader />
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <p className="text-sm text-[var(--color-muted)]">
          Real-time view of patient and medication state.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <MetricCard label="Patients" value={list.length} />
        <MetricCard label="Medications" value={totalMeds} />
        <MetricCard
          label="Pregnant patients"
          value={list.filter((p) => p.pregnant).length}
          tone="muted"
        />
        <MetricCard
          label="Low eGFR (<60)"
          value={list.filter((p) => p.egfr !== null && p.egfr < 60).length}
          tone="moderate"
        />
      </div>

      <div>
        <h2 className="mb-2 text-lg font-semibold">Recent patients</h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {list.map((p) => (
            <Link
              key={p.id}
              href={`/patients/${p.id}`}
              className="rounded-xl border border-[var(--color-border)] bg-[var(--color-panel)] p-4 hover:border-[var(--color-accent)]"
            >
              <div className="text-sm font-medium">
                Patient · {p.age ?? "?"}y
                {p.pregnant && " · pregnant"}
              </div>
              <div className="mt-1 text-xs text-[var(--color-muted)]">
                eGFR {p.egfr ?? "?"} · {p.medications.length} meds
              </div>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
