"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

export function AuthGatewayScene({
  mode,
  focusedField,
}: {
  mode: "login" | "signup";
  focusedField: "none" | "name" | "email" | "password";
}) {
  const mountRef = useRef<HTMLDivElement>(null);
  const modeRef = useRef(mode);
  const focusRef = useRef(focusedField);
  useEffect(() => {
    modeRef.current = mode;
    focusRef.current = focusedField;
  }, [mode, focusedField]);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = container.clientWidth || 460;
    const height = container.clientHeight || 260;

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
    camera.position.set(0, 0.1, 5.8);

    scene.add(new THREE.AmbientLight(0xe8f4f5, 0.72));
    const aquaLight = new THREE.PointLight(0x22c7c0, 3.2, 18);
    aquaLight.position.set(3.2, 2.2, 4);
    scene.add(aquaLight);
    const violetLight = new THREE.PointLight(0xa99bff, 2.2, 18);
    violetLight.position.set(-3.2, -1.8, 3.2);
    scene.add(violetLight);

    const root = new THREE.Group();
    scene.add(root);

    // Central luminous identity diamond (no molecular sphere!)
    const identityMat = new THREE.MeshStandardMaterial({
      color: 0x69d9f0,
      emissive: 0x22c7c0,
      emissiveIntensity: 0.9,
      roughness: 0.18,
      metalness: 0.25,
    });
    const identityDiamond = new THREE.Mesh(new THREE.OctahedronGeometry(0.54, 0), identityMat);
    root.add(identityDiamond);

    // Concentric identity rings
    const ringMatA = new THREE.MeshBasicMaterial({ color: 0x22c7c0, transparent: true, opacity: 0.48 });
    const ringA = new THREE.Mesh(new THREE.TorusGeometry(1.35, 0.014, 12, 96), ringMatA);
    ringA.rotation.x = Math.PI * 0.42;
    root.add(ringA);

    const ringMatB = new THREE.MeshBasicMaterial({ color: 0xa99bff, transparent: true, opacity: 0.34 });
    const ringB = new THREE.Mesh(new THREE.TorusGeometry(1.78, 0.011, 12, 96), ringMatB);
    ringB.rotation.y = Math.PI * 0.32;
    root.add(ringB);

    // Translucent glass ribbon curve
    const ribbonGeo = new THREE.TorusKnotGeometry(1.05, 0.032, 96, 12, 2, 3);
    const ribbonMat = new THREE.MeshPhysicalMaterial({
      color: 0x69d9f0,
      emissive: 0x123c46,
      emissiveIntensity: 0.5,
      transparent: true,
      opacity: 0.42,
      roughness: 0.15,
      metalness: 0.15,
    });
    const ribbonMesh = new THREE.Mesh(ribbonGeo, ribbonMat);
    root.add(ribbonMesh);

    // Floating geometric glass prisms (converge on Sign-In, expand outward on Create Account)
    const prismSpecs = [
      new THREE.Vector3(-1.85, 0.95, 0.3),
      new THREE.Vector3(1.85, 0.8, -0.25),
      new THREE.Vector3(-1.45, -1.05, 0.45),
      new THREE.Vector3(1.45, -0.95, 0.35),
    ];
    const prisms: THREE.Mesh[] = [];
    const prismGeo = new THREE.BoxGeometry(0.24, 0.42, 0.12);
    prismSpecs.forEach((pos, idx) => {
      const mat = new THREE.MeshPhysicalMaterial({
        color: idx % 2 === 0 ? 0x69d9f0 : 0xa99bff,
        emissive: 0x0d2632,
        emissiveIntensity: 0.55,
        transparent: true,
        opacity: 0.72,
        roughness: 0.15,
      });
      const mesh = new THREE.Mesh(prismGeo, mat);
      mesh.position.copy(pos);
      root.add(mesh);
      prisms.push(mesh);
    });

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 460;
      const h = container.clientHeight || 260;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const startMs = performance.now();
    let expansionMix = modeRef.current === "signup" ? 1 : 0;

    const animate = () => {
      if (document.hidden) {
        rafId = requestAnimationFrame(animate);
        return;
      }
      const t = reducedMotion ? 0 : (performance.now() - startMs) * 0.001;
      const targetExp = modeRef.current === "signup" ? 1 : 0;
      expansionMix += (targetExp - expansionMix) * 0.06;

      const focus = focusRef.current;
      const targetGlow = focus === "email" || focus === "name" ? 1.45 : 0.9;
      identityMat.emissiveIntensity += (targetGlow - identityMat.emissiveIntensity) * 0.08;
      ringMatA.opacity += ((focus === "password" ? 0.85 : 0.48) - ringMatA.opacity) * 0.08;

      root.rotation.y = t * 0.15;
      identityDiamond.rotation.y = -t * 0.4;
      ribbonMesh.rotation.x = t * 0.22;
      ribbonMesh.rotation.z = t * 0.12;
      const ribbonScale = 0.82 + expansionMix * 0.34;
      ribbonMesh.scale.setScalar(ribbonScale);

      ringA.rotation.z = t * (focus === "password" ? 0.55 : 0.22);
      ringA.scale.setScalar(0.88 + expansionMix * 0.24);
      ringB.scale.setScalar(0.9 + expansionMix * 0.28);

      prisms.forEach((p, idx) => {
        const base = prismSpecs[idx]!;
        const scale = 0.72 + expansionMix * 0.48;
        p.position.set(
          base.x * scale,
          base.y * scale + Math.sin(t * 1.1 + idx) * 0.08,
          base.z * scale
        );
        p.rotation.y = t * 0.45 + idx;
        p.rotation.x = t * 0.25;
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
      className="h-[220px] w-full xl:h-[250px]"
      aria-label="3D Identity Flow visualization adapting between sign-in convergence and registration expansion"
    />
  );
}
