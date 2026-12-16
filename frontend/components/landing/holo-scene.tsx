"use client";

import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

const FRESNEL_VERTEX = /* glsl */ `
  varying vec3 vNormalW;
  varying vec3 vViewDirW;
  varying vec3 vWorldPos;

  void main() {
    vec4 worldPos = modelMatrix * vec4(position, 1.0);
    vWorldPos = worldPos.xyz;
    vNormalW = normalize(mat3(modelMatrix) * normal);
    vViewDirW = normalize(cameraPosition - worldPos.xyz);
    gl_Position = projectionMatrix * viewMatrix * worldPos;
  }
`;

const FRESNEL_FRAGMENT = /* glsl */ `
  uniform float uTime;
  uniform vec3 uColor;
  uniform vec3 uAccent;
  uniform float uRimPower;
  uniform float uOpacity;

  varying vec3 vNormalW;
  varying vec3 vViewDirW;
  varying vec3 vWorldPos;

  void main() {
    vec3 n = normalize(vNormalW);
    vec3 v = normalize(vViewDirW);
    float fresnel = pow(1.0 - abs(dot(n, v)), uRimPower);

    // Subtle horizontal scanlines & upward telemetry sweep
    float scan = sin(vWorldPos.y * 55.0 - uTime * 2.4) * 0.5 + 0.5;
    float sweep = smoothstep(0.0, 0.25, 0.25 - abs(fract(vWorldPos.y * 0.35 - uTime * 0.16) - 0.5));

    vec3 col = mix(uColor, uAccent, fresnel * 0.45 + sweep * 0.35);
    float alpha = clamp(fresnel * 0.85 + scan * 0.08 + sweep * 0.22 + 0.06, 0.0, 0.95) * uOpacity;

    gl_FragColor = vec4(col * (1.05 + fresnel * 0.75 + sweep * 0.45), alpha);
  }
`;

function createFresnelMaterial(
  colorHex: number,
  accentHex: number,
  rimPower = 2.4,
  opacity = 0.9,
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      uTime: { value: 0 },
      uColor: { value: new THREE.Color(colorHex) },
      uAccent: { value: new THREE.Color(accentHex) },
      uRimPower: { value: rimPower },
      uOpacity: { value: opacity },
    },
    vertexShader: FRESNEL_VERTEX,
    fragmentShader: FRESNEL_FRAGMENT,
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
  });
}

