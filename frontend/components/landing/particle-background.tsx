"use client";

import { useEffect, useRef } from "react";

interface Node {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  depth: number;
}

export function ParticleBackground({ scrollProgress = 0 }: { scrollProgress?: number }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    const nodeCount = width < 768 ? 20 : 44;
    const nodes: Node[] = Array.from({ length: nodeCount }, () => {
      const depth = 0.4 + Math.random() * 0.6;
      return {
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.24 * depth,
        vy: (Math.random() - 0.5) * 0.24 * depth,
        r: (0.9 + Math.random() * 1.4) * depth,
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

      for (let i = 0; i < nodes.length; i += 1) {
        const a = nodes[i]!;
        if (!reducedMotion) {
          a.x += a.vx;
          a.y += a.vy;
          if (a.x < 0 || a.x > width) a.vx *= -1;
          if (a.y < 0 || a.y > height) a.vy *= -1;
        }

        ctx.beginPath();
        ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(105, 217, 240, ${0.18 + a.depth * 0.22})`;
        ctx.fill();

        for (let j = i + 1; j < nodes.length; j += 1) {
          const b = nodes[j]!;
          const dx = a.x - b.x;
          const dy = a.y - b.y;
          const dist = Math.hypot(dx, dy);
          if (dist < 150) {
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.strokeStyle = `rgba(34, 199, 192, ${(1 - dist / 150) * 0.13})`;
            ctx.lineWidth = 0.75;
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

  const shiftY = Math.round(scrollProgress * 90);

  return (
    <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#06131C]">
      <div
        aria-hidden="true"
        className="absolute inset-0 opacity-[0.12] transition-transform duration-300"
        style={{
          backgroundImage:
            "linear-gradient(to right, rgba(105,217,240,0.16) 1px, transparent 1px), linear-gradient(to bottom, rgba(105,217,240,0.16) 1px, transparent 1px)",
          backgroundSize: "58px 58px",
          transform: `translate3d(0, ${-shiftY * 0.3}px, 0)`,
          maskImage: "radial-gradient(ellipse at 50% 28%, black 22%, transparent 82%)",
        }}
      />
      <div
        aria-hidden="true"
        className="absolute -top-44 left-[18%] h-[540px] w-[540px] rounded-full bg-[#22C7C0]/14 blur-[140px]"
        style={{ transform: `translate3d(0, ${shiftY}px, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute top-[28%] -right-28 h-[480px] w-[480px] rounded-full bg-[#69D9F0]/10 blur-[145px]"
        style={{ transform: `translate3d(0, ${-shiftY * 0.6}px, 0)` }}
      />
      <div
        aria-hidden="true"
        className="absolute bottom-[10%] left-[-8%] h-[420px] w-[420px] rounded-full bg-[#A99BFF]/8 blur-[150px]"
      />
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" aria-hidden="true" />
    </div>
  );
}
