"use client";

import { useEffect, useRef } from "react";

interface MicroParticle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  depth: number;
  life?: number;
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

    const baseCount = width < 768 ? 16 : 36;
    const maxTotal = width < 768 ? 56 : 120;
    const particles: MicroParticle[] = Array.from({ length: baseCount }, () => {
      const depth = 0.45 + Math.random() * 0.55;
      return {
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.24 * depth,
        vy: (Math.random() - 0.5) * 0.24 * depth,
        r: (1.0 + Math.random() * 1.4) * depth,
        depth,
      };
    });

    const onResize = () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;

    // Clicking anywhere spawns a cluster of nodes & connecting sticks that wander in random directions
    const onPointerDown = (e: PointerEvent) => {
      if (reducedMotion || pausedRef.current) return;
      const spawnCount = width < 768 ? 5 : 9;
      for (let i = 0; i < spawnCount; i += 1) {
        const angle = Math.random() * Math.PI * 2;
        const speed = 0.25 + Math.random() * 0.55;
        const depth = 0.7 + Math.random() * 0.3;
        particles.push({
          x: e.clientX + (Math.random() - 0.5) * 24,
          y: e.clientY + (Math.random() - 0.5) * 24,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed,
          r: (1.3 + Math.random() * 1.3) * depth,
          depth,
          life: 1.0,
        });
      }
      while (particles.length > maxTotal) {
        const idx = particles.findIndex((p) => p.life !== undefined);
        particles.splice(idx >= 0 ? idx : 0, 1);
      }
    };
    window.addEventListener("pointerdown", onPointerDown, { passive: true });

    const draw = () => {
      if (document.hidden) {
        rafId = requestAnimationFrame(draw);
        return;
      }
      ctx.clearRect(0, 0, width, height);
      const alphaScale = Math.max(0.3, intensityRef.current);

      for (let i = particles.length - 1; i >= 0; i -= 1) {
        const a = particles[i]!;
        if (!reducedMotion && !pausedRef.current) {
          // Gentle random-direction wander for spawned particles
          if (a.life !== undefined) {
            a.vx += (Math.random() - 0.5) * 0.025;
            a.vy += (Math.random() - 0.5) * 0.025;
            const spd = Math.hypot(a.vx, a.vy);
            if (spd > 0.75) {
              a.vx = (a.vx / spd) * 0.75;
              a.vy = (a.vy / spd) * 0.75;
            }
            a.life -= 0.00045;
            if (a.life <= 0.03) {
              particles.splice(i, 1);
              continue;
            }
          }
          a.x += a.vx;
          a.y += a.vy;
          if (a.x < 0 || a.x > width) a.vx *= -1;
          if (a.y < 0 || a.y > height) a.vy *= -1;
        }
      }

      for (let i = 0; i < particles.length; i += 1) {
        const a = particles[i]!;
        const lifeA = a.life ?? 1;
        const isSpawned = a.life !== undefined;
        ctx.beginPath();
        ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(105, 217, 240, ${(isSpawned ? 0.58 : 0.28 + a.depth * 0.22) * alphaScale * lifeA})`;
        ctx.fill();

        for (let j = i + 1; j < particles.length; j += 1) {
          const b = particles[j]!;
          const dist = Math.hypot(a.x - b.x, a.y - b.y);
          if (dist < 180) {
            const lifeFade = Math.min(lifeA, b.life ?? 1);
            const boost = isSpawned || b.life !== undefined ? 0.38 : 0.24;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.strokeStyle = `rgba(34, 199, 192, ${(1 - dist / 180) * boost * alphaScale * lifeFade})`;
            ctx.lineWidth = isSpawned || b.life !== undefined ? 1.15 : 0.9;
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
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, []);

  const shiftY = Math.round(scrollProgress * 85);

  return (
    <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#02080E]">
      {/* Lightweight static technical grid (keeps 3D models & GPU clean) */}
      <div
        aria-hidden="true"
        className="absolute inset-0 opacity-[0.035] transition-transform duration-300"
        style={{
          backgroundImage:
            "linear-gradient(to right, rgba(105,217,240,0.14) 1px, transparent 1px), linear-gradient(to bottom, rgba(105,217,240,0.14) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
          transform: `translate3d(0, ${-shiftY * 0.2}px, 0)`,
          maskImage: "radial-gradient(ellipse at 50% 28%, black 18%, transparent 80%)",
        }}
      />

      {/* Restrained, deep-night atmospheric lighting so generated sticks stand out crisply */}
      <div
        aria-hidden="true"
        className="absolute -top-48 left-[14%] h-[580px] w-[580px] rounded-full bg-[#22C7C0]/4 blur-[175px] transition-transform duration-500"
        style={{ transform: `translate3d(0, ${shiftY}px, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute top-[28%] -right-28 h-[520px] w-[520px] rounded-full bg-[#A99BFF]/4 blur-[180px] transition-transform duration-500"
        style={{ transform: `translate3d(0, ${-shiftY * 0.55}px, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute bottom-[-180px] left-[28%] h-[460px] w-[620px] rounded-full bg-[#69D9F0]/3 blur-[180px] transition-transform duration-500"
        style={{ transform: `translate3d(${shiftY * 0.35}px, 0, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-[radial-gradient(circle_at_50%_0%,rgba(34,199,192,0.03),transparent_55%)]"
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
