"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { motion } from "framer-motion";
import GradientText from "@/components/ui/gradient-text";
import Shuffle from "@/components/ui/shuffle";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FileText,
  HeartPulse,
  Layers,
  Play,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  Users,
  Zap,
} from "lucide-react";

const HoloScene = dynamic(
  () => import("./holo-scene").then((mod) => mod.HoloScene),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[440px] w-full items-center justify-center rounded-3xl border border-[#123C46]/70 bg-[#06131C]/50">
        <div className="h-32 w-32 animate-pulse rounded-full border border-[#69D9F0]/40 bg-[#22C7C0]/15 shadow-[0_0_60px_rgba(34,199,192,0.28)]" />
      </div>
    ),
  },
);

interface RxCardSpec {
  title: string;
  meta: string;
  date: string;
  items: string[];
  accent: string;
  border: string;
  dot: string;
  posClass: string;
}

const RX_CARDS: RxCardSpec[] = [
  {
    title: "Physician Rx",
    meta: "Dr. Ramesh Rao · General Medicine",
    date: "12 Dec 2026",
    items: ["Glycomet-GP 1 (1-0-1)", "Ecosprin 75 OD"],
    accent: "text-[#69D9F0]",
    border: "border-[#22C7C0]/40",
    dot: "bg-[#22C7C0]",
    posClass: "lg:left-0 lg:top-8 lg:-rotate-1",
  },
  {
    title: "Specialist Rx",
    meta: "Dr. Kavita Devi · Cardiology",
    date: "18 Nov 2026",
    items: ["Metformin 500 BD", "Aceclofenac 100 BD"],
    accent: "text-[#A99BFF]",
    border: "border-[#A99BFF]/40",
    dot: "bg-[#A99BFF]",
    posClass: "lg:left-0 lg:top-[168px]",
  },
  {
    title: "OPD / Clinic Rx",
    meta: "City Clinic · Last Week",
    date: "08 Dec 2026",
    items: ["Dolo 650 SOS", "Acenocoumarol 2 mg OD"],
    accent: "text-[#F5B94C]",
    border: "border-[#F5B94C]/40",
    dot: "bg-[#F5B94C]",
    posClass: "lg:left-0 lg:top-[328px] lg:rotate-1",
  },
];

const CAPABILITIES = [
  {
    icon: Users,
    title: "Multi-Doctor Intake",
    subtitle: "3 Prescriptions → 1 View",
    tone: "text-[#69D9F0]",
  },
  {
    icon: Layers,
    title: "Identity Resolution",
    subtitle: "Brand · Generic · Combination",
    tone: "text-[#22C7C0]",
  },
  {
    icon: ShieldCheck,
    title: "Safety Engine",
    subtitle: "Interactions · Renal · Contraindications",
    tone: "text-[#A99BFF]",
  },
  {
    icon: Zap,
    title: "Faster Reviews",
    subtitle: "Evidence-backed & traceable",
    tone: "text-[#69D9F0]",
  },
];

function TiltCard({
  children,
  className = "",
  baseRx = 0,
  baseRy = 0,
  baseRz = 0,
}: {
  children: React.ReactNode;
  className?: string;
  baseRx?: number;
  baseRy?: number;
  baseRz?: number;
}) {
  const [tilt, setTilt] = useState({ rx: 0, ry: 0 });

  return (
    <div
      onPointerMove={(e) => {
        const rect = e.currentTarget.getBoundingClientRect();
        const x = (e.clientX - rect.left) / rect.width - 0.5;
        const y = (e.clientY - rect.top) / rect.height - 0.5;
        setTilt({ rx: -y * 8, ry: x * 9 });
      }}
      onPointerLeave={() => setTilt({ rx: 0, ry: 0 })}
      style={{
        transform: `perspective(950px) rotateX(${baseRx + tilt.rx}deg) rotateY(${baseRy + tilt.ry}deg) rotateZ(${baseRz}deg)`,
        transition: "transform 240ms cubic-bezier(0.22, 1, 0.36, 1)",
        transformStyle: "preserve-3d",
      }}
      className={className}
    >
      {children}
    </div>
  );
}

