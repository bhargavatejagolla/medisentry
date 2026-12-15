import { PrescriptionReviewWorkspace } from "@/components/prescriptions/prescription-review-workspace";

export default async function PatientPrescriptionReviewPage({
  params,
}: {
  params: Promise<{ id: string; jobId: string }>;
}) {
  const { id, jobId } = await params;
  return <PrescriptionReviewWorkspace patientId={id} jobId={jobId} />;
}
