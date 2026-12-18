"use client";

import { useEffect, useRef, useState } from "react";
import * as THREE from "three";

const CORE_NODES = [
  {
    id: "core",
    label: "MediSentry Intelligence Core",
    detail: "Consolidates fragmented prescriptions, resolves brand/combo generics, and prepares deterministic safety checks.",
  },
  {
    id: "physician",
    label: "Source 01 · Physician Rx",
    detail: "Chronic primary care slips (e.g. Glycomet-GP 1 -> glimepiride + metformin) unified with full prescriber date.",
  },
  {
    id: "specialist",
    label: "Source 02 · Specialist Rx",
    detail: "Cardiology / Orthopaedics prescriptions cross-checked for NSAID-anticoagulant interactions and duplicate therapies.",
  },
  {
    id: "opd",
    label: "Source 03 · OPD / Clinic Slip",
    detail: "Handwritten or photographed slips extracted via CPU OCR and held for pharmacist verification when uncertain.",
  },
];

export function HeroScene({ scrollProgress }: { scrollProgress: number }) {
  const mountRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef(scrollProgress);
  useEffect(() => {
    scrollRef.current = scrollProgress;
  }, [scrollProgress]);
  const [selectedNode, setSelectedNode] = useState(CORE_NODES[0]!);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = container.clientWidth || 540;
    const height = container.clientHeight || 460;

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
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(0, 0.15, 6.5);

    scene.add(new THREE.AmbientLight(0xe8f4f5, 0.75));
    const aquaLight = new THREE.PointLight(0x22c7c0, 3.4, 20);
    aquaLight.position.set(3.4, 2.6, 4.2);
    scene.add(aquaLight);
    const violetLight = new THREE.PointLight(0xa99bff, 1.8, 16);
    violetLight.position.set(-3.5, -2.2, 3.2);
    scene.add(violetLight);

    const root = new THREE.Group();
    scene.add(root);

    // Translucent molecular sphere
    const outerSphere = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1.38, 3),
      new THREE.MeshPhysicalMaterial({
        color: 0x123c46,
        emissive: 0x0d2632,
        emissiveIntensity: 0.45,
        transparent: true,
        opacity: 0.42,
        roughness: 0.14,
        metalness: 0.12,
      })
    );
    root.add(outerSphere);

    const wireSphere = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1.42, 2),
      new THREE.MeshBasicMaterial({ color: 0x69d9f0, wireframe: true, transparent: true, opacity: 0.16 })
    );
    root.add(wireSphere);

    // Scanning ring around the intelligence core
    const scanRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.78, 0.018, 12, 96),
      new THREE.MeshBasicMaterial({ color: 0x22c7c0, transparent: true, opacity: 0.55 })
    );
    scanRing.rotation.x = Math.PI * 0.38;
    root.add(scanRing);

    const violetRing = new THREE.Mesh(
      new THREE.TorusGeometry(2.05, 0.012, 12, 96),
      new THREE.MeshBasicMaterial({ color: 0xa99bff, transparent: true, opacity: 0.3 })
    );
    violetRing.rotation.y = Math.PI * 0.3;
    root.add(violetRing);

    // Glowing patient identity core
    const coreMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.45, 32, 32),
      new THREE.MeshStandardMaterial({
        color: 0x69d9f0,
        emissive: 0x22c7c0,
        emissiveIntensity: 1.5,
        roughness: 0.2,
      })
    );
    root.add(coreMesh);

    // Three prescription source nodes + data stream lines + traveling pulses
    const sourceOffsets = [
      new THREE.Vector3(-2.45, 1.4, 0.35),
      new THREE.Vector3(2.45, 0.95, -0.3),
      new THREE.Vector3(-0.2, -2.15, 0.85),
    ];
    const sourceMeshes: THREE.Mesh[] = [];
    const streamLines: THREE.Line[] = [];
    const pulses: THREE.Mesh[] = [];

    sourceOffsets.forEach((pos, idx) => {
      const node = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.22, 1),
        new THREE.MeshStandardMaterial({
          color: idx === 1 ? 0xa99bff : 0x69d9f0,
          emissive: 0x22c7c0,
          emissiveIntensity: 0.95,
          roughness: 0.22,
        })
      );
      node.position.copy(pos);
      root.add(node);
      sourceMeshes.push(node);

      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints([pos.clone(), new THREE.Vector3(0, 0, 0)]),
        new THREE.LineBasicMaterial({ color: idx === 1 ? 0xa99bff : 0x69d9f0, transparent: true, opacity: 0.48 })
      );
      root.add(line);
      streamLines.push(line);

      const pulse = new THREE.Mesh(
        new THREE.SphereGeometry(0.06, 12, 12),
        new THREE.MeshBasicMaterial({ color: 0xe8f4f5 })
      );
      root.add(pulse);
      pulses.push(pulse);
    });

    // Floating 3D capsules
    const capsules: { mesh: THREE.Mesh; angle: number; radius: number; yOffset: number; speed: number }[] = [];
    const capsuleGeo = new THREE.CapsuleGeometry(0.075, 0.2, 6, 12);
    for (let i = 0; i < 6; i += 1) {
      const mesh = new THREE.Mesh(
        capsuleGeo,
        new THREE.MeshStandardMaterial({
          color: i % 3 === 0 ? 0xa99bff : i % 2 === 0 ? 0x69d9f0 : 0x22c7c0,
          emissive: 0x0d2632,
          emissiveIntensity: 0.65,
          roughness: 0.24,
          metalness: 0.22,
        })
      );
      root.add(mesh);
      capsules.push({
        mesh,
        angle: (i / 6) * Math.PI * 2,
        radius: 1.92 + (i % 2) * 0.24,
        yOffset: ((i % 3) - 1) * 0.44,
        speed: 0.2 + (i % 3) * 0.05,
      });
    }

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 540;
      const h = container.clientHeight || 460;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const startMs = performance.now();

    const animate = () => {
      if (document.hidden) {
        rafId = requestAnimationFrame(animate);
        return;
      }

      const t = reducedMotion ? 0 : (performance.now() - startMs) * 0.001;
      const converge = Math.min(1, Math.max(0, scrollRef.current * 2.5));

      root.rotation.y = t * 0.14;
      wireSphere.rotation.x = t * 0.07;
      scanRing.rotation.z = t * 0.35;
      violetRing.rotation.x = t * 0.22;
      coreMesh.scale.setScalar(1 + Math.sin(t * 1.8) * 0.06);

      sourceMeshes.forEach((node, idx) => {
        const base = sourceOffsets[idx]!;
        const targetScale = 1 - converge * 0.35;
        node.position.set(
          base.x * targetScale,
          base.y * targetScale + Math.sin(t * 1.15 + idx) * 0.08,
          base.z * targetScale
        );
        node.rotation.y = t * 0.55;
        streamLines[idx]!.geometry.setFromPoints([node.position.clone(), new THREE.Vector3(0, 0, 0)]);

        const flow = (t * 0.55 + idx * 0.33) % 1;
        pulses[idx]!.position.lerpVectors(node.position, new THREE.Vector3(0, 0, 0), flow);
      });

      capsules.forEach((c) => {
        const a = c.angle + t * c.speed;
        c.mesh.position.set(
          Math.cos(a) * c.radius,
          c.yOffset + Math.sin(t * 1.05 + c.angle) * 0.14,
          Math.sin(a) * c.radius
        );
        c.mesh.rotation.z = a * 0.75;
        c.mesh.rotation.x = t * 0.35;
      });

      renderer.render(scene, camera);
      if (!reducedMotion) {
        rafId = requestAnimationFrame(animate);
      }
    };

    animate();
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
    };
  }, []);

  return (
    <div className="relative flex flex-col">
      <div className="relative h-[340px] w-full sm:h-[400px]">
        <div
          ref={mountRef}
          className="h-full w-full"
          aria-label="3D MediSentry Intelligence Core showing three prescription sources converging into one patient identity node"
        />
      </div>

      {/* Interactive node selector */}
      <div className="space-y-2.5 rounded-2xl border border-[#123C46] bg-[#06131C]/90 p-3.5 backdrop-blur-md">
        <div className="flex flex-wrap gap-1.5">
          {CORE_NODES.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => setSelectedNode(n)}
              className={`rounded-lg px-2.5 py-1 text-[11px] font-medium transition-colors ${
                selectedNode.id === n.id
                  ? "bg-[#22C7C0] text-[#06131C]"
                  : "border border-[#123C46] bg-[#0D2632] text-[#8BA9B8] hover:text-[#E8F4F5]"
              }`}
            >
              {n.label}
            </button>
          ))}
        </div>
        <p className="text-xs leading-relaxed text-[#E8F4F5]">{selectedNode.detail}</p>
      </div>
    </div>
  );
}
