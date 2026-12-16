"use client";

import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { Search, UserPlus, Users } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";
import { SampleLoader } from "@/components/sample-loader";
import { TableSkeleton } from "@/components/feedback/page-skeleton";
import { ErrorPanel } from "@/components/feedback/error-panel";
import { useToast } from "@/components/feedback/toast-provider";
import { Badge, Button, Card, CardContent, Input, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";

export default function PatientsPage() {
  const [search, setSearch] = useState("");
  const [settledSearch, setSettledSearch] = useState("");
  const [recordStatus, setRecordStatus] = useState<"active" | "archived">("active");
  const [showCreate, setShowCreate] = useState(false);
  const [displayName, setDisplayName] = useState("");
  const [preferredName, setPreferredName] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [localIdentifier, setLocalIdentifier] = useState("");
  const [possibleDuplicate, setPossibleDuplicate] = useState(false);
  const qc = useQueryClient();
  const { toast } = useToast();

  useEffect(() => {
    const handle = window.setTimeout(() => setSettledSearch(search.trim()), 250);
    return () => window.clearTimeout(handle);
  }, [search]);

  const queryKey = useMemo(() => [...queryKeys.patients.all, settledSearch, recordStatus], [settledSearch, recordStatus]);
  const q = useQuery({
    queryKey,
    queryFn: () => api.listPatients(settledSearch, recordStatus),
    placeholderData: (previous) => previous,
  });

  const create = useMutation({
    mutationFn: (allowPossibleDuplicate: boolean) => api.createPatient({
      display_name: displayName.trim(),
      preferred_name: preferredName.trim() || null,
      date_of_birth: dateOfBirth || null,
      identifiers: localIdentifier.trim() ? [{ type: "local", value: localIdentifier.trim() }] : [],
      allow_possible_duplicate: allowPossibleDuplicate,
      medications: [],
      diagnoses: [],
    }),
    onSuccess: async (patient) => {
      await qc.invalidateQueries({ queryKey: queryKeys.patients.all });
      await qc.invalidateQueries({ queryKey: queryKeys.dashboard.summary });
      toast({ tone: "success", title: "Patient registered", description: "The patient record and creator access have been saved." });
      window.location.assign(`/patients/${patient.id}`);
    },
    onError: (error) => {
      const detail = (error as Error).message;
      if (detail.includes('"possible_match":true') || detail.includes('possible_duplicate')) setPossibleDuplicate(true);
      toast({ tone: "error", title: "Registration needs attention", description: detail });
    },
  });

  if (q.isLoading) return <TableSkeleton rows={5} />;
  if (q.error) return <ErrorPanel error={q.error} onRetry={() => q.refetch()} backHref="/" />;

  const list = q.data ?? [];
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="type-overline text-[var(--primary)]">Clinical workspace</p>
          <h1 className="type-h1 mt-1">Patient registry</h1>
          <p className="mt-1 text-sm text-[var(--foreground-muted)]">Search and manage patient records within your active organization.</p>
        </div>
        <Button onClick={() => { setShowCreate((v) => !v); setPossibleDuplicate(false); }}>
          <UserPlus className="h-4 w-4" /> Register patient
        </Button>
      </div>

      {showCreate && (
        <Card>
          <CardContent className="space-y-4 pt-5">
            <div>
              <h2 className="type-h3">Register a patient</h2>
              <p className="type-small mt-1 text-[var(--foreground-muted)]">Only collect information needed to identify and support the patient's care.</p>
            </div>
            <form className="grid gap-3 md:grid-cols-2" onSubmit={(event) => { event.preventDefault(); setPossibleDuplicate(false); create.mutate(false); }}>
              <label className="space-y-1 text-sm">Patient name <span className="text-[var(--danger)]">*</span><Input required maxLength={255} value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder="Full name" /></label>
              <label className="space-y-1 text-sm">Preferred name <Input maxLength={255} value={preferredName} onChange={(e) => setPreferredName(e.target.value)} placeholder="Optional" /></label>
              <label className="space-y-1 text-sm">Date of birth <Input type="date" max={new Date().toISOString().slice(0, 10)} value={dateOfBirth} onChange={(e) => setDateOfBirth(e.target.value)} /></label>
              <label className="space-y-1 text-sm">Organization patient ID <Input maxLength={128} value={localIdentifier} onChange={(e) => setLocalIdentifier(e.target.value)} placeholder="Optional local identifier" /></label>
              {possibleDuplicate && (
                <div className="md:col-span-2 rounded-[var(--radius-md)] border border-[var(--severity-moderate-border)] bg-[var(--severity-moderate-bg)] p-3 text-sm text-[var(--severity-moderate-fg)]">
                  A possible duplicate exists within this organization. Review the match using your authorized patient access before deciding whether a separate record is appropriate. Patient details are not disclosed by the duplicate check.
                  <div className="mt-3"><Button type="button" size="sm" variant="secondary" disabled={create.isPending} onClick={() => create.mutate(true)}>I reviewed it — create a separate record</Button></div>
                </div>
              )}
              <div className="md:col-span-2 flex flex-wrap justify-end gap-2">
                <Button type="button" variant="ghost" onClick={() => setShowCreate(false)}>Cancel</Button>
                <Button type="submit" disabled={create.isPending || !displayName.trim()}>{create.isPending ? "Registering…" : "Create patient record"}</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="flex flex-wrap gap-3">
        <div className="relative min-w-[240px] flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--foreground-subtle)]" />
          <Input className="pl-9" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name, preferred name, ID or identifier" aria-label="Search patients" />
        </div>
        <div className="flex rounded-[var(--radius-md)] border border-[var(--border)] p-1">
          <Button size="sm" variant={recordStatus === "active" ? "secondary" : "ghost"} onClick={() => setRecordStatus("active")}>Active</Button>
          <Button size="sm" variant={recordStatus === "archived" ? "secondary" : "ghost"} onClick={() => setRecordStatus("archived")}>Archived</Button>
        </div>
      </div>

      {q.isFetching && !q.isLoading && <p className="type-small text-[var(--foreground-muted)]" role="status">Updating patient results…</p>}
      {q.isFetching && !q.isLoading && <p className="type-small text-[var(--foreground-muted)]" role="status">Updating patient results…</p>}
      {list.length === 0 ? (
        <Card><CardContent className="flex flex-col items-center py-12 text-center">
          <Users className="mb-3 h-8 w-8 text-[var(--foreground-subtle)]" />
          <h2 className="type-h3">{settledSearch ? "No matching patients" : recordStatus === "archived" ? "No archived patients" : "No patient records yet"}</h2>
          <p className="mt-1 text-sm text-[var(--foreground-muted)]">{settledSearch ? "Try another name or identifier." : "Register a patient to create the first clinical workspace."}</p>
          {!search && recordStatus === "active" && process.env.NODE_ENV === "development" && (
            <div className="mt-4"><SampleLoader /></div>
          )}
        </CardContent></Card>
      ) : (
        <Card className="overflow-hidden">
          <Table>
            <TableHeader><TableRow><TableHead>Patient</TableHead><TableHead>Patient Identifier</TableHead><TableHead>Age</TableHead><TableHead>eGFR</TableHead><TableHead>Medications</TableHead><TableHead>Diagnoses</TableHead><TableHead>Status</TableHead><TableHead className="text-right">Record</TableHead></TableRow></TableHeader>
            <TableBody>{list.map((p) => (
              <TableRow key={p.id}>
                <TableCell><div className="font-medium">{p.preferred_name || p.display_name || `Patient ${p.id.slice(0, 8)}`}</div><div className="type-data text-xs text-[var(--foreground-muted)]">{p.display_name && p.preferred_name ? p.display_name : p.id.slice(0, 8)}</div></TableCell>
                <TableCell className="type-data">{p.identifiers?.[0]?.value ?? "—"}</TableCell>
                <TableCell className="type-data">{p.age ?? "—"}</TableCell>
                <TableCell className="type-data">{p.egfr ?? "—"}</TableCell>
                <TableCell className="type-data">{p.medications.length}</TableCell>
                <TableCell className="max-w-[220px] truncate text-[var(--foreground-muted)]">{p.diagnoses.join(", ") || "—"}</TableCell>
                <TableCell><Badge variant={p.status === "archived" ? "neutral" : "success"}>{p.status ?? "active"}</Badge></TableCell>
                <TableCell className="text-right"><Link href={`/patients/${p.id}`} className="font-medium text-[var(--link)] hover:underline">Open →</Link></TableCell>
              </TableRow>
            ))}</TableBody>
          </Table>
        </Card>
      )}
      <p className="type-small text-[var(--foreground-muted)]">Showing up to 50 records. Access is limited to patients assigned to your account.</p>
    </div>
  );
}
