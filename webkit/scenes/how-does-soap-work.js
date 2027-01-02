// How Does Soap Work? (three.js, 2 Jan 2027). Y is up. Timeline in scene seconds:
//  0  grease on a plate, water beads roll off       (hook)
//  5  one soap molecule: water-loving head           (reveal the inside)
// 10  its tail sinks into the grease                 (the hidden link)
// 15  many tails wrap the grease into a ball         (best shot)
// 22  water pulls on the heads, balls rinse away     (follow it through)
// 28  clean plate, one ball drifting off             (payoff)
import * as THREE from "three";
import { MAT, named, mesh, swarm, streaks, phase, rng, clamp } from "../kit.js";

const up = new THREE.Vector3(0, 1, 0), Q = new THREE.Quaternion(), V = new THREE.Vector3();
const PLATE = () => new THREE.MeshPhysicalMaterial({ color: 0x5f6b78, roughness: 0.3, clearcoat: 0.7, clearcoatRoughness: 0.15 });
let plate, grease, drops, mol, heads, tails, flow, balls = [];
const N = 90, GC = new THREE.Vector3(0, 0.34, 0), GR = 0.42;
const MOL = new THREE.Vector3(14, 3.2, 0);          // close-up set for one molecule

export async function setup({ scene }) {
  // plate with a grease blob
  plate = mesh("SOAP_Plate", new THREE.CylinderGeometry(1.6, 1.4, 0.12, 96), PLATE());
  plate.position.y = 0.06;
  const lip = mesh("SOAP_PlateLip", new THREE.TorusGeometry(1.58, 0.05, 16, 96), PLATE()); lip.rotation.x = Math.PI / 2; lip.position.y = 0.13;
  grease = mesh("SOAP_Grease", new THREE.SphereGeometry(GR, 64, 48), MAT.oil());
  grease.scale.set(1.5, 0.55, 1.2); grease.position.copy(GC);
  scene.add(named("SOAP_PlateSet", plate, lip), grease);
  // water beads that slide off the grease
  drops = swarm("SOAP_Water", new THREE.SphereGeometry(0.07, 24, 16), MAT.water(), 14);
  scene.add(drops);
  // one big molecule on its own set
  const head = mesh("SOAP_Head", new THREE.SphereGeometry(0.32, 48, 32), MAT.head());
  const chain = new THREE.Group(); chain.name = "SOAP_Tail";
  for (let i = 0; i < 12; i++) {   // zig-zag carbon chain
    const c = mesh("SOAP_TailC" + i, new THREE.SphereGeometry(0.11, 24, 16), MAT.tail());
    c.position.set(0.18 * (i % 2 ? 1 : -1) * 0.5, -0.45 - i * 0.2, 0); chain.add(c);
  }
  mol = named("SOAP_Molecule", head, chain); mol.position.copy(MOL); scene.add(mol);
  const blob = mesh("SOAP_Blob", new THREE.SphereGeometry(1.1, 64, 48), MAT.oil()); blob.scale.set(1.6, 0.8, 1.2); blob.position.set(MOL.x, 0.75, 0);
  scene.add(blob);
  // many small molecules for the grease ball
  heads = swarm("MANY_Heads", new THREE.SphereGeometry(0.045, 20, 14), MAT.head(), N);
  tails = swarm("MANY_Tails", new THREE.CylinderGeometry(0.012, 0.016, 0.2, 8), MAT.tail(), N);
  scene.add(heads, tails);
  // rinse water streaks across the plate
  const paths = []; const r = rng(3);
  for (let i = 0; i < 10; i++) { const z = -0.9 + i * 0.2, y = 0.5 + r() * 0.4; paths.push([[-3, y + 0.3, z], [0, y, z], [3.5, y - 0.1, z + 0.2]]); }
  flow = streaks("SOAP_Rinse", paths, 0x4d99ff, { count: 5 }); scene.add(flow);
  const rr = rng(11);
  for (let i = 0; i < N; i++) {
    const y = 1 - (2 * (i + 0.5)) / N, rad = Math.sqrt(1 - y * y), a = i * 2.399963;
    balls.push({ n: new THREE.Vector3(Math.cos(a) * rad, y, Math.sin(a) * rad),
                 start: new THREE.Vector3((rr() - 0.5) * 4, 0.4 + rr() * 2, (rr() - 0.5) * 3), d: rr() * 1.4 });
  }
}

export function render(t) {
  // 1. water beads roll off the grease (they cannot rinse it)
  const rd = rng(5);
  for (let i = 0; i < 14; i++) {
    const a = i / 14 * Math.PI * 2, k = ((t * 0.5 + rd()) % 1);
    const p = new THREE.Vector3(Math.cos(a) * (0.2 + k * 1.2), 0.75 - Math.pow(k, 1.6) * 0.5, Math.sin(a) * (0.2 + k * 1.0));
    drops.put(i, p, null, new THREE.Vector3().setScalar(t < 14 ? 1 : 0));
  }
  drops.commit();
  // 2-3. the single molecule: head glows in, tail dips into the blob
  mol.visible = t >= 4.5 && t < 15;
  mol.rotation.y = t * 0.25;
  mol.position.y = MOL.y - phase(t, 10.3, 13.5) * 1.1;
  // 4. tails dig into the grease and wrap it
  const wrap = phase(t, 15, 19.5), rinse = phase(t, 22, 27), lift = phase(t, 18.5, 21.5);
  grease.scale.set(1.5 - 0.5 * lift, 0.55 + 0.45 * lift, 1.2 - 0.2 * lift);
  const gc = GC.clone(); gc.y += 0.35 * lift; gc.x += 3.6 * rinse; gc.y += 0.4 * rinse;
  grease.position.copy(gc);
  const R = GR * (1 + 0.0 * lift) + 0.16;
  for (let i = 0; i < N; i++) {
    const b = balls[i], p = clamp((t - 15 - b.d * 0.6) / 2.6), e = p * p * (3 - 2 * p);
    const end = b.n.clone().multiplyScalar(R).add(gc);
    const pos = t < 15 ? new THREE.Vector3(0, -50, 0) : b.start.clone().lerp(end, e);
    Q.setFromUnitVectors(up, b.n);
    heads.put(i, pos, Q); tails.put(i, pos.clone().addScaledVector(b.n, -0.11), Q);
  }
  heads.commit(); tails.commit();
  // 5. rinse water flows and carries the ball away
  flow.update(t, t > 21 ? clamp((t - 21) * 2) : 0);
  grease.material.emissiveIntensity = 0.3 + 0.2 * Math.sin(t * 3) * (t > 15 ? 1 : 0);
}
