"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

export function HeroScene({ scrollProgress }: { scrollProgress: number }) {
  const mountRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef(scrollProgress);
  scrollRef.current = scrollProgress;

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = container.clientWidth || 520;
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
    camera.position.set(0, 0.2, 6.2);

    const ambient = new THREE.AmbientLight(0xdcebf0, 0.7);
    scene.add(ambient);
    const tealLight = new THREE.PointLight(0x17b8b0, 3.2, 18);
    tealLight.position.set(3, 2.5, 4);
    scene.add(tealLight);
    const cyanLight = new THREE.PointLight(0x56d9e9, 2.4, 18);
    cyanLight.position.set(-3.5, -2, 3);
    scene.add(cyanLight);

    const root = new THREE.Group();
    scene.add(root);

    // Central translucent consolidated medication sphere
    const glassGeo = new THREE.IcosahedronGeometry(1.32, 3);
    const glassMat = new THREE.MeshPhysicalMaterial({
      color: 0x123542,
      emissive: 0x0c202a,
      emissiveIntensity: 0.45,
      transparent: true,
      opacity: 0.48,
      roughness: 0.15,
      metalness: 0.1,
      wireframe: false,
    });
    const outerSphere = new THREE.Mesh(glassGeo, glassMat);
    root.add(outerSphere);

    // Subtle wireframe lattice around sphere
    const wireMat = new THREE.MeshBasicMaterial({
      color: 0x56d9e9,
      wireframe: true,
      transparent: true,
      opacity: 0.14,
    });
    const wireSphere = new THREE.Mesh(new THREE.IcosahedronGeometry(1.36, 2), wireMat);
    root.add(wireSphere);

    // Illuminated patient-context core
    const coreMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.46, 32, 32),
      new THREE.MeshStandardMaterial({
        color: 0x56d9e9,
        emissive: 0x17b8b0,
        emissiveIntensity: 1.4,
        roughness: 0.2,
      })
    );
    root.add(coreMesh);

    // Three prescription-source nodes (Physician, Specialist, OPD) converging on scroll
    const sourceOffsets = [
      new THREE.Vector3(-2.35, 1.35, 0.35),
      new THREE.Vector3(2.4, 0.95, -0.25),
      new THREE.Vector3(-0.3, -2.1, 0.8),
    ];
    const sourceMeshes: THREE.Mesh[] = [];
    const streamLines: THREE.Line[] = [];

    sourceOffsets.forEach((pos, idx) => {
      const node = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.22, 1),
        new THREE.MeshStandardMaterial({
          color: idx === 2 ? 0x17b8b0 : 0x56d9e9,
          emissive: 0x17b8b0,
          emissiveIntensity: 0.9,
          roughness: 0.25,
        })
      );
      node.position.copy(pos);
      root.add(node);
      sourceMeshes.push(node);

      const lineGeo = new THREE.BufferGeometry().setFromPoints([pos.clone(), new THREE.Vector3(0, 0, 0)]);
      const lineMat = new THREE.LineBasicMaterial({
        color: 0x56d9e9,
        transparent: true,
        opacity: 0.45,
      });
      const line = new THREE.Line(lineGeo, lineMat);
      root.add(line);
      streamLines.push(line);
    });

    // Floating medication capsules around the consolidated profile
    const capsules: { mesh: THREE.Mesh; angle: number; radius: number; yOffset: number; speed: number }[] = [];
    const capsuleGeo = new THREE.CapsuleGeometry(0.08, 0.22, 6, 12);
    for (let i = 0; i < 6; i += 1) {
      const mat = new THREE.MeshStandardMaterial({
        color: i % 2 === 0 ? 0x56d9e9 : 0x17b8b0,
        emissive: 0x123542,
        emissiveIntensity: 0.6,
        roughness: 0.25,
        metalness: 0.2,
      });
      const mesh = new THREE.Mesh(capsuleGeo, mat);
      root.add(mesh);
      capsules.push({
        mesh,
        angle: (i / 6) * Math.PI * 2,
        radius: 1.85 + (i % 2) * 0.25,
        yOffset: (i % 3 - 1) * 0.45,
        speed: 0.22 + (i % 3) * 0.06,
      });
    }

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 520;
      const h = container.clientHeight || 460;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const clock = new THREE.Clock();

    const animate = () => {
      if (document.hidden) {
        rafId = requestAnimationFrame(animate);
        return;
      }

      const t = reducedMotion ? 0 : clock.getElapsedTime();
      const converge = Math.min(1, Math.max(0, scrollRef.current * 2.4));

      root.rotation.y = t * 0.16;
      wireSphere.rotation.x = t * 0.08;
      coreMesh.scale.setScalar(1 + Math.sin(t * 1.8) * 0.06);

      sourceMeshes.forEach((node, idx) => {
        const base = sourceOffsets[idx]!;
        const targetScale = 1 - converge * 0.36;
        node.position.set(
          base.x * targetScale,
          base.y * targetScale + Math.sin(t * 1.2 + idx) * 0.08,
          base.z * targetScale
        );
        node.rotation.y = t * 0.6;
        const line = streamLines[idx]!;
        line.geometry.setFromPoints([node.position.clone(), new THREE.Vector3(0, 0, 0)]);
      });

      capsules.forEach((c) => {
        const a = c.angle + t * c.speed;
        c.mesh.position.set(
          Math.cos(a) * c.radius,
          c.yOffset + Math.sin(t * 1.1 + c.angle) * 0.14,
          Math.sin(a) * c.radius
        );
        c.mesh.rotation.z = a * 0.8;
        c.mesh.rotation.x = t * 0.4;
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
    <div className="relative h-[380px] w-full sm:h-[450px]">
      <div ref={mountRef} className="h-full w-full" aria-label="3D visualization of three prescription sources converging into one consolidated patient medication profile" />
      {/* Floating glass HUD badges around the 3D centerpiece */}
      <div className="pointer-events-none absolute left-3 top-6 rounded-xl border border-[#123542] bg-[#0C202A]/85 px-3 py-2 text-[11px] backdrop-blur-md">
        <span className="text-[#56D9E9]">Source 01 ·</span> <span className="text-[#DCEBF0]">Physician Rx</span>
      </div>
      <div className="pointer-events-none absolute right-3 top-14 rounded-xl border border-[#123542] bg-[#0C202A]/85 px-3 py-2 text-[11px] backdrop-blur-md">
        <span className="text-[#56D9E9]">Source 02 ·</span> <span className="text-[#DCEBF0]">Specialist Rx</span>
      </div>
      <div className="pointer-events-none absolute bottom-6 left-1/2 -translate-x-1/2 rounded-xl border border-[#17B8B0]/40 bg-[#0C202A]/90 px-3.5 py-2 text-[11px] backdrop-blur-md">
        <span className="text-[#17B8B0]">Source 03 ·</span> <span className="text-[#DCEBF0]">OPD / Clinic Slip → Consolidated Core</span>
      </div>
    </div>
  );
}
