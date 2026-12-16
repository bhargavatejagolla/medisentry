"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ShieldAlert } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { Button } from "@/components/ui";

export default function PatientPrescriptionReviewRedirectPage() {
  const params = useParams<{ id: string; jobId: string }>();
  const router = useRouter();
  const { loading, activeOrganization, activePermissions } = useAuth();

  const canReview =
    Boolean(activeOrganization) &&
    (activePermissions.includes("prescription.review") ||
      activePermissions.includes("prescription.verify"));

  useEffect(() => {
    if (loading) return;
    if (canReview && params?.id && params?.jobId) {
      router.replace(`/pharmacy/patients/${params.id}/prescriptions/${params.jobId}/review`);
    } else {
      router.replace("/portal");
    }
  }, [loading, canReview, params?.id, params?.jobId, router]);

  return (
    <main className="mx-auto max-w-2xl p-6">
      <div className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-4">
        <div className="flex items-center gap-2 text-[var(--primary)]">
          <ShieldAlert className="h-5 w-5" />
          <h1 className="text-base font-semibold">Redirecting…</h1>
        </div>
        <p className="text-sm text-[var(--foreground-muted)]">
          Prescription review is available only in the staff Pharmacist Workspace. Patients can view prescription status and uploaded documents in the Patient Portal.
        </p>
        <Button asChild size="sm">
          <Link href="/portal">Go to Patient Portal</Link>
        </Button>
      </div>
    </main>
  );
}
