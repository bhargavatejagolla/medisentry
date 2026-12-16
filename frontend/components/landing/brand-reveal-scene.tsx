"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

export function BrandRevealScene() {
  const mountRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = container.clientWidth || 900;
    const height = container.clientHeight || 360;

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
    camera.position.set(0, 0, 6.2);

    scene.add(new THREE.AmbientLight(0xe8f4f5, 0.55));
    const aqua = new THREE.PointLight(0x22c7c0, 3.2, 22);
    aqua.position.set(3, 1.8, 4);
    scene.add(aqua);
    const violet = new THREE.PointLight(0xa99bff, 2.0, 20);
    violet.position.set(-3, -1.5, 3);
    scene.add(violet);

    const group = new THREE.Group();
    scene.add(group);

    // Sleek sculpted glass ribbon torus-knot canopy
    const canopy = new THREE.Mesh(
      new THREE.TorusKnotGeometry(2.15, 0.04, 120, 14, 2, 3),
      new THREE.MeshPhysicalMaterial({
        color: 0x69d9f0,
        emissive: 0x123c46,
        emissiveIntensity: 0.45,
        transparent: true,
        opacity: 0.34,
        roughness: 0.15,
        clearcoat: 1.0,
      })
    );
    group.add(canopy);

    const horizonRing = new THREE.Mesh(
      new THREE.TorusGeometry(3.1, 0.014, 12, 110),
      new THREE.MeshBasicMaterial({ color: 0x22c7c0, transparent: true, opacity: 0.28 })
    );
    horizonRing.rotation.x = Math.PI * 0.44;
    group.add(horizonRing);

    // Subtle drifting particle canopy
    const pCount = 140;
    const pPos = new Float32Array(pCount * 3);
    for (let i = 0; i < pCount; i += 1) {
      pPos[i * 3] = (Math.random() - 0.5) * 9;
      pPos[i * 3 + 1] = (Math.random() - 0.5) * 4.5;
      pPos[i * 3 + 2] = (Math.random() - 0.5) * 4;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
    const stars = new THREE.Points(
      pGeo,
      new THREE.PointsMaterial({ color: 0x69d9f0, size: 0.03, transparent: true, opacity: 0.45 })
    );
    group.add(stars);

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 900;
      const h = container.clientHeight || 360;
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
      group.rotation.y = t * 0.08;
      canopy.rotation.x = t * 0.1;
      horizonRing.rotation.z = t * 0.14;
      stars.rotation.y = -t * 0.04;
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

  return <div ref={mountRef} className="h-full w-full" aria-hidden="true" />;
}
