"use client";

import Link from "next/link";
import { ArrowRight, Pill, Stethoscope, Users } from "lucide-react";
import BorderGlow from "@/components/ui/border-glow";
import { Reveal, SectionHeader } from "./motion-primitives";

const ROLES = [
  {
    title: "Patient",
    badge: "Extended Product Capability",
    accent: "glass-optical",
    icon: Users,
    href: "/login/patient",
    authedHref: "/portal",
    points: [
      "View own consolidated medication history",
      "Upload prescriptions with prescribing doctor & date",
      "Submit correction requests when medicines change",
      "Read reviewed safety notices with clear disclaimers",
    ],
  },
  {
    title: "Pharmacist",
    badge: "Identity & Reconciliation",
    accent: "glass-iridescent",
    icon: Pill,
    href: "/login/pharmacy",
    authedHref: "/pharmacy",
    points: [
      "Process incoming OCR & extraction queue",
      "Verify brand, strength & combination candidates",
      "Reconcile multi-doctor lists & flag duplicates",
      "Escalate unresolved risks to clinicians",
    ],
  },
  {
    title: "Clinician",
    badge: "Final Clinical Authority",
    accent: "glass-frosted",
    icon: Stethoscope,
    href: "/login/clinical",
    authedHref: "/clinical",
    points: [
      "Inspect consolidated view & missing-context gaps",
      "Run deterministic safety assessments",
      "Review evidence-backed alerts & limitations",
      "Document final decisions in append-only audit trail",
    ],
  },
];

export function RolesSection({ isAuthenticated }: { isAuthenticated: boolean }) {
  return (
    <section id="roles" className="relative z-10 border-t border-[#123C46]/40 py-20">
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <SectionHeader
          eyebrow="Three Clinical Experiences"
          title="One platform."
          accent="Three connected roles."
          subtitle="Pharmacists verify identities and reconcile drafts; clinicians hold final safety authority."
        />

        <div className="mt-10 grid gap-5 lg:grid-cols-3">
          {ROLES.map((r, idx) => {
            const Icon = r.icon;
            return (
              <Reveal key={r.title} delay={idx * 0.1} className="h-full">
                <BorderGlow
                  edgeSensitivity={30}
                  glowColor="184 76 62"
                  backgroundColor="#081C26"
                  borderRadius={18}
                  glowRadius={28}
                  glowIntensity={0.75}
                  coneSpread={25}
                  colors={["#22C7C0", "#69D9F0", "#A99BFF"]}
                  fillOpacity={0.32}
                  className="h-full transition-transform duration-300 hover:-translate-y-1"
                >
                  <div className="flex h-full flex-col justify-between p-6">
                    <div>
                      <div className="flex items-center justify-between">
                        <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#22C7C0]/45 bg-[#06131C] text-[#69D9F0]">
                          <Icon className="h-5 w-5" />
                        </div>
                        <span className="rounded-full border border-[#123C46] bg-[#06131C] px-2.5 py-0.5 text-[11px] text-[#69D9F0]">
                          {r.badge}
                        </span>
                      </div>
                      <h3 className="mt-4 text-xl font-semibold text-[#E8F4F5]">{r.title}</h3>
                      <ul className="mt-4 space-y-2 text-xs text-[#8BA9B8]">
                        {r.points.map((pt) => (
                          <li key={pt}>• {pt}</li>
                        ))}
                      </ul>
                    </div>

                    <Link
                      href={isAuthenticated ? r.authedHref : r.href}
                      className="mt-6 inline-flex items-center gap-1.5 text-xs font-semibold text-[#69D9F0] hover:text-[#22C7C0]"
                    >
                      Open {r.title} workspace
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </BorderGlow>
              </Reveal>
            );
          })}
        </div>
      </div>
    </section>
  );
}
