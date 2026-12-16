"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Brain,
  ClipboardCheck,
  FileSearch,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { MOTION_EASE, SectionHeader } from "./motion-primitives";

const STEPS = [
  {
    step: "01",
    title: "Multi-Doctor Intake",
    subtitle: "Private prescription upload & provenance",
    icon: FileSearch,
    detail:
      "Prescriptions enter with doctor, specialty, clinic, and date preserved in patient-scoped private storage.",
    boundary: "Nothing enters active medications without human review.",
  },
  {
    step: "02",
    title: "CPU OCR & Extraction",
    subtitle: "PaddleOCR + field-level bounding boxes",
    icon: ScanLine,
    detail:
      "Extracts drug lines, strengths, forms, and frequencies with exact bounding-box provenance on CPU.",
    boundary: "OCR drafts remain unconfirmed until verified.",
  },
  {
    step: "03",
    title: "Identity & ML Resolution",
    subtitle: "Brand-to-generic, combos & abstention",
    icon: Brain,
    detail:
      "Resolves Indian brands, combinations, and typos against versioned catalogues using calibrated ML rankers.",
    boundary: "Ambiguous matches trigger pharmacist verification.",
  },
  {
    step: "04",
    title: "Deterministic Safety Engine",
    subtitle: "Interactions, duplicates, renal & contraindications",
    icon: ShieldAlert,
    detail:
      "Evaluates the consolidated regimen against governed clinical rules, eGFR thresholds, allergies, and diagnoses.",
    boundary: "Never claims an incomplete list is safe.",
  },
  {
    step: "05",
    title: "Clinician Review & Audit",
    subtitle: "Human decision & append-only trail",
    icon: ClipboardCheck,
    detail:
      "Pharmacists reconcile drafts; clinicians acknowledge, escalate, or dismiss findings in an immutable audit trail.",
    boundary: "Final authority remains with the qualified clinician.",
  },
];

export function WorkflowSection() {
  const [active, setActive] = useState(1);
  const current = STEPS[active]!;
  const ActiveIcon = current.icon;

  return (
    <section id="workflow" className="relative z-10 border-t border-[#123C46]/40 py-20">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <SectionHeader
          eyebrow="The MediSentry Workflow"
          title="One connected medication intelligence"
          accent="workflow."
          subtitle="Five accountable stages from fragmented paper slips to clinician sign-off."
        />

        <div className="mt-10 grid items-start gap-6 lg:grid-cols-[1.05fr_0.95fr]">
          <div className="relative space-y-2.5 pl-4">
            <div
              aria-hidden="true"
              className="absolute bottom-5 left-[19px] top-5 w-px bg-[#123C46]"
            />
            {STEPS.map((s, idx) => {
              const Icon = s.icon;
              const selected = idx === active;
              return (
                <button
                  key={s.step}
                  type="button"
                  onClick={() => setActive(idx)}
                  className={`relative flex w-full items-center gap-4 rounded-2xl border p-3.5 text-left transition-all duration-200 ${
                    selected
                      ? "border-[#22C7C0] bg-[#123C46]/60 shadow-[0_0_28px_rgba(34,199,192,0.16)]"
                      : "border-[#123C46]/80 bg-[#0D2632]/55 hover:border-[#22C7C0]/45"
                  }`}
                >
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#22C7C0]/45 bg-[#06131C] text-[#69D9F0]">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-[10px] font-semibold tracking-wider text-[#22C7C0]">
                      STAGE {s.step}
                    </div>
                    <div className="text-sm font-semibold text-[#E8F4F5]">
                      {s.title}
                    </div>
                    <div className="truncate text-xs text-[#8BA9B8]">
                      {s.subtitle}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          <AnimatePresence mode="wait">
            <motion.div
              key={current.step}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.25, ease: MOTION_EASE }}
              className="glass-optical rounded-3xl p-6 sm:p-8"
            >
              <div className="flex items-center justify-between">
                <span className="rounded-full border border-[#22C7C0]/40 bg-[#06131C]/80 px-3 py-1 text-[11px] font-semibold text-[#69D9F0]">
                  STAGE {current.step}
                </span>
                <div className="flex h-11 w-11 items-center justify-center rounded-2xl border border-[#22C7C0]/40 bg-[#06131C] text-[#69D9F0]">
                  <ActiveIcon className="h-5 w-5" />
                </div>
              </div>

              <h3 className="font-display mt-5 text-2xl font-semibold text-[#E8F4F5]">
                {current.title}
              </h3>
              <p className="mt-2.5 text-sm leading-relaxed text-[#9BB7C6]">
                {current.detail}
              </p>

              <div className="mt-6 flex items-center gap-2.5 rounded-xl border border-[#22C7C0]/30 bg-[#06131C]/75 px-4 py-3 text-xs text-[#69D9F0]">
                <ShieldCheck className="h-4 w-4 shrink-0 text-[#22C7C0]" />
                <span>{current.boundary}</span>
              </div>
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </section>
  );
}
