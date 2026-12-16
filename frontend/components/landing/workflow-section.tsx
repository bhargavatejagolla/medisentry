"use client";

import { useState } from "react";
import { Brain, ClipboardCheck, FileSearch, ScanLine, ShieldAlert } from "lucide-react";
import { Reveal } from "./motion-primitives";

const STEPS = [
  {
    step: "01",
    title: "Multi-Doctor Intake",
    subtitle: "Private prescription upload & provenance",
    icon: FileSearch,
    detail:
      "Patients and intake staff upload PDF or photo prescriptions with prescribing doctor, specialty, clinic, and prescription date preserved.",
  },
  {
    step: "02",
    title: "CPU OCR & Extraction",
    subtitle: "PaddleOCR + field-level provenance",
    icon: ScanLine,
    detail:
      "Extracts medication lines, strengths, and frequencies with bounding coordinates. Unverified OCR never silently mutates active medication records.",
  },
  {
    step: "03",
    title: "Identity & ML Resolution",
    subtitle: "Brand-to-generic, combos & abstention",
    icon: Brain,
    detail:
      "Resolves Indian brand names, combination products, and typos against versioned catalogues using calibrated ML rankers—flagging ambiguity for human review.",
  },
  {
    step: "04",
    title: "Deterministic Safety Engine",
    subtitle: "Interactions, duplicates, renal & contraindications",
    icon: ShieldAlert,
    detail:
      "Evaluates the consolidated regimen against governed clinical rules, eGFR thresholds, allergies, and diagnoses—always reporting missing-data limitations.",
  },
  {
    step: "05",
    title: "Clinician Review & Audit",
    subtitle: "Human decision, action & append-only trail",
    icon: ClipboardCheck,
    detail:
      "Pharmacists reconcile uncertain drafts and clinicians acknowledge, escalate, or dismiss findings with an immutable PostgreSQL RLS-protected audit trail.",
  },
];

export function WorkflowSection() {
  const [active, setActive] = useState(0);
  const current = STEPS[active]!;

  return (
    <section id="workflow" className="relative z-10 mx-auto max-w-7xl px-5 py-20 sm:px-8">
      <Reveal>
        <div className="max-w-3xl">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#56D9E9]">
            03 · How MediSentry Works
          </div>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#DCEBF0] sm:text-4xl">
            From messy paper prescriptions to clinician-verified safety decisions.
          </h2>
        </div>
      </Reveal>

      <div className="mt-10 grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
        <div className="space-y-3">
          {STEPS.map((s, idx) => {
            const Icon = s.icon;
            const selected = idx === active;
            return (
              <button
                key={s.step}
                type="button"
                onClick={() => setActive(idx)}
                className={`flex w-full items-center gap-4 rounded-2xl border p-4 text-left transition-all ${
                  selected
                    ? "border-[#17B8B0] bg-[#123542]/60 shadow-[0_0_28px_rgba(23,184,176,0.16)]"
                    : "border-[#123542] bg-[#0C202A]/65 hover:border-[#17B8B0]/40"
                }`}
              >
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#17B8B0]/40 bg-[#07131B] text-[#56D9E9]">
                  <Icon className="h-4 w-4" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-[11px] font-semibold tracking-wider text-[#17B8B0]">STEP {s.step}</div>
                  <div className="text-sm font-semibold text-[#DCEBF0]">{s.title}</div>
                  <div className="truncate text-xs text-[#8BA9B8]">{s.subtitle}</div>
                </div>
              </button>
            );
          })}
        </div>

        <Reveal delay={0.1}>
          <div className="flex h-full flex-col justify-between rounded-2xl border border-[#123542] bg-[#0C202A]/85 p-6 backdrop-blur-xl">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full border border-[#17B8B0]/35 bg-[#07131B] px-3 py-1 text-xs font-semibold text-[#56D9E9]">
                Stage {current.step} · {current.title}
              </div>
              <h3 className="mt-4 text-2xl font-semibold text-[#DCEBF0]">{current.subtitle}</h3>
              <p className="mt-4 text-sm leading-relaxed text-[#8BA9B8] sm:text-base">{current.detail}</p>
            </div>

            <div className="mt-8 rounded-xl border border-[#123542] bg-[#07131B]/90 p-4 text-xs text-[#8BA9B8]">
              <span className="font-semibold text-[#56D9E9]">Clinical boundary:</span> Automated extraction and ML ranking assist preparation; deterministic safety rules and human clinicians hold final authority.
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
