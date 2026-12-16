"use client";

import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { AlertCircle, ArrowRight, CheckCircle2, Sparkles } from "lucide-react";
import { Reveal } from "./motion-primitives";

const EXAMPLES = [
  {
    id: "glycomet",
    written: "Tab Glycomet-GP 1 1-0-1",
    kind: "Brand name · Combination product",
    status: "Resolved",
    ambiguous: false,
    ingredients: [
      { name: "Glimepiride", strength: "1 mg", note: "Sulfonylurea" },
      { name: "Metformin", strength: "500 mg", note: "Biguanide · Renal eGFR checked" },
    ],
    message: "Combination brand split into both active generics before duplicate & renal checking.",
  },
  {
    id: "misspell",
    written: "T croken 500 mg SOS",
    kind: "Misspelled brand entry",
    status: "Human verification recommended",
    ambiguous: true,
    ingredients: [
      { name: "Paracetamol", strength: "500 mg", note: "Fuzzy + phonetic candidate (review required)" },
    ],
    message: "Ambiguous or misspelled entries receive a human-verification indicator rather than silent confirmation.",
  },
  {
    id: "dolo",
    written: "Dolo 650 sos",
    kind: "Indian brand · Strength-aware",
    status: "Resolved",
    ambiguous: false,
    ingredients: [
      { name: "Paracetamol", strength: "650 mg", note: "Check duplicate paracetamol across combo products" },
    ],
    message: "Strength-aware match links into consolidated duplicate-therapy detection (graded major for paracetamol).",
  },
];

export function ResolutionSection() {
  const [selectedId, setSelectedId] = useState(EXAMPLES[0]!.id);
  const ex = EXAMPLES.find((item) => item.id === selectedId) ?? EXAMPLES[0]!;

  return (
    <section id="resolution" className="relative z-10 mx-auto max-w-7xl px-5 py-20 sm:px-8">
      <Reveal>
        <div className="max-w-3xl">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#56D9E9]">
            04 · Illustrative Medication Resolution
          </div>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#DCEBF0] sm:text-4xl">
            Resolve brands, combinations, and typos before checking safety.
          </h2>
          <p className="mt-3 text-sm text-[#8BA9B8] sm:text-base">
            Select an illustrative entry below to see how MediSentry separates combination products into ingredient candidates and flags uncertainty for clinician verification.
          </p>
        </div>
      </Reveal>

      <div className="mt-8 flex flex-wrap gap-2.5">
        {EXAMPLES.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setSelectedId(item.id)}
            className={`rounded-xl border px-4 py-2 font-mono text-xs transition-all ${
              item.id === selectedId
                ? "border-[#17B8B0] bg-[#123542]/75 text-[#56D9E9]"
                : "border-[#123542] bg-[#0C202A]/70 text-[#8BA9B8] hover:border-[#17B8B0]/40"
            }`}
          >
            {item.written}
          </button>
        ))}
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={ex.id}
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={{ duration: 0.3 }}
          className="mt-6 grid items-center gap-6 rounded-3xl border border-[#123542] bg-[#0C202A]/80 p-6 backdrop-blur-xl lg:grid-cols-[1fr_auto_1.2fr]"
        >
          <div className="rounded-2xl border border-[#123542] bg-[#07131B]/95 p-5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8BA9B8]">
              Written medication entry
            </div>
            <div className="mt-2 font-mono text-xl font-semibold text-[#DCEBF0]">{ex.written}</div>
            <div className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-[#123542] bg-[#0C202A] px-2.5 py-0.5 text-xs text-[#56D9E9]">
              <Sparkles className="h-3 w-3" />
              {ex.kind}
            </div>
          </div>

          <div className="flex justify-center">
            <div className="flex h-10 w-10 items-center justify-center rounded-full border border-[#17B8B0]/40 bg-[#07131B] text-[#56D9E9]">
              <ArrowRight className="h-4 w-4" />
            </div>
          </div>

          <div className="space-y-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold uppercase tracking-wider text-[#8BA9B8]">
                Identity resolution · Illustrative match
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-medium ${
                  ex.ambiguous
                    ? "border border-amber-500/40 bg-amber-500/10 text-amber-300"
                    : "border border-[#17B8B0]/40 bg-[#17B8B0]/15 text-[#56D9E9]"
                }`}
              >
                {ex.ambiguous ? <AlertCircle className="h-3 w-3" /> : <CheckCircle2 className="h-3 w-3" />}
                {ex.status}
              </span>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              {ex.ingredients.map((ing) => (
                <div key={ing.name} className="rounded-xl border border-[#17B8B0]/30 bg-[#07131B]/90 p-3.5">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-semibold text-[#DCEBF0]">{ing.name}</span>
                    <span className="font-mono text-xs text-[#56D9E9]">{ing.strength}</span>
                  </div>
                  <div className="mt-1 text-xs text-[#8BA9B8]">{ing.note}</div>
                </div>
              ))}
            </div>

            <p className="text-xs text-[#8BA9B8]">
              {ex.message} Actual catalogue match, strength, and product identity must be verified by a clinician or pharmacist.
            </p>
          </div>
        </motion.div>
      </AnimatePresence>
    </section>
  );
}
