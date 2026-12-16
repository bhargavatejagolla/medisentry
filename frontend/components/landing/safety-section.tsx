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
    tone: "amber" as const,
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
    tone: "amber" as const,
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
    tone: "amber" as const,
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
    tone: "coral" as const,
    exampleDrugs: "propranolol + asthma",
    exampleRule: "Non-selective beta-blockade can precipitate bronchospasm in asthma.",
    action: "Stop propranolol; consult clinician for cardioselective alternative if indicated.",
  },
];

export function SafetySection() {
  const [selectedId, setSelectedId] = useState<string>(CATEGORIES[0]!.id);
  const active = CATEGORIES.find((c) => c.id === selectedId) ?? CATEGORIES[0]!;

  return (
    <section id="safety" className="relative z-10 border-t border-[#123C46]/50 bg-[#07141C]/90 py-20">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <Reveal>
          <div className="max-w-3xl">
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[#69D9F0]">
              05 · Four Core Safety Categories (HC-04)
            </div>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-[#E8F4F5] sm:text-4xl">
              Catch serious risks without drowning clinicians in alert fatigue.
            </h2>
            <p className="mt-3 text-sm text-[#8BA9B8] sm:text-base">
              Severity colors are reserved strictly for clinical warnings. Select a category to inspect an official simplified HC-04 rule example.
            </p>
          </div>
        </Reveal>

        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {CATEGORIES.map((cat, idx) => {
            const Icon = cat.icon;
            const selected = cat.id === selectedId;
            const isCoral = cat.tone === "coral";
            return (
              <Reveal key={cat.id} delay={idx * 0.08}>
                <button
                  type="button"
                  onClick={() => setSelectedId(cat.id)}
                  className={`group flex h-full w-full flex-col justify-between rounded-2xl border p-5 text-left transition-all duration-300 hover:-translate-y-1 ${
                    selected
                      ? isCoral
                        ? "border-[#F16D83] bg-[#0D2632] shadow-[0_0_32px_rgba(241,109,131,0.18)]"
                        : "border-[#F5B94C] bg-[#0D2632] shadow-[0_0_32px_rgba(245,185,76,0.16)]"
                      : "border-[#123C46] bg-[#0D2632]/65 hover:border-[#69D9F0]/45"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#123C46] bg-[#06131C] text-[#69D9F0]">
                        <Icon className="h-4 w-4" />
                      </div>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                          isCoral
                            ? "border-[#F16D83]/45 bg-[#F16D83]/10 text-[#F16D83]"
                            : "border-[#F5B94C]/45 bg-[#F5B94C]/10 text-[#F5B94C]"
                        }`}
                      >
                        {cat.severity}
                      </span>
                    </div>
                    <h3 className="mt-4 text-base font-semibold text-[#E8F4F5]">{cat.title}</h3>
                    <p className="mt-2 text-xs leading-relaxed text-[#8BA9B8]">{cat.summary}</p>
                  </div>
                  <div className="mt-4 text-[11px] font-medium text-[#69D9F0] group-hover:underline">
                    {selected ? "Inspecting below ↓" : "Inspect HC-04 example →"}
                  </div>
                </button>
              </Reveal>
            );
          })}
        </div>

        <Reveal delay={0.12}>
          <div className="mt-6 rounded-2xl border border-[#123C46] bg-[#0D2632]/85 p-6 backdrop-blur-xl">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex items-center gap-2 text-sm font-semibold text-[#E8F4F5]">
                <ShieldAlert className={`h-4 w-4 ${active.tone === "coral" ? "text-[#F16D83]" : "text-[#F5B94C]"}`} />
                Illustrative HC-04 Rule · {active.title}
              </div>
              <span className="rounded-full border border-[#123C46] bg-[#06131C] px-3 py-1 font-mono text-xs text-[#69D9F0]">
                {active.exampleDrugs}
              </span>
            </div>
            <p className="mt-3 text-sm text-[#E8F4F5]">{active.exampleRule}</p>
            <p className="mt-2 text-xs text-[#22C7C0]">
              Suggested prescriber action: <span className="text-[#E8F4F5]">{active.action}</span>
            </p>
            <div className="mt-4 border-t border-[#123C46] pt-3 text-[11px] text-[#8BA9B8]">
              Confidence &amp; limitations: Simplified HC-04 teaching reference shown for demonstration. Clinical decisions remain with the treating clinician; no issue found in what was seen never means a list is safe.
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
