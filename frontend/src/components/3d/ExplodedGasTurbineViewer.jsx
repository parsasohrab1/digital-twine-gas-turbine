import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const STATUS_COLORS = {
  normal: '#27b6a1',
  warning: '#e6a23c',
  critical: '#e05252',
  unknown: '#7890a6',
};

const PARTS = [
  { id: 'inlet', label: 'Inlet / IGV', x: -3.75 },
  { id: 'compressor', label: 'Compressor', x: -2.35 },
  { id: 'combustion', label: 'Combustor', x: -0.35 },
  { id: 'turbine', label: 'Turbine stages', x: 1.65 },
  { id: 'exhaust', label: 'Exhaust', x: 3.45 },
  { id: 'bearings', label: 'Bearings', x: 0 },
];

function makeMaterial(color, metalness = 0.72, roughness = 0.28) {
  return new THREE.MeshStandardMaterial({
    color,
    metalness,
    roughness,
    emissive: color,
    emissiveIntensity: 0.08,
  });
}

function addCylinder(group, radiusTop, radiusBottom, length, color, x = 0) {
  const geometry = new THREE.CylinderGeometry(radiusTop, radiusBottom, length, 48, 1);
  const mesh = new THREE.Mesh(geometry, makeMaterial(color));
  mesh.rotation.z = -Math.PI / 2;
  mesh.position.x = x;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.userData.componentId = group.userData.componentId;
  group.add(mesh);
  return mesh;
}

function addRing(group, radius, tube, color, x = 0) {
  const mesh = new THREE.Mesh(
    new THREE.TorusGeometry(radius, tube, 12, 64),
    makeMaterial(color),
  );
  mesh.rotation.y = Math.PI / 2;
  mesh.position.x = x;
  mesh.userData.componentId = group.userData.componentId;
  group.add(mesh);
  return mesh;
}

function addBladeRing(group, radius, count, color, x = 0) {
  const material = makeMaterial(color, 0.86, 0.22);
  for (let i = 0; i < count; i += 1) {
    const angle = (i / count) * Math.PI * 2;
    const blade = new THREE.Mesh(
      new THREE.BoxGeometry(0.12, 0.09, radius * 0.9),
      material,
    );
    blade.position.set(
      x,
      Math.cos(angle) * radius * 0.53,
      Math.sin(angle) * radius * 0.53,
    );
    blade.rotation.x = angle;
    blade.castShadow = true;
    blade.userData.componentId = group.userData.componentId;
    group.add(blade);
  }
}

