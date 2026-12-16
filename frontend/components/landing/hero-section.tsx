"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowRight, ChevronDown, ShieldCheck, Sparkles } from "lucide-react";

const AnatomicalIntelligenceScene = dynamic(
  () => import("./anatomical-intelligence-scene").then((mod) => mod.AnatomicalIntelligenceScene),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[430px] w-full items-center justify-center rounded-2xl border border-[#123C46] bg-[#0D2632]/50">
        <div className="h-28 w-28 animate-pulse rounded-full border border-[#69D9F0]/40 bg-[#22C7C0]/15 shadow-[0_0_50px_rgba(34,199,192,0.28)]" />
      </div>
    ),
  }
);

export function HeroSection({
  isAuthenticated,
  scrollProgress,
  intensity,
  onIntensityChange,
  paused,
  onTogglePause,
}: {
  isAuthenticated: boolean;
  scrollProgress: number;
  intensity: number;
  onIntensityChange: (v: number) => void;
  paused: boolean;
  onTogglePause: () => void;
}) {
  return (
    <section className="relative z-10 mx-auto max-w-7xl px-5 pb-16 pt-12 sm:px-8 lg:pt-16">
      <div className="grid items-center gap-10 lg:grid-cols-[1.05fr_0.95fr]">
        <div>
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.1 }}
            className="inline-flex items-center gap-2 rounded-full border border-[#22C7C0]/45 bg-[#0D2632]/90 px-3.5 py-1.5 text-[11px] font-semibold tracking-[0.18em] text-[#69D9F0]"
          >
            <Sparkles className="h-3.5 w-3.5 text-[#A99BFF]" />
            CLINICAL MEDICATION INTELLIGENCE PLATFORM
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.65, delay: 0.25, ease: [0.22, 1, 0.36, 1] }}
            className="font-display mt-6 text-4xl font-bold leading-[1.06] tracking-tight text-[#E8F4F5] sm:text-5xl lg:text-[3.75rem]"
          >
            One patient.
            <br />
            <span className="bg-gradient-to-r from-[#69D9F0] via-[#22C7C0] to-[#A99BFF] bg-clip-text text-transparent">
              One consolidated view.
            </span>
            <br />
            Better-informed decisions.
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.42 }}
            className="mt-6 max-w-xl text-base leading-relaxed text-[#8BA9B8] sm:text-lg"
          >
            MediSentry consolidates multi-doctor medication histories, resolves messy brand and combination identities, and surfaces evidence-backed safety risks for clinician review.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.58 }}
            className="mt-8 flex flex-wrap items-center gap-3.5"
          >
            <a
              href="#preview"
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#22C7C0] to-[#69D9F0] px-5 py-3 text-sm font-semibold text-[#06131C] shadow-[0_0_28px_rgba(34,199,192,0.4)] transition-all hover:-translate-y-0.5"
            >
              Explore the platform
              <ArrowRight className="h-4 w-4" />
            </a>
            <Link
              href={isAuthenticated ? "/clinical" : "/login"}
              className="glass-frosted inline-flex items-center gap-2 rounded-xl px-5 py-3 text-sm font-medium text-[#E8F4F5] transition-all hover:-translate-y-0.5 hover:border-[#22C7C0]/65"
            >
              {isAuthenticated ? "Enter clinical workspace" : "Sign in to workspace"}
            </Link>
          </motion.div>

          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.6, delay: 0.75 }}
            className="mt-6 flex items-center gap-2 text-xs text-[#8BA9B8]"
          >
            <ShieldCheck className="h-4 w-4 shrink-0 text-[#22C7C0]" />
            <span>Decision support only · Clinician remains in control · Never claims an incomplete list is safe</span>
          </motion.div>
        </div>

        <motion.div
          initial={{ opacity: 0, scale: 0.96 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.8, delay: 0.3, ease: [0.22, 1, 0.36, 1] }}
          className="glass-optical rounded-3xl p-4"
        >
          <AnatomicalIntelligenceScene
            scrollProgress={scrollProgress}
            intensity={intensity}
            onIntensityChange={onIntensityChange}
            paused={paused}
            onTogglePause={onTogglePause}
          />
        </motion.div>
      </div>

      <div className="mt-10 flex justify-center">
        <a
          href="#problem"
          className="inline-flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.2em] text-[#8BA9B8] transition-colors hover:text-[#69D9F0]"
        >
          Scroll to explore
          <ChevronDown className="h-3.5 w-3.5 animate-bounce" />
        </a>
      </div>
    </section>
  );
}