function buildProceduralBody(
  bodyMat: THREE.ShaderMaterial,
  wireMat: THREE.LineBasicMaterial,
  lungMat: THREE.ShaderMaterial,
): { group: THREE.Group; heart: THREE.Mesh; heartGlow: THREE.Mesh } {
  const group = new THREE.Group();

  // Torso lathe profile (waist -> chest -> shoulders -> neck base)
  const torsoPts = [
    new THREE.Vector2(0.01, -1.05),
    new THREE.Vector2(0.46, -1.02),
    new THREE.Vector2(0.42, -0.65),
    new THREE.Vector2(0.39, -0.25),
    new THREE.Vector2(0.54, 0.18),
    new THREE.Vector2(0.62, 0.42),
    new THREE.Vector2(0.34, 0.56),
    new THREE.Vector2(0.17, 0.63),
    new THREE.Vector2(0.16, 0.8),
    new THREE.Vector2(0.01, 0.82),
  ];
  const torsoGeo = new THREE.LatheGeometry(torsoPts, 40);
  torsoGeo.scale(1.0, 1.0, 0.62);
  const torso = new THREE.Mesh(torsoGeo, bodyMat);
  group.add(torso);

  const torsoWire = new THREE.LineSegments(
    new THREE.WireframeGeometry(torsoGeo),
    wireMat,
  );
  torsoWire.scale.set(1.005, 1.005, 0.625);
  group.add(torsoWire);

  // Cranial head
  const headGeo = new THREE.SphereGeometry(0.24, 28, 24);
  headGeo.scale(0.86, 1.08, 0.94);
  const head = new THREE.Mesh(headGeo, bodyMat);
  head.position.set(0, 1.05, 0.02);
  group.add(head);

  const headWire = new THREE.LineSegments(
    new THREE.WireframeGeometry(headGeo),
    wireMat,
  );
  headWire.position.copy(head.position);
  headWire.scale.set(0.87, 1.09, 0.95);
  group.add(headWire);

  // Shoulders & upper arms
  const armGeo = new THREE.CapsuleGeometry(0.115, 0.72, 10, 18);
  const leftArm = new THREE.Mesh(armGeo, bodyMat);
  leftArm.position.set(-0.66, -0.02, 0);
  leftArm.rotation.z = 0.14;
  group.add(leftArm);

  const rightArm = new THREE.Mesh(armGeo, bodyMat);
  rightArm.position.set(0.66, -0.02, 0);
  rightArm.rotation.z = -0.14;
  group.add(rightArm);

  // Bilateral lung lobes (subtle cyan-violet internal anatomy)
  const lungGeo = new THREE.SphereGeometry(0.19, 20, 18);
  lungGeo.scale(0.82, 1.45, 0.68);
  const leftLung = new THREE.Mesh(lungGeo, lungMat);
  leftLung.position.set(-0.2, 0.17, 0.04);
  leftLung.rotation.z = -0.12;
  group.add(leftLung);

  const rightLung = new THREE.Mesh(lungGeo, lungMat);
  rightLung.position.set(0.2, 0.17, 0.04);
  rightLung.rotation.z = 0.12;
  group.add(rightLung);

  // Spine telemetry column
  const spineGeo = new THREE.CylinderGeometry(0.022, 0.026, 1.35, 12);
  const spine = new THREE.Mesh(spineGeo, lungMat);
  spine.position.set(0, -0.05, -0.12);
  group.add(spine);

  // Pulsing 72 bpm Heart node
  const heartGeo = new THREE.OctahedronGeometry(0.095, 2);
  const heartMat = new THREE.MeshBasicMaterial({
    color: 0xf16d83,
    transparent: true,
    opacity: 0.95,
  });
  const heart = new THREE.Mesh(heartGeo, heartMat);
  heart.position.set(0.08, 0.16, 0.11);
  group.add(heart);

  const heartGlowGeo = new THREE.SphereGeometry(0.16, 20, 20);
  const heartGlowMat = new THREE.MeshBasicMaterial({
    color: 0xa99bff,
    transparent: true,
    opacity: 0.3,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const heartGlow = new THREE.Mesh(heartGlowGeo, heartGlowMat);
  heartGlow.position.copy(heart.position);
  group.add(heartGlow);

  return { group, heart, heartGlow };
}

interface StreamDef {
  curve: THREE.CubicBezierCurve3;
  color: number;
  speed: number;
  count: number;
}

export function HoloScene({ className = "" }: { className?: string }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [webglFailed, setWebglFailed] = useState(false);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let renderer: THREE.WebGLRenderer | null = null;
    let composer: EffectComposer | null = null;
    let rafId = 0;
    let isVisible = true;
    const pointer = { x: 0, y: 0, targetX: 0, targetY: 0 };

    const disposables: Array<{ dispose: () => void }> = [];

    try {
      const width = Math.max(container.clientWidth, 320);
      const height = Math.max(container.clientHeight, 360);

      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
      });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
      renderer.setSize(width, height);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.1;
      container.appendChild(renderer.domElement);

      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(38, width / height, 0.1, 40);
      camera.position.set(0, 0.18, 4.7);

      // Postprocessing composer with HalfFloat render target for crisp bloom
      const renderTarget = new THREE.WebGLRenderTarget(width, height, {
        type: THREE.HalfFloatType,
        samples: 0,
      });
      disposables.push(renderTarget);

      composer = new EffectComposer(renderer, renderTarget);
      const renderPass = new RenderPass(scene, camera);
      const bloomPass = new UnrealBloomPass(
        new THREE.Vector2(width, height),
        0.55,
        0.48,
        0.45,
      );
      const outputPass = new OutputPass();
      composer.addPass(renderPass);
      composer.addPass(bloomPass);
      composer.addPass(outputPass);

      const stageGroup = new THREE.Group();
      scene.add(stageGroup);

      // Holographic materials
      const bodyMat = createFresnelMaterial(0x22c7c0, 0x69d9f0, 2.2, 0.86);
      const lungMat = createFresnelMaterial(0x69d9f0, 0xa99bff, 1.8, 0.55);
      const wireMat = new THREE.LineBasicMaterial({
        color: 0x22c7c0,
        transparent: true,
        opacity: 0.12,
        blending: THREE.AdditiveBlending,
      });
      disposables.push(bodyMat, lungMat, wireMat);

      const { group: bodyGroup, heart, heartGlow } = buildProceduralBody(
        bodyMat,
        wireMat,
        lungMat,
      );
      bodyGroup.position.set(0, 0.08, 0);
      stageGroup.add(bodyGroup);

      // Optional /human.glb upgrade if user provides an anatomical mesh in public/
      const loader = new GLTFLoader();
      loader.load(
        "/human.glb",
        (gltf) => {
          const model = gltf.scene;
          const box = new THREE.Box3().setFromObject(model);
          const size = new THREE.Vector3();
          box.getSize(size);
          const maxDim = Math.max(size.x, size.y, size.z) || 1;
          const scale = 2.15 / maxDim;
          model.scale.setScalar(scale);
          const center = new THREE.Vector3();
          box.getCenter(center);
          model.position.sub(center.multiplyScalar(scale));
          model.traverse((child) => {
            if ((child as THREE.Mesh).isMesh) {
              (child as THREE.Mesh).material = bodyMat;
            }
          });
          bodyGroup.clear();
          bodyGroup.add(model);
          bodyGroup.add(heart);
          bodyGroup.add(heartGlow);
        },
        undefined,
        () => {
          // Procedural anatomical hologram remains active when /human.glb is not present
        },
      );

      // Pedestal holographic rings
      const ringGroup = new THREE.Group();
      ringGroup.position.set(0, -1.04, 0);
      stageGroup.add(ringGroup);

      const ringConfigs = [
        { inner: 0.72, outer: 0.75, color: 0x22c7c0, opacity: 0.65 },
        { inner: 0.94, outer: 0.96, color: 0x69d9f0, opacity: 0.38 },
        { inner: 1.18, outer: 1.195, color: 0xa99bff, opacity: 0.25 },
      ];
      const rings: THREE.Mesh[] = [];
      for (const cfg of ringConfigs) {
        const geo = new THREE.RingGeometry(cfg.inner, cfg.outer, 72);
        const mat = new THREE.MeshBasicMaterial({
          color: cfg.color,
          transparent: true,
          opacity: cfg.opacity,
          side: THREE.DoubleSide,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        const mesh = new THREE.Mesh(geo, mat);
        mesh.rotation.x = Math.PI / 2;
        ringGroup.add(mesh);
        rings.push(mesh);
        disposables.push(geo, mat);
      }

      // Base holographic light cone
      const beamGeo = new THREE.CylinderGeometry(0.68, 0.9, 0.65, 40, 1, true);
      const beamMat = new THREE.MeshBasicMaterial({
        color: 0x22c7c0,
        transparent: true,
        opacity: 0.08,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const baseBeam = new THREE.Mesh(beamGeo, beamMat);
      baseBeam.position.set(0, -0.74, 0);
      stageGroup.add(baseBeam);
      disposables.push(beamGeo, beamMat);

      // 3D Bezier data streams from left Rx cards -> anatomical core -> right Consolidated card
      const streamDefs: StreamDef[] = [
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(-1.85, 0.78, 0.15),
            new THREE.Vector3(-1.05, 0.72, 0.32),
            new THREE.Vector3(-0.55, 0.35, 0.18),
            new THREE.Vector3(-0.08, 0.22, 0.08),
          ),
          color: 0x22c7c0,
          speed: 0.32,
          count: 14,
        },
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(-1.85, 0.08, 0.15),
            new THREE.Vector3(-1.05, 0.12, 0.35),
            new THREE.Vector3(-0.55, 0.16, 0.22),
            new THREE.Vector3(0.04, 0.16, 0.1),
          ),
          color: 0xa99bff,
          speed: 0.28,
          count: 14,
        },
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(-1.85, -0.62, 0.15),
            new THREE.Vector3(-1.05, -0.45, 0.28),
            new THREE.Vector3(-0.5, -0.05, 0.16),
            new THREE.Vector3(-0.02, 0.06, 0.08),
          ),
          color: 0xf5b94c,
          speed: 0.35,
          count: 14,
        },
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(0.12, 0.2, 0.1),
            new THREE.Vector3(0.68, 0.28, 0.26),
            new THREE.Vector3(1.22, 0.24, 0.2),
            new THREE.Vector3(1.88, 0.16, 0.08),
          ),
          color: 0x69d9f0,
          speed: 0.34,
          count: 16,
        },
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(0.08, 0.08, 0.1),
            new THREE.Vector3(0.7, -0.04, 0.24),
            new THREE.Vector3(1.26, -0.08, 0.18),
            new THREE.Vector3(1.88, -0.06, 0.08),
          ),
          color: 0xa99bff,
          speed: 0.3,
          count: 12,
        },
      ];

      interface ActiveStream {
        curve: THREE.CubicBezierCurve3;
        speed: number;
        points: THREE.Points;
        offsets: Float32Array;
      }

      const activeStreams: ActiveStream[] = [];
      for (const def of streamDefs) {
        // Faint guide tube
        const tubeGeo = new THREE.TubeGeometry(def.curve, 40, 0.0045, 6, false);
        const tubeMat = new THREE.MeshBasicMaterial({
          color: def.color,
          transparent: true,
          opacity: 0.22,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        const tube = new THREE.Mesh(tubeGeo, tubeMat);
        stageGroup.add(tube);
        disposables.push(tubeGeo, tubeMat);

        // Traveling particles
        const positions = new Float32Array(def.count * 3);
        const offsets = new Float32Array(def.count);
        for (let i = 0; i < def.count; i++) {
          offsets[i] = i / def.count;
          const pt = def.curve.getPointAt(offsets[i]);
          positions[i * 3] = pt.x;
          positions[i * 3 + 1] = pt.y;
          positions[i * 3 + 2] = pt.z;
        }
        const pGeo = new THREE.BufferGeometry();
        pGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
        const pMat = new THREE.PointsMaterial({
          color: def.color,
          size: 0.048,
          transparent: true,
          opacity: 0.9,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        const points = new THREE.Points(pGeo, pMat);
        stageGroup.add(points);
        disposables.push(pGeo, pMat);

        activeStreams.push({
          curve: def.curve,
          speed: def.speed,
          points,
          offsets,
        });
      }

      // Ambient clinical dust particles
      const dustCount = 90;
      const dustPos = new Float32Array(dustCount * 3);
      for (let i = 0; i < dustCount; i++) {
        dustPos[i * 3] = (Math.random() - 0.5) * 4.4;
        dustPos[i * 3 + 1] = (Math.random() - 0.5) * 2.8;
        dustPos[i * 3 + 2] = (Math.random() - 0.5) * 2.0;
      }
      const dustGeo = new THREE.BufferGeometry();
      dustGeo.setAttribute("position", new THREE.BufferAttribute(dustPos, 3));
      const dustMat = new THREE.PointsMaterial({
        color: 0x69d9f0,
        size: 0.022,
        transparent: true,
        opacity: 0.45,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const dust = new THREE.Points(dustGeo, dustMat);
      scene.add(dust);
      disposables.push(dustGeo, dustMat);

      const handlePointerMove = (e: PointerEvent) => {
        const rect = container.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        pointer.targetX = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
        pointer.targetY = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
      };
      const handlePointerLeave = () => {
        pointer.targetX = 0;
        pointer.targetY = 0;
      };
      container.addEventListener("pointermove", handlePointerMove, {
        passive: true,
      });
      container.addEventListener("pointerleave", handlePointerLeave, {
        passive: true,
      });

      const resizeObserver = new ResizeObserver((entries) => {
        const entry = entries[0];
        if (!entry || !renderer || !composer) return;
        const w = Math.max(entry.contentRect.width, 280);
        const h = Math.max(entry.contentRect.height, 320);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
        composer.setSize(w, h);
        bloomPass.resolution.set(w, h);
      });
      resizeObserver.observe(container);

      const intersectionObserver = new IntersectionObserver(
        (entries) => {
          isVisible = entries[0]?.isIntersecting ?? true;
        },
        { threshold: 0.05 },
      );
      intersectionObserver.observe(container);

      const tempPt = new THREE.Vector3();
      const startTime = performance.now() * 0.001;

      const renderFrame = () => {
        rafId = requestAnimationFrame(renderFrame);
        if (!isVisible || document.hidden || !composer) return;

        const t = performance.now() * 0.001 - startTime;
        bodyMat.uniforms.uTime.value = t;
        lungMat.uniforms.uTime.value = t;

        if (!prefersReduced) {
          pointer.x += (pointer.targetX - pointer.x) * 0.05;
          pointer.y += (pointer.targetY - pointer.y) * 0.05;

          bodyGroup.rotation.y = Math.sin(t * 0.35) * 0.22 + pointer.x * 0.26;
          bodyGroup.rotation.x = pointer.y * 0.08;
          bodyGroup.position.y = 0.08 + Math.sin(t * 1.1) * 0.025;

          // 72 bpm realistic lub-dub cardiac pulse (1.2 Hz)
          const cycle = (t * 1.2) % 1;
          const lub = Math.exp(-Math.pow((cycle - 0.14) * 14, 2));
          const dub = Math.exp(-Math.pow((cycle - 0.32) * 18, 2)) * 0.65;
          const pulse = 1 + (lub + dub) * 0.32;
          heart.scale.setScalar(pulse);
          heartGlow.scale.setScalar(1 + (lub + dub) * 0.65);

          // Rotate rings
          rings[0].rotation.z = t * 0.22;
          rings[1].rotation.z = -t * 0.16;
          rings[2].rotation.z = t * 0.1;

          // Dust drift
          dust.rotation.y = t * 0.03;

          // Update Bezier particle streams
          for (const stream of activeStreams) {
            const attr = stream.points.geometry.getAttribute(
              "position",
            ) as THREE.BufferAttribute;
            const arr = attr.array as Float32Array;
            for (let i = 0; i < stream.offsets.length; i++) {
              const u = (stream.offsets[i] + t * stream.speed) % 1;
              stream.curve.getPointAt(u, tempPt);
              arr[i * 3] = tempPt.x;
              arr[i * 3 + 1] = tempPt.y;
              arr[i * 3 + 2] = tempPt.z;
            }
            attr.needsUpdate = true;
          }
        }

        composer.render();
      };

      if (prefersReduced) {
        composer.render();
      } else {
        rafId = requestAnimationFrame(renderFrame);
      }

      return () => {
        cancelAnimationFrame(rafId);
        container.removeEventListener("pointermove", handlePointerMove);
        container.removeEventListener("pointerleave", handlePointerLeave);
        resizeObserver.disconnect();
        intersectionObserver.disconnect();

        for (const d of disposables) {
          d.dispose();
        }
        composer?.dispose();
        if (renderer) {
          renderer.dispose();
          renderer.domElement.remove();
        }
      };
    } catch {
      setWebglFailed(true);
    }
  }, []);

  if (webglFailed) {
    return (
      <div
        className={`relative flex items-center justify-center rounded-3xl border border-[#22c7c0]/20 bg-[#06131c]/60 ${className}`}
      >
        <div className="relative flex h-64 w-64 items-center justify-center rounded-full border border-[#22c7c0]/30 bg-radial from-[#22c7c0]/20 via-[#69d9f0]/10 to-transparent shadow-[0_0_80px_rgba(34,199,192,0.2)]">
          <div className="h-32 w-32 animate-pulse rounded-full border border-[#69d9f0]/40 bg-[#22c7c0]/10" />
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`relative h-full w-full select-none ${className}`}
      aria-label="Interactive 3D holographic clinical medication intelligence visualization"
    />
  );
}
