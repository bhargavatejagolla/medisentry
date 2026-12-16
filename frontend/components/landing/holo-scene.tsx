"use client";

import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

type TargetSystem = "integumentary" | "respiratory" | "cardiac" | "urinary";

interface AtlasPart {
  id: string;
  name: string;
  system: string;
  chunk: number;
  positions: number;
  normals: number;
  indices: number;
  vertexCount: number;
  indexCount: number;
}

interface AtlasManifest {
  parts: AtlasPart[];
  chunks: Array<{
    url: string;
    bytes: number;
    gzip?: string;
    gzipBytes?: number;
  }>;
}

const TARGET_SYSTEMS = new Set<TargetSystem>([
  "integumentary",
  "respiratory",
  "cardiac",
  "urinary",
]);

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
  uniform float uPulse;
  uniform float uBottomFade;

  varying vec3 vNormalW;
  varying vec3 vViewDirW;
  varying vec3 vWorldPos;

  void main() {
    vec3 n = normalize(vNormalW);
    vec3 v = normalize(vViewDirW);
    float ndotv = abs(dot(n, v));
    float fresnel = smoothstep(0.04, 0.96, pow(1.0 - ndotv, uRimPower));

    // Crisp volumetric Fresnel rim + subtle upward telemetry wave (anti-flicker smoothed)
    float wave = smoothstep(0.0, 0.42, 0.42 - abs(fract(vWorldPos.y * 0.28 - uTime * 0.1) - 0.5)) * 0.12;

    // Dissolve cleanly into the holographic pedestal rings below y = -0.58
    float bottomMask = mix(1.0, smoothstep(-1.06, -0.54, vWorldPos.y), uBottomFade);
    if (bottomMask < 0.01) discard;

    vec3 col = mix(uColor, uAccent, fresnel * 0.58 + wave);
    float alpha = clamp(fresnel * 0.94 + wave * 0.28, 0.0, 0.94) * uOpacity * bottomMask;

    gl_FragColor = vec4(col * (0.78 + fresnel * 0.72 + wave * 0.4 + uPulse * 0.32), alpha);
  }
`;

const STREAM_VERTEX = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const STREAM_FRAGMENT = /* glsl */ `
  uniform float uTime;
  uniform float uSpeed;
  uniform vec3 uColor;
  varying vec2 vUv;

  void main() {
    float flow1 = fract(vUv.x - uTime * uSpeed);
    float pulse1 = smoothstep(0.55, 0.92, flow1) * smoothstep(1.0, 0.92, flow1);

    float flow2 = fract(vUv.x - uTime * uSpeed + 0.5);
    float pulse2 = smoothstep(0.62, 0.94, flow2) * smoothstep(1.0, 0.94, flow2) * 0.7;

    // Taper ends smoothly with refined, non-blown-out intensity
    float edgeFade = smoothstep(0.0, 0.1, vUv.x) * smoothstep(1.0, 0.9, vUv.x);
    float base = 0.08;
    float intensity = (base + (pulse1 + pulse2) * 0.95) * edgeFade;

    vec3 col = mix(uColor, vec3(0.85, 0.96, 1.0), (pulse1 + pulse2) * 0.35);
    gl_FragColor = vec4(col * (0.95 + pulse1 * 0.45), clamp(intensity, 0.0, 0.82));
  }
`;

const BEAM_VERTEX = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const BEAM_FRAGMENT = /* glsl */ `
  uniform vec3 uColor;
  varying vec2 vUv;
  void main() {
    float fade = pow(1.0 - vUv.y, 2.2) * smoothstep(0.0, 0.12, vUv.y);
    gl_FragColor = vec4(uColor, fade * 0.16);
  }
