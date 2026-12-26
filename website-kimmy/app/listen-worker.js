// Turns speech into text on the visitor's own device: a Kroko streaming zipformer (https://huggingface.co/Banafo/Kroko-ASR,
// CC BY-SA) run by ONNX Runtime Web. Nothing that is said leaves the device; only the model comes in, once.
//   in:  { load:"en" }                 out: { progress:0..1 }, then { ready:"en" } or { failed:"..." }
//   in:  { begin:u }                   a new sentence starts: forget the last one
//        { u, sound:Float32Array }     its sound, piece by piece (16 kHz, one channel); it is understood while it comes in
//        { u, peek:true }              what is it so far, as if it ended here?
//   out: { u, text, last, at, peek }   the words so far; last: when the last word was said, at: how much sound went into this answer (ms), peek: it was asked for
import * as ort from "./vendor/ort.wasm.min.mjs";
import { MODELS } from "./models.js";
ort.env.wasm.numThreads = 1;                               // the plain engine: no special web server settings, no threads
ort.env.wasm.wasmPaths = new URL("./vendor/", import.meta.url).href;
const RATE = 16000, MELS = 80, HOP = 160, WIN = 400, FFT = 512, BLANK = 0, UNK = 2;

// ---------- Getting the model ----------
async function bytes({ url, size, sha }, onBytes) {
  let cache = null; try { cache = await caches.open("kimmy-ears-1"); } catch (e) {}
  const kept = cache && await cache.match(url).catch(() => null);
  if (kept) { const b = new Uint8Array(await kept.arrayBuffer()); if (b.length === size) { onBytes(size); return b; } }
  const r = await fetch(url); if (!r.ok) throw new Error("download " + r.status);
  const all = new Uint8Array(size), reader = r.body.getReader(); let at = 0;
  for (;;) { const { done, value } = await reader.read(); if (done) break; if (at + value.length > size) throw new Error("download too long"); all.set(value, at); at += value.length; onBytes(value.length); }
  if (at !== size) throw new Error("download cut off");
  const got = [...new Uint8Array(await crypto.subtle.digest("SHA-256", all))].map(b => b.toString(16).padStart(2, "0")).join("");
  if (got !== sha) throw new Error("download damaged");
  if (cache) await cache.put(url, new Response(all)).catch(() => {});       // no room: it downloads again next time
  return all;
}
function unpack(b) {                                       // Kroko's file: a length and a part, five times: about, encoder, decoder, joiner, tokens
  const v = new DataView(b.buffer, b.byteOffset), parts = [];
  for (let p = 0; p < b.length;) { const n = v.getUint32(p, true); parts.push(b.subarray(p + 4, p + 4 + n)); p += 4 + n; }
  return parts.slice(1);
}

let net = null;
async function load(lang) {
  const files = MODELS[lang].files, total = files.reduce((n, f) => n + f.size, 0); let had = 0, told = -1;
  const parts = [];
  for (const f of files) {
    const b = await bytes(f, n => { had += n; const pc = Math.floor(had / total * 100); if (pc !== told) { told = pc; postMessage({ progress:had / total }); } });
    parts.push(...(files.length === 1 ? unpack(b) : [b]));
  }
  const words = new TextDecoder().decode(parts.pop()).split("\n").reduce((t, l) => { const i = l.lastIndexOf(" "); if (i >= 0) t[+l.slice(i + 1)] = l.slice(0, i); return t; }, []);
  const make = () => ort.InferenceSession.create(parts.shift(), { executionProviders:["wasm"] });
  const encoder = await make(), decoder = await make(), joiner = await make(), info = encoder.inputMetadata;
  net = { encoder, decoder, joiner, words, chunk:info.find(i => i.name === "x").shape[1], states:info.filter(i => i.name !== "x") };
  const s = await fresh(); s.pcm = new Float32Array(RATE); await peek(s);      // the first run is the slow one: do it before anyone waits for it
}

