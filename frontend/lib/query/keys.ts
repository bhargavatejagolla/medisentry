export const queryKeys = {
  patients: {
    all: ["patients"] as const,
    detail: (id: string) => ["patient", id] as const,
  },
  assessments: {
    detail: (id: string) => ["assessment", id] as const,
    history: (patientId: string) => ["history", patientId] as const,
    diff: (id: string) => ["diff", id] as const,
  },
};
