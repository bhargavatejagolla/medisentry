"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

export function ClinicalIdentityChamber({
  mode,
  focusedField,
  submitting,
}: {
  mode: "login" | "signup";
  focusedField: "none" | "name" | "email" | "password";
  submitting: boolean;
}) {
  const mountRef = useRef<HTMLDivElement>(null);
  const stateRef = useRef({ mode, focusedField, submitting });
  stateRef.current = { mode, focusedField, submitting };

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = container.clientWidth || 480;
    const height = container.clientHeight || 250;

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
    camera.position.set(0, 0, 5.6);

    scene.add(new THREE.AmbientLight(0xe8f4f5, 0.72));
    const aquaLight = new THREE.PointLight(0x22c7c0, 3.0, 18);
    aquaLight.position.set(2.5, 2.2, 4);
    scene.add(aquaLight);
    const violetLight = new THREE.PointLight(0xa99bff, 2.0, 16);
    violetLight.position.set(-2.5, -1.6, 3.2);
    scene.add(violetLight);

    const root = new THREE.Group();
    scene.add(root);

    // 1. Primary Translucent Prescription Document Plane (left-center)
    const docMatA = new THREE.MeshPhysicalMaterial({
      color: 0x123c46,
      emissive: 0x0d2632,
      emissiveIntensity: 0.45,
      transparent: true,
      opacity: 0.62,
      roughness: 0.14,
      side: THREE.DoubleSide,
    });
    const docPlaneA = new THREE.Mesh(new THREE.PlaneGeometry(1.65, 2.15), docMatA);
    docPlaneA.position.set(-1.15, 0, 0.15);
    docPlaneA.rotation.y = 0.24;
    root.add(docPlaneA);

    const docFrameA = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.PlaneGeometry(1.65, 2.15)),
      new THREE.LineBasicMaterial({ color: 0x69d9f0, transparent: true, opacity: 0.55 })
    );
    docPlaneA.add(docFrameA);

    // Document horizontal text-line bars
    for (let i = 0; i < 4; i += 1) {
      const bar = new THREE.Mesh(
        new THREE.PlaneGeometry(1.15 - (i % 2) * 0.28, 0.06),
        new THREE.MeshBasicMaterial({ color: 0x69d9f0, transparent: true, opacity: 0.32, side: THREE.DoubleSide })
      );
      bar.position.set(-0.08, 0.55 - i * 0.34, 0.02);
      docPlaneA.add(bar);
    }

    // Scanning light bar moving vertically across document
    const scanBar = new THREE.Mesh(
      new THREE.PlaneGeometry(1.56, 0.045),
      new THREE.MeshBasicMaterial({ color: 0x22c7c0, transparent: true, opacity: 0.85, side: THREE.DoubleSide })
    );
    scanBar.position.z = 0.03;
    docPlaneA.add(scanBar);

    // 2. Secondary Document Layer (emerges in Registration mode)
    const docMatB = new THREE.MeshPhysicalMaterial({
      color: 0x1a2847,
      emissive: 0x123c46,
      emissiveIntensity: 0.35,
      transparent: true,
      opacity: 0.0,
      roughness: 0.16,
      side: THREE.DoubleSide,
    });
    const docPlaneB = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 1.95), docMatB);
    docPlaneB.position.set(-1.55, -0.15, -0.35);
    docPlaneB.rotation.y = 0.28;
    root.add(docPlaneB);

    // 3. Biometric-inspired Clinical Identity Core (right-center)
    const coreGroup = new THREE.Group();
    coreGroup.position.set(1.25, 0, 0.1);
    root.add(coreGroup);

    const coreMat = new THREE.MeshStandardMaterial({
      color: 0x69d9f0,
      emissive: 0x22c7c0,
      emissiveIntensity: 0.95,
      roughness: 0.2,
    });
    const coreDisc = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, 0.06, 32), coreMat);
    coreDisc.rotation.x = Math.PI / 2;
    coreGroup.add(coreDisc);

    // Biometric circular scan arcs
    const arcMatA = new THREE.MeshBasicMaterial({ color: 0x22c7c0, transparent: true, opacity: 0.55 });
    const arcA = new THREE.Mesh(new THREE.TorusGeometry(0.62, 0.015, 8, 48, Math.PI * 1.35), arcMatA);
    coreGroup.add(arcA);

    const arcMatB = new THREE.MeshBasicMaterial({ color: 0xa99bff, transparent: true, opacity: 0.42 });
    const arcB = new THREE.Mesh(new THREE.TorusGeometry(0.86, 0.012, 8, 48, Math.PI * 1.15), arcMatB);
    coreGroup.add(arcB);

    // 4. Data Pathways & Travelling Light Pulses from Document -> Identity Core
    const pathwayCurves: THREE.QuadraticBezierCurve3[] = [];
    const pulses: THREE.Mesh[] = [];
    const yAnchors = [0.55, 0.0, -0.55];
    yAnchors.forEach((yVal, idx) => {
      const start = new THREE.Vector3(-0.35, yVal, 0.15);
      const mid = new THREE.Vector3(0.45, yVal * 0.45 + (idx === 1 ? 0.25 : 0), 0.35);
      const end = new THREE.Vector3(1.15, 0, 0.1);
      const curve = new THREE.QuadraticBezierCurve3(start, mid, end);
      pathwayCurves.push(curve);

      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(curve.getPoints(28)),
        new THREE.LineBasicMaterial({ color: idx === 2 ? 0xa99bff : 0x69d9f0, transparent: true, opacity: 0.48 })
      );
      root.add(line);

      const pulse = new THREE.Mesh(
        new THREE.SphereGeometry(0.05, 10, 10),
        new THREE.MeshBasicMaterial({ color: 0xe8f4f5 })
      );
      root.add(pulse);
      pulses.push(pulse);

      // Medication identity node at pathway origin
      const medNode = new THREE.Mesh(
        new THREE.SphereGeometry(0.07, 14, 14),
        new THREE.MeshStandardMaterial({
          color: idx === 2 ? 0xa99bff : 0x22c7c0,
          emissive: 0x22c7c0,
          emissiveIntensity: 0.9,
        })
      );
      medNode.position.copy(start);
      root.add(medNode);
    });

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 480;
      const h = container.clientHeight || 250;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const startMs = performance.now();
    let regMix = stateRef.current.mode === "signup" ? 1 : 0;

    const animate = () => {
      if (document.hidden) {
        rafId = requestAnimationFrame(animate);
        return;
      }
      const s = stateRef.current;
      const t = reducedMotion ? 0 : (performance.now() - startMs) * 0.001;
      regMix += ((s.mode === "signup" ? 1 : 0) - regMix) * 0.07;

      // Document planes shift smoothly between Sign In & Register
      docPlaneA.position.x = -1.15 + regMix * 0.15;
      docPlaneA.position.y = Math.sin(t * 0.8) * 0.05;
      scanBar.position.y = Math.sin(t * 1.4) * 0.85;

      docMatB.opacity = regMix * 0.52;
      docPlaneB.position.x = -1.75 + regMix * 0.25;
      docPlaneB.position.y = -0.1 + Math.cos(t * 0.7) * 0.04;

      // Biometric core responds subtly to focus & submission
      const focusBoost = s.focusedField !== "none" ? 0.45 : 0;
      const submitBoost = s.submitting ? 0.75 : 0;
      coreMat.emissiveIntensity += (0.9 + focusBoost + submitBoost - coreMat.emissiveIntensity) * 0.1;

      arcA.rotation.z = t * (s.submitting ? 1.8 : 0.45);
      arcB.rotation.z = -t * (s.submitting ? 1.4 : 0.32);
      arcB.scale.setScalar(0.92 + regMix * 0.18);

      const pulseSpeed = s.submitting ? 1.35 : 0.48;
      pathwayCurves.forEach((curve, idx) => {
        const flow = (t * pulseSpeed + idx * 0.33) % 1;
        pulses[idx]!.position.copy(curve.getPoint(flow));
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
    <div
      ref={mountRef}
      className="h-[220px] w-full xl:h-[245px]"
      aria-label="Clinical Identity Verification Chamber visualization"
    />
  );
}
