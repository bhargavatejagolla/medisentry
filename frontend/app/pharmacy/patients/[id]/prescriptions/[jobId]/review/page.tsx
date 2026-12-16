import { StaffReviewGate } from "@/components/prescriptions/staff-review-gate";

export default async function PharmacyPrescriptionReviewPage({
  params,
}: {
  params: Promise<{ id: string; jobId: string }>;
}) {
  const { id, jobId } = await params;
  return <StaffReviewGate patientId={id} jobId={jobId} />;
}