function buildPart(scene, part, status) {
  const group = new THREE.Group();
  group.userData.componentId = part.id;
  group.userData.baseX = part.x;
  group.userData.label = part.label;
  const color = STATUS_COLORS[status] || STATUS_COLORS.unknown;
  const steel = '#71869a';
  const darkSteel = '#34495b';

  if (part.id === 'inlet') {
    addCylinder(group, 0.82, 0.72, 0.48, steel);
    addRing(group, 0.79, 0.07, color, -0.22);
    addRing(group, 0.72, 0.045, darkSteel, 0.22);
    addBladeRing(group, 0.68, 18, color);
  } else if (part.id === 'compressor') {
    const shell = new THREE.Mesh(new THREE.CylinderGeometry(0.94, 0.78, 1.05, 48, 1, true, Math.PI * 0.65, Math.PI * 1.3), makeMaterial(darkSteel));
    shell.rotation.z = -Math.PI / 2;
    shell.material.side = THREE.DoubleSide;
    group.add(shell);
    const rotor = new THREE.Group(); rotor.userData.componentId = part.id; rotor.userData.rotor = true;
    group.add(rotor);
    addCylinder(rotor, 0.24, 0.24, 1.16, steel);
    [-0.43, -0.14, 0.15, 0.43].forEach((x, i) => {
      addRing(group, 0.78 - i * 0.025, 0.035, color, x);
      addBladeRing(rotor, 0.7 - i * 0.035, 16 + i * 2, steel, x);
    });
  } else if (part.id === 'combustion') {
    addCylinder(group, 0.9, 0.9, 1.0, darkSteel);
    addRing(group, 0.88, 0.075, color, -0.42);
    addRing(group, 0.88, 0.075, color, 0.42);
    for (let i = 0; i < 8; i += 1) {
      const angle = (i / 8) * Math.PI * 2;
      const can = new THREE.Mesh(
        new THREE.CylinderGeometry(0.13, 0.13, 0.7, 20),
        makeMaterial('#c17b43', 0.5, 0.38),
      );
      can.rotation.z = -Math.PI / 2;
      can.position.set(0, Math.cos(angle) * 0.56, Math.sin(angle) * 0.56);
      can.userData.componentId = part.id;
      group.add(can);
    }
  } else if (part.id === 'turbine') {
    [-0.48, 0, 0.48].forEach((x, i) => {
      addCylinder(group, 0.76 - i * 0.07, 0.76 - i * 0.07, 0.2, darkSteel, x);
      addRing(group, 0.74 - i * 0.07, 0.045, color, x);
      addBladeRing(group, 0.66 - i * 0.07, 14 - i * 2, steel, x);
    });
    addCylinder(group, 0.8, 0.66, 1.35, darkSteel);
  } else if (part.id === 'exhaust') {
    addCylinder(group, 0.78, 0.5, 0.95, steel);
    addRing(group, 0.76, 0.06, color, -0.4);
    addRing(group, 0.5, 0.05, darkSteel, 0.43);
  } else if (part.id === 'bearings') {
    [-2.75, 2.75].forEach((x) => {
      const bearing = new THREE.Group();
      bearing.position.x = x;
      const outer = new THREE.Mesh(
        new THREE.TorusGeometry(0.48, 0.16, 18, 48),
        makeMaterial(color),
      );
      outer.rotation.y = Math.PI / 2;
      outer.userData.componentId = part.id;
      bearing.add(outer);
      const inner = new THREE.Mesh(
        new THREE.TorusGeometry(0.28, 0.055, 12, 40),
        makeMaterial(steel),
      );
      inner.rotation.y = Math.PI / 2;
      inner.userData.componentId = part.id;
      bearing.add(inner);
      bearing.userData.componentId = part.id;
      group.add(bearing);
    });
  }

  group.position.x = part.x;
  group.traverse((child) => {
    if (child.isMesh) {
      child.userData.componentId = part.id;
      child.castShadow = true;
      child.receiveShadow = true;
    }
  });
  scene.add(group);
  return group;
}

