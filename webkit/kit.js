// YT Factory three.js scene kit (2 Jan 2027). Small helpers so every scene is a pure function of time t.
import * as THREE from "three";

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const smooth = x => { x = clamp(x); return x * x * (3 - 2 * x); };
export const ease = x => { x = clamp(x); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
/** 0 -> 1 between t0 and t1 (eased) */
export const phase = (t, t0, t1) => ease((t - t0) / (t1 - t0));
/** deterministic random numbers: same scene, same picture, every render */
export function rng(seed = 7) { let s = seed; return () => (s = (s * 16807) % 2147483647) / 2147483647; }

export const MAT = {
  water: () => new THREE.MeshPhysicalMaterial({ color: 0x7fc8ff, roughness: 0.05, transmission: 0.9, thickness: 0.6, ior: 1.33, clearcoat: 1 }),
  oil: () => new THREE.MeshPhysicalMaterial({ color: 0xffa83a, roughness: 0.1, transmission: 0.45, thickness: 1.0, ior: 1.47, clearcoat: 1, emissive: 0x4a1d00, emissiveIntensity: 0.3 }),
  head: () => new THREE.MeshPhysicalMaterial({ color: 0x38c6ff, roughness: 0.2, clearcoat: 1, emissive: 0x0a5a9a, emissiveIntensity: 0.6 }),
  tail: () => new THREE.MeshStandardMaterial({ color: 0xe8dcc4, roughness: 0.4 }),
  ceramic: () => new THREE.MeshPhysicalMaterial({ color: 0xf4f1ea, roughness: 0.25, clearcoat: 0.8 }),
  metal: (c = 0xb8bcc2) => new THREE.MeshStandardMaterial({ color: c, metalness: 0.9, roughness: 0.28 }),
  glow: (c = 0x19beff, k = 2.2) => new THREE.MeshStandardMaterial({ color: c, emissive: c, emissiveIntensity: k }),
};

/** A named group, so labels can point at it by name ("obj" in spec.shots). */
export function named(name, ...children) { const g = new THREE.Group(); g.name = name; children.forEach(c => g.add(c)); return g; }

export function mesh(name, geo, mat, { shadow = true } = {}) {
  const m = new THREE.Mesh(geo, mat); m.name = name; m.castShadow = shadow; m.receiveShadow = true; return m;
}

/** Instanced copies with a per-frame setter: set(i, position, quaternion, scale) then commit(). */
export function swarm(name, geo, mat, n) {
  const im = new THREE.InstancedMesh(geo, mat, n); im.name = name; im.castShadow = true;
  const m4 = new THREE.Matrix4(), one = new THREE.Vector3(1, 1, 1);
  im.put = (i, p, q, s) => { m4.compose(p, q || new THREE.Quaternion(), s || one); im.setMatrixAt(i, m4); };
  im.commit = () => { im.instanceMatrix.needsUpdate = true; im.computeBoundingSphere(); };
  return im;
}

/** Flow streaks (three.js twin of sk.flow.streaks): thin glowing dashes sliding along paths.
 *  Use for air, water and gas; never glowing balls. colour: air 0x73b8ff, hot 0xff5914, fuel 0xffcc33, water 0x4d99ff */
export function streaks(name, paths, colour, { count = 6, length = 0.18, width = 0.012 } = {}) {
  const curves = paths.map(p => new THREE.CatmullRomCurve3(p.map(v => new THREE.Vector3(...v))));
  const geo = new THREE.CapsuleGeometry(width, length, 4, 8); geo.rotateZ(Math.PI / 2);
  const im = swarm(name, geo, MAT.glow(colour, 2.4), curves.length * count);
  const x = new THREE.Vector3(1, 0, 0), q = new THREE.Quaternion();
  im.update = (t, on = 1, speed = 0.35) => {
    let i = 0;
    curves.forEach((c, ci) => { for (let k = 0; k < count; k++, i++) {
      const u = ((t * speed + k / count + ci * 0.137) % 1 + 1) % 1;
      q.setFromUnitVectors(x, c.getTangent(u));
      im.put(i, c.getPoint(u), q, new THREE.Vector3(on, on, on));
    } });
    im.commit();
  };
  return im;
}
