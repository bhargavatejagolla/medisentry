"use client";

import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { Pause, Play, SlidersHorizontal, Sparkles } from "lucide-react";

type VisualMode = "anatomy" | "molecules" | "prescriptions";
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
  const [visualMode, setVisualMode] = useState<VisualMode>("anatomy");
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
  stateRef.current.scrollProgress = scrollProgress;
  stateRef.current.intensity = intensity;
  stateRef.current.paused = paused;
  stateRef.current.visualMode = visualMode;
  stateRef.current.motionStyle = motionStyle;
  stateRef.current.consolidated = consolidated;

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = container.clientWidth || 540;
    const height = container.clientHeight || 400;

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
    const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
    camera.position.set(0, 0.25, 6.2);

    scene.add(new THREE.AmbientLight(0xe8f4f5, 0.72));
    const aquaLight = new THREE.PointLight(0x22c7c0, 3.2, 20);
    aquaLight.position.set(3.2, 2.8, 4.2);
    scene.add(aquaLight);
    const violetLight = new THREE.PointLight(0xa99bff, 2.0, 18);
    violetLight.position.set(-3.2, -1.8, 3.4);
    scene.add(violetLight);

    const root = new THREE.Group();
    scene.add(root);

    // 1. Symbolic Translucent Human Anatomical Silhouette (non-diagnostic visualization)
    const bodyGroup = new THREE.Group();
    const bodyMat = new THREE.MeshPhysicalMaterial({
      color: 0x123c46,
      emissive: 0x0d2632,
      emissiveIntensity: 0.45,
      transparent: true,
      opacity: 0.48,
      roughness: 0.18,
      metalness: 0.1,
    });
    const wireBodyMat = new THREE.MeshBasicMaterial({
      color: 0x69d9f0,
      wireframe: true,
      transparent: true,
      opacity: 0.16,
    });

    const addPart = (geo: THREE.BufferGeometry, y: number, x = 0, z = 0) => {
      const solid = new THREE.Mesh(geo, bodyMat);
      solid.position.set(x, y, z);
      const wire = new THREE.Mesh(geo, wireBodyMat);
      wire.position.set(x, y, z);
      wire.scale.setScalar(1.015);
      bodyGroup.add(solid, wire);
    };

    // Head, neck, upper torso, pelvis silhouette
    addPart(new THREE.SphereGeometry(0.32, 20, 20), 1.38);
    addPart(new THREE.CylinderGeometry(0.12, 0.14, 0.24, 16), 0.98);
    addPart(new THREE.CylinderGeometry(0.56, 0.38, 1.05, 20), 0.34);
    addPart(new THREE.CylinderGeometry(0.38, 0.42, 0.5, 20), -0.45);
    addPart(new THREE.CapsuleGeometry(0.14, 0.72, 6, 12), -1.12, -0.21);
    addPart(new THREE.CapsuleGeometry(0.14, 0.72, 6, 12), -1.12, 0.21);
    root.add(bodyGroup);

    // Regional illuminated nodes (cardiac, hepatic, renal)
    const regionNodes = [
      { pos: new THREE.Vector3(0.14, 0.56, 0.32), color: 0x69d9f0 }, // Cardiac
      { pos: new THREE.Vector3(-0.18, 0.18, 0.3), color: 0x22c7c0 }, // Hepatic/metabolic
      { pos: new THREE.Vector3(0.18, -0.02, -0.24), color: 0xa99bff }, // Renal
    ];
    regionNodes.forEach((rn) => {
      const node = new THREE.Mesh(
        new THREE.SphereGeometry(0.085, 16, 16),
        new THREE.MeshStandardMaterial({ color: rn.color, emissive: rn.color, emissiveIntensity: 1.5 })
      );
      node.position.copy(rn.pos);
      bodyGroup.add(node);
    });

    // 2. Vertical scanning ring + outer optical glass ring
    const scanRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.86, 0.014, 12, 64),
      new THREE.MeshBasicMaterial({ color: 0x69d9f0, transparent: true, opacity: 0.6 })
    );
    scanRing.rotation.x = Math.PI / 2;
    root.add(scanRing);

    const outerGlassRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.92, 0.022, 16, 96),
      new THREE.MeshBasicMaterial({ color: 0x22c7c0, transparent: true, opacity: 0.34 })
    );
    outerGlassRing.rotation.x = Math.PI * 0.38;
    root.add(outerGlassRing);

    // 3. Three prescription-source nodes + data beams
    const sourceOffsets = [
      new THREE.Vector3(-2.35, 1.15, 0.35),
      new THREE.Vector3(2.35, 0.75, -0.25),
      new THREE.Vector3(-0.15, -1.75, 0.8),
    ];
    const sourceMeshes: THREE.Mesh[] = [];
    const sourceLines: THREE.Line[] = [];
    sourceOffsets.forEach((pos, idx) => {
      const mesh = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.19, 1),
        new THREE.MeshStandardMaterial({
          color: idx === 1 ? 0xa99bff : 0x69d9f0,
          emissive: 0x22c7c0,
          emissiveIntensity: 0.9,
        })
      );
      mesh.position.copy(pos);
      root.add(mesh);
      sourceMeshes.push(mesh);

      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints([pos.clone(), new THREE.Vector3(0, 0.2, 0)]),
        new THREE.LineBasicMaterial({ color: idx === 1 ? 0xa99bff : 0x69d9f0, transparent: true, opacity: 0.45 })
      );
      root.add(line);
      sourceLines.push(line);
    });

    // 4. Floating 3D capsules
    const capsules: { mesh: THREE.Mesh; angle: number; radius: number; yOff: number }[] = [];
    const capGeo = new THREE.CapsuleGeometry(0.068, 0.18, 6, 12);
    for (let i = 0; i < 6; i += 1) {
      const mesh = new THREE.Mesh(
        capGeo,
        new THREE.MeshStandardMaterial({
          color: i % 3 === 0 ? 0xa99bff : i % 2 === 0 ? 0x69d9f0 : 0x22c7c0,
          emissive: 0x0d2632,
          emissiveIntensity: 0.6,
          roughness: 0.25,
        })
      );
      root.add(mesh);
      capsules.push({ mesh, angle: (i / 6) * Math.PI * 2, radius: 1.55 + (i % 2) * 0.25, yOff: ((i % 3) - 1) * 0.5 });
    }

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 540;
      const h = container.clientHeight || 400;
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

      // Mode visibility tuning
      bodyGroup.visible = s.visualMode !== "molecules";
      bodyMat.opacity = s.visualMode === "prescriptions" ? 0.24 : 0.48;
      wireBodyMat.opacity = (s.visualMode === "prescriptions" ? 0.08 : 0.17) * Math.max(0.4, s.intensity);

      camera.position.z = 6.2 - Math.min(1.1, s.scrollProgress * 2.2);
      root.rotation.y = t * 0.16 + s.dragRotY;
      root.rotation.x = s.dragRotX;

      scanRing.position.y = Math.sin(t * 0.9) * 1.1;
      outerGlassRing.rotation.z = t * 0.24;

      const converge = Math.max(consolMix, Math.min(1, s.scrollProgress * 2.1));
      sourceMeshes.forEach((mesh, idx) => {
        const base = sourceOffsets[idx]!;
        const scale = 1 - converge * 0.48;
        mesh.position.set(
          base.x * scale,
          base.y * scale + Math.sin(t + idx) * 0.07,
          base.z * scale
        );
        mesh.rotation.y = t * 0.5;
        sourceLines[idx]!.geometry.setFromPoints([mesh.position.clone(), new THREE.Vector3(0, 0.2, 0)]);
      });

      capsules.forEach((c, idx) => {
        const a = c.angle + t * 0.24;
        const r = s.visualMode === "molecules" ? c.radius * 0.78 : c.radius;
        c.mesh.position.set(Math.cos(a) * r, c.yOff + Math.sin(t + idx) * 0.12, Math.sin(a) * r);
        c.mesh.rotation.z = a;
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
      {/* Drag-to-rotate 3D Viewport */}
      <div
        className="relative h-[330px] w-full cursor-grab active:cursor-grabbing sm:h-[380px]"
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
          aria-label="Interactive 3D anatomical medication intelligence visualization; drag to rotate"
        />
        <div className="pointer-events-none absolute left-2 top-2 rounded-full border border-[#123C46] bg-[#06131C]/80 px-2.5 py-1 text-[10px] text-[#8BA9B8]">
          Symbolic visualization · Drag to rotate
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

      {/* Optional Interactive Scene Controls */}
      {controlsOpen && (
        <div className="glass-frosted space-y-2.5 rounded-2xl p-3 text-[11px]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-1">
              {(["anatomy", "molecules", "prescriptions"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setVisualMode(m)}
                  className={`rounded-md px-2 py-1 capitalize ${
                    visualMode === m ? "bg-[#22C7C0] text-[#06131C] font-semibold" : "bg-[#06131C] text-[#8BA9B8]"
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

      {/* Interactive Source Selector + Consolidate Trigger */}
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
