"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { Brain, ClipboardCheck, FileSearch, ScanLine, ShieldAlert } from "lucide-react";
import { Reveal } from "./motion-primitives";

const STEPS = [
  {
    step: "01",
    title: "Multi-Doctor Intake",
    subtitle: "Private prescription upload & provenance",
    icon: FileSearch,
    detail:
      "Patients and intake staff upload PDF or image prescriptions with prescribing doctor, specialty, clinic, and prescription date preserved.",
    boundary: "Files stay in patient-scoped private storage; nothing enters active medications without review.",
  },
  {
    step: "02",
    title: "CPU OCR & Extraction",
    subtitle: "PaddleOCR + field-level bounding provenance",
    icon: ScanLine,
    detail:
      "Extracts medication lines, strengths, dosage forms, and frequencies with bounding coordinates on CPU.",
    boundary: "OCR drafts remain unconfirmed until a pharmacist or clinician verifies extracted fields.",
  },
  {
    step: "03",
    title: "Identity & ML Resolution",
    subtitle: "Brand-to-generic, combos & abstention",
    icon: Brain,
    detail:
      "Resolves Indian brand names, combination products, and typos against versioned catalogues using calibrated ML rankers.",
    boundary: "Ambiguous or low-confidence entries trigger human verification instead of silent auto-matching.",
  },
  {
    step: "04",
    title: "Deterministic Safety Engine",
    subtitle: "Interactions, duplicates, renal & contraindications",
    icon: ShieldAlert,
    detail:
      "Evaluates the consolidated regimen against governed clinical rules, eGFR thresholds, allergies, and diagnoses.",
    boundary: "Explicitly flags missing eGFR, weight, or unverified drugs; never claims an incomplete list is safe.",
  },
  {
    step: "05",
    title: "Clinician Review & Audit",
    subtitle: "Human decision & append-only trail",
    icon: ClipboardCheck,
    detail:
      "Pharmacists reconcile uncertain drafts and clinicians acknowledge, escalate, or dismiss findings in an immutable audit trail.",
    boundary: "Final clinical authority always remains with the qualified clinician.",
  },
];

export function WorkflowSection() {
  const [active, setActive] = useState(1);
  const current = STEPS[active]!;

  return (
    <section id="workflow" className="relative z-10 border-t border-[#123C46]/50 bg-[#082028]/75 py-20 backdrop-blur-sm">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <Reveal>
          <div className="max-w-3xl">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#69D9F0]">
              The MediSentry Workflow
            </div>
            <h2 className="font-display mt-3 text-3xl font-semibold tracking-tight text-[#E8F4F5] sm:text-4xl">
              A connected clinical workflow,{" "}
              <span className="animate-gradient-x bg-gradient-to-r from-[#22C7C0] via-[#69D9F0] to-[#A99BFF] bg-[length:200%_auto] bg-clip-text text-transparent">
                end to end.
              </span>
            </h2>
            <p className="mt-3 text-sm text-[#9BB7C6]">
              Turn fragmented prescriptions into a single, safe, and review-ready medication view.
            </p>
          </div>
        </Reveal>

        <div className="mt-10 grid gap-6 lg:grid-cols-[1.05fr_0.95fr]">
          <div className="relative space-y-3 pl-4">
            <div aria-hidden="true" className="absolute bottom-5 left-[19px] top-5 w-px bg-[#123C46]" />
            {STEPS.map((s, idx) => {
              const Icon = s.icon;
              const selected = idx === active;
              return (
                <button
                  key={s.step}
                  type="button"
                  onClick={() => setActive(idx)}
                  className={`relative flex w-full items-center gap-4 rounded-2xl border p-4 text-left transition-all ${
                    selected
                      ? "border-[#22C7C0] bg-[#123C46]/65 shadow-[0_0_28px_rgba(34,199,192,0.16)]"
                      : "border-[#123C46] bg-[#0D2632]/70 hover:border-[#22C7C0]/45"
                  }`}
                >
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#22C7C0]/45 bg-[#06131C] text-[#69D9F0]">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-[11px] font-semibold tracking-wider text-[#22C7C0]">STAGE {s.step}</div>
                    <div className="text-sm font-semibold text-[#E8F4F5]">{s.title}</div>
                    <div className="truncate text-xs text-[#8BA9B8]">{s.subtitle}</div>
                  </div>
                </button>
              );
            })}
          </div>

          <Reveal delay={0.1}>
            <div className="flex h-full flex-col justify-between rounded-2xl border border-[#123C46] bg-[#06131C]/90 p-6 backdrop-blur-xl">
              <div>
                <div className="inline-flex items-center gap-2 rounded-full border border-[#22C7C0]/40 bg-[#0D2632] px-3 py-1 text-xs font-semibold text-[#69D9F0]">
                  Stage {current.step} · {current.title}
                </div>
                <h3 className="mt-4 text-2xl font-semibold text-[#E8F4F5]">{current.subtitle}</h3>
                <p className="mt-3 text-sm leading-relaxed text-[#8BA9B8]">{current.detail}</p>

                {/* Animated OCR / Process Scanner Visual with Bounding Boxes */}
                <div className="relative mt-6 overflow-hidden rounded-xl border border-[#123C46] bg-[#0D2632]/85 p-4 font-mono text-xs">
                  <motion.div
                    aria-hidden="true"
                    animate={{ y: [0, 82, 0] }}
                    transition={{ duration: 3.2, repeat: Infinity, ease: "easeInOut" }}
                    className="pointer-events-none absolute inset-x-0 top-2 h-0.5 bg-gradient-to-r from-transparent via-[#69D9F0] to-transparent shadow-[0_0_12px_#69D9F0]"
                  />
                  <div className="text-[11px] text-[#69D9F0]">Rx Slip · Provenance &amp; OCR Bounding Detection</div>
                  <motion.div
                    animate={{ borderColor: ["rgba(18,60,70,0.4)", "rgba(105,217,240,0.75)", "rgba(18,60,70,0.4)"] }}
                    transition={{ duration: 3.2, repeat: Infinity }}
                    className="mt-2 rounded border px-2 py-1 text-[#E8F4F5]"
                  >
                    1. Tab Glycomet-GP 1 [1-0-1] · bbox(42,118)
                  </motion.div>
                  <motion.div
                    animate={{ borderColor: ["rgba(18,60,70,0.4)", "rgba(34,199,192,0.75)", "rgba(18,60,70,0.4)"] }}
                    transition={{ duration: 3.2, repeat: Infinity, delay: 0.8 }}
                    className="mt-1 rounded border px-2 py-1 text-[#E8F4F5]"
                  >
                    2. Tab Acenocoumarol 2 [OD] · bbox(42,148)
                  </motion.div>
                  <div className="mt-1.5 text-[#8BA9B8]">3. Confidence tracked · Pending pharmacist verification</div>
                </div>
              </div>

              <div className="mt-6 rounded-xl border border-[#123C46] bg-[#0D2632]/70 p-4 text-xs text-[#8BA9B8]">
                <span className="font-semibold text-[#22C7C0]">System boundary:</span> {current.boundary}
              </div>
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
