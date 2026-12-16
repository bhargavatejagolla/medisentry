"use client";

import type { ReactNode } from "react";
import { motion, useReducedMotion } from "framer-motion";

export const MOTION_EASE = [0.22, 1, 0.36, 1] as const;

export function Reveal({
  children,
  delay = 0,
  className = "",
}: {
  children: ReactNode;
  delay?: number;
  className?: string;
}) {
  const reduced = useReducedMotion();

  if (reduced) {
    return <div className={className}>{children}</div>;
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.15 }}
      transition={{ duration: 0.52, delay, ease: MOTION_EASE }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

export function SectionHeader({
  eyebrow,
  title,
  accent,
  subtitle,
  tone = "cyan",
}: {
  eyebrow: string;
  title: string;
  accent?: string;
  subtitle?: string;
  tone?: "cyan" | "violet";
}) {
  const eyebrowColor = tone === "violet" ? "text-[#A99BFF]" : "text-[#69D9F0]";
  return (
    <Reveal>
      <div className="max-w-2xl">
        <div
          className={`text-[11px] font-semibold uppercase tracking-[0.18em] ${eyebrowColor}`}
        >
          {eyebrow}
        </div>
        <h2 className="font-display mt-2.5 text-3xl font-semibold tracking-tight text-[#E8F4F5] sm:text-4xl">
          {title}
          {accent ? (
            <>
              {" "}
              <span className="animate-gradient-x bg-gradient-to-r from-[#22C7C0] via-[#69D9F0] to-[#A99BFF] bg-[length:200%_auto] bg-clip-text text-transparent">
                {accent}
              </span>
            </>
          ) : null}
        </h2>
        {subtitle ? (
          <p className="mt-2.5 text-sm leading-relaxed text-[#9BB7C6] sm:text-base">
            {subtitle}
          </p>
        ) : null}
      </div>
    </Reveal>
  );
}
