"use client";

import { motion } from "framer-motion";
import { ArrowDown, FileWarning, GitMerge, Stethoscope } from "lucide-react";
import { Reveal } from "./motion-primitives";

const PRESCRIPTIONS = [
  {
    doctor: "Physician · 2 years ago",
    clinic: "General Medicine",
    entries: ["Tab Glycomet-GP 1 (1-0-1)", "Tab Ecosprin 75 OD"],
    risk: "Combination brand hides glimepiride + metformin",
  },
  {
    doctor: "Specialist · 6 months ago",
    clinic: "Cardiology / Ortho",
    entries: ["Tab Metfomin 500 BD", "Tab Aceclofenac 100 BD"],
    risk: "Misspelling & duplicate metformin across prescribers",
  },
  {
    doctor: "OPD / Clinic · Last week",
    clinic: "Outpatient Slip",
    entries: ["Dolo 650 sos", "Acenocoumarol 2 mg OD · eGFR 28"],
    risk: "NSAID + anticoagulant bleeding risk & renal threshold",
  },
];

export function ProblemSection() {
  return (
    <section id="problem" className="relative z-10 border-t border-[#123C46]/50 bg-[#091B26]/75 py-20 backdrop-blur-sm">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <Reveal>
          <div className="max-w-3xl">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#69D9F0]">
              02 · The Medication Fragmentation Problem (HC-04)
            </div>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#E8F4F5] sm:text-4xl">
              Three doctors. Handwritten slips. Nobody sees the complete regimen.
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-[#8BA9B8] sm:text-base">
              Illustrative HC-04 scenario: elderly patients carry prescriptions from up to three prescribers over two years—mixing brands, misspellings, and stopped drugs.
            </p>
          </div>
        </Reveal>

        <div className="mt-10 grid gap-5 lg:grid-cols-3">
          {PRESCRIPTIONS.map((src, idx) => (
            <Reveal key={src.doctor} delay={idx * 0.1}>
              <motion.div
                whileHover={{ y: -5 }}
                transition={{ duration: 0.25 }}
                className="flex h-full flex-col justify-between rounded-2xl border border-[#123C46] bg-[#0D2632]/80 p-5 shadow-[0_12px_36px_rgba(6,19,28,0.45)] backdrop-blur-md"
              >
                <div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-[#69D9F0]">
                      <Stethoscope className="h-3.5 w-3.5" />
                      {src.doctor}
                    </span>
                    <span className="rounded-full border border-[#123C46] bg-[#06131C] px-2.5 py-0.5 text-[11px] text-[#8BA9B8]">
                      {src.clinic}
                    </span>
                  </div>

                  <ul className="mt-4 space-y-2">
                    {src.entries.map((entry) => (
                      <li
                        key={entry}
                        className="rounded-lg border border-[#123C46] bg-[#06131C]/90 px-3 py-2 font-mono text-xs text-[#E8F4F5]"
                      >
                        {entry}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="mt-4 flex items-start gap-2 rounded-lg border border-[#F5B94C]/35 bg-[#F5B94C]/10 p-2.5 text-xs text-[#F5B94C]">
                  <FileWarning className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{src.risk}</span>
                </div>
              </motion.div>
            </Reveal>
          ))}
        </div>

        <div className="my-4 flex justify-center">
          <ArrowDown className="h-5 w-5 animate-bounce text-[#22C7C0]" />
        </div>

        <Reveal delay={0.15}>
          <div className="rounded-2xl border border-[#22C7C0]/40 bg-[#06131C]/90 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#22C7C0]">
                <GitMerge className="h-4 w-4" />
                Consolidated Normalized Timeline (Illustrative Example)
              </div>
              <span className="text-[11px] text-[#8BA9B8]">Duplicate &amp; interaction signals surfaced before prescribing</span>
            </div>
            <div className="mt-3 grid gap-2.5 sm:grid-cols-3 text-xs">
              <div className="rounded-xl border border-[#F5B94C]/40 bg-[#F5B94C]/10 px-3 py-2 text-[#E8F4F5]">
                <span className="font-semibold text-[#F5B94C]">Duplicate Generic:</span> metformin (Glycomet-GP + Metfomin 500)
              </div>
              <div className="rounded-xl border border-[#F16D83]/45 bg-[#F16D83]/10 px-3 py-2 text-[#E8F4F5]">
                <span className="font-semibold text-[#F16D83]">Interaction:</span> acenocoumarol + aceclofenac
              </div>
              <div className="rounded-xl border border-[#F5B94C]/40 bg-[#F5B94C]/10 px-3 py-2 text-[#E8F4F5]">
                <span className="font-semibold text-[#F5B94C]">Renal eGFR 28:</span> metformin below eGFR 30 threshold
              </div>
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
