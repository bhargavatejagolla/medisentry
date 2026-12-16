"use client";

import { useEffect, useRef } from "react";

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

    const count = width < 768 ? 18 : 44;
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
    const ripples: Array<{ x: number; y: number; r: number; alpha: number }> = [];

    const onPointerDown = (e: PointerEvent) => {
      if (reducedMotion || pausedRef.current) return;
      ripples.push({ x: e.clientX, y: e.clientY, r: 4, alpha: 0.65 });
      if (ripples.length > 6) ripples.shift();
    };
    window.addEventListener("pointerdown", onPointerDown, { passive: true });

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
        ctx.fillStyle = `rgba(105, 217, 240, ${(0.18 + a.depth * 0.2) * alphaScale})`;
        ctx.fill();

        for (let j = i + 1; j < particles.length; j += 1) {
          const b = particles[j]!;
          const dist = Math.hypot(a.x - b.x, a.y - b.y);
          if (dist < 165) {
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.strokeStyle = `rgba(34, 199, 192, ${(1 - dist / 165) * 0.14 * alphaScale})`;
            ctx.lineWidth = 0.8;
            ctx.stroke();
          }
        }
      }

      // Expanding telemetry click ripples
      for (let k = ripples.length - 1; k >= 0; k -= 1) {
        const rp = ripples[k]!;
        rp.r += 4.2;
        rp.alpha *= 0.94;
        if (rp.alpha < 0.015) {
          ripples.splice(k, 1);
          continue;
        }
        ctx.beginPath();
        ctx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(105, 217, 240, ${rp.alpha * 0.55})`;
        ctx.lineWidth = 1.25;
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(rp.x, rp.y, rp.r * 0.58, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(169, 155, 255, ${rp.alpha * 0.35})`;
        ctx.lineWidth = 0.9;
        ctx.stroke();
      }

      if (!reducedMotion) {
        rafId = requestAnimationFrame(draw);
      }
    };

    draw();
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, []);

  const shiftY = Math.round(scrollProgress * 85);

  return (
    <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#040E15]">
      {/* Lightweight static technical grid (keeps 3D models & GPU clean) */}
      <div
        aria-hidden="true"
        className="absolute inset-0 opacity-[0.06] transition-transform duration-300"
        style={{
          backgroundImage:
            "linear-gradient(to right, rgba(105,217,240,0.14) 1px, transparent 1px), linear-gradient(to bottom, rgba(105,217,240,0.14) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
          transform: `translate3d(0, ${-shiftY * 0.2}px, 0)`,
          maskImage: "radial-gradient(ellipse at 50% 28%, black 18%, transparent 80%)",
        }}
      />

      {/* Restrained, darker atmospheric radial lighting */}
      <div
        aria-hidden="true"
        className="absolute -top-48 left-[14%] h-[580px] w-[580px] rounded-full bg-[#22C7C0]/8 blur-[165px] transition-transform duration-500"
        style={{ transform: `translate3d(0, ${shiftY}px, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute top-[28%] -right-28 h-[520px] w-[520px] rounded-full bg-[#A99BFF]/7 blur-[170px] transition-transform duration-500"
        style={{ transform: `translate3d(0, ${-shiftY * 0.55}px, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute bottom-[-180px] left-[28%] h-[460px] w-[620px] rounded-full bg-[#69D9F0]/5 blur-[170px] transition-transform duration-500"
        style={{ transform: `translate3d(${shiftY * 0.35}px, 0, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-[radial-gradient(circle_at_50%_0%,rgba(34,199,192,0.045),transparent_55%)]"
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