`;

function createFresnelMaterial(
  colorHex: number,
  accentHex: number,
  rimPower = 2.2,
  opacity = 0.86,
  bottomFade = 1.0,
  useAdditive = true,
  depthWrite = false,
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      uTime: { value: 0 },
      uColor: { value: new THREE.Color(colorHex) },
      uAccent: { value: new THREE.Color(accentHex) },
      uRimPower: { value: rimPower },
      uOpacity: { value: opacity },
      uPulse: { value: 0 },
      uBottomFade: { value: bottomFade },
    },
    vertexShader: FRESNEL_VERTEX,
    fragmentShader: FRESNEL_FRAGMENT,
    transparent: true,
    depthWrite,
    side: THREE.DoubleSide,
    blending: useAdditive ? THREE.AdditiveBlending : THREE.NormalBlending,
  });
}

async function decodeModelResponse(
  response: Response,
  expectedBytes: number,
  compressed: boolean,
): Promise<ArrayBuffer> {
  if (!response.ok) {
    throw new Error("Could not load anatomical chunk.");
  }
  const payload = await response.arrayBuffer();
  const sig = new Uint8Array(payload, 0, Math.min(2, payload.byteLength));
  const isGzip = compressed && sig[0] === 0x1f && sig[1] === 0x8b;
  const buffer = isGzip
    ? await new Response(
        new Blob([payload]).stream().pipeThrough(new DecompressionStream("gzip")),
      ).arrayBuffer()
    : payload;
  if (buffer.byteLength !== expectedBytes) {
    throw new Error("Anatomical chunk size mismatch.");
  }
  return buffer;
}

function buildProceduralFallback(
  bodyMat: THREE.ShaderMaterial,
  lungMat: THREE.ShaderMaterial,
  heartMat: THREE.ShaderMaterial,
): THREE.Group {
  const group = new THREE.Group();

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
  group.add(new THREE.Mesh(torsoGeo, bodyMat));

  const headGeo = new THREE.SphereGeometry(0.24, 28, 24);
  headGeo.scale(0.86, 1.08, 0.94);
  const head = new THREE.Mesh(headGeo, bodyMat);
  head.position.set(0, 1.05, 0.02);
  group.add(head);

  const armGeo = new THREE.CapsuleGeometry(0.115, 0.72, 10, 18);
  const leftArm = new THREE.Mesh(armGeo, bodyMat);
  leftArm.position.set(-0.66, -0.02, 0);
  leftArm.rotation.z = 0.14;
  group.add(leftArm);

  const rightArm = new THREE.Mesh(armGeo, bodyMat);
  rightArm.position.set(0.66, -0.02, 0);
  rightArm.rotation.z = -0.14;
  group.add(rightArm);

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

  const heartGeo = new THREE.OctahedronGeometry(0.095, 2);
  const heart = new THREE.Mesh(heartGeo, heartMat);
  heart.position.set(0.08, 0.16, 0.11);
  group.add(heart);

  return group;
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
    let disposed = false;
    const abort = new AbortController();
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
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(width, height);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 0.94;
      container.appendChild(renderer.domElement);

      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(38, width / height, 0.1, 40);
      camera.position.set(0, 0.16, 4.75);

      const renderTarget = new THREE.WebGLRenderTarget(width, height, {
        type: THREE.HalfFloatType,
        samples: 4,
      });
      disposables.push(renderTarget);

      composer = new EffectComposer(renderer, renderTarget);
      composer.addPass(new RenderPass(scene, camera));
      const bloomPass = new UnrealBloomPass(
        new THREE.Vector2(width, height),
        0.14,
        0.3,
        0.8,
      );
      composer.addPass(bloomPass);
      composer.addPass(new OutputPass());

      const stageGroup = new THREE.Group();
      scene.add(stageGroup);

      // Brighter crisp outer silhouette + darker, deeply saturated internal organs (MSAA + depthWrite prevents flickering)
      const bodyMat = createFresnelMaterial(0x2ee0d8, 0x7be8ff, 3.2, 0.56, 1.0, true, false);
      const lungMat = createFresnelMaterial(0x1e6f99, 0x5248b8, 2.0, 0.64, 1.0, false, true);
      const heartMat = createFresnelMaterial(0xb8294a, 0x6b4ce6, 1.75, 0.86, 0.0, false, true);
      const renalMat = createFresnelMaterial(0xb86e18, 0xb83850, 1.75, 0.84, 0.0, false, true);
      disposables.push(bodyMat, lungMat, heartMat, renalMat);

      const systemMaterials: Record<TargetSystem, THREE.ShaderMaterial> = {
        integumentary: bodyMat,
        respiratory: lungMat,
        cardiac: heartMat,
        urinary: renalMat,
      };

      const bodyPivot = new THREE.Group();
      stageGroup.add(bodyPivot);

      // Immediate procedural fallback until BodyParts3D chunks finish streaming
      const fallbackGroup = buildProceduralFallback(bodyMat, lungMat, heartMat);
      bodyPivot.add(fallbackGroup);

      // Real BodyParts3D anatomical group (scaled & positioned for upper-body portrait)
      const atlasGroup = new THREE.Group();
      // BodyParts3D adult male height is ~1.72m (Y=0..1.72). Scale 2.25 puts upper torso+head in [-1.05, 1.25]
      const atlasScale = 2.25;
      atlasGroup.scale.setScalar(atlasScale);
      atlasGroup.position.set(0, -2.62, 0);
      atlasGroup.visible = false;
      bodyPivot.add(atlasGroup);

      // Load BodyParts3D atlas manifest & stream only the 8 needed gzipped chunks
      (async () => {
        try {
          const res = await fetch("/models/atlas.json", { signal: abort.signal });
          if (!res.ok) return;
          const atlas = (await res.json()) as AtlasManifest;
          if (disposed) return;

          const neededChunks = Array.from(
            new Set(
              atlas.parts
                .filter((p) => TARGET_SYSTEMS.has(p.system as TargetSystem))
                .map((p) => p.chunk),
            ),
          ).sort((a, b) => a - b);

          const systemGeometries = new Map<TargetSystem, THREE.BufferGeometry[]>();

          let cursor = 0;
          await Promise.all(
            Array.from({ length: 3 }, async () => {
              while (cursor < neededChunks.length && !disposed) {
                const ci = neededChunks[cursor++]!;
                const chunk = atlas.chunks[ci];
                if (!chunk) continue;
                const compressed =
                  !!chunk.gzip && typeof DecompressionStream !== "undefined";
                const chunkRes = await fetch(
                  compressed ? chunk.gzip! : chunk.url,
                  { signal: abort.signal },
                );
                const buffer = await decodeModelResponse(
                  chunkRes,
                  chunk.bytes,
                  compressed,
                );
                if (disposed) return;

                for (const part of atlas.parts) {
                  if (
                    part.chunk !== ci ||
                    !TARGET_SYSTEMS.has(part.system as TargetSystem)
                  ) {
                    continue;
                  }
                  const g = new THREE.BufferGeometry();
                  g.setAttribute(
                    "position",
                    new THREE.BufferAttribute(
                      new Float32Array(buffer, part.positions, part.vertexCount * 3),
                      3,
                    ),
                  );
                  g.setAttribute(
                    "normal",
                    new THREE.BufferAttribute(
                      new Int16Array(buffer, part.normals, part.vertexCount * 3),
                      3,
                      true,
                    ),
                  );
                  g.setIndex(
                    new THREE.BufferAttribute(
                      new Uint32Array(buffer, part.indices, part.indexCount),
                      1,
                    ),
                  );
                  const sys = part.system as TargetSystem;
                  const arr = systemGeometries.get(sys) ?? [];
                  arr.push(g);
                  systemGeometries.set(sys, arr);
                  disposables.push(g);
                }
              }
            }),
          );

          if (disposed) return;

          systemGeometries.forEach((geos, sys) => {
            if (!geos.length) return;
            const merged = mergeGeometries(geos, false);
            if (!merged) return;
            disposables.push(merged);
            const mesh = new THREE.Mesh(merged, systemMaterials[sys]);
            mesh.frustumCulled = false;
            atlasGroup.add(mesh);
          });

          if (atlasGroup.children.length > 0) {
            fallbackGroup.visible = false;
            atlasGroup.visible = true;
          }
        } catch {
          // Keep procedural holographic fallback silently if network/abort occurs
        }
      })();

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

      // Soft 3D lighting for physical pharmaceutical capsule & depth
      scene.add(new THREE.AmbientLight(0x69d9f0, 0.55));
      const keyLight = new THREE.DirectionalLight(0xe8f4f5, 2.2);
      keyLight.position.set(2.5, 3.5, 4);
      scene.add(keyLight);
      const rimLight = new THREE.PointLight(0xa99bff, 3.0, 8);
      rimLight.position.set(1.8, -0.6, 1.4);
      scene.add(rimLight);

      // Base holographic light cone with smooth vertical gradient (no hard edge)
      const beamGeo = new THREE.CylinderGeometry(0.68, 0.94, 0.72, 48, 1, true);
      const beamMat = new THREE.ShaderMaterial({
        uniforms: { uColor: { value: new THREE.Color(0x22c7c0) } },
        vertexShader: BEAM_VERTEX,
        fragmentShader: BEAM_FRAGMENT,
        transparent: true,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const baseBeam = new THREE.Mesh(beamGeo, beamMat);
      baseBeam.position.set(0, -0.7, 0);
      stageGroup.add(baseBeam);
      disposables.push(beamGeo, beamMat);

      // Floating 3D glossy dual-tone capsule pill accent (lower right)
      const capsuleGroup = new THREE.Group();
      capsuleGroup.position.set(1.38, -0.9, 0.48);
      capsuleGroup.rotation.set(0.4, 0.25, -0.62);
      const capHalfGeo = new THREE.CapsuleGeometry(0.082, 0.12, 14, 24);
      const capCyanMat = new THREE.MeshPhysicalMaterial({
        color: 0x3ecae0,
        emissive: 0x0e4d5c,
        emissiveIntensity: 0.6,
        roughness: 0.16,
        metalness: 0.1,
        clearcoat: 1.0,
        clearcoatRoughness: 0.12,
        transparent: true,
        opacity: 0.92,
      });
      const capVioletMat = new THREE.MeshPhysicalMaterial({
        color: 0x9b8cff,
        emissive: 0x2f2566,
        emissiveIntensity: 0.65,
        roughness: 0.16,
        metalness: 0.1,
        clearcoat: 1.0,
        clearcoatRoughness: 0.12,
        transparent: true,
        opacity: 0.94,
      });
      const capTop = new THREE.Mesh(capHalfGeo, capCyanMat);
      capTop.position.y = 0.055;
      const capBot = new THREE.Mesh(capHalfGeo, capVioletMat);
      capBot.position.y = -0.055;
      capsuleGroup.add(capTop, capBot);
      stageGroup.add(capsuleGroup);
      disposables.push(capHalfGeo, capCyanMat, capVioletMat);

      // 5 Graceful S-curve Bezier data arcs from left Rx cards -> anatomical core -> right Consolidated card
      const streamDefs: StreamDef[] = [
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(-1.85, 0.78, 0.15),
            new THREE.Vector3(-0.95, 0.85, 0.35),
            new THREE.Vector3(-0.68, 0.12, 0.2),
            new THREE.Vector3(-0.08, 0.22, 0.08),
          ),
          color: 0x22c7c0,
          speed: 0.32,
          count: 14,
        },
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(-1.85, 0.08, 0.15),
            new THREE.Vector3(-1.1, 0.42, 0.38),
            new THREE.Vector3(-0.58, -0.18, 0.24),
            new THREE.Vector3(0.04, 0.16, 0.1),
          ),
          color: 0xa99bff,
          speed: 0.28,
          count: 14,
        },
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(-1.85, -0.62, 0.15),
            new THREE.Vector3(-1.05, -0.78, 0.32),
            new THREE.Vector3(-0.58, 0.18, 0.18),
            new THREE.Vector3(-0.02, -0.08, 0.08),
          ),
          color: 0xf5b94c,
          speed: 0.35,
          count: 14,
        },
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(0.12, 0.2, 0.1),
            new THREE.Vector3(0.65, 0.56, 0.32),
            new THREE.Vector3(1.22, -0.1, 0.22),
            new THREE.Vector3(1.88, 0.16, 0.08),
          ),
          color: 0x69d9f0,
          speed: 0.34,
          count: 16,
        },
        {
          curve: new THREE.CubicBezierCurve3(
            new THREE.Vector3(0.08, 0.02, 0.1),
            new THREE.Vector3(0.68, -0.4, 0.28),
            new THREE.Vector3(1.26, 0.18, 0.2),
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
        shaderMat: THREE.ShaderMaterial;
      }

      const activeStreams: ActiveStream[] = [];
      for (const def of streamDefs) {
        const tubeGeo = new THREE.TubeGeometry(def.curve, 64, 0.0055, 8, false);
        const tubeMat = new THREE.ShaderMaterial({
          uniforms: {
            uTime: { value: 0 },
            uSpeed: { value: def.speed },
            uColor: { value: new THREE.Color(def.color) },
          },
          vertexShader: STREAM_VERTEX,
          fragmentShader: STREAM_FRAGMENT,
          transparent: true,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        stageGroup.add(new THREE.Mesh(tubeGeo, tubeMat));
        disposables.push(tubeGeo, tubeMat);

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
          size: 0.062,
          transparent: true,
          opacity: 0.92,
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
          shaderMat: tubeMat,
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
        heartMat.uniforms.uTime.value = t;
        renalMat.uniforms.uTime.value = t;

        if (!prefersReduced) {
          pointer.x += (pointer.targetX - pointer.x) * 0.05;
          pointer.y += (pointer.targetY - pointer.y) * 0.05;

          bodyPivot.rotation.y = Math.sin(t * 0.35) * 0.24 + pointer.x * 0.28;
          bodyPivot.rotation.x = pointer.y * 0.08;
          bodyPivot.position.y = Math.sin(t * 1.1) * 0.02;

          // 72 bpm realistic lub-dub cardiac pulse (1.2 Hz)
          const cycle = (t * 1.2) % 1;
          const lub = Math.exp(-Math.pow((cycle - 0.14) * 14, 2));
          const dub = Math.exp(-Math.pow((cycle - 0.32) * 18, 2)) * 0.65;
          heartMat.uniforms.uPulse.value = lub + dub;

          capsuleGroup.position.y = -0.92 + Math.sin(t * 1.4) * 0.06;
          capsuleGroup.rotation.z = -0.65 + Math.sin(t * 0.8) * 0.12;

          rings[0].rotation.z = t * 0.22;
          rings[1].rotation.z = -t * 0.16;
          rings[2].rotation.z = t * 0.1;

          dust.rotation.y = t * 0.03;

          for (const stream of activeStreams) {
            stream.shaderMat.uniforms.uTime.value = t;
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
        disposed = true;
        abort.abort();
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
      aria-label="Interactive 3D BodyParts3D holographic clinical medication intelligence visualization"
    />
  );
}
