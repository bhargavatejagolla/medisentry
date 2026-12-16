"use client";

import { useState } from "react";
import { Activity, AlertOctagon, Copy, Droplets, ShieldAlert } from "lucide-react";
import { Reveal } from "./motion-primitives";

const CATEGORIES = [
  {
    id: "interaction",
    title: "Drug Interactions",
    summary: "Potentially harmful combinations across different medicines and prescribers.",
    icon: Activity,
    severity: "Major",
    exampleDrugs: "acenocoumarol + aceclofenac",
    exampleRule: "Increased bleeding risk when NSAID is combined with oral anticoagulant.",
    action: "Avoid NSAID; consider paracetamol; monitor INR.",
  },
  {
    id: "duplicate",
    title: "Duplicate Therapy",
    summary: "Same generic or overlapping therapeutic group across separate prescription entries.",
    icon: Copy,
    severity: "Major",
    exampleDrugs: "paracetamol (combo brand) + paracetamol 650",
    exampleRule: "Paracetamol duplication across combination and single-ingredient products risks hepatotoxicity.",
    action: "Consolidate to a single paracetamol source and verify total daily dose.",
  },
  {
    id: "renal",
    title: "Renal-Dose Risks",
    summary: "Medication dose rules evaluated strictly against recorded kidney function (eGFR).",
    icon: Droplets,
    severity: "Major",
    exampleDrugs: "metformin (eGFR 28 < 30 mL/min/1.73m²)",
    exampleRule: "Most restrictive applicable renal tier triggers when recorded eGFR falls below threshold.",
    action: "Stop metformin below eGFR 30; review safer glycemic alternatives.",
  },
  {
    id: "contraindication",
    title: "Contraindications",
    summary: "Potential conflicts with documented conditions, allergies, and pregnancy context.",
    icon: AlertOctagon,
    severity: "Contraindicated",
    exampleDrugs: "propranolol + asthma",
    exampleRule: "Non-selective beta-blockade can precipitate bronchospasm in asthma.",
    action: "Stop propranolol; consult clinician for cardioselective alternative if indicated.",
  },
];

export function SafetySection() {
  const [selectedId, setSelectedId] = useState<string>(CATEGORIES[0]!.id);
  const active = CATEGORIES.find((c) => c.id === selectedId) ?? CATEGORIES[0]!;

  return (
    <section id="safety" className="relative z-10 mx-auto max-w-7xl px-5 py-20 sm:px-8">
      <Reveal>
        <div className="max-w-3xl">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#56D9E9]">
            05 · Four Core Safety Categories (HC-04)
          </div>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#DCEBF0] sm:text-4xl">
            Catch serious risks without drowning clinicians in alert fatigue.
          </h2>
          <p className="mt-3 text-sm text-[#8BA9B8] sm:text-base">
            Click any category to inspect an illustrative example derived from the official simplified HC-04 rules.
          </p>
        </div>
      </Reveal>

      <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {CATEGORIES.map((cat, idx) => {
          const Icon = cat.icon;
          const selected = cat.id === selectedId;
          return (
            <Reveal key={cat.id} delay={idx * 0.08}>
              <button
                type="button"
                onClick={() => setSelectedId(cat.id)}
                className={`group flex h-full w-full flex-col justify-between rounded-2xl border p-5 text-left transition-all duration-300 hover:-translate-y-1 ${
                  selected
                    ? "border-[#17B8B0] bg-[#123542]/70 shadow-[0_0_32px_rgba(23,184,176,0.2)]"
                    : "border-[#123542] bg-[#0C202A]/75 hover:border-[#56D9E9]/50"
                }`}
              >
                <div>
                  <div className="flex items-center justify-between">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#17B8B0]/40 bg-[#07131B] text-[#56D9E9]">
                      <Icon className="h-4 w-4" />
                    </div>
                    <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
                      {cat.severity}
                    </span>
                  </div>
                  <h3 className="mt-4 text-base font-semibold text-[#DCEBF0]">{cat.title}</h3>
                  <p className="mt-2 text-xs leading-relaxed text-[#8BA9B8]">{cat.summary}</p>
                </div>
                <div className="mt-4 text-[11px] font-medium text-[#56D9E9] group-hover:underline">
                  {selected ? "Showing HC-04 example ↓" : "Inspect HC-04 example →"}
                </div>
              </button>
            </Reveal>
          );
        })}
      </div>

      <Reveal delay={0.15}>
        <div className="mt-6 rounded-2xl border border-[#123542] bg-[#0C202A]/90 p-6 backdrop-blur-xl">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex items-center gap-2 text-sm font-semibold text-[#DCEBF0]">
              <ShieldAlert className="h-4 w-4 text-amber-400" />
              Illustrative HC-04 Rule · {active.title}
            </div>
            <span className="rounded-full border border-[#123542] bg-[#07131B] px-3 py-1 font-mono text-xs text-[#56D9E9]">
              {active.exampleDrugs}
            </span>
          </div>
          <p className="mt-3 text-sm text-[#DCEBF0]">{active.exampleRule}</p>
          <p className="mt-2 text-xs text-[#17B8B0]">
            Suggested prescriber action: <span className="text-[#DCEBF0]">{active.action}</span>
          </p>
          <div className="mt-4 border-t border-[#123542] pt-3 text-[11px] text-[#8BA9B8]">
            Confidence &amp; limitations: Simplified HC-04 teaching reference shown for demonstration. Clinical decisions remain with the treating clinician; no issue found in what was seen never means a list is safe.
          </div>
        </div>
      </Reveal>
    </section>
  );
}
