export const queryKeys = {
  dashboard: {
    summary: ["dashboard", "summary"] as const,
  },
  patients: {
    all: ["patients"] as const,
    detail: (id: string) => ["patient", id] as const,
  },
  documents: {
    patient: (patientId: string) => ["patient-documents", patientId] as const,
  },
  prescriptions: {
    jobs: (patientId: string) => ["prescription-jobs", patientId] as const,
    review: (patientId: string, jobId: string) => ["prescription-review", patientId, jobId] as const,
  },
  assessments: {
    detail: (id: string) => ["assessment", id] as const,
    history: (patientId: string) => ["history", patientId] as const,
    diff: (id: string) => ["diff", id] as const,
  },
};
