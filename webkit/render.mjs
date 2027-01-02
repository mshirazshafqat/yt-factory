// Deterministic three.js renderer. Usage:
//   node render.mjs <scene.js> <outdir> [seconds=3] [fps=30] [w=1080] [h=1920]
// The scene module exports async setup(ctx) and render(t); every frame is rendered at an exact time t,
// so output never depends on how fast the Mac is.
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import http from "node:http";

const [scene, out, secs = "3", fps = "30", W = "1080", H = "1920"] = process.argv.slice(2);
const ROOT = path.dirname(new URL(import.meta.url).pathname);
const BASE = path.dirname(ROOT);
fs.mkdirSync(out, { recursive: true });

// tiny static server: /w/* = webkit folder, /a/* = YT-Factory/assets
const types = { ".js": "text/javascript", ".mjs": "text/javascript", ".html": "text/html", ".glb": "model/gltf-binary", ".png": "image/png", ".jpg": "image/jpeg", ".hdr": "application/octet-stream" };
const srv = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split("?")[0]);
  const f = u.startsWith("/a/") ? path.join(BASE, "assets", u.slice(3)) : path.join(ROOT, u.replace(/^\/w\//, "/"));
  if (!fs.existsSync(f)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": types[path.extname(f)] || "application/octet-stream" });
  fs.createReadStream(f).pipe(res);
});
await new Promise(r => srv.listen(0, "127.0.0.1", r));
const port = srv.address().port;

const browser = await puppeteer.launch({
  executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  headless: "new",
  args: ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--no-first-run", `--window-size=${W},${H}`],
});
const page = await browser.newPage();
await page.setViewport({ width: +W, height: +H, deviceScaleFactor: 1 });
page.on("console", m => console.log("page:", m.text()));
page.on("pageerror", e => { console.error("PAGE_ERROR", e.message); process.exit(2); });
await page.goto(`http://127.0.0.1:${port}/w/page.html?scene=${encodeURIComponent(path.relative(ROOT, path.resolve(scene)))}&w=${W}&h=${H}`);
await page.waitForFunction("window.__ready === true", { timeout: 120000 });
const gpu = await page.evaluate("window.__gpu");
console.log("GPU", gpu);
const n = Math.round(+secs * +fps);
const t0 = Date.now();
for (let i = 0; i < n; i++) {
  const r = await page.evaluate(t => window.__frame(t), i / +fps);
  fs.writeFileSync(path.join(out, `f_${String(i).padStart(4, "0")}.png`), Buffer.from(r.img, "base64"));
}
console.log(`FRAMES ${n} in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
await browser.close(); srv.close();
