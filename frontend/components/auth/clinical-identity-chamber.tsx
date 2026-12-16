"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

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
    float flow = fract(vUv.x - uTime * uSpeed);
    float pulse = smoothstep(0.55, 0.92, flow) * smoothstep(1.0, 0.92, flow);
    float edgeFade = smoothstep(0.0, 0.1, vUv.x) * smoothstep(1.0, 0.9, vUv.x);
    vec3 col = mix(uColor, vec3(0.92, 0.99, 1.0), pulse * 0.6);
    gl_FragColor = vec4(col * (1.1 + pulse * 0.8), clamp((0.22 + pulse * 1.2) * edgeFade, 0.0, 0.95));
  }
`;

function createRxCardTexture(accentHex: string): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 320;
  const ctx = canvas.getContext("2d")!;

  ctx.clearRect(0, 0, 256, 320);
  const grad = ctx.createLinearGradient(0, 0, 256, 320);
  grad.addColorStop(0, "rgba(18, 60, 70, 0.72)");
  grad.addColorStop(1, "rgba(6, 19, 28, 0.85)");
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.roundRect(8, 8, 240, 304, 20);
  ctx.fill();

  ctx.strokeStyle = accentHex;
  ctx.lineWidth = 3;
  ctx.stroke();

  // Rx symbol
  ctx.fillStyle = "#E8F4F5";
  ctx.font = "bold 54px sans-serif";
  ctx.fillText("Rx", 30, 82);

  // Prescription lines
  ctx.fillStyle = "rgba(105, 217, 240, 0.45)";
  ctx.fillRect(30, 124, 150, 10);
  ctx.fillStyle = "rgba(139, 169, 184, 0.35)";
  ctx.fillRect(30, 158, 185, 9);
  ctx.fillRect(30, 190, 130, 9);
  ctx.fillStyle = accentHex;
  ctx.globalAlpha = 0.5;
  ctx.fillRect(30, 232, 95, 10);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createShieldShape(): THREE.Shape {
  const s = new THREE.Shape();
  s.moveTo(0, 0.85);
  s.bezierCurveTo(0.45, 0.8, 0.72, 0.65, 0.72, 0.58);
  s.bezierCurveTo(0.72, -0.05, 0.46, -0.58, 0, -0.88);
  s.bezierCurveTo(-0.46, -0.58, -0.72, -0.05, -0.72, 0.58);
  s.bezierCurveTo(-0.72, 0.65, -0.45, 0.8, 0, 0.85);
  return s;
}

export function ClinicalIdentityChamber({
  mode,
  focusedField,
  submitting,
  typingTick = 0,
}: {
  mode: "login" | "signup";
  focusedField: "none" | "name" | "email" | "password";
  submitting: boolean;
  typingTick?: number;
}) {
  const mountRef = useRef<HTMLDivElement>(null);
  const stateRef = useRef({ mode, focusedField, submitting, typingTick });
  const pulseEnergyRef = useRef(0);
  if (stateRef.current.typingTick !== typingTick) {
    pulseEnergyRef.current = 1.0;
  }
  stateRef.current = { mode, focusedField, submitting, typingTick };

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const width = Math.max(container.clientWidth, 320);
    const height = Math.max(container.clientHeight, 240);

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        alpha: true,
        antialias: true,
        powerPreference: "high-performance",
      });
    } catch {
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    renderer.setSize(width, height);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const disposables: Array<{ dispose: () => void }> = [];

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(36, width / height, 0.1, 50);
    camera.position.set(0, 0.12, 5.4);

    scene.add(new THREE.AmbientLight(0x69d9f0, 0.7));
    const keyLight = new THREE.DirectionalLight(0xe8f4f5, 2.2);
    keyLight.position.set(2.5, 3, 4);
    scene.add(keyLight);
    const cyanLight = new THREE.PointLight(0x22c7c0, 3.2, 14);
    cyanLight.position.set(1.2, 0.3, 2.4);
    scene.add(cyanLight);
    const violetLight = new THREE.PointLight(0xa99bff, 2.6, 14);
    violetLight.position.set(-1.8, -0.4, 2.0);
    scene.add(violetLight);

    const root = new THREE.Group();
    scene.add(root);

    // 1. Three angled glowing Rx glass cards on the left
    const rxSpecs = [
      { pos: [-2.15, -0.1, 0.65], rotY: 0.42, color: "#22C7C0", scale: 0.92 },
      { pos: [-1.52, 0.18, 0.12], rotY: 0.38, color: "#69D9F0", scale: 0.8 },
      { pos: [-0.95, 0.42, -0.35], rotY: 0.34, color: "#A99BFF", scale: 0.68 },
    ];
    const rxCards: THREE.Mesh[] = [];
    const rxGeo = new THREE.PlaneGeometry(0.95, 1.2);
    disposables.push(rxGeo);

    for (const spec of rxSpecs) {
      const tex = createRxCardTexture(spec.color);
      const mat = new THREE.MeshBasicMaterial({
        map: tex,
        transparent: true,
        opacity: 0.92,
        side: THREE.DoubleSide,
      });
      const mesh = new THREE.Mesh(rxGeo, mat);
      mesh.position.set(spec.pos[0]!, spec.pos[1]!, spec.pos[2]!);
      mesh.rotation.y = spec.rotY;
      mesh.scale.setScalar(spec.scale);
      root.add(mesh);
      rxCards.push(mesh);
      disposables.push(tex, mat);
    }

    // 2. Central Glowing Clinical Verification Shield (right-center)
    const shieldGroup = new THREE.Group();
    shieldGroup.position.set(1.05, 0.08, 0.15);
    root.add(shieldGroup);

    const shieldShape = createShieldShape();
    const shieldGeo = new THREE.ExtrudeGeometry(shieldShape, {
      depth: 0.08,
      bevelEnabled: true,
      bevelThickness: 0.03,
      bevelSize: 0.025,
      bevelSegments: 3,
    });
    shieldGeo.center();
    const shieldMat = new THREE.MeshPhysicalMaterial({
      color: 0x22c7c0,
      emissive: 0x165e6b,
      emissiveIntensity: 0.85,
      roughness: 0.14,
      metalness: 0.18,
      clearcoat: 1.0,
      transparent: true,
      opacity: 0.84,
    });
    const shieldMesh = new THREE.Mesh(shieldGeo, shieldMat);
    shieldGroup.add(shieldMesh);
    disposables.push(shieldGeo, shieldMat);

    // Shield luminous rim
    const shieldEdgesGeo = new THREE.EdgesGeometry(shieldGeo, 25);
    const shieldEdgesMat = new THREE.LineBasicMaterial({
      color: 0x69d9f0,
      transparent: true,
      opacity: 0.85,
    });
    const shieldEdges = new THREE.LineSegments(shieldEdgesGeo, shieldEdgesMat);
    shieldGroup.add(shieldEdges);
    disposables.push(shieldEdgesGeo, shieldEdgesMat);

    // Glowing checkmark inside shield
    const checkPoints = [
      new THREE.Vector3(-0.24, -0.02, 0.08),
      new THREE.Vector3(-0.06, -0.2, 0.08),
      new THREE.Vector3(0.28, 0.2, 0.08),
    ];
    const checkCurve = new THREE.CatmullRomCurve3(checkPoints);
    const checkGeo = new THREE.TubeGeometry(checkCurve, 24, 0.042, 8, false);
    const checkMat = new THREE.MeshBasicMaterial({ color: 0xe8f4f5 });
    const checkMesh = new THREE.Mesh(checkGeo, checkMat);
    shieldGroup.add(checkMesh);
    disposables.push(checkGeo, checkMat);

    // Pedestal rings below shield
    const ringGeo1 = new THREE.RingGeometry(0.68, 0.72, 64);
    const ringGeo2 = new THREE.RingGeometry(0.95, 0.975, 64);
    const ringMat1 = new THREE.MeshBasicMaterial({
      color: 0x22c7c0,
      transparent: true,
      opacity: 0.7,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
    });
    const ringMat2 = new THREE.MeshBasicMaterial({
      color: 0xa99bff,
      transparent: true,
      opacity: 0.42,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
    });
    const ring1 = new THREE.Mesh(ringGeo1, ringMat1);
    ring1.rotation.x = Math.PI / 2;
    ring1.position.set(1.05, -0.96, 0.15);
    const ring2 = new THREE.Mesh(ringGeo2, ringMat2);
    ring2.rotation.x = Math.PI / 2;
    ring2.position.set(1.05, -0.98, 0.15);
    root.add(ring1, ring2);
    disposables.push(ringGeo1, ringGeo2, ringMat1, ringMat2);

    // 3. Flowing energy ribbons from Rx cards into the Shield
    const streamCurves = [
      {
        curve: new THREE.CubicBezierCurve3(
          new THREE.Vector3(-1.7, -0.1, 0.55),
          new THREE.Vector3(-0.7, -0.35, 0.4),
          new THREE.Vector3(0.15, -0.1, 0.25),
          new THREE.Vector3(0.45, 0.05, 0.15),
        ),
        color: 0x22c7c0,
        speed: 0.42,
      },
      {
        curve: new THREE.CubicBezierCurve3(
          new THREE.Vector3(-1.15, 0.18, 0.12),
          new THREE.Vector3(-0.35, 0.05, 0.25),
          new THREE.Vector3(0.2, 0.14, 0.2),
          new THREE.Vector3(0.45, 0.12, 0.15),
        ),
        color: 0x69d9f0,
        speed: 0.36,
      },
      {
        curve: new THREE.CubicBezierCurve3(
          new THREE.Vector3(-0.65, 0.4, -0.25),
          new THREE.Vector3(-0.1, 0.32, 0.05),
          new THREE.Vector3(0.25, 0.22, 0.15),
          new THREE.Vector3(0.45, 0.18, 0.15),
        ),
        color: 0xa99bff,
        speed: 0.48,
      },
    ];

    const streamMats: THREE.ShaderMaterial[] = [];
    for (const sc of streamCurves) {
      const geo = new THREE.TubeGeometry(sc.curve, 44, 0.015, 8, false);
      const mat = new THREE.ShaderMaterial({
        uniforms: {
          uTime: { value: 0 },
          uSpeed: { value: sc.speed },
          uColor: { value: new THREE.Color(sc.color) },
        },
        vertexShader: STREAM_VERTEX,
        fragmentShader: STREAM_FRAGMENT,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      root.add(new THREE.Mesh(geo, mat));
      streamMats.push(mat);
      disposables.push(geo, mat);
    }

    // 4. Two glossy 3D dual-tone capsule pills
    const capGeo = new THREE.CapsuleGeometry(0.075, 0.11, 12, 20);
    const capCyanMat = new THREE.MeshPhysicalMaterial({
      color: 0x3ecae0,
      emissive: 0x0e4d5c,
      emissiveIntensity: 0.6,
      roughness: 0.15,
      clearcoat: 1.0,
    });
    const capVioletMat = new THREE.MeshPhysicalMaterial({
      color: 0x9b8cff,
      emissive: 0x2f2566,
      emissiveIntensity: 0.65,
      roughness: 0.15,
      clearcoat: 1.0,
    });
    disposables.push(capGeo, capCyanMat, capVioletMat);

    const makeCapsule = (x: number, y: number, z: number, rz: number, scale: number) => {
      const g = new THREE.Group();
      const top = new THREE.Mesh(capGeo, capCyanMat);
      top.position.y = 0.05;
      const bot = new THREE.Mesh(capGeo, capVioletMat);
      bot.position.y = -0.05;
      g.add(top, bot);
      g.position.set(x, y, z);
      g.rotation.set(0.35, 0.2, rz);
      g.scale.setScalar(scale);
      root.add(g);
      return g;
    };
    const capsule1 = makeCapsule(2.05, 0.55, 0.3, -0.6, 1.0);
    const capsule2 = makeCapsule(0.22, -0.52, 0.4, 0.75, 0.72);

    // 5. Ambient floating dust particles
    const pCount = 70;
    const pPos = new Float32Array(pCount * 3);
    for (let i = 0; i < pCount; i++) {
      pPos[i * 3] = (Math.random() - 0.5) * 5.8;
      pPos[i * 3 + 1] = (Math.random() - 0.5) * 2.4;
      pPos[i * 3 + 2] = (Math.random() - 0.5) * 1.6;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
    const pMat = new THREE.PointsMaterial({
      color: 0x69d9f0,
      size: 0.032,
      transparent: true,
      opacity: 0.55,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const dust = new THREE.Points(pGeo, pMat);
    scene.add(dust);
    disposables.push(pGeo, pMat);

    const resizeObserver = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const w = Math.max(entry.contentRect.width, 280);
      const h = Math.max(entry.contentRect.height, 200);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
    resizeObserver.observe(container);

    const startTime = performance.now() * 0.001;
    let rafId = 0;

    const renderFrame = () => {
      rafId = requestAnimationFrame(renderFrame);
      if (document.hidden) return;

      const t = performance.now() * 0.001 - startTime;
      const { mode: curMode, focusedField: curFocus, submitting: curBusy } =
        stateRef.current;

      pulseEnergyRef.current *= 0.94;
      const energy = pulseEnergyRef.current;
      const speedMult = curBusy ? 2.4 : curFocus !== "none" ? 1.55 + energy * 1.1 : 1.0;

      if (!reducedMotion) {
        for (const m of streamMats) {
          m.uniforms.uTime.value = t * speedMult;
        }

        rxCards.forEach((card, i) => {
          card.position.y += Math.sin(t * 1.3 + i * 1.1) * 0.0008;
        });

        const targetRotY = curMode === "signup" ? -0.35 : 0.08;
        shieldGroup.rotation.y +=
          (targetRotY + Math.sin(t * 0.9) * 0.14 + energy * 0.18 - shieldGroup.rotation.y) *
          0.08;
        shieldGroup.position.y = 0.08 + Math.sin(t * 1.5) * 0.035;
        shieldGroup.scale.setScalar(1 + energy * 0.08);
        shieldMat.emissiveIntensity = 0.85 + energy * 0.9 + (curFocus !== "none" ? 0.25 : 0);

        capsule1.position.y = 0.55 + Math.sin(t * 1.4) * 0.06;
        capsule1.rotation.z = -0.6 + Math.sin(t * 0.8) * 0.12 + energy * 0.2;
        capsule2.position.y = -0.52 + Math.cos(t * 1.6) * 0.05;

        ring1.rotation.z = t * (0.25 + energy * 0.45);
        ring2.rotation.z = -t * (0.18 + energy * 0.35);
        dust.rotation.y = t * 0.025;
      }

      renderer.render(scene, camera);
    };

    if (reducedMotion) {
      renderer.render(scene, camera);
    } else {
      rafId = requestAnimationFrame(renderFrame);
    }

    return () => {
      cancelAnimationFrame(rafId);
      resizeObserver.disconnect();
      for (const d of disposables) d.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, []);

  return (
    <div
      ref={mountRef}
      className="h-[200px] w-full select-none xl:h-[220px]"
      aria-label="Interactive 3D clinical identity verification chamber"
    />
  );
}
