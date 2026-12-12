"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import { EmptyState } from "@/components/empty-state";
import { SampleLoader } from "@/components/sample-loader";
import { TableSkeleton } from "@/components/feedback/page-skeleton";
import { ErrorPanel } from "@/components/feedback/error-panel";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui";

export default function PatientsPage() {
  const q = useQuery({
    queryKey: queryKeys.patients.all,
    queryFn: api.listPatients,
  });

  if (q.isLoading) return <TableSkeleton rows={4} />;
  if (q.error) {
    return (
      <ErrorPanel
        error={q.error}
        onRetry={() => q.refetch()}
        backHref="/"
      />
    );
  }

  const list = q.data ?? [];
  if (list.length === 0) {
    return (
      <div className="space-y-4">
        <h1 className="type-h1">Patients</h1>
        <EmptyState title="No patients yet" hint="Load samples to begin.">
          <SampleLoader />
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <p className="type-overline text-[var(--primary)]">Patient Registry</p>
        <h1 className="type-h1 mt-1">Patients</h1>
      </div>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Record</TableHead>
            <TableHead>Age</TableHead>
            <TableHead>eGFR</TableHead>
            <TableHead>Pregnant</TableHead>
            <TableHead>Medications</TableHead>
            <TableHead>Diagnoses</TableHead>
            <TableHead className="text-right">Action</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {list.map((p) => (
            <TableRow key={p.id}>
              <TableCell className="type-data text-xs text-[var(--foreground-muted)]">
                {p.id.slice(0, 8)}
              </TableCell>
              <TableCell className="type-data">{p.age ?? "—"}</TableCell>
              <TableCell className="type-data">{p.egfr ?? "—"}</TableCell>
              <TableCell>{p.pregnant ? "Yes" : "No"}</TableCell>
              <TableCell className="type-data">{p.medications.length}</TableCell>
              <TableCell className="text-[var(--foreground-muted)]">
                {p.diagnoses.join(", ") || "—"}
              </TableCell>
              <TableCell className="text-right">
                <Link
                  href={`/patients/${p.id}`}
                  aria-label={`Open record for patient ${p.id.slice(0, 8)}`}
                  className="font-medium text-[var(--link)] hover:underline"
                >
                  Open →
                </Link>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
