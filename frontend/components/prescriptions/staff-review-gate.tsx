"use client";

import Link from "next/link";
import { ShieldAlert } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { Button } from "@/components/ui";
import { PrescriptionReviewWorkspace } from "./prescription-review-workspace";

export function StaffReviewGate({
  patientId,
  jobId,
}: {
  patientId: string;
  jobId: string;
}) {
  const { loading, activeOrganization, activePermissions } = useAuth();

  if (loading) {
    return (
      <main className="mx-auto max-w-4xl p-6">
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6 text-sm text-[var(--foreground-muted)]">
          Checking staff authorization…
        </div>
      </main>
    );
  }

  const canReview =
    Boolean(activeOrganization) &&
    (activePermissions.includes("prescription.review") ||
      activePermissions.includes("prescription.verify"));

  if (!canReview) {
    return (
      <main className="mx-auto max-w-2xl p-6">
        <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-4">
          <div className="flex items-center gap-2 text-[var(--danger)]">
            <ShieldAlert className="h-5 w-5" />
            <h1 className="text-base font-semibold">Pharmacist / Clinician Access Required</h1>
          </div>
          <p className="text-sm text-[var(--foreground-muted)]">
            Prescription OCR review and verification are restricted to authorized pharmacy and clinical staff within an active organization.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button asChild size="sm">
              <Link href="/portal">Go to Patient Portal</Link>
            </Button>
            <Button asChild size="sm" variant="secondary">
              <Link href="/pharmacy">Back to Pharmacist Workspace</Link>
            </Button>
          </div>
        </div>
      </main>
    );
  }

  return <PrescriptionReviewWorkspace patientId={patientId} jobId={jobId} />;
}
