"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, FileWarning, GitMerge, ShieldCheck, Stethoscope } from "lucide-react";
import { MOTION_EASE, Reveal, SectionHeader } from "./motion-primitives";

const PRESCRIPTIONS = [
  {
    id: "physician",
    doctor: "Physician · 2 years ago",
    clinic: "General Medicine",
    entries: ["Tab Glycomet-GP 1 (1-0-1)", "Tab Ecosprin 75 OD"],
    risk: "Combination brand hides glimepiride + metformin",
    dot: "bg-[#22C7C0]",
  },
  {
    id: "specialist",
    doctor: "Specialist · 6 months ago",
    clinic: "Cardiology / Ortho",
    entries: ["Tab Metfomin 500 BD", "Tab Aceclofenac 100 BD"],
    risk: "Misspelling & duplicate metformin across prescribers",
    dot: "bg-[#A99BFF]",
  },
  {
    id: "opd",
    doctor: "OPD / Clinic · Last week",
    clinic: "Outpatient Slip",
    entries: ["Dolo 650 sos", "Acenocoumarol 2 mg OD · eGFR 28"],
    risk: "NSAID + anticoagulant bleeding risk & renal threshold",
    dot: "bg-[#F5B94C]",
  },
];

const CONSOLIDATED_SIGNALS = [
  {
    label: "Glycomet-GP 1 → Glimepiride 1 mg + Metformin 500 mg",
    tag: "Combo split",
    tone: "text-[#69D9F0] border-[#22C7C0]/35 bg-[#22C7C0]/10",
  },
  {
    label: "Metfomin 500 BD + Glycomet-GP 1 → Duplicate Metformin",
    tag: "Duplicate + typo",
    tone: "text-[#F5B94C] border-[#F5B94C]/40 bg-[#F5B94C]/10",
  },
  {
    label: "Aceclofenac + Acenocoumarol (eGFR 28) → Bleeding & Renal Risk",
    tag: "Major alert",
    tone: "text-[#F16D83] border-[#F16D83]/40 bg-[#F16D83]/10",
  },
];

export function ProblemSection() {
  const [merged, setMerged] = useState(false);

  return (
    <section id="problem" className="relative z-10 border-t border-[#123C46]/40 py-20">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionHeader
            eyebrow="Prescription Convergence · HC-04"
            title="Three doctors. Multiple prescriptions."
            accent="One incomplete history."
            subtitle="Illustrative HC-04 scenario: elderly patients carry slips across prescribers—mixing brands, typos, and stopped drugs."
          />
          <button
            type="button"
            onClick={() => setMerged((v) => !v)}
            className="inline-flex items-center gap-2 rounded-full border border-[#22C7C0]/50 bg-[#0D2632]/85 px-4 py-2 text-xs font-semibold text-[#69D9F0] shadow-[0_0_20px_rgba(34,199,192,0.16)] transition-all hover:bg-[#123C46]"
          >
            <GitMerge className="h-3.5 w-3.5" />
            {merged ? "Reset fragmented view" : "Animate consolidation"}
          </button>
        </div>

        <div className="mt-10 grid gap-5 lg:grid-cols-3">
          {PRESCRIPTIONS.map((src, idx) => (
            <Reveal key={src.id} delay={idx * 0.08}>
              <motion.div
                animate={{
                  y: merged ? 8 : 0,
                  scale: merged ? 0.985 : 1,
                  borderColor: merged
                    ? "rgba(34, 199, 192, 0.52)"
                    : "rgba(34, 199, 192, 0.2)",
                }}
                transition={{ duration: 0.35, ease: MOTION_EASE }}
                className="glass-frosted flex h-full flex-col justify-between rounded-2xl p-5"
              >
                <div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="inline-flex items-center gap-2 font-semibold text-[#E8F4F5]">
                      <span className={`h-2 w-2 rounded-full ${src.dot}`} />
                      <Stethoscope className="h-3.5 w-3.5 text-[#69D9F0]" />
                      {src.doctor}
                    </span>
                    <span className="rounded-full border border-[#123C46] bg-[#06131C]/90 px-2.5 py-0.5 text-[11px] text-[#8BA9B8]">
                      {src.clinic}
                    </span>
                  </div>

                  <ul className="mt-4 space-y-2">
                    {src.entries.map((entry) => (
                      <li
                        key={entry}
                        className="rounded-xl border border-[#123C46] bg-[#06131C]/85 px-3 py-2 font-mono text-xs text-[#E8F4F5]"
                      >
                        {entry}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="glass-warning mt-4 flex items-start gap-2 rounded-xl p-2.5 text-xs text-[#F5B94C]">
                  <FileWarning className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{src.risk}</span>
                </div>
              </motion.div>
            </Reveal>
          ))}
        </div>

        <AnimatePresence>
          {merged ? (
            <motion.div
              initial={{ opacity: 0, y: 14, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 8, scale: 0.98 }}
              transition={{ duration: 0.35, ease: MOTION_EASE }}
              className="glass-optical mt-6 rounded-2xl p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#123C46]/70 pb-3">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#69D9F0]">
                  <ShieldCheck className="h-4 w-4 text-[#22C7C0]" />
                  CONSOLIDATED MEDICATION HISTORY (ILLUSTRATIVE)
                </div>
                <span className="inline-flex items-center gap-1.5 text-[11px] text-[#F5B94C]">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  Uncertain entries remain marked for pharmacist verification
                </span>
              </div>
              <div className="mt-3 grid gap-2.5 lg:grid-cols-3">
                {CONSOLIDATED_SIGNALS.map((sig) => (
                  <div
                    key={sig.label}
                    className="flex flex-col justify-between gap-2 rounded-xl border border-[#123C46] bg-[#06131C]/80 p-3"
                  >
                    <div className="text-xs font-medium text-[#E8F4F5]">
                      {sig.label}
                    </div>
                    <span
                      className={`w-fit rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${sig.tone}`}
                    >
                      {sig.tag}
                    </span>
                  </div>
                ))}
              </div>
            </motion.div>
          ) : null}
        </AnimatePresence>
      </div>
    </section>
  );
}
