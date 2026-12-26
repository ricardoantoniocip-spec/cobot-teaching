// Kimmy's Portuguese (from Portugal) sentences, made while the app is built, because this Space can't hold big files from us.
// Voice: Piper's Tugão, made from CC0 recordings. Same settings as tools/make_voice.py. Keeps sentences that the pack already has.
import fs from "node:fs/promises"; import os from "node:os"; import path from "node:path"; import vm from "node:vm"; import { createRequire } from "node:module";
import { Mp3Encoder } from "@breezystack/lamejs";
const MODEL = "csukuangfj/vits-piper-pt_PT-tugao-medium", HUB = "https://huggingface.co", RATE = 24000;
const SAY = [["6 cm", "seis centímetros"], ["112", "um um dois"], ['"', ""]];

async function getModel(dir) {
  const all = await (await fetch(`${HUB}/api/models/${MODEL}/tree/main?recursive=1`)).json();
  const want = all.filter(f => f.type === "file" && /\.onnx$|^tokens\.txt$|^espeak-ng-data\/(phon|intonations$|pt_dict$|lang\/roa\/pt)/.test(f.path)).map(f => f.path);      // the files for other languages stay there
  await Promise.all(Array.from({ length:4 }, async () => {
    for (let f; (f = want.pop());) {
      const p = path.join(dir, f); await fs.mkdir(path.dirname(p), { recursive:true });
      let r; for (let i = 0; i < 5; i++) { r = await fetch(`${HUB}/${MODEL}/resolve/main/${f}`); if (r.status !== 429) break; await new Promise(ok => setTimeout(ok, 20000)); }
      if (!r.ok) throw new Error(`${r.status} ${f}`);
      await fs.writeFile(p, Buffer.from(await r.arrayBuffer()));
    }
  }));
  return dir;
}
function slower(x, was) {                                  // 8% slower and lower, closer to George, at 24 kHz
  const step = was * 0.92 / RATE, out = new Float32Array(Math.floor(x.length / step));
  for (let i = 0; i < out.length; i++) { const p = i * step, k = Math.floor(p), a = x[k], b = x[Math.min(k + 1, x.length - 1)]; out[i] = a + (b - a) * (p - k); }
  return out;
}
function tidy(x) {                                         // cut the silence at both ends, set an even loudness, soften the edges
  const W = 240; let sum = 0, from = -1, to = 0;
  for (let i = 0; i < x.length; i++) { sum += Math.abs(x[i]) - (i >= W ? Math.abs(x[i - W]) : 0); if (sum / W > 0.012) { if (from < 0) from = i - W; to = i; } }
  x = x.slice(Math.max(0, from - 0.06 * RATE), to + 0.1 * RATE);
  let e = 0, n = 0; for (const v of x) if (Math.abs(v) > 0.01) { e += v * v; n++; }
  const g = 0.11 / (Math.sqrt(e / n) + 1e-6), fade = Math.min(x.length >> 1, 0.02 * RATE);
  return Int16Array.from(x, (v, i) => 32767 * Math.tanh(v * g * 1.05) / 1.05 * Math.min(1, i / fade, (x.length - 1 - i) / fade));
}
function mp3(x) { const e = new Mp3Encoder(1, RATE, 40); return Buffer.concat([Buffer.from(e.encodeBuffer(x)), Buffer.from(e.flush())]); }

export async function portuguese(speechFile, old) {        // old: { index, sound } or null -> the same, complete
  const box = { exports:{} }; vm.runInThisContext(`(function (module) {${await fs.readFile(speechFile, "utf8")}\n})`)(box);      // a page script, not a module
  const S = box.exports, lines = S.allSpoken().filter(([l]) => l === "pt").map(([, s]) => [S.clipId("pt", s), s]);
  if (old && lines.every(([id]) => old.index[id])) return old;
  const dir = await getModel(await fs.mkdtemp(path.join(os.tmpdir(), "tugao-")));
  const tts = createRequire(import.meta.url)("sherpa-onnx").createOfflineTts({ offlineTtsModelConfig:{ offlineTtsVitsModelConfig:{ model:`${dir}/pt_PT-tugao-medium.onnx`, lexicon:"", tokens:`${dir}/tokens.txt`, dataDir:`${dir}/espeak-ng-data`, noiseScale:0.5, noiseScaleW:0.6, lengthScale:0.97 }, numThreads:1, debug:0, provider:"cpu" }, maxNumSentences:1 });
  const index = {}, parts = []; let at = 0;
  for (const [id, text] of lines) {
    let b;
    if (old && old.index[id]) b = old.sound.subarray(old.index[id][0], old.index[id][0] + old.index[id][1]);
    else { const say = SAY.reduce((t, [a, c]) => t.replaceAll(a, c), text), o = tts.generate({ text:say, sid:0, speed:1 }); b = mp3(tidy(slower(o.samples, o.sampleRate))); }
    index[id] = [at, b.length]; parts.push(b); at += b.length;
  }
  tts.free(); return { index, sound:Buffer.concat(parts) };
}
