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

    const baseCount = width < 768 ? 14 : 26;
    const maxTotal = width < 768 ? 32 : 55;
    const particles: MicroParticle[] = Array.from({ length: baseCount }, () => {
      const depth = 0.45 + Math.random() * 0.55;
      const angle = Math.random() * Math.PI * 2;
      const spd = (0.14 + Math.random() * 0.22) * depth;
      return {
        x: Math.random() * width,
        y: Math.random() * height,
        vx: Math.cos(angle) * spd,
        vy: Math.sin(angle) * spd,
        r: (1.1 + Math.random() * 1.2) * depth,
        depth,
      };
    });

    const onResize = () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const pointer = { x: -9999, y: -9999, active: false };

    const onPointerMove = (e: PointerEvent) => {
      pointer.x = e.clientX;
      pointer.y = e.clientY;
      pointer.active = true;
    };
    const onPointerLeave = () => {
      pointer.active = false;
    };
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    document.documentElement.addEventListener("pointerleave", onPointerLeave);

    // Clicking spawns 3 light nodes moving in distinct random angles that connect with mouse & neighbors
    const onPointerDown = (e: PointerEvent) => {
      if (reducedMotion || pausedRef.current) return;
      const spawnCount = width < 768 ? 2 : 3;
      for (let i = 0; i < spawnCount; i += 1) {
        const angle = Math.random() * Math.PI * 2;
        const speed = 0.35 + Math.random() * 0.45;
        const depth = 0.7 + Math.random() * 0.3;
        particles.push({
          x: e.clientX + Math.cos(angle) * 10,
          y: e.clientY + Math.sin(angle) * 10,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed,
          r: 1.5 + Math.random() * 0.9,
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
          // Slight angular rotation so nodes curve & drift in varied angles
          const turn = a.life !== undefined ? 0.008 : 0.003;
          const cos = Math.cos(turn);
          const sin = Math.sin(turn);
          const nvx = a.vx * cos - a.vy * sin;
          const nvy = a.vx * sin + a.vy * cos;
          a.vx = nvx;
          a.vy = nvy;

          // Subtle mouse deflection so cursor moves nearby nodes smoothly
          if (pointer.active) {
            const dx = a.x - pointer.x;
            const dy = a.y - pointer.y;
            const d = Math.hypot(dx, dy);
            if (d > 8 && d < 120) {
              const push = ((120 - d) / 120) * 0.045;
              a.vx += (dx / d) * push;
              a.vy += (dy / d) * push;
            }
          }

          const spd = Math.hypot(a.vx, a.vy);
          const maxSpd = a.life !== undefined ? 0.85 : 0.42;
          if (spd > maxSpd) {
            a.vx = (a.vx / spd) * maxSpd;
            a.vy = (a.vy / spd) * maxSpd;
          }

          if (a.life !== undefined) {
            a.life -= 0.0005;
            if (a.life <= 0.04) {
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
        ctx.fillStyle = `rgba(105, 217, 240, ${(isSpawned ? 0.55 : 0.28 + a.depth * 0.18) * alphaScale * lifeA})`;
        ctx.fill();

        // Connect node to mouse cursor within 165px
        if (pointer.active) {
          const md = Math.hypot(a.x - pointer.x, a.y - pointer.y);
          if (md < 165) {
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(pointer.x, pointer.y);
            ctx.strokeStyle = `rgba(169, 155, 255, ${(1 - md / 165) * 0.34 * alphaScale * lifeA})`;
            ctx.lineWidth = 1.0;
            ctx.stroke();
          }
        }

        for (let j = i + 1; j < particles.length; j += 1) {
          const b = particles[j]!;
          const dist = Math.hypot(a.x - b.x, a.y - b.y);
          if (dist < 170) {
            const lifeFade = Math.min(lifeA, b.life ?? 1);
            const boost = isSpawned || b.life !== undefined ? 0.34 : 0.2;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.strokeStyle = `rgba(34, 199, 192, ${(1 - dist / 170) * boost * alphaScale * lifeFade})`;
            ctx.lineWidth = isSpawned || b.life !== undefined ? 1.05 : 0.85;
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
      window.removeEventListener("pointermove", onPointerMove);
      document.documentElement.removeEventListener("pointerleave", onPointerLeave);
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

      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" aria-hidden="true" />
    </div>
  );
}
