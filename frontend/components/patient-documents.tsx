"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Download, FileSearch, FileText, UploadCloud } from "lucide-react";
import { api } from "@/lib/api";
import { prescriptionReviewApi } from "@/lib/prescription-review-api";
import { queryKeys } from "@/lib/query/keys";
import { Button } from "@/components/ui";
import { useToast } from "@/components/feedback/toast-provider";

const MAX_BYTES = 10 * 1024 * 1024;
const ACCEPT = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png";

export function PatientDocuments({ patientId, readOnly = false }: { patientId: string; readOnly?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const [prescriberName, setPrescriberName] = useState("");
  const [prescriberSpecialty, setPrescriberSpecialty] = useState("");
  const [facilityName, setFacilityName] = useState("");
  const [prescriptionDate, setPrescriptionDate] = useState("");
  const router = useRouter();
  const qc = useQueryClient();
  const { toast } = useToast();
  const key = queryKeys.documents.patient(patientId);
  const documents = useQuery({ queryKey: key, queryFn: () => api.listPatientDocuments(patientId) });
  const startRxReview = useMutation({
    mutationFn: async (documentId: string) => {
      const existing = await prescriptionReviewApi.listJobs(patientId, documentId);
      if (existing.length > 0) return existing[0];
      return prescriptionReviewApi.enqueueJob(patientId, documentId);
    },
    onSuccess: (job) => {
      router.push(`/patients/${patientId}/prescriptions/${job.id}/review`);
    },
    onError: (error) => toast({ tone: "error", title: "Unable to open Rx review", description: (error as Error).message }),
  });
  const upload = useMutation({
    mutationFn: (file: File) =>
      api.uploadPatientDocument(patientId, file, {
        prescriber_name: prescriberName,
        prescriber_specialty: prescriberSpecialty,
        facility_name: facilityName,
        prescription_date: prescriptionDate,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: key });
      toast({ tone: "success", title: "Document uploaded", description: "The private patient document is stored." });
      if (input.current) input.current.value = "";
      setPrescriberName("");
      setPrescriberSpecialty("");
      setFacilityName("");
      setPrescriptionDate("");
    },
    onError: (error) => toast({ tone: "error", title: "Upload failed", description: (error as Error).message }),
  });

  async function download(documentId: string) {
    try {
      const result = await api.getPatientDocumentDownload(patientId, documentId);
      window.location.assign(result.signed_url);
    } catch (error) {
      toast({ tone: "error", title: "Download unavailable", description: (error as Error).message });
    }
  }

  function chooseFile(file?: File) {
    if (!file) return;
    if (file.size > MAX_BYTES) {
      toast({ tone: "error", title: "File too large", description: "Maximum document size is 10 MB." });
      return;
    }
    if (!["application/pdf", "image/jpeg", "image/png"].includes(file.type)) {
      toast({ tone: "error", title: "Unsupported file", description: "Choose a PDF, JPEG or PNG document." });
      return;
    }
    upload.mutate(file);
  }

  return (
    <section id="clinical-documents" className="space-y-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="type-h2">Clinical documents</h2>
          <p className="type-small text-[var(--foreground-muted)]">Private patient files · PDF, JPEG or PNG · 10 MB maximum</p>
        </div>
        {!readOnly && <>
          <input ref={input} type="file" accept={ACCEPT} className="sr-only" aria-label="Choose clinical document" onChange={(event) => chooseFile(event.target.files?.[0])} />
          <Button type="button" variant="secondary" disabled={upload.isPending} onClick={() => input.current?.click()}>
            <UploadCloud className="mr-2 h-4 w-4" />{upload.isPending ? "Uploading…" : "Upload document"}
          </Button>
        </>}
      </div>
      {readOnly && <p className="type-small text-[var(--foreground-muted)]" role="note">Archived patient records are read-only. Documents can be viewed but not added.</p>}
      {!readOnly && (
        <div className="grid gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-sunken)]/50 p-3 sm:grid-cols-2 lg:grid-cols-4">
          <input
            type="text"
            value={prescriberName}
            onChange={(e) => setPrescriberName(e.target.value)}
            placeholder="Prescriber (e.g. Dr. Rao)"
            aria-label="Prescriber name"
            className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs"
          />
          <input
            type="text"
            value={prescriberSpecialty}
            onChange={(e) => setPrescriberSpecialty(e.target.value)}
            placeholder="Specialty (e.g. Cardiology)"
            aria-label="Prescriber specialty"
            className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs"
          />
          <input
            type="text"
            value={facilityName}
            onChange={(e) => setFacilityName(e.target.value)}
            placeholder="Clinic / Hospital"
            aria-label="Clinic or hospital"
            className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs"
          />
          <input
            type="date"
            value={prescriptionDate}
            onChange={(e) => setPrescriptionDate(e.target.value)}
            aria-label="Prescription date"
            className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs"
          />
        </div>
      )}
      {documents.isLoading && <p className="type-small text-[var(--foreground-muted)]" role="status">Loading documents…</p>}
      {documents.error && <p role="alert" className="type-small text-[var(--severity-high-fg)]">Unable to load documents: {(documents.error as Error).message}</p>}
      {documents.data?.length === 0 && <p className="type-small text-[var(--foreground-muted)]">No documents have been uploaded for this patient.</p>}
      {documents.data && documents.data.length > 0 && (
        <ul className="divide-y divide-[var(--border)]">
          {documents.data.map((document) => (
            <li key={document.id} className="flex items-center justify-between gap-3 py-3">
              <div className="flex min-w-0 items-center gap-2">
                <FileText className="h-4 w-4 shrink-0 text-[var(--foreground-muted)]" />
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{document.filename}</p>
                  <p className="type-small text-[var(--foreground-muted)]">
                    {(document.size_bytes / 1024).toFixed(0)} KB · {document.content_type}
                    {document.prescriber_name ? ` · ${document.prescriber_name}` : ""}
                    {document.prescriber_specialty ? ` (${document.prescriber_specialty})` : ""}
                    {document.facility_name ? ` · ${document.facility_name}` : ""}
                    {document.prescription_date ? ` · ${document.prescription_date}` : ""}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={startRxReview.isPending}
                  onClick={() => startRxReview.mutate(document.id)}
                >
                  <FileSearch className="mr-1.5 h-3.5 w-3.5" />
                  Review Rx
                </Button>
                <Button type="button" size="sm" variant="ghost" onClick={() => void download(document.id)} aria-label={`Download ${document.filename}`}>
                  <Download className="h-4 w-4" />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
