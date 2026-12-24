// Makes the app: node build.mjs [SOURCE] [OUT]. SOURCE is website-kimmy/public with its audio. Without it (on Hugging Face) the big files come from
// the version of the app that is online now, or else from robotonic.eu/kimmy. A file of the same name beside this script goes first.
import fs from "node:fs/promises"; import path from "node:path"; import { fileURLToPath } from "node:url"; import { Resvg } from "@resvg/resvg-js";
const HERE = path.dirname(fileURLToPath(import.meta.url)), [SOURCE = "", OUT = path.join(HERE, "dist")] = process.argv.slice(2);
const ONLINE = ["https://ricardocipriano-kimmy.static.hf.space", "https://robotonic.eu/kimmy"];
const FILES = `style.css speech.js ears.js ears-worklet.js app.js vendor/three.min.js vendor/OrbitControls.js vendor/three-LICENSE.txt
  assets/arm.bin assets/arm-meta.json assets/person.bin assets/person.json assets/person-hair.webp assets/person-head.jpg assets/person-headn.jpg assets/person-body.jpg assets/person-bodyn.jpg assets/person-LICENSE.txt
  audio/george.en.mp3 audio/george.en.json audio/george.nl.mp3 audio/george.nl.json audio/george.pt.mp3 audio/george.pt.json`.split(/\s+/);
async function get(f) {
  if (SOURCE) return fs.readFile(path.join(SOURCE, f));
  try { return await fs.readFile(path.join(HERE, f)); } catch (e) {}
  for (const site of ONLINE) { const r = await fetch(`${site}/${f}`).catch(() => null); if (r && r.ok && !/text\/html/.test(r.headers.get("content-type"))) return Buffer.from(await r.arrayBuffer()); }
  throw new Error("can't get " + f);
}
const put = async (f, b) => { const p = path.join(OUT, f); await fs.mkdir(path.dirname(p), { recursive:true }); await fs.writeFile(p, b); };
await fs.rm(OUT, { recursive:true, force:true });
for (const f of FILES) await put(f, await get(f));
// app.js keeps its names to itself: hand app-mode.js the few it needs
const END = "\n})();", HOOK = `\nkimmyApp({ $, UI, note, trace, stopTalk, ownEars, get hear() { return hear; }, get convo() { return convo; }, askAgain() { agreed = false; }, noEars() { canHear = false; } });`;
let app = (await fs.readFile(path.join(OUT, "app.js"), "utf8")).trimEnd();
for (const [was, now] of JSON.parse(await fs.readFile(path.join(HERE, "rules.json"), "utf8"))) {      // rules that aren't online yet: rules.json can go once app.js is uploaded
  if (app.includes(now)) continue; if (app.split(was).length !== 2) throw new Error("rules.json no longer fits: " + was.slice(0, 60)); app = app.replace(was, () => now);
}
if (!app.includes("kimmyApp({")) {                         // the online version of the app has it already
  if (!app.endsWith(END)) throw new Error("app.js ends in a new way: check the hook");
  app = app.slice(0, -END.length) + HOOK + END;
}
await put("app.js", app + "\n");
for (const f of ["app-mode.js", "listen-worker.js", "models.js", "index.html", "privacy.html", "credits.html", "manifest.webmanifest", "icon.svg"]) await put(f, await fs.readFile(path.join(HERE, f)));
await put("icon.png", new Resvg(await fs.readFile(path.join(HERE, "icon.svg"), "utf8")).render().asPng());                      // iPhones want a PNG on the home screen
const ORT = path.join(HERE, "node_modules/onnxruntime-web/dist");
for (const f of ["ort.wasm.min.mjs", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"]) await put("vendor/" + f, await fs.readFile(path.join(ORT, f)));
console.log("made", OUT);
