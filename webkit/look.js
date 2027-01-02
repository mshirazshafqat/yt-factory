// Shared "studio" look for every Short: dark world, glossy floor, studio reflections, soft bloom, AgX.
// Mirrors the Blender formula look (scenekit/formula.py) so both engines can share a channel.
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { Reflector } from "three/addons/objects/Reflector.js";

export function look(renderer, W, H) {
  renderer.toneMapping = THREE.AgXToneMapping; renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x030407);
  const pm = new THREE.PMREMGenerator(renderer);
  scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.75;
  const camera = new THREE.PerspectiveCamera(32, W / H, 0.05, 200);
  // key light with soft shadows, cool rim light
  const key = new THREE.DirectionalLight(0xffffff, 2.2); key.position.set(3, 6, 4); key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048); key.shadow.camera.left = key.shadow.camera.bottom = -4; key.shadow.camera.right = key.shadow.camera.top = 4; key.shadow.radius = 6;
  const rim = new THREE.DirectionalLight(0x9fc4ff, 0.9); rim.position.set(-4, 3, -5);
  scene.add(key, rim);
  // glossy dark floor: a real reflection under a dark, slightly rough layer
  const mirror = new Reflector(new THREE.CircleGeometry(40, 64), { textureWidth: W, textureHeight: H, color: 0x1a1d22 });
  mirror.rotation.x = -Math.PI / 2; scene.add(mirror);
  const floor = new THREE.Mesh(new THREE.CircleGeometry(40, 64), new THREE.MeshStandardMaterial({ color: 0x05060a, roughness: 0.5, metalness: 0, transparent: true, opacity: 0.94 }));
  floor.rotation.x = -Math.PI / 2; floor.position.y = 0.002; floor.receiveShadow = true; scene.add(floor);
  scene.fog = new THREE.Fog(0x030407, 6, 16);
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), 0.45, 0.6, 0.88));
  composer.addPass(new OutputPass());
  return { THREE, renderer, scene, camera, key, draw: () => composer.render(),
           ease: x => x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2 };
}
