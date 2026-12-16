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
    const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
    camera.position.set(0, 0, 6);

    scene.add(new THREE.AmbientLight(0xe8f4f5, 0.55));
    const aqua = new THREE.PointLight(0x22c7c0, 3.0, 20);
    aqua.position.set(2.5, 1.5, 4);
    scene.add(aqua);
    const cyan = new THREE.PointLight(0x69d9f0, 2.2, 20);
    cyan.position.set(-2.5, -1.5, 3);
    scene.add(cyan);

    const group = new THREE.Group();
    scene.add(group);

    // Iconic wireframe lattice sphere
    const lattice = new THREE.Mesh(
      new THREE.IcosahedronGeometry(2.15, 2),
      new THREE.MeshBasicMaterial({ color: 0x22c7c0, wireframe: true, transparent: true, opacity: 0.2 })
    );
    group.add(lattice);

    // Inner translucent medical shield octahedron
    const innerShield = new THREE.Mesh(
      new THREE.OctahedronGeometry(1.15, 1),
      new THREE.MeshPhysicalMaterial({
        color: 0x123c46,
        emissive: 0x0d2632,
        emissiveIntensity: 0.55,
        transparent: true,
        opacity: 0.48,
        roughness: 0.18,
      })
    );
    group.add(innerShield);

    // Subtle cyan horizon orbital ring
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(2.65, 0.015, 12, 96),
      new THREE.MeshBasicMaterial({ color: 0x69d9f0, transparent: true, opacity: 0.38 })
    );
    ring.rotation.x = Math.PI * 0.42;
    group.add(ring);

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
      group.rotation.y = t * 0.12;
      group.rotation.x = Math.sin(t * 0.2) * 0.08;
      ring.rotation.z = t * 0.25;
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
