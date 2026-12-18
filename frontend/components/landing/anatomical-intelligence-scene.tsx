"use client";

import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { Pause, Play, SlidersHorizontal, Sparkles } from "lucide-react";

type VisualMode = "helix" | "molecules" | "prescriptions";
type MotionStyle = "cinematic" | "interactive" | "minimal";

const SOURCE_PREVIEWS = [
  {
    id: "physician",
    label: "Physician Rx",
    region: "Metabolic / Systemic",
    entry: "Tab Glycomet-GP 1 (1-0-1)",
    note: "Illustrative: glimepiride 1 mg + metformin 500 mg",
  },
  {
    id: "specialist",
    label: "Specialist Rx",
    region: "Cardiovascular",
    entry: "Acenocoumarol 2 mg OD + Aceclofenac 100",
    note: "Illustrative: cross-prescriber bleeding risk flagged",
  },
  {
    id: "opd",
    label: "OPD / Clinic Slip",
    region: "Renal Context (eGFR 28)",
    entry: "Tab Metfomin 500 BD · Dolo 650 sos",
    note: "Illustrative: misspelling + duplicate metformin + eGFR < 30",
  },
];

export function AnatomicalIntelligenceScene({
  scrollProgress,
  intensity,
  onIntensityChange,
  paused,
  onTogglePause,
}: {
  scrollProgress: number;
  intensity: number;
  onIntensityChange: (v: number) => void;
  paused: boolean;
  onTogglePause: () => void;
}) {
  const mountRef = useRef<HTMLDivElement>(null);
  const [visualMode, setVisualMode] = useState<VisualMode>("helix");
  const [motionStyle, setMotionStyle] = useState<MotionStyle>("cinematic");
  const [selectedSource, setSelectedSource] = useState<string | null>("physician");
  const [consolidated, setConsolidated] = useState(false);
  const [controlsOpen, setControlsOpen] = useState(false);

  const stateRef = useRef({
    scrollProgress,
    intensity,
    paused,
    visualMode,
    motionStyle,
    consolidated,
    dragRotY: 0,
    dragRotX: 0,
    isDragging: false,
    lastX: 0,
    lastY: 0,
  });
  useEffect(() => {
    stateRef.current.scrollProgress = scrollProgress;
    stateRef.current.intensity = intensity;
    stateRef.current.paused = paused;
    stateRef.current.visualMode = visualMode;
    stateRef.current.motionStyle = motionStyle;
    stateRef.current.consolidated = consolidated;
  }, [scrollProgress, intensity, paused, visualMode, motionStyle, consolidated]);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = container.clientWidth || 540;
    const height = container.clientHeight || 390;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "high-performance" });
    } catch {
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(38, width / height, 0.1, 100);
    camera.position.set(0, 0.1, 6.4);

    // Studio-grade 3-point clinical lighting
    scene.add(new THREE.AmbientLight(0xe8f4f5, 0.55));
    const keyLight = new THREE.DirectionalLight(0x69d9f0, 2.2);
    keyLight.position.set(4, 5, 5);
    scene.add(keyLight);
    const rimLight = new THREE.PointLight(0x22c7c0, 3.6, 20);
    rimLight.position.set(-3.5, 2, 3.5);
    scene.add(rimLight);
    const violetFill = new THREE.PointLight(0xa99bff, 2.4, 18);
    violetFill.position.set(3.2, -2.5, 2.8);
    scene.add(violetFill);

    const root = new THREE.Group();
    scene.add(root);

    // 1. Realistic Curved Glass Double-Helix Pharmacology Core
    const helixGroup = new THREE.Group();
    const ptsA: THREE.Vector3[] = [];
    const ptsB: THREE.Vector3[] = [];
    const steps = 48;
    for (let i = 0; i <= steps; i += 1) {
      const u = i / steps;
      const y = (u - 0.5) * 3.1;
      const angle = u * Math.PI * 3.0;
      const r = 0.78;
      ptsA.push(new THREE.Vector3(Math.cos(angle) * r, y, Math.sin(angle) * r));
      ptsB.push(new THREE.Vector3(Math.cos(angle + Math.PI) * r, y, Math.sin(angle + Math.PI) * r));
    }

    const strandMatA = new THREE.MeshPhysicalMaterial({
      color: 0x69d9f0,
      emissive: 0x123c46,
      emissiveIntensity: 0.6,
      roughness: 0.12,
      metalness: 0.25,
      clearcoat: 1.0,
      clearcoatRoughness: 0.1,
    });
    const strandMatB = new THREE.MeshPhysicalMaterial({
      color: 0x22c7c0,
      emissive: 0x0d2632,
      emissiveIntensity: 0.55,
      roughness: 0.14,
      metalness: 0.25,
      clearcoat: 1.0,
    });

    const strandA = new THREE.Mesh(
      new THREE.TubeGeometry(new THREE.CatmullRomCurve3(ptsA), 72, 0.045, 12, false),
      strandMatA
    );
    const strandB = new THREE.Mesh(
      new THREE.TubeGeometry(new THREE.CatmullRomCurve3(ptsB), 72, 0.045, 12, false),
      strandMatB
    );
    helixGroup.add(strandA, strandB);

    // Molecular rungs & glowing pharmacophore nodes along the helix
    const nodeMatCyan = new THREE.MeshStandardMaterial({
      color: 0x69d9f0,
      emissive: 0x22c7c0,
      emissiveIntensity: 1.2,
      roughness: 0.15,
    });
    const nodeMatViolet = new THREE.MeshStandardMaterial({
      color: 0xa99bff,
      emissive: 0x69d9f0,
      emissiveIntensity: 0.9,
      roughness: 0.15,
    });
    const rungMat = new THREE.MeshBasicMaterial({ color: 0x69d9f0, transparent: true, opacity: 0.32 });

    for (let i = 4; i < steps; i += 5) {
      const a = ptsA[i]!;
      const b = ptsB[i]!;
      const n1 = new THREE.Mesh(new THREE.SphereGeometry(0.085, 16, 16), i % 2 === 0 ? nodeMatCyan : nodeMatViolet);
      n1.position.copy(a);
      const n2 = new THREE.Mesh(new THREE.SphereGeometry(0.085, 16, 16), i % 2 === 0 ? nodeMatViolet : nodeMatCyan);
      n2.position.copy(b);
      const rung = new THREE.Mesh(
        new THREE.TubeGeometry(new THREE.LineCurve3(a, b), 4, 0.014, 6, false),
        rungMat
      );
      helixGroup.add(n1, n2, rung);
    }
    root.add(helixGroup);

    // 2. Two-tone realistic orbiting pharmaceutical capsules
    const capsules: { group: THREE.Group; angle: number; radius: number; yOff: number }[] = [];
    const capBodyMat = new THREE.MeshPhysicalMaterial({
      color: 0xe8f4f5,
      roughness: 0.15,
      metalness: 0.1,
      clearcoat: 1.0,
    });
    const capTipMatA = new THREE.MeshPhysicalMaterial({
      color: 0x22c7c0,
      emissive: 0x123c46,
      emissiveIntensity: 0.4,
      roughness: 0.15,
      clearcoat: 1.0,
    });
    const capTipMatB = new THREE.MeshPhysicalMaterial({
      color: 0xa99bff,
      emissive: 0x123c46,
      emissiveIntensity: 0.35,
      roughness: 0.15,
      clearcoat: 1.0,
    });

    for (let i = 0; i < 5; i += 1) {
      const cg = new THREE.Group();
      const half1 = new THREE.Mesh(new THREE.CapsuleGeometry(0.075, 0.1, 8, 14), capBodyMat);
      half1.position.y = -0.055;
      const half2 = new THREE.Mesh(
        new THREE.CapsuleGeometry(0.078, 0.1, 8, 14),
        i % 2 === 0 ? capTipMatA : capTipMatB
      );
      half2.position.y = 0.055;
      cg.add(half1, half2);
      root.add(cg);
      capsules.push({
        group: cg,
        angle: (i / 5) * Math.PI * 2,
        radius: 1.68 + (i % 2) * 0.28,
        yOff: ((i % 3) - 1) * 0.55,
      });
    }

    // 3. Precision optical ring + 3 curved prescription streams with travelling light pulses
    const outerRing = new THREE.Mesh(
      new THREE.TorusGeometry(2.05, 0.014, 14, 110),
      new THREE.MeshBasicMaterial({ color: 0x22c7c0, transparent: true, opacity: 0.34 })
    );
    outerRing.rotation.x = Math.PI * 0.4;
    root.add(outerRing);

    const sourceOffsets = [
      new THREE.Vector3(-2.4, 1.1, 0.35),
      new THREE.Vector3(2.4, 0.7, -0.3),
      new THREE.Vector3(-0.1, -1.7, 0.8),
    ];
    const sourceMeshes: THREE.Mesh[] = [];
    const sourceCurves: THREE.QuadraticBezierCurve3[] = [];
    const sourceLines: THREE.Line[] = [];
    const pulses: THREE.Mesh[] = [];

    sourceOffsets.forEach((pos, idx) => {
      const node = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.16, 1),
        idx === 1 ? nodeMatViolet : nodeMatCyan
      );
      node.position.copy(pos);
      root.add(node);
      sourceMeshes.push(node);

      const mid = pos.clone().multiplyScalar(0.5).add(new THREE.Vector3(0, 0.35, 0.25));
      const curve = new THREE.QuadraticBezierCurve3(pos.clone(), mid, new THREE.Vector3(0, 0, 0));
      sourceCurves.push(curve);

      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(curve.getPoints(24)),
        new THREE.LineBasicMaterial({ color: idx === 1 ? 0xa99bff : 0x69d9f0, transparent: true, opacity: 0.42 })
      );
      root.add(line);
      sourceLines.push(line);

      const pulse = new THREE.Mesh(
        new THREE.SphereGeometry(0.055, 10, 10),
        new THREE.MeshBasicMaterial({ color: 0xe8f4f5 })
      );
      root.add(pulse);
      pulses.push(pulse);
    });

    // 4. Soft volumetric micro-particles around the helix
    const pCount = 160;
    const pPos = new Float32Array(pCount * 3);
    for (let i = 0; i < pCount; i += 1) {
      const r = 1.2 + Math.random() * 2.2;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      pPos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      pPos[i * 3 + 1] = (Math.random() - 0.5) * 3.2;
      pPos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
    const pMat = new THREE.PointsMaterial({ color: 0x69d9f0, size: 0.032, transparent: true, opacity: 0.45 });
    const cloud = new THREE.Points(pGeo, pMat);
    root.add(cloud);

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 540;
      const h = container.clientHeight || 390;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const startMs = performance.now();
    let consolMix = 0;

    const animate = () => {
      if (document.hidden) {
        rafId = requestAnimationFrame(animate);
        return;
      }
      const s = stateRef.current;
      const speedMult = s.motionStyle === "minimal" ? 0.35 : s.motionStyle === "interactive" ? 1.25 : 0.85;
      const t = reducedMotion || s.paused ? 0 : (performance.now() - startMs) * 0.001 * speedMult;

      consolMix += ((s.consolidated ? 1 : 0) - consolMix) * 0.07;

      helixGroup.visible = s.visualMode !== "prescriptions";
      pMat.opacity = 0.45 * Math.max(0.35, s.intensity);
      camera.position.z = 6.4 - Math.min(1.0, s.scrollProgress * 2.0);

      root.rotation.y = t * 0.18 + s.dragRotY;
      root.rotation.x = s.dragRotX;
      helixGroup.rotation.y = t * 0.24;
      outerRing.rotation.z = t * 0.22;
      cloud.rotation.y = -t * 0.05;

      const converge = Math.max(consolMix, Math.min(1, s.scrollProgress * 2.0));
      sourceMeshes.forEach((node, idx) => {
        const base = sourceOffsets[idx]!;
        const scale = 1 - converge * 0.45;
        node.position.set(
          base.x * scale,
          base.y * scale + Math.sin(t + idx) * 0.06,
          base.z * scale
        );
        node.rotation.y = t * 0.5;
        const mid = node.position.clone().multiplyScalar(0.5).add(new THREE.Vector3(0, 0.3, 0.2));
        const curve = sourceCurves[idx]!;
        curve.v0.copy(node.position);
        curve.v1.copy(mid);
        sourceLines[idx]!.geometry.setFromPoints(curve.getPoints(24));

        const flow = (t * 0.55 + idx * 0.33) % 1;
        pulses[idx]!.position.copy(curve.getPoint(flow));
      });

      capsules.forEach((c, idx) => {
        const a = c.angle + t * 0.25;
        c.group.position.set(Math.cos(a) * c.radius, c.yOff + Math.sin(t + idx) * 0.12, Math.sin(a) * c.radius);
        c.group.rotation.z = a * 0.8;
        c.group.rotation.x = t * 0.45;
      });

      renderer.render(scene, camera);
      rafId = requestAnimationFrame(animate);
    };

    animate();
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
    };
  }, []);

  const activeSource = SOURCE_PREVIEWS.find((p) => p.id === selectedSource) ?? SOURCE_PREVIEWS[0]!;

  return (
    <div className="relative flex flex-col gap-3">
      <div
        className="relative h-[330px] w-full cursor-grab active:cursor-grabbing sm:h-[385px]"
        onPointerDown={(e) => {
          stateRef.current.isDragging = true;
          stateRef.current.lastX = e.clientX;
          stateRef.current.lastY = e.clientY;
        }}
        onPointerMove={(e) => {
          if (!stateRef.current.isDragging) return;
          const dx = e.clientX - stateRef.current.lastX;
          const dy = e.clientY - stateRef.current.lastY;
          stateRef.current.dragRotY += dx * 0.008;
          stateRef.current.dragRotX = Math.max(-0.45, Math.min(0.45, stateRef.current.dragRotX + dy * 0.006));
          stateRef.current.lastX = e.clientX;
          stateRef.current.lastY = e.clientY;
        }}
        onPointerUp={() => {
          stateRef.current.isDragging = false;
        }}
        onPointerLeave={() => {
          stateRef.current.isDragging = false;
        }}
      >
        <div
          ref={mountRef}
          className="h-full w-full"
          aria-label="Interactive 3D pharmaceutical double-helix and prescription convergence core; drag to rotate"
        />
        <div className="pointer-events-none absolute left-2 top-2 rounded-full border border-[#123C46] bg-[#06131C]/80 px-2.5 py-1 text-[10px] text-[#8BA9B8]">
          3D Pharmacology Core · Drag to rotate
        </div>
        <button
          type="button"
          onClick={() => setControlsOpen((v) => !v)}
          className="absolute right-2 top-2 inline-flex items-center gap-1.5 rounded-full border border-[#123C46] bg-[#06131C]/85 px-2.5 py-1 text-[10px] font-medium text-[#69D9F0] hover:border-[#22C7C0]"
        >
          <SlidersHorizontal className="h-3 w-3" />
          Explore visualization
        </button>
      </div>

      {controlsOpen && (
        <div className="glass-frosted space-y-2.5 rounded-2xl p-3 text-[11px]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1">
              {(["helix", "molecules", "prescriptions"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setVisualMode(m)}
                  className={`rounded-md px-2 py-1 capitalize ${
                    visualMode === m ? "bg-[#22C7C0] font-semibold text-[#06131C]" : "bg-[#06131C] text-[#8BA9B8]"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={onTogglePause}
              className="inline-flex items-center gap-1 rounded-md border border-[#123C46] bg-[#06131C] px-2 py-1 text-[#E8F4F5]"
            >
              {paused ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
              {paused ? "Resume" : "Pause"}
            </button>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex gap-1">
              {(["cinematic", "interactive", "minimal"] as const).map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setMotionStyle(st)}
                  className={`rounded-md px-2 py-0.5 capitalize ${
                    motionStyle === st ? "border border-[#69D9F0] text-[#69D9F0]" : "text-[#8BA9B8]"
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
            <label className="flex items-center gap-2 text-[#8BA9B8]">
              <span>Intensity {Math.round(intensity * 100)}%</span>
              <input
                type="range"
                min={30}
                max={100}
                value={Math.round(intensity * 100)}
                onChange={(e) => onIntensityChange(Number(e.target.value) / 100)}
                className="w-20 accent-[#22C7C0]"
              />
            </label>
          </div>
        </div>
      )}

      <div className="glass-frosted space-y-2.5 rounded-2xl p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {SOURCE_PREVIEWS.map((src) => (
              <button
                key={src.id}
                type="button"
                onClick={() => setSelectedSource(src.id)}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  selectedSource === src.id
                    ? "bg-[#22C7C0] text-[#06131C]"
                    : "border border-[#123C46] bg-[#06131C] text-[#8BA9B8] hover:text-[#E8F4F5]"
                }`}
              >
                {src.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => setConsolidated((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-semibold transition-colors ${
              consolidated
                ? "border border-[#A99BFF]/60 bg-[#A99BFF]/20 text-[#E8F4F5]"
                : "border border-[#69D9F0]/40 bg-[#06131C] text-[#69D9F0]"
            }`}
          >
            <Sparkles className="h-3 w-3" />
            {consolidated ? "Consolidated ✓" : "Consolidate"}
          </button>
        </div>

        <div className="rounded-xl border border-[#123C46] bg-[#06131C]/90 px-3 py-2 text-xs">
          <div className="flex items-center justify-between text-[11px] text-[#69D9F0]">
            <span>{activeSource.region}</span>
            <span className="font-mono">{activeSource.entry}</span>
          </div>
          <div className="mt-1 text-[11px] text-[#8BA9B8]">{activeSource.note}</div>
        </div>
      </div>
    </div>
  );
}
