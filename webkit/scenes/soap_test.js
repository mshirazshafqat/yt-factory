// 3-second look test for Ordinary, Explained: soap molecules wrapping an oil droplet (a micelle).
import * as THREE from "three";
const N = 140, R = 0.62, C = new THREE.Vector3(0, 1.25, 0);
let heads, tails, drop, data = [];
const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0);

export async function setup({ scene }) {
  drop = new THREE.Mesh(new THREE.SphereGeometry(R, 96, 64), new THREE.MeshPhysicalMaterial({
    color: 0xffb347, roughness: 0.08, transmission: 0.55, thickness: 1.2, ior: 1.47, clearcoat: 1, clearcoatRoughness: 0.05,
    emissive: 0x552200, emissiveIntensity: 0.25 }));
  drop.position.copy(C); drop.castShadow = true; scene.add(drop);
  heads = new THREE.InstancedMesh(new THREE.SphereGeometry(0.055, 24, 16),
    new THREE.MeshPhysicalMaterial({ color: 0x38c6ff, roughness: 0.2, clearcoat: 1, emissive: 0x0a5a9a, emissiveIntensity: 0.6 }), N);
  tails = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.012, 0.018, 0.24, 10),
    new THREE.MeshStandardMaterial({ color: 0xd9d2c0, roughness: 0.45 }), N);
  heads.castShadow = tails.castShadow = true;
  scene.add(heads, tails);
  let s = 7;
  const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < N; i++) {
    // final spot: even points on the sphere; start: scattered around the scene
    const y = 1 - (2 * (i + 0.5)) / N, r = Math.sqrt(1 - y * y), a = i * 2.399963;
    const n = new THREE.Vector3(Math.cos(a) * r, y, Math.sin(a) * r);
    const start = new THREE.Vector3((rnd() - 0.5) * 6, 0.3 + rnd() * 3, (rnd() - 0.5) * 5 - 0.5);
    data.push({ n, start, delay: rnd() * 0.9, spin: rnd() * 6.28 });
  }
}

export function render(t, { camera, ease }) {
  const k = ease(Math.min(1, t / 3));
  camera.position.set(1.0 - 0.6 * k, 1.9 - 0.25 * k, 6.6 - 1.2 * k);
  camera.lookAt(C.x, C.y - 0.05, C.z);
  drop.rotation.y = t * 0.3;
  for (let i = 0; i < N; i++) {
    const d = data[i];
    const p = ease(Math.min(1, Math.max(0, (t - d.delay) / 1.6)));
    const end = d.n.clone().multiplyScalar(R + 0.2).add(C);
    const pos = d.start.clone().lerp(end, p);
    pos.y += Math.sin(t * 2 + d.spin) * 0.05 * (1 - p);
    // the tail points into the oil, the head sits outside in the water
    const dir = d.n.clone().applyAxisAngle(up, (1 - p) * d.spin * 0.6);
    q.setFromUnitVectors(up, dir);
    m4.compose(pos, q, new THREE.Vector3(1, 1, 1)); heads.setMatrixAt(i, m4);
    const tp = pos.clone().addScaledVector(dir, -0.15);
    m4.compose(tp, q, new THREE.Vector3(1, 1, 1)); tails.setMatrixAt(i, m4);
  }
  heads.instanceMatrix.needsUpdate = tails.instanceMatrix.needsUpdate = true;
}
