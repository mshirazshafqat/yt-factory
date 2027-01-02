// three.js twin of worker/shotplan.py: render a formula Short shot by shot.
// Usage: node shotplan.mjs <job_dir>            (SHOT_PREVIEW=1: one frame per shot, into preview/)
// spec.engine = "threejs", spec.scene_js = "scenes/<slug>.js" (in webkit/), coordinates are Y-up.
// spec.shots: as for Blender: {src, cam: {from, to, look, lens}, labels: [{text, obj, side, dy, t0, t1, offset}]}
// Writes frames/f_####.jpg at 24 fps and labels.json in exactly the format worker/shorts.py reads.
import fs from "node:fs";
import path from "node:path";
import { open, ROOT } from "./browser.mjs";

const job = path.resolve(process.argv[2]);
const spec = JSON.parse(fs.readFileSync(path.join(job, "spec.json")));
const words = JSON.parse(fs.readFileSync(path.join(job, "words.json")));
const PREVIEW = !!process.env.SHOT_PREVIEW, FPS = 24;
const outDir = path.join(job, PREVIEW ? "preview" : "frames"); fs.mkdirSync(outDir, { recursive: true });
const beats = words.beats, total = words.duration + 0.4;
const ease = q => q * q * (3 - 2 * q);
const lerp = (a, b, q) => a.map((v, i) => v + (b[i] - v) * q);

const { page, close, gpu } = await open(path.join(ROOT, spec.scene_js));
console.log("GPU", gpu);
const names = await page.evaluate("window.__names()");
for (const sh of spec.shots) for (const lb of sh.labels || [])
  if (!names.some(n => n === lb.obj || n.startsWith(lb.obj))) console.log(`WARN  label '${lb.text}': no object '${lb.obj}'`);
const labelsOut = {}; let idx = 0; const t0 = Date.now();
for (let si = 0; si < spec.shots.length; si++) {
  const shot = spec.shots[si], c = shot.cam;
  const ts0 = si < beats.length ? beats[si].start : total, ts1 = si + 1 < beats.length ? beats[si + 1].start : total;
  const n = Math.max(1, Math.round((ts1 - ts0) * FPS));
  const labs = shot.labels || [];
  for (let k = 0; k < n; k++) {
    idx++;
    const ts = k / FPS;
    const cam = { pos: lerp(c.from, c.to, ease(k / Math.max(1, n - 1))), look: c.look, lens: c.lens || 45 };
    const file = path.join(outDir, `f_${String(idx).padStart(4, "0")}.jpg`);
    const want = !PREVIEW || k === Math.floor(n / 2);
    const have = fs.existsSync(file) && fs.statSync(file).size > 4096;
    const r = await page.evaluate((t, cam, labs) => window.__frame(t, cam, labs, "jpeg"), shot.src + ts, cam, labs);
    const items = [];
    labs.forEach((lb, j) => {
      const p = r.pts[j];
      if (p && ts >= (lb.t0 ?? 0.3) && ts <= (lb.t1 ?? 99))
        items.push({ text: lb.text, x: p.x, y: p.y, side: lb.side || "auto", dy: lb.dy ?? -200, age: +(ts - (lb.t0 ?? 0.3)).toFixed(3) });
    });
    labelsOut[idx] = items;
    if (want && !have) fs.writeFileSync(file, Buffer.from(r.img, "base64"));
  }
  console.log(`SHOT_DONE ${si + 1}/${spec.shots.length} frames ${idx}`);
}
fs.writeFileSync(path.join(job, "labels.json"), JSON.stringify({ cuts: beats.slice(1).map(b => +b.start.toFixed(3)), frames: labelsOut }));
console.log(`SHOTPLAN_DONE ${idx} in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
await close();
