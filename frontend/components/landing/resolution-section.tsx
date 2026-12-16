"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, ArrowRight, CheckCircle2, Sparkles } from "lucide-react";
import { MOTION_EASE, SectionHeader } from "./motion-primitives";

const PharmaceuticalLabScene = dynamic(
  () => import("./pharmaceutical-lab-scene").then((mod) => mod.PharmaceuticalLabScene),
  { ssr: false }
);

const EXAMPLES = [
  {
    id: "glycomet",
    written: "Tab Glycomet-GP 1 1-0-1",
    kind: "Combination Brand",
    confidence: 0.96,
    verification: "Candidate Match · Pharmacist Verifies",
    ambiguous: false,
    missing: ["Route inferred as oral (verify)"],
    ingredients: [
      { name: "Glimepiride", strength: "1 mg", note: "Sulfonylurea" },
      { name: "Metformin", strength: "500 mg", note: "Biguanide · eGFR checked" },
    ],
  },
  {
    id: "misspell",
    written: "T croken 500 mg SOS",
    kind: "Misspelled Brand Entry",
    confidence: 0.72,
    verification: "Ambiguous · Human Verification Required",
    ambiguous: true,
    missing: ["Brand spelling mismatch", "Frequency: as needed"],
    ingredients: [
      { name: "Paracetamol", strength: "500 mg", note: "Fuzzy + phonetic candidate" },
    ],
  },
  {
    id: "dolo",
    written: "Dolo 650 sos",
    kind: "Strength-Specific Brand",
    confidence: 0.94,
    verification: "Candidate Match · Pharmacist Verifies",
    ambiguous: false,
    missing: ["Max daily total depends on other combo drugs"],
    ingredients: [
      { name: "Paracetamol", strength: "650 mg", note: "Duplicate paracetamol check active" },
    ],
  },
];

export function ResolutionSection() {
  const [selectedId, setSelectedId] = useState(EXAMPLES[0]!.id);
  const ex = EXAMPLES.find((item) => item.id === selectedId) ?? EXAMPLES[0]!;

  return (
    <section id="resolution" className="relative z-10 border-t border-[#123C46]/40 py-20">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <SectionHeader
          tone="violet"
          eyebrow="Medication Intelligence"
          title="Resolve the medicine."
          accent="Preserve the uncertainty."
          subtitle="Brand-to-generic mapping, combination separation, and explicit ambiguity flags—never silent auto-confirmation."
        />

        <div className="mt-6 flex flex-wrap items-center gap-2 text-[11px] font-medium text-[#8BA9B8]">
          {[
            "Original text",
            "Candidate match",
            "Combo split",
            "Missing attributes",
            "Pharmacist verifies",
          ].map((stage, i, arr) => (
            <span key={stage} className="inline-flex items-center gap-2">
              <span className="rounded-full border border-[#123C46] bg-[#0D2632]/70 px-3 py-1 text-[#E8F4F5]">
                {stage}
              </span>
              {i < arr.length - 1 ? (
                <ArrowRight className="h-3 w-3 text-[#A99BFF]" />
              ) : null}
            </span>
          ))}
        </div>

        <div className="mt-8 flex flex-wrap gap-2.5">
          {EXAMPLES.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setSelectedId(item.id)}
              className={`rounded-xl border px-4 py-2 font-mono text-xs transition-all ${
                item.id === selectedId
                  ? "border-[#A99BFF] bg-[#123C46]/70 text-[#E8F4F5] shadow-[0_0_20px_rgba(169,155,255,0.2)]"
                  : "border-[#123C46] bg-[#0D2632]/70 text-[#8BA9B8] hover:border-[#A99BFF]/45"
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
            transition={{ duration: 0.28 }}
            className="glass-iridescent mt-6 grid items-center gap-6 rounded-3xl p-6 lg:grid-cols-[0.9fr_0.8fr_1.3fr]"
          >
            <div className="space-y-3 rounded-2xl border border-[#123C46] bg-[#06131C]/85 p-5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8BA9B8]">
                Written medication entry
              </div>
              <div className="font-mono text-xl font-semibold text-[#E8F4F5]">{ex.written}</div>
              <div className="inline-flex items-center gap-1.5 rounded-full border border-[#A99BFF]/40 bg-[#A99BFF]/10 px-2.5 py-0.5 text-xs text-[#A99BFF]">
                <Sparkles className="h-3 w-3" />
                {ex.kind}
              </div>
              <div className="pt-2">
                <div className="flex justify-between text-[11px] text-[#8BA9B8]">
                  <span>Illustrative resolver score</span>
                  <span className="font-mono text-[#69D9F0]">{(ex.confidence * 100).toFixed(0)}%</span>
                </div>
                <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[#0D2632]">
                  <div
                    className={`h-full rounded-full ${ex.ambiguous ? "bg-[#F5B94C]" : "bg-[#22C7C0]"}`}
                    style={{ width: `${ex.confidence * 100}%` }}
                  />
                </div>
              </div>
            </div>

            <div className="rounded-2xl border border-[#123C46]/70 bg-[#06131C]/65 p-2">
              <PharmaceuticalLabScene splitCount={ex.ingredients.length} ambiguous={ex.ambiguous} />
            </div>

            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold uppercase tracking-wider text-[#8BA9B8]">
                  Ingredient Candidates
                </span>
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-medium ${
                    ex.ambiguous
                      ? "border border-[#F5B94C]/45 bg-[#F5B94C]/10 text-[#F5B94C]"
                      : "border border-[#22C7C0]/45 bg-[#22C7C0]/15 text-[#69D9F0]"
                  }`}
                >
                  {ex.ambiguous ? <AlertCircle className="h-3 w-3" /> : <CheckCircle2 className="h-3 w-3" />}
                  {ex.verification}
                </span>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                {ex.ingredients.map((ing) => (
                  <div key={ing.name} className="rounded-xl border border-[#22C7C0]/35 bg-[#06131C]/85 p-3.5">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-[#E8F4F5]">{ing.name}</span>
                      <span className="font-mono text-xs text-[#69D9F0]">{ing.strength}</span>
                    </div>
                    <div className="mt-1 text-xs text-[#8BA9B8]">{ing.note}</div>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap gap-2 pt-1 text-[11px] text-[#8BA9B8]">
                {ex.missing.map((m) => (
                  <span key={m} className="rounded-md border border-[#123C46] bg-[#06131C]/70 px-2 py-0.5">
                    Note: {m}
                  </span>
                ))}
              </div>
            </div>
          </motion.div>
        </AnimatePresence>
      </div>
    </section>
  );
}
