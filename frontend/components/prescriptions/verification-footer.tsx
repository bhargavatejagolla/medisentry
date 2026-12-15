"use client";

import { useState } from "react";
import { Button, Input } from "@/components/ui";

export function VerificationFooter({
  jobStatus,
  approvalBlockers,
  isSubmitting,
  onSubmit,
}: {
  jobStatus: string;
  approvalBlockers: string[];
  isSubmitting?: boolean;
  onSubmit: (payload: { decision: "approved" | "rejected" | "needs_reupload"; patient_identity_confirmed: boolean; notes?: string }) => void;
}) {
  const [identityConfirmed, setIdentityConfirmed] = useState(false);
  const [notes, setNotes] = useState("");

  return (
    <section className="space-y-3 rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="type-h3">Prescription-Level Verification</h3>
        <span className="text-xs font-medium text-[var(--foreground-muted)]">Job Status: {jobStatus}</span>
      </div>

      {approvalBlockers.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-xs text-amber-600 dark:text-amber-400">
          {approvalBlockers.map((b) => (
            <li key={b}>{b}</li>
          ))}
        </ul>
      )}

      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={identityConfirmed}
          onChange={(e) => setIdentityConfirmed(e.target.checked)}
        />
        <span>I confirm the patient identity on this prescription matches the active patient chart.</span>
      </label>

      <Input
        aria-label="Prescription verification notes"
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        placeholder="Verification notes or re-upload reason"
      />

      <div className="flex flex-wrap justify-end gap-2">
        <Button
          type="button"
          size="sm"
          variant="ghost"
          disabled={isSubmitting}
          onClick={() =>
            onSubmit({
              decision: "needs_reupload",
              patient_identity_confirmed: identityConfirmed,
              notes: notes.trim() || "Requested clearer document upload",
            })
          }
        >
          Request Re-upload
        </Button>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          disabled={isSubmitting}
          onClick={() =>
            onSubmit({
              decision: "rejected",
              patient_identity_confirmed: identityConfirmed,
              notes: notes.trim() || "Prescription rejected by clinician",
            })
          }
        >
          Reject Prescription
        </Button>
        <Button
          type="button"
          size="sm"
          variant="primary"
          disabled={isSubmitting || !identityConfirmed}
          onClick={() =>
            onSubmit({
              decision: "approved",
              patient_identity_confirmed: identityConfirmed,
              notes: notes.trim() || "Prescription verified by clinician",
            })
          }
        >
          Approve Prescription
        </Button>
      </div>
    </section>
  );
}
