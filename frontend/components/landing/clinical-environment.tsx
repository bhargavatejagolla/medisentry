"use client";

import { useEffect, useRef } from "react";
import CursorGrid from "@/components/ui/cursor-grid";

interface MicroParticle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  depth: number;
}

export function ClinicalEnvironment({
  scrollProgress = 0,
  intensity = 0.65,
  motionPaused = false,
}: {
  scrollProgress?: number;
  intensity?: number;
  motionPaused?: boolean;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const intensityRef = useRef(intensity);
  const pausedRef = useRef(motionPaused);
  intensityRef.current = intensity;
  pausedRef.current = motionPaused;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    const count = width < 768 ? 16 : 34;
    const particles: MicroParticle[] = Array.from({ length: count }, () => {
      const depth = 0.4 + Math.random() * 0.6;
      return {
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.2 * depth,
        vy: (Math.random() - 0.5) * 0.2 * depth,
        r: (0.9 + Math.random() * 1.3) * depth,
        depth,
      };
    });

    const onResize = () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const draw = () => {
      if (document.hidden) {
        rafId = requestAnimationFrame(draw);
        return;
      }
      ctx.clearRect(0, 0, width, height);
      const alphaScale = Math.max(0.2, intensityRef.current);

      for (let i = 0; i < particles.length; i += 1) {
        const a = particles[i]!;
        if (!reducedMotion && !pausedRef.current) {
          a.x += a.vx;
          a.y += a.vy;
          if (a.x < 0 || a.x > width) a.vx *= -1;
          if (a.y < 0 || a.y > height) a.vy *= -1;
        }
        ctx.beginPath();
        ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(105, 217, 240, ${(0.14 + a.depth * 0.18) * alphaScale})`;
        ctx.fill();

        for (let j = i + 1; j < particles.length; j += 1) {
          const b = particles[j]!;
          const dist = Math.hypot(a.x - b.x, a.y - b.y);
          if (dist < 140) {
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.strokeStyle = `rgba(34, 199, 192, ${(1 - dist / 140) * 0.1 * alphaScale})`;
            ctx.lineWidth = 0.7;
            ctx.stroke();
          }
        }
      }

      if (!reducedMotion) {
        rafId = requestAnimationFrame(draw);
      }
    };

    draw();
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
    };
  }, []);

  const shiftY = Math.round(scrollProgress * 85);

  return (
    <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#06131C]">
      {/* Interactive WebGL2 clinical technical grid */}
      <div aria-hidden="true" className="absolute inset-0">
        <CursorGrid
          cellSize={64}
          color="#22C7C0"
          gridColor="#69D9F0"
          highlight="area"
          gridStyle="lines"
          radius={160}
          holdTime={360}
          fadeDuration={750}
          maxOpacity={0.62}
          fillOpacity={0.045}
          gridOpacity={0.075}
          spotlight={0.52}
          ambient={motionPaused ? 0 : 0.14}
          edgeFade={0.22}
          clickPulse={!motionPaused}
          dpr={1.5}
        />
      </div>

      {/* Section-aware atmospheric radial lighting */}
      <div
        aria-hidden="true"
        className="absolute -top-48 left-[14%] h-[580px] w-[580px] rounded-full bg-[#22C7C0]/16 blur-[155px] transition-transform duration-500"
        style={{ transform: `translate3d(0, ${shiftY}px, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute top-[28%] -right-28 h-[520px] w-[520px] rounded-full bg-[#A99BFF]/12 blur-[160px] transition-transform duration-500"
        style={{ transform: `translate3d(0, ${-shiftY * 0.55}px, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute bottom-[-180px] left-[28%] h-[460px] w-[620px] rounded-full bg-[#69D9F0]/10 blur-[160px] transition-transform duration-500"
        style={{ transform: `translate3d(${shiftY * 0.35}px, 0, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-[radial-gradient(circle_at_50%_0%,rgba(34,199,192,0.08),transparent_55%)]"
      />

      {/* Sweeping ECG-inspired clinical signal waveform */}
      <svg
        aria-hidden="true"
        viewBox="0 0 1200 120"
        className="absolute bottom-8 left-0 w-full opacity-[0.18]"
        preserveAspectRatio="none"
        style={{ transform: `translate3d(${-scrollProgress * 70}px, 0, 0)` }}
      >
        <defs>
          <linearGradient id="ecg-sweep" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#22C7C0" stopOpacity="0" />
            <stop offset="50%" stopColor="#69D9F0" stopOpacity="0.95" />
            <stop offset="100%" stopColor="#A99BFF" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path
          d="M0 60 L220 60 L245 60 L260 40 L275 82 L292 16 L310 98 L325 56 L342 60 L620 60 L645 60 L660 42 L675 80 L692 18 L710 96 L725 58 L742 60 L1200 60"
          fill="none"
          stroke="url(#ecg-sweep)"
          strokeWidth="2"
        />
      </svg>

      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" aria-hidden="true" />
    </div>
  );
}