export default function ExplodedGasTurbineViewer({
  componentStates = {},
  selectedComponent,
  onComponentSelect,
  exploded = 0.72,
  height = 480,
  rotating = false,
}) {
  const hostRef = useRef(null);
  const partsRef = useRef([]);
  const selectedRef = useRef(selectedComponent);
  const stateRef = useRef(componentStates);
  const explodedRef = useRef(exploded);
  const rotationRef = useRef(rotating);
  const selectRef = useRef(onComponentSelect);
  useEffect(() => { rotationRef.current = rotating; }, [rotating]);
  useEffect(() => { selectRef.current = onComponentSelect; }, [onComponentSelect]);

  useEffect(() => { selectedRef.current = selectedComponent; }, [selectedComponent]);
  useEffect(() => { stateRef.current = componentStates; }, [componentStates]);
  useEffect(() => { explodedRef.current = exploded; }, [exploded]);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return undefined;

    let renderer;
    let frameId;
    let resizeObserver;
    let controls;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#081522');
    scene.fog = new THREE.Fog('#081522', 13, 28);

    const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
    camera.position.set(8.5, 6.4, 10.5);

    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    } catch {
      host.dataset.webgl = 'unavailable';
      return undefined;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.8));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    host.appendChild(renderer.domElement);
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    renderer.domElement.style.display = 'block';
    renderer.domElement.setAttribute('aria-label', 'Interactive exploded 3D gas turbine model');

    scene.add(new THREE.HemisphereLight('#d8e8f5', '#142536', 2.0));
    const keyLight = new THREE.DirectionalLight('#ffffff', 3.2);
    keyLight.position.set(4, 8, 7);
    keyLight.castShadow = true;
    scene.add(keyLight);
    const rimLight = new THREE.PointLight('#36b9b0', 24, 18);
    rimLight.position.set(-5, 2, -4);
    scene.add(rimLight);

    const grid = new THREE.GridHelper(16, 32, '#294256', '#182d40');
    grid.position.y = -1.25;
    scene.add(grid);

    const shaft = new THREE.Mesh(
      new THREE.CylinderGeometry(0.13, 0.13, 8.7, 32),
      makeMaterial('#b6c6d2', 0.92, 0.2),
    );
    shaft.rotation.z = -Math.PI / 2;
    shaft.castShadow = true;
    shaft.userData.componentId = 'shaft';
    scene.add(shaft);

    const parts = PARTS.map((part) =>
      buildPart(scene, part, stateRef.current[part.id]?.status || 'unknown'),
    );
    partsRef.current = parts;

    controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.06;
    controls.minDistance = 6;
    controls.maxDistance = 22;
    controls.target.set(0, 0, 0);
    controls.update();

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    const handleClick = (event) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(scene.children, true);
      const hit = hits.find((item) => item.object.userData.componentId);
      if (hit && selectRef.current) selectRef.current(hit.object.userData.componentId);
    };
    renderer.domElement.addEventListener('click', handleClick);

    const resize = () => {
      const width = Math.max(host.clientWidth, 320);
      const heightPx = Math.max(host.clientHeight, 280);
      camera.aspect = width / heightPx;
      camera.updateProjectionMatrix();
      renderer.setSize(width, heightPx, false);
    };
    resizeObserver = new ResizeObserver(resize);
    resizeObserver.observe(host);
    resize();

    let last = performance.now();
    const animate = () => {
      const now = performance.now(); const dt = Math.min((now-last)/1000, 0.05); last=now;
      frameId = requestAnimationFrame(animate);
      const amount = explodedRef.current;
      parts.forEach((group, index) => {
        const centeredIndex = index - (parts.length - 1) / 2;
        group.position.x = group.userData.baseX + centeredIndex * amount * 0.34;
        const selected = group.userData.componentId === selectedRef.current;
        group.scale.setScalar(selected ? 1.09 : 1);
        shaft.material.emissive.set(selectedRef.current === 'shaft' ? '#f4c56a' : STATUS_COLORS.unknown);
        const state = stateRef.current[group.userData.componentId]?.status || 'unknown';
        const color = STATUS_COLORS[state] || STATUS_COLORS.unknown;
        group.traverse((child) => {
          if (child.userData.rotor && rotationRef.current) child.rotation.x += dt * 3;
          if (child.isMesh && child.material?.emissive) {
            child.material.emissive.set(selected ? '#f4c56a' : color);
            child.material.emissiveIntensity = selected ? 0.48 : 0.09;
          }
        });
      });
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(frameId);
      resizeObserver?.disconnect();
      renderer.domElement.removeEventListener('click', handleClick);
      controls?.dispose();
      scene.traverse((object) => {
        if (object.isMesh) {
          object.geometry?.dispose();
          if (Array.isArray(object.material)) object.material.forEach((m) => m.dispose());
          else object.material?.dispose();
        }
      });
      renderer.dispose();
      renderer.domElement.remove();
      partsRef.current = [];
    };
  }, []);

  return (
    <div
      ref={hostRef}
      style={{
        width: '100%',
        height,
        minHeight: 280,
        overflow: 'hidden',
        borderRadius: 12,
        background: 'radial-gradient(ellipse at 50% 35%, #183148 0%, #081522 72%)',
      }}
    />
  );
}
