// 3-second look test for Inside the Machine: the same CC BY turbo model as the Blender pilot.
// "Basic Turbo Charger" by Angus Whitburn (Sketchfab, CC BY 4.0)
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
let root, spinners = [], centre = new THREE.Vector3(), size = 1;

export async function setup({ scene }) {
  const g = await new GLTFLoader().loadAsync("/a/models/basic_turbo_charger.glb");
  root = g.scene;
  const box = new THREE.Box3().setFromObject(root), sz = box.getSize(new THREE.Vector3());
  const s = 2.2 / Math.max(sz.x, sz.y, sz.z); root.scale.setScalar(s);
  root.updateMatrixWorld(true);
  const b2 = new THREE.Box3().setFromObject(root);
  root.position.set(-(b2.min.x + b2.max.x) / 2, -b2.min.y + 0.02, -(b2.min.z + b2.max.z) / 2);
  root.updateMatrixWorld(true);
  // The GLB's lambert materials arrive matte: make them cast metal, as the real part is.
  root.traverse(o => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; const m = o.material;
    if (m) { m.metalness = /bolt|clip|flange/i.test(o.name) ? 0.6 : 0.85; m.roughness = /exhaust_housing/i.test(o.name) ? 0.55 : 0.28; m.envMapIntensity = 1.6; m.needsUpdate = true; } } });
  scene.add(root);
  new THREE.Box3().setFromObject(root).getCenter(centre); size = 2.2;
  const names = []; root.traverse(o => names.push(o.name));
  console.log("nodes: " + names.filter(Boolean).slice(0, 40).join(", "));
  const wheels = []; root.traverse(o => { if (/_turbine$/i.test(o.name) && o.children.length + (o.isMesh ? 1 : 0)) wheels.push(o); });
  const top = wheels.filter(w => !wheels.some(p => p !== w && isAncestor(p, w)));
  const cs = top.map(w => new THREE.Box3().setFromObject(w).getCenter(new THREE.Vector3()));
  const axis = cs.length >= 2 ? cs[1].clone().sub(cs[0]).normalize() : new THREE.Vector3(1, 0, 0);
  top.forEach((w, i) => {
    const pivot = new THREE.Object3D(); pivot.position.copy(cs[i]); scene.add(pivot); pivot.attach(w);
    spinners.push({ pivot, axis });
  });
  console.log("spinning " + top.map(w => w.name).join(", "));
}
function isAncestor(a, b) { for (let p = b.parent; p; p = p.parent) if (p === a) return true; return false; }

export function render(t, { camera, ease }) {
  const k = ease(Math.min(1, t / 3));
  camera.position.set(centre.x + 4.2 - 0.8 * k, centre.y + 2.0 - 0.3 * k, centre.z + 8.2 - 1.2 * k);
  camera.fov = 32; camera.updateProjectionMatrix();
  camera.lookAt(centre);
  for (const s of spinners) s.pivot.quaternion.setFromAxisAngle(s.axis, t * 14);
}
