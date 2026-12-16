"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

export function PharmaceuticalLabScene({
  splitCount,
  ambiguous,
}: {
  splitCount: number;
  ambiguous: boolean;
}) {
  const mountRef = useRef<HTMLDivElement>(null);
  const splitRef = useRef(splitCount);
  const ambigRef = useRef(ambiguous);
  splitRef.current = splitCount;
  ambigRef.current = ambiguous;

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = container.clientWidth || 300;
    const height = container.clientHeight || 220;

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
    camera.position.set(0, 0, 4.4);

    scene.add(new THREE.AmbientLight(0xe8f4f5, 0.75));
    const aqua = new THREE.PointLight(0x22c7c0, 3.0, 16);
    aqua.position.set(2.5, 2, 3);
    scene.add(aqua);
    const violet = new THREE.PointLight(0xa99bff, 2.2, 16);
    violet.position.set(-2.5, -1.5, 3);
    scene.add(violet);

    const group = new THREE.Group();
    scene.add(group);

    // Two capsule halves that separate for combination products
    const leftHalf = new THREE.Mesh(
      new THREE.CapsuleGeometry(0.32, 0.45, 8, 16),
      new THREE.MeshStandardMaterial({
        color: 0x69d9f0,
        emissive: 0x22c7c0,
        emissiveIntensity: 0.75,
        roughness: 0.2,
      })
    );
    leftHalf.rotation.z = Math.PI / 2;
    group.add(leftHalf);

    const rightMat = new THREE.MeshStandardMaterial({
      color: 0xa99bff,
      emissive: 0x69d9f0,
      emissiveIntensity: 0.55,
      roughness: 0.2,
    });
    const rightHalf = new THREE.Mesh(new THREE.CapsuleGeometry(0.32, 0.45, 8, 16), rightMat);
    rightHalf.rotation.z = Math.PI / 2;
    group.add(rightHalf);

    const ringMat = new THREE.MeshBasicMaterial({ color: 0x22c7c0, transparent: true, opacity: 0.45 });
    const labRing = new THREE.Mesh(new THREE.TorusGeometry(1.28, 0.015, 12, 64), ringMat);
    labRing.rotation.x = Math.PI * 0.35;
    group.add(labRing);

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 300;
      const h = container.clientHeight || 220;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const startMs = performance.now();
    let sep = 0;

    const animate = () => {
      if (document.hidden) {
        rafId = requestAnimationFrame(animate);
        return;
      }
      const t = reducedMotion ? 0 : (performance.now() - startMs) * 0.001;
      const targetSep = splitRef.current > 1 ? 0.72 : 0.16;
      sep += (targetSep - sep) * 0.08;

      leftHalf.position.x = -sep;
      rightHalf.position.x = sep;
      rightMat.color.setHex(ambigRef.current ? 0xf5b94c : 0xa99bff);
      ringMat.color.setHex(ambigRef.current ? 0xf5b94c : 0x22c7c0);

      group.rotation.y = t * 0.35;
      group.rotation.x = Math.sin(t * 0.6) * 0.15;
      labRing.rotation.z = t * 0.3;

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

  return <div ref={mountRef} className="h-[200px] w-full" aria-label="3D capsule separation laboratory visualization" />;
}