export function HeroSection({
  isAuthenticated,
}: {
  isAuthenticated: boolean;
  scrollProgress?: number;
  intensity?: number;
  onIntensityChange?: (v: number) => void;
  paused?: boolean;
  onTogglePause?: () => void;
}) {
  return (
    <section className="relative z-10 mx-auto max-w-7xl px-5 pb-14 pt-24 sm:px-8 lg:pt-28">
      <div className="grid items-center gap-10 lg:grid-cols-12 lg:gap-6">
        {/* Left Editorial Column */}
        <div className="lg:col-span-5">
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.08 }}
            className="inline-flex items-center gap-2 rounded-full border border-[#22C7C0]/40 bg-[#0D2632]/85 px-3.5 py-1.5 text-[11px] font-semibold tracking-[0.14em] text-[#69D9F0] shadow-[0_0_24px_rgba(34,199,192,0.16)]"
          >
            <Sparkles className="h-3.5 w-3.5 text-[#22C7C0]" />
            <Shuffle
              text="CLINICAL MEDICATION INTELLIGENCE PLATFORM"
              tag="span"
              effect="slide"
              shuffleDirection="right"
              duration={0.3}
              stagger={0.018}
              accentColor="#A99BFF"
              hoverRadius={50}
            />
          </motion.div>

          <h1 className="font-display mt-5 text-4xl font-bold leading-[1.06] tracking-tight text-[#E8F4F5] sm:text-5xl lg:text-[3.35rem]">
            <motion.span
              initial={{ opacity: 0, y: 18, filter: "blur(6px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              transition={{ duration: 0.55, delay: 0.14, ease: [0.22, 1, 0.36, 1] }}
              className="block"
            >
              From fragmented
            </motion.span>
            <motion.span
              initial={{ opacity: 0, y: 18, filter: "blur(6px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              transition={{ duration: 0.55, delay: 0.24, ease: [0.22, 1, 0.36, 1] }}
              className="block"
            >
              prescriptions to
            </motion.span>
            <motion.span
              initial={{ opacity: 0, y: 18, filter: "blur(6px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              transition={{ duration: 0.6, delay: 0.34, ease: [0.22, 1, 0.36, 1] }}
              className="block"
            >
              <GradientText
                colors={["#22C7C0", "#69D9F0", "#A99BFF"]}
                animationSpeed={7}
                variant="flow"
                glow={0.32}
                followPointer
              >
                confident clinical decisions.
              </GradientText>
            </motion.span>
          </h1>

          <motion.p
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, delay: 0.3 }}
            className="mt-5 max-w-xl text-base leading-relaxed text-[#9BB7C6]"
          >
            MediSentry unifies multi-doctor medication histories, resolves identity and combination products, and surfaces evidence-backed safety risks for clinicians.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, delay: 0.42 }}
            className="mt-7 flex flex-wrap items-center gap-3.5"
          >
            <Link
              href={isAuthenticated ? "/clinical" : "/login"}
              className="inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] px-6 py-3 text-sm font-semibold text-[#06131C] shadow-[0_0_32px_rgba(34,199,192,0.45)] transition-all hover:-translate-y-0.5 hover:brightness-110"
            >
              {isAuthenticated ? "Open Clinical Workspace" : "Explore the Platform"}
              <ArrowRight className="h-4 w-4" />
            </Link>
            <a
              href="#workflow"
              className="glass-frosted inline-flex items-center gap-2 rounded-full px-5 py-3 text-sm font-medium text-[#E8F4F5] transition-all hover:-translate-y-0.5 hover:border-[#22C7C0]/60"
            >
              <Play className="h-3.5 w-3.5 text-[#69D9F0]" />
              See How It Works
            </a>
          </motion.div>

          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.55, delay: 0.55 }}
            className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-[#9BB7C6]"
          >
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5 text-[#22C7C0]" />
              Safer prescribing
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5 text-[#69D9F0]" />
              Evidence aligned
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5 text-[#A99BFF]" />
              Clinician in control
            </span>
          </motion.div>
        </div>

        {/* Right Holographic Stage — seamlessly merged into page atmosphere (no box) */}
        <motion.div
          initial={{ opacity: 0, scale: 0.97 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.75, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
          className="relative lg:col-span-7"
        >
          <div className="relative min-h-[480px] w-full overflow-visible lg:h-[520px]">
            {/* Soft dark protective halo behind human anatomy so background sticks never clutter the 3D body */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute left-1/2 top-1/2 h-[440px] w-[360px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[radial-gradient(circle,rgba(2,8,14,0.88)_0%,rgba(2,8,14,0.48)_55%,transparent_78%)]"
            />

            {/* 3D Fresnel Hologram + Particle Streams */}
            <div className="h-[360px] w-full lg:h-full">
              <HoloScene />
            </div>

            {/* Vitals Top-Right Floating Pill */}
            <div className="pointer-events-none absolute right-2 top-3 hidden rounded-2xl border border-[#22C7C0]/35 bg-[#06131C]/70 px-3.5 py-2 shadow-[inset_0_1px_0_rgba(232,244,245,0.16),0_16px_36px_rgba(0,0,0,0.45)] backdrop-blur-xl lg:block">
              <div className="flex items-center gap-2 text-[11px] font-medium text-[#8BA9B8]">
                <HeartPulse className="h-3.5 w-3.5 text-[#F16D83]" />
                <span>HR</span>
                <span className="font-mono text-sm font-semibold text-[#E8F4F5]">
                  72 bpm
                </span>
              </div>
              <svg
                viewBox="0 0 110 22"
                className="mt-1 h-4 w-24 text-[#22C7C0]"
                fill="none"
              >
                <path
                  d="M0 12 H22 L27 5 L32 18 L38 2 L44 16 L49 12 H76 L81 7 L86 14 L91 12 H110"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </div>

            {/* Vitals Bottom-Center-Right Pill */}
            <div className="pointer-events-none absolute bottom-4 right-[250px] hidden rounded-2xl border border-[#F5B94C]/40 bg-[#06131C]/75 px-3.5 py-2 shadow-[inset_0_1px_0_rgba(245,185,76,0.18),0_16px_36px_rgba(0,0,0,0.45)] backdrop-blur-xl lg:block">
              <div className="text-[10px] font-medium uppercase tracking-[0.14em] text-[#8BA9B8]">
                Renal function
              </div>
              <div className="mt-0.5 flex items-baseline gap-1.5">
                <span className="text-xs text-[#9BB7C6]">eGFR</span>
                <span className="font-mono text-sm font-semibold text-[#F5B94C]">
                  28 mL/min
                </span>
              </div>
            </div>

            {/* Left 3 Floating 3D-Angled Prescriptions */}
            <div className="mt-3 grid gap-2.5 sm:grid-cols-3 lg:mt-0">
              {RX_CARDS.map((card, idx) => (
                <motion.div
                  key={card.title}
                  initial={{ opacity: 0, x: -16 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.45, delay: 0.35 + idx * 0.1 }}
                  className={`lg:absolute lg:w-[205px] ${card.posClass}`}
                >
                  <TiltCard
                    baseRx={idx === 0 ? 3 : idx === 2 ? -3 : 0}
                    baseRy={11}
                    baseRz={idx === 0 ? -1.5 : idx === 2 ? 1.5 : 0}
                    className={`rounded-2xl border ${card.border} bg-gradient-to-br from-[#103242]/56 via-[#06131C]/48 to-[#06131C]/62 p-3 shadow-[inset_0_1px_0_rgba(232,244,245,0.24),0_22px_48px_rgba(0,0,0,0.58)] backdrop-blur-2xl backdrop-saturate-150`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        <span className={`h-2 w-2 rounded-full ${card.dot}`} />
                        <span className={`text-xs font-semibold ${card.accent}`}>
                          {card.title}
                        </span>
                      </div>
                      <FileText className="h-3.5 w-3.5 text-[#8BA9B8]/70" />
                    </div>
                    <div className="mt-0.5 truncate text-[10px] text-[#8BA9B8]">
                      {card.meta}
                    </div>
                    <div className="mt-2 space-y-1">
                      {card.items.map((item) => (
                        <div
                          key={item}
                          className="truncate rounded-lg border border-[#123C46]/90 bg-[#06131C]/75 px-2 py-1 text-[11px] font-medium text-[#E8F4F5]"
                        >
                          {item}
                        </div>
                      ))}
                    </div>
                    <div className="mt-1.5 text-[9px] text-[#8BA9B8]/80">
                      {card.date}
                    </div>
                  </TiltCard>
                </motion.div>
              ))}
            </div>

            {/* Right Consolidated Regimen 3D-Angled Output Card */}
            <motion.div
              initial={{ opacity: 0, x: 18 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.55, delay: 0.5 }}
              className="mt-3 lg:absolute lg:right-2 lg:top-[136px] lg:mt-0 lg:w-[238px]"
            >
              <TiltCard
                baseRx={2}
                baseRy={-11}
                className="rounded-2xl border border-[#22C7C0]/60 bg-gradient-to-bl from-[#123848]/58 via-[#06131C]/50 to-[#06131C]/64 p-3.5 shadow-[inset_0_1px_0_rgba(105,217,240,0.36),0_26px_60px_rgba(0,0,0,0.62),0_0_40px_rgba(34,199,192,0.2)] backdrop-blur-2xl backdrop-saturate-150"
              >
                <div className="flex items-center gap-2">
                  <div className="flex h-6 w-6 items-center justify-center rounded-full bg-[#22C7C0]/20 text-[#22C7C0]">
                    <Stethoscope className="h-3.5 w-3.5" />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-[#E8F4F5]">
                      Consolidated Regimen
                    </div>
                    <div className="text-[9px] text-[#69D9F0]">
                      Identity resolved · Screened
                    </div>
                  </div>
                </div>

                <div className="mt-2.5 space-y-1.5 text-xs">
                  {[
                    { name: "Glimepiride", dose: "1 mg" },
                    { name: "Metformin", dose: "500 mg" },
                    { name: "Acenocoumarol", dose: "2 mg" },
                  ].map((med) => (
                    <div
                      key={med.name}
                      className="flex items-center justify-between rounded-lg border border-[#123C46] bg-[#0D2632]/75 px-2.5 py-1.5"
                    >
                      <span className="font-medium text-[#E8F4F5]">
                        {med.name}
                      </span>
                      <span className="font-mono text-[11px] text-[#69D9F0]">
                        {med.dose}
                      </span>
                    </div>
                  ))}
                </div>

                <a
                  href="#safety"
                  className="mt-2.5 flex items-center justify-between rounded-xl border border-[#F5B94C]/45 bg-[#F5B94C]/12 px-2.5 py-1.5 text-[11px] font-medium text-[#F5B94C] transition-colors hover:bg-[#F5B94C]/20"
                >
                  <span className="inline-flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    1 interaction · Review
                  </span>
                  <ArrowRight className="h-3 w-3" />
                </a>
              </TiltCard>
            </motion.div>
          </div>
        </motion.div>
      </div>

      {/* 4-Column Glassmorphic Capability Strip */}
      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, delay: 0.55 }}
        className="glass-optical mt-8 grid gap-3 rounded-2xl p-3 sm:grid-cols-2 lg:grid-cols-4"
      >
        {CAPABILITIES.map((cap) => {
          const Icon = cap.icon;
          return (
            <div
              key={cap.title}
              className="glass-frosted flex items-center gap-3 rounded-xl px-3.5 py-2.5 transition-all hover:-translate-y-0.5 hover:border-[#22C7C0]/55"
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#123C46] bg-[#0D2632]">
                <Icon className={`h-4 w-4 ${cap.tone}`} />
              </div>
              <div>
                <div className="text-xs font-semibold text-[#E8F4F5]">
                  {cap.title}
                </div>
                <div className="text-[11px] text-[#8BA9B8]">{cap.subtitle}</div>
              </div>
            </div>
          );
        })}
      </motion.div>
    </section>
  );
}
