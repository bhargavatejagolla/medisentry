"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { FileWarning, GitMerge, Stethoscope } from "lucide-react";
import { Reveal } from "./motion-primitives";

const PRESCRIPTIONS = [
  {
    id: "physician",
    doctor: "Physician · 2 years ago",
    clinic: "General Medicine",
    entries: ["Tab Glycomet-GP 1 (1-0-1)", "Tab Ecosprin 75 OD"],
    risk: "Combination brand hides glimepiride + metformin",
    depthClass: "lg:translate-y-0",
  },
  {
    id: "specialist",
    doctor: "Specialist · 6 months ago",
    clinic: "Cardiology / Ortho",
    entries: ["Tab Metfomin 500 BD", "Tab Aceclofenac 100 BD"],
    risk: "Misspelling & duplicate metformin across prescribers",
    depthClass: "lg:translate-y-3",
  },
  {
    id: "opd",
    doctor: "OPD / Clinic · Last week",
    clinic: "Outpatient Slip",
    entries: ["Dolo 650 sos", "Acenocoumarol 2 mg OD · eGFR 28"],
    risk: "NSAID + anticoagulant bleeding risk & renal threshold",
    depthClass: "lg:translate-y-1",
  },
];

export function ProblemSection() {
  const [merged, setMerged] = useState(false);

  return (
    <section id="problem" className="relative z-10 border-t border-[#123C46]/50 bg-[#091B26]/75 py-20 backdrop-blur-sm">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <Reveal>
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="max-w-3xl">
              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#69D9F0]">
                02 · Prescription Convergence (HC-04)
              </div>
              <h2 className="font-display mt-3 text-3xl font-semibold tracking-tight text-[#E8F4F5] sm:text-4xl">
                Three doctors. Handwritten slips. Nobody sees the full list.
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-[#8BA9B8] sm:text-base">
                Illustrative HC-04 scenario: elderly patients carry prescriptions from up to three prescribers over two years—mixing brands, misspellings, and stopped drugs.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setMerged((v) => !v)}
              className="inline-flex items-center gap-2 rounded-xl border border-[#22C7C0]/50 bg-[#0D2632] px-4 py-2 text-xs font-semibold text-[#69D9F0] transition-all hover:bg-[#123C46]"
            >
              <GitMerge className="h-3.5 w-3.5" />
              {merged ? "Reset fragmented view" : "Animate consolidation"}
            </button>
          </div>
        </Reveal>

        <div className="mt-10 grid gap-5 lg:grid-cols-3">
          {PRESCRIPTIONS.map((src, idx) => (
            <Reveal key={src.id} delay={idx * 0.08}>
              <motion.div
                animate={{
                  y: merged ? 10 : 0,
                  scale: merged ? 0.97 : 1,
                  borderColor: merged ? "rgba(34, 199, 192, 0.55)" : "rgba(34, 199, 192, 0.2)",
                }}
                transition={{ duration: 0.4 }}
                className={`glass-frosted flex h-full flex-col justify-between rounded-2xl p-5 ${src.depthClass}`}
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

                <div className="glass-warning mt-4 flex items-start gap-2 rounded-lg p-2.5 text-xs text-[#F5B94C]">
                  <FileWarning className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{src.risk}</span>
                </div>
              </motion.div>
            </Reveal>
          ))}
        </div>

        <motion.div
          animate={{ scale: merged ? 1.01 : 1, borderColor: merged ? "rgba(105, 217, 240, 0.6)" : "rgba(34, 199, 192, 0.35)" }}
          className="glass-optical mt-6 rounded-2xl p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#22C7C0]">
              <GitMerge className="h-4 w-4" />
              Unified Normalized Timeline (Illustrative Example)
            </div>
            <span className="text-[11px] text-[#8BA9B8]">Duplicate &amp; interaction signals surfaced before prescribing</span>
          </div>
          <div className="mt-3 grid gap-2.5 text-xs sm:grid-cols-3">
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
        </motion.div>
      </div>
    </section>
  );
}