// ---------- Sound to features: the same log-mel filter bank as Kaldi, which the models were trained on ----------
const windowed = Float64Array.from({ length:WIN }, (_, i) => Math.pow(.5 - .5 * Math.cos(2 * Math.PI * i / (WIN - 1)), .85));
const mel = f => 1127 * Math.log(1 + f / 700), LOW = mel(20), STEP = (mel(RATE / 2 - 400) - LOW) / (MELS + 1);
const bank = Array.from({ length:MELS }, (_, m) => {
  const l = LOW + m * STEP, w = [];
  for (let k = 0; k < FFT / 2; k++) { const x = mel(k * RATE / FFT); if (x > l && x < l + 2 * STEP) w.push([k, x <= l + STEP ? (x - l) / STEP : (l + 2 * STEP - x) / STEP]); }
  return w;
});
function power(re) {                                       // |FFT|^2 of a real frame
  const im = new Float64Array(FFT);
  for (let i = 1, j = 0; i < FFT; i++) { let b = FFT >> 1; for (; j & b; b >>= 1) j ^= b; j ^= b; if (i < j) { const t = re[i]; re[i] = re[j]; re[j] = t; } }
  for (let n = 2; n <= FFT; n <<= 1) for (let k = 0; k < n / 2; k++) {
    const c = Math.cos(-2 * Math.PI * k / n), s = Math.sin(-2 * Math.PI * k / n);
    for (let i = k; i < FFT; i += n) { const o = i + n / 2, x = re[o] * c - im[o] * s, y = re[o] * s + im[o] * c; re[o] = re[i] - x; im[o] = im[i] - y; re[i] += x; im[i] += y; }
  }
  return re.map((r, k) => r * r + im[k] * im[k]);
}
function frame(x, f, out, o) {                            // frame f of the sound x; past the ends the sound is mirrored
  const s = Math.floor(HOP * (f + .5) - WIN / 2), a = new Float64Array(FFT), at = i => { while (i < 0 || i >= x.length) i = i < 0 ? -i - 1 : 2 * x.length - 1 - i; return x[i]; }; let mean = 0;
  for (let i = 0; i < WIN; i++) mean += a[i] = at(s + i);
  mean /= WIN; for (let i = 0; i < WIN; i++) a[i] -= mean;
  for (let i = WIN - 1; i > 0; i--) a[i] -= .97 * a[i - 1];
  a[0] -= .97 * a[0]; for (let i = 0; i < WIN; i++) a[i] *= windowed[i];
  const p = power(a); bank.forEach((w, m) => { let e = 0; for (const [k, v] of w) e += p[k] * v; out[o + m] = Math.log(Math.max(e, 1.1920929e-7)); });
}

// ---------- Features to words ----------
const dims = i => i.shape.map(d => typeof d === "number" ? d : 1);
async function context(said) {
  const y = BigInt64Array.from([said.at(-2) ?? (said.length ? BLANK : -1), said.at(-1) ?? BLANK].map(BigInt));
  return (await net.decoder.run({ y:new ort.Tensor("int64", y, [1, 2]) })).decoder_out;
}
async function fresh() {
  const state = {}; for (const i of net.states) { const d = dims(i), n = d.reduce((a, b) => a * b, 1); state[i.name] = new ort.Tensor(i.type, i.type === "int64" ? new BigInt64Array(n) : new Float32Array(n), d); }
  return { state, said:[], times:[], ctx:await context([]), pcm:new Float32Array(0), next:0 };       // next: the first frame that hasn't been used
}
async function step(s) {                                   // one chunk of sound to words (1.28 s)
  const { encoder, joiner, chunk, states } = net, x = new Float32Array(chunk * MELS); for (let f = 0; f < chunk; f++) frame(s.pcm, s.next + f, x, f * MELS);
  const r = await encoder.run({ x:new ort.Tensor("float32", x, [1, chunk, MELS]), ...s.state }), [, n, d] = r.encoder_out.dims, hop = chunk - 13;       // 13 frames of every chunk belong to the next one
  s.state = Object.fromEntries(states.map(i => [i.name, r["new_" + i.name]]));
  for (let t = 0; t < n; t++) {
    const { logit } = await joiner.run({ encoder_out:new ort.Tensor("float32", r.encoder_out.data.slice(t * d, (t + 1) * d), [1, d]), decoder_out:s.ctx });
    const l = logit.data; let best = 0; for (let i = 1; i < l.length; i++) if (l[i] > l[best]) best = i;
    if (best !== BLANK && best !== UNK) { s.said.push(best); s.times.push((s.next + t * hop / n) * 10); s.ctx = await context(s.said); }
  }
  s.next += hop;
}
async function peek(s) {                                   // finish a copy with a second of silence, or the last letters go missing; the real one goes on listening
  const c = { ...s, said:[...s.said], times:[...s.times] }, hop = net.chunk - 13, frames = s.next + Math.max(1, Math.ceil((s.pcm.length / HOP + 100 - 13 - s.next) / hop)) * hop + 13;
  c.pcm = new Float32Array(frames * HOP); c.pcm.set(s.pcm);
  while (c.next + net.chunk <= frames) await step(c);
  return c;
}
const text = s => s.said.map(i => net.words[i]).join("").replace(/▁/g, " ").trim();
const tell = (u, s, at, peek) => { const w = s.said.findLastIndex(i => /[\p{L}\d]/u.test(net.words[i])); postMessage({ u, text:text(s), last:w < 0 ? 0 : s.times[w], at, peek }); };      // a full stop is not a word

let line = Promise.resolve(), cur = null, u = 0;           // one thing at a time
onmessage = ({ data:m }) => { line = line.then(async () => {
  try {
    if (m.load) { await load(m.load); cur = null; postMessage({ ready:m.load }); }
    else if (m.begin) { cur = await fresh(); u = m.begin; }
    else if (m.u === u && cur) {
      if (m.sound) {
        const all = new Float32Array(cur.pcm.length + m.sound.length); all.set(cur.pcm); all.set(m.sound, cur.pcm.length); cur.pcm = all; let more = false;
        while ((cur.next + net.chunk + 1) * HOP + WIN / 2 <= all.length) { await step(cur); more = true; }
        if (more) tell(u, cur, cur.next * 10, false);
      } else tell(u, await peek(cur), cur.pcm.length / RATE * 1000, true);
    }
  } catch (e) { postMessage({ u:m.u || m.begin, failed:String(e && e.message || e) }); }
}); };
