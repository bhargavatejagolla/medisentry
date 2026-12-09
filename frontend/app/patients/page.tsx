"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api } from "@/lib/api";
import { EmptyState } from "@/components/empty-state";
import { SampleLoader } from "@/components/sample-loader";

export default function PatientsPage() {
  const q = useQuery({ queryKey: ["patients"], queryFn: api.listPatients });

  if (q.isLoading) return <div>Loading…</div>;
  if (q.error)
    return <EmptyState title="Cannot reach backend" hint={(q.error as Error).message} />;

  const list = q.data ?? [];
  if (list.length === 0) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold">Patients</h1>
        <EmptyState title="No patients yet" hint="Load samples to begin.">
          <SampleLoader />
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Patients</h1>
      <div className="overflow-hidden rounded-xl border border-[var(--color-border)]">
        <table className="w-full text-sm">
          <thead className="bg-[var(--color-panel)] text-left text-xs uppercase tracking-wide text-[var(--color-muted)]">
            <tr>
              <th className="px-4 py-2">Age</th>
              <th className="px-4 py-2">eGFR</th>
              <th className="px-4 py-2">Pregnant</th>
              <th className="px-4 py-2">Medications</th>
              <th className="px-4 py-2">Diagnoses</th>
              <th className="px-4 py-2"></th>
            </tr>
          </thead>
          <tbody>
            {list.map((p) => (
              <tr
                key={p.id}
                className="border-t border-[var(--color-border)] hover:bg-[var(--color-panel)]"
              >
                <td className="px-4 py-2">{p.age ?? "—"}</td>
                <td className="px-4 py-2">{p.egfr ?? "—"}</td>
                <td className="px-4 py-2">{p.pregnant ? "Yes" : "No"}</td>
                <td className="px-4 py-2">{p.medications.length}</td>
                <td className="px-4 py-2 text-[var(--color-muted)]">
                  {p.diagnoses.join(", ") || "—"}
                </td>
                <td className="px-4 py-2 text-right">
                  <Link
                    href={`/patients/${p.id}`}
                    className="text-[var(--color-accent)] hover:underline"
                  >
                    Open →
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
