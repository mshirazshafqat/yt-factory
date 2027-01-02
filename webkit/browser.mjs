// Shared: serve webkit/ and assets/, open the scene page in headless Chrome on the Metal GPU.
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import http from "node:http";

export const ROOT = path.dirname(new URL(import.meta.url).pathname);
export const BASE = path.dirname(ROOT);
const types = { ".js": "text/javascript", ".mjs": "text/javascript", ".html": "text/html", ".glb": "model/gltf-binary", ".png": "image/png", ".jpg": "image/jpeg", ".hdr": "application/octet-stream", ".json": "application/json" };

export async function open(scene, W = 1080, H = 1920) {
  const srv = http.createServer((req, res) => {
    const u = decodeURIComponent(req.url.split("?")[0]);
    const f = u.startsWith("/a/") ? path.join(BASE, "assets", u.slice(3)) : path.join(ROOT, u.replace(/^\/w\//, "/"));
    if (!f.startsWith(BASE) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "Content-Type": types[path.extname(f)] || "application/octet-stream" });
    fs.createReadStream(f).pipe(res);
  });
  await new Promise(r => srv.listen(0, "127.0.0.1", r));
  const browser = await puppeteer.launch({
    executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: "new",
    args: ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--no-first-run", `--window-size=${W},${H}`],
  });
  const page = await browser.newPage();
  await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });
  page.on("console", m => { if (!/Failed to load resource/.test(m.text())) console.log("page:", m.text()); });
  let err = null; page.on("pageerror", e => { err = e.message; });
  const rel = path.relative(ROOT, path.resolve(scene));
  await page.goto(`http://127.0.0.1:${srv.address().port}/w/page.html?scene=${encodeURIComponent(rel)}&w=${W}&h=${H}`);
  try { await page.waitForFunction("window.__ready === true", { timeout: 180000 }); }
  catch (e) { throw new Error("scene did not load: " + (err || e.message)); }
  if (err) throw new Error("scene error: " + err);
  const gpu = await page.evaluate("window.__gpu");
  if (!/Metal|Apple/i.test(gpu)) console.log("WARN  not on the Mac GPU:", gpu);
  return { page, close: async () => { await browser.close(); srv.close(); }, gpu };
}
