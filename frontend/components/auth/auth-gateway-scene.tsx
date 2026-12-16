"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

export function AuthGatewayScene({ focusedField }: { focusedField: "none" | "email" | "password" }) {
  const mountRef = useRef<HTMLDivElement>(null);
  const focusRef = useRef(focusedField);
  focusRef.current = focusedField;

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const width = container.clientWidth || 460;
    const height = container.clientHeight || 280;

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
    camera.position.set(0, 0, 5.6);

    scene.add(new THREE.AmbientLight(0xe8f4f5, 0.7));
    const aquaLight = new THREE.PointLight(0x22c7c0, 3.0, 18);
    aquaLight.position.set(3, 2, 4);
    scene.add(aquaLight);
    const violetLight = new THREE.PointLight(0xa99bff, 1.5, 16);
    violetLight.position.set(-3, -2, 3);
    scene.add(violetLight);

    const root = new THREE.Group();
    scene.add(root);

    // Central translucent medical shield core
    const shieldMat = new THREE.MeshStandardMaterial({
      color: 0x69d9f0,
      emissive: 0x22c7c0,
      emissiveIntensity: 0.85,
      roughness: 0.2,
      metalness: 0.2,
    });
    const shieldCore = new THREE.Mesh(new THREE.OctahedronGeometry(0.62, 0), shieldMat);
    root.add(shieldCore);

    // Molecular wireframe sphere
    const molSphere = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1.22, 2),
      new THREE.MeshBasicMaterial({ color: 0x69d9f0, wireframe: true, transparent: true, opacity: 0.18 })
    );
    root.add(molSphere);

    // Security orbital ring (responds to password focus)
    const secRingMat = new THREE.MeshBasicMaterial({ color: 0x22c7c0, transparent: true, opacity: 0.42 });
    const secRing = new THREE.Mesh(new THREE.TorusGeometry(1.62, 0.018, 12, 96), secRingMat);
    secRing.rotation.x = Math.PI * 0.36;
    root.add(secRing);

    // Three prescription-source nodes + traveling light pulses
    const sourceOffsets = [
      new THREE.Vector3(-2.0, 1.05, 0.25),
      new THREE.Vector3(2.05, 0.75, -0.2),
      new THREE.Vector3(-0.15, -1.65, 0.55),
    ];
    const pulses: THREE.Mesh[] = [];
    sourceOffsets.forEach((pos, idx) => {
      const node = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.16, 1),
        new THREE.MeshStandardMaterial({
          color: idx === 1 ? 0xa99bff : 0x69d9f0,
          emissive: 0x22c7c0,
          emissiveIntensity: 0.8,
        })
      );
      node.position.copy(pos);
      root.add(node);

      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints([pos.clone(), new THREE.Vector3(0, 0, 0)]),
        new THREE.LineBasicMaterial({ color: 0x69d9f0, transparent: true, opacity: 0.38 })
      );
      root.add(line);

      const pulse = new THREE.Mesh(
        new THREE.SphereGeometry(0.05, 10, 10),
        new THREE.MeshBasicMaterial({ color: 0xe8f4f5 })
      );
      root.add(pulse);
      pulses.push(pulse);
    });

    // Floating 3D capsules
    const capsules: { mesh: THREE.Mesh; angle: number; radius: number; yOff: number }[] = [];
    const capGeo = new THREE.CapsuleGeometry(0.06, 0.16, 6, 10);
    for (let i = 0; i < 4; i += 1) {
      const mesh = new THREE.Mesh(
        capGeo,
        new THREE.MeshStandardMaterial({
          color: i % 2 === 0 ? 0x69d9f0 : 0x22c7c0,
          emissive: 0x0d2632,
          emissiveIntensity: 0.6,
          roughness: 0.25,
        })
      );
      root.add(mesh);
      capsules.push({ mesh, angle: (i / 4) * Math.PI * 2, radius: 1.55, yOff: (i % 2 === 0 ? 1 : -1) * 0.35 });
    }

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 460;
      const h = container.clientHeight || 280;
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
      const focus = focusRef.current;

      root.rotation.y = t * 0.14;
      molSphere.rotation.x = t * 0.08;
      shieldCore.rotation.y = -t * 0.3;

      // Subtle response to input focus without distraction
      const targetShieldGlow = focus === "email" ? 1.45 : 0.85;
      shieldMat.emissiveIntensity += (targetShieldGlow - shieldMat.emissiveIntensity) * 0.08;

      const targetRingOpacity = focus === "password" ? 0.88 : 0.42;
      secRingMat.opacity += (targetRingOpacity - secRingMat.opacity) * 0.08;
      secRing.rotation.z = t * (focus === "password" ? 0.6 : 0.24);

      sourceOffsets.forEach((pos, idx) => {
        const flow = (t * 0.5 + idx * 0.33) % 1;
        pulses[idx]!.position.lerpVectors(pos, new THREE.Vector3(0, 0, 0), flow);
      });

      capsules.forEach((c, idx) => {
        const a = c.angle + t * 0.22;
        c.mesh.position.set(Math.cos(a) * c.radius, c.yOff + Math.sin(t + idx) * 0.1, Math.sin(a) * c.radius);
        c.mesh.rotation.z = a;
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
      className="h-[240px] w-full xl:h-[270px]"
      aria-label="3D clinical intelligence shield and molecular prescription network"
    />
  );
}
