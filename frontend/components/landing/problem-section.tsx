"use client";

import { FileWarning, GitMerge, Stethoscope } from "lucide-react";
import { Reveal } from "./motion-primitives";

const SOURCES = [
  {
    doctor: "Physician (2 years ago)",
    clinic: "General Medicine",
    entries: ["Tab Glycomet-GP 1 (1-0-1)", "Tab Ecosprin 75 OD"],
    risk: "Combination brand hides glimepiride + metformin",
  },
  {
    doctor: "Specialist (6 months ago)",
    clinic: "Cardiology / Orthopaedics",
    entries: ["Tab Metfomin 500 BD", "Tab Aceclofenac 100 BD"],
    risk: "Misspelling & duplicate metformin across prescribers",
  },
  {
    doctor: "OPD / Private Clinic (Last week)",
    clinic: "Outpatient Slip",
    entries: ["Dolo 650 SOS", "Acenocoumarol 2 mg OD · eGFR 28"],
    risk: "NSAID + anticoagulant bleeding risk & renal threshold",
  },
];

export function ProblemSection() {
  return (
    <section id="problem" className="relative z-10 mx-auto max-w-7xl px-5 py-20 sm:px-8">
      <Reveal>
        <div className="max-w-3xl">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#56D9E9]">
            02 · The Medication Fragmentation Problem (HC-04)
          </div>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#DCEBF0] sm:text-4xl">
            Three doctors. Handwritten slips. Nobody sees the complete regimen.
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-[#8BA9B8] sm:text-base">
            Elderly patients often carry prescriptions from up to three prescribers over two years—mixing brand names, abbreviations, typos, and stopped medicines. Dangerous interactions and renal-dose hazards slip through.
          </p>
        </div>
      </Reveal>

      <div className="mt-10 grid gap-5 lg:grid-cols-3">
        {SOURCES.map((src, idx) => (
          <Reveal key={src.doctor} delay={idx * 0.1}>
            <div className="group h-full rounded-2xl border border-[#123542] bg-[#0C202A]/75 p-5 backdrop-blur-md transition-all duration-300 hover:-translate-y-1 hover:border-[#17B8B0]/60 hover:shadow-[0_0_32px_rgba(23,184,176,0.14)]">
              <div className="flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-semibold text-[#56D9E9]">
                  <Stethoscope className="h-3.5 w-3.5" />
                  {src.doctor}
                </span>
                <span className="rounded-full border border-[#123542] bg-[#07131B] px-2.5 py-0.5 text-[11px] text-[#8BA9B8]">
                  {src.clinic}
                </span>
              </div>

              <ul className="mt-4 space-y-2">
                {src.entries.map((entry) => (
                  <li
                    key={entry}
                    className="rounded-lg border border-[#123542]/80 bg-[#07131B]/90 px-3 py-2 font-mono text-xs text-[#DCEBF0]"
                  >
                    {entry}
                  </li>
                ))}
              </ul>

              <div className="mt-4 flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs text-amber-200">
                <FileWarning className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                <span>{src.risk}</span>
              </div>
            </div>
          </Reveal>
        ))}
      </div>

      <Reveal delay={0.2}>
        <div className="mt-6 flex items-center justify-center gap-3 rounded-2xl border border-[#17B8B0]/30 bg-[#0C202A]/80 px-5 py-4 text-xs text-[#DCEBF0] sm:text-sm">
          <GitMerge className="h-4 w-4 shrink-0 text-[#56D9E9]" />
          <span>
            MediSentry consolidates every slip into one normalized regimen before running deterministic safety checks—keeping alert fatigue low so clinicians act on real risks.
          </span>
        </div>
      </Reveal>
    </section>
  );
}
