import * as THREE from 'three';
import { COMPONENTS, componentById, asNumber } from '../../features/twin/turbineCatalog';

const TAU = Math.PI * 2;
const metal = (color, opts = {}) => new THREE.MeshStandardMaterial({color, metalness: .65, roughness: .38, ...opts});
function cylinder(group, radius1, radius2, height, x, material, open = false, thetaStart = 0, thetaLength = TAU) {
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius1, radius2, height, 48, 1, open, thetaStart, thetaLength), material);
  mesh.rotation.z = -Math.PI / 2;
  mesh.position.x = x;
  group.add(mesh);
  return mesh;
}
function ring(group, x, radius, thickness, material) {
  const mesh = new THREE.Mesh(new THREE.TorusGeometry(radius, thickness, 10, 64), material);
  mesh.rotation.y = Math.PI / 2;
  mesh.position.x = x;
  group.add(mesh);
}
function bladeStage(group, x, radius, count, color) {
  const mat = metal(color);
  cylinder(group, radius * .35, radius * .35, .18, x, metal('#75878e'));
  const bladeGeometry = new THREE.BoxGeometry(.23, radius * .64, .11);
  for (let i = 0; i < count; i++) {
    const angle = i * TAU / count;
    const holder = new THREE.Group();
    holder.position.x = x;
    holder.rotation.x = angle;
    const blade = new THREE.Mesh(bladeGeometry, mat);
    blade.position.y = radius * .65;
    blade.rotation.x = .21;
    blade.rotation.z = -.19;
    holder.add(blade);
    group.add(holder);
  }
  ring(group, x, radius, .028, metal('#9eb1bb'));
}
function shell(group, r1, r2, width, material) {
  const casing = cylinder(group, r1, r2, width, 0, material, true);
  casing.userData.shell = true;
  // Rear half only, opening the rotor assembly. Full shell is shown only in solid view.
  const cutaway = cylinder(group, r1, r2, width, 0, material, true, Math.PI / 2, Math.PI);
  cutaway.userData.cutaway = true;
  ring(group, -width / 2, r2, .065, metal('#9eafb8'));
  ring(group, width / 2, r1, .065, metal('#9eafb8'));
}
export function createTurbineScene() {
  const root = new THREE.Group();
  root.name = 'SGT-400 class — schematic twin-shaft assembly';
  const groups = {};
  for (const part of COMPONENTS) {
    const group = new THREE.Group();
    group.name = part.name;
    group.userData.componentId = part.id;
    group.position.x = part.x;
    root.add(group);
    groups[part.id] = group;
    const material = metal(part.color, {side: THREE.DoubleSide});
    if (part.id === 'inlet') {
      shell(group, 1.12, 1.38, 1.1, material);
      bladeStage(group, .13, 1.15, 20, '#b8ced5');
    } else if (part.group === 'compressor') {
      const rear = part.id === 'comp2';
      shell(group, rear ? .82 : 1.04, rear ? 1.04 : 1.25, 1.65, material);
      for (let i = 0; i < 5; i++) bladeStage(group, -.65 + .32 * i, (rear ? 1 : 1.20) - .036 * i, 18 + i * 2, part.color);
    } else if (part.id === 'combustion') {
      shell(group, 1.45, 1.45, 1.45, material);
      cylinder(group, .62, .75, 1.5, 0, metal('#888d94'));
      for (let i = 0; i < 6; i++) {
        const angle = i * TAU / 6;
        const can = new THREE.Mesh(new THREE.CylinderGeometry(.26, .36, 1.3, 24), metal('#b68b55'));
        can.rotation.z = -Math.PI / 2;
        can.position.set(0, Math.cos(angle) * 1.03, Math.sin(angle) * 1.03);
        group.add(can);
      }
    } else if (part.group === 'turbine') {
      shell(group, 1.28, 1.16, 1.4, material);
      bladeStage(group, -.34, 1.12, 20, '#b1b7be');
      bladeStage(group, .34, 1.21, 24, '#8696a3');
    } else if (part.id === 'exhaust') {
      shell(group, 1.45, 1.08, 1.55, material);
      cylinder(group, .29, .49, 1.35, 0, metal('#536674'));
    } else if (part.id === 'shaft') {
      // Distinct coaxial assemblies; no claim of exact OEM dimensions.
      cylinder(group, .22, .22, 8.3, -1.7, material);
      cylinder(group, .32, .32, 4.05, 3.8, metal('#b0c4d2'));
      for (const x of [-5.3, .9, 3.4, 5.6]) ring(group, x, .34, .08, metal('#98a9b7'));
    } else if (part.id === 'bearings') {
      for (const x of [-4.8, 1.1, 4.6]) {
        ring(group, x, .45, .16, material);
        ring(group, x, .29, .05, metal('#70818e'));
      }
    }
    group.traverse(child => {
      if (!child.isMesh) return;
      // Clone materials for independent highlight / temperature treatment.
      child.material = child.material.clone();
      child.userData.baseColor = child.material.color.getHex();
      child.userData.componentId = part.id;
    });
  }
  return { root, groups };
}
export function updateTurbineScene(groups, {mode = 'exploded', explosion = .65, focus = 'all', selected, heatMap = false, dvr = null} = {}) {
  const spread = mode === 'exploded' ? explosion : 0;
  for (const part of COMPONENTS) {
    const group = groups[part.id];
    const offset = part.offset || [part.x * .62, 0, 0];
    group.position.set(part.x + offset[0] * spread, offset[1] * spread, offset[2] * spread);
    group.visible = focus === 'all' || focus === part.id || focus === part.group;
    const selectedPart = part.id === selected;
    group.traverse(child => {
      if (!child.isMesh) return;
      if (child.userData.shell) child.visible = mode === 'solid' || mode === 'full' || mode === 'wireframe';
      if (child.userData.cutaway) child.visible = mode === 'cutaway' || mode === 'exploded';
      child.material.wireframe = mode === 'wireframe';
      const translucent = Boolean(child.userData.shell && mode === 'full');
      child.material.transparent = translucent;
      child.material.opacity = translucent ? .27 : 1;
      child.material.depthWrite = !translucent;
      child.material.color.setHex(child.userData.baseColor);
      // Measured generic channel only — do not invent temperatures for turbine stages.
      const tempTag = part.tags.find(t => t.startsWith('Temperature'));
      const temp = tempTag && asNumber(dvr?.[tempTag]);
      if (heatMap && temp != null && tempTag) {
        child.material.color.setHSL(.62 * (1 - THREE.MathUtils.clamp(temp / 1000, 0, 1)), .78, .49);
      }
      child.material.emissive.set(selectedPart ? '#4bc7df' : '#000000');
      child.material.emissiveIntensity = selectedPart ? .25 : 0;
    });
  }
}
export function disposeTurbine(root) {
  const geometries = new Set(), materials = new Set();
  root.traverse(child => {
    if (child.geometry) geometries.add(child.geometry);
    if (child.material) materials.add(child.material);
  });
  geometries.forEach(g => g.dispose());
  materials.forEach(m => m.dispose());
}
export function pickComponent(raycaster, camera, root, x, y) {
  raycaster.setFromCamera(new THREE.Vector2(x,y), camera);
  const result = raycaster.intersectObject(root,true).find(hit => {
    let obj = hit.object;
    while (obj) { if (!obj.visible) return false; obj = obj.parent; }
    return componentById(hit.object.userData.componentId);
  });
  return result?.object.userData.componentId || null;
}
