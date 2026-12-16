"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth-context";
import { LandingNavbar } from "@/components/landing/landing-navbar";
import { ParticleBackground } from "@/components/landing/particle-background";
import { HeroSection } from "@/components/landing/hero-section";
import { ProblemSection } from "@/components/landing/problem-section";
import { WorkflowSection } from "@/components/landing/workflow-section";
import { ResolutionSection } from "@/components/landing/resolution-section";
import { SafetySection } from "@/components/landing/safety-section";
import { ProductPreviewSection } from "@/components/landing/product-preview";
import { RolesSection } from "@/components/landing/roles-section";
import { GovernanceAndFinalSections } from "@/components/landing/governance-tech-cta";

export default function WelcomeLandingPage() {
  const { user } = useAuth();
  const isAuthenticated = Boolean(user);
  const [scrollProgress, setScrollProgress] = useState(0);

  useEffect(() => {
    const onScroll = () => {
      const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      setScrollProgress(Math.min(1, Math.max(0, window.scrollY / max)));
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div className="relative min-h-screen overflow-x-clip bg-[#06131C] text-[#E8F4F5] selection:bg-[#22C7C0]/30 selection:text-[#E8F4F5]">
      <ParticleBackground scrollProgress={scrollProgress} />
      <LandingNavbar isAuthenticated={isAuthenticated} />
      <main>
        <HeroSection isAuthenticated={isAuthenticated} scrollProgress={scrollProgress} />
        <ProblemSection />
        <WorkflowSection />
        <ResolutionSection />
        <SafetySection />
        <ProductPreviewSection isAuthenticated={isAuthenticated} />
        <RolesSection isAuthenticated={isAuthenticated} />
        <GovernanceAndFinalSections isAuthenticated={isAuthenticated} />
      </main>
    </div>
  );
}
