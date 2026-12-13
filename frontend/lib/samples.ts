import type { PatientCreate } from "./schemas";

export const SAMPLE_PATIENTS: PatientCreate[] = [
  {
    display_name: "Robert Morgan",
    age: 68,
    weight_kg: 72,
    egfr: 32,
    pregnant: false,
    diagnoses: ["hypertension", "type 2 diabetes", "atrial fibrillation"],
    medications: [
      { original_name: "Warf", strength: "5mg", status: "active", source: "clinician", verified: true },
      { original_name: "Brufen 400mg", status: "active", source: "patient", verified: false },
      { original_name: "Metfornin 500mg", status: "active", source: "patient", verified: false },
      { original_name: "Zestril", status: "active", source: "clinician", verified: true },
      { original_name: "Aldactone", status: "active", source: "clinician", verified: true },
      { original_name: "Digoxin", status: "active", source: "clinician", verified: true },
      { original_name: "Glucophage", status: "active", source: "patient", verified: false },
      { original_name: "Unknown-Pill", status: "unknown", source: "patient", verified: false },
    ],
  },
  {
    display_name: "Amelia Carter",
    age: 34,
    weight_kg: 65,
    egfr: 95,
    pregnant: false,
    diagnoses: [],
    medications: [
      { original_name: "Paracetamol 500mg", status: "active", source: "patient", verified: false },
      { original_name: "Omeprazole", status: "active", source: "clinician", verified: true },
    ],
  },
  {
    display_name: "Sofia Bennett",
    age: 29,
    weight_kg: 60,
    egfr: 110,
    pregnant: true,
    diagnoses: [],
    medications: [
      { original_name: "Warfarin", status: "active", source: "clinician", verified: true },
      { original_name: "Lipitor", status: "active", source: "patient", verified: false },
    ],
  },
];
