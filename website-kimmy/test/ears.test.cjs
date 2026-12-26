// A long hands-free conversation on a make-believe iPhone: real sound goes into the browser's microphone, and the phone misbehaves
// the way Safari does. Only /api/hear is a stand-in (it checks the recording and gives back the next sentence).
//   node test/ears.test.cjs
const assert = require("node:assert"), http = require("node:http"), fs = require("node:fs"), path = require("node:path"), os = require("node:os");
const { execFileSync } = require("node:child_process"), { chromium, devices } = require("playwright");
const ROOT = path.join(__dirname, "../public");
const TYPE = { ".html":"text/html", ".js":"text/javascript", ".css":"text/css", ".json":"application/json", ".jpg":"image/jpeg", ".webp":"image/webp" };
// after a long gap (a fault, a dead microphone) the visitor says his name again
const SAID = ["Hey Kimmy", "How are you doing", "I'm good, thank you", "Hey Kimmy, tell me a joke", "ERROR", "ERROR", "What do you see", "", "ERROR", "Hey Kimmy, I feel a bit lonely today", "Can you get me the banana", "Thank you Kimmy", "What do you see", "Hey Kimmy, tell me a joke"];
let turn = 0; const wavs = [];
const server = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split("?")[0]), json = v => r.writeHead(200, { "content-type":"application/json" }).end(JSON.stringify(v));
  if (u === "/api/kimmy") return json({ chat:false });
  if (u === "/api/hear") {
    if (q.method === "GET") return json({ hear:true });
    const b = []; q.on("data", d => b.push(d)).on("end", () => { wavs.push(Buffer.concat(b)); const t = SAID[turn++]; t === undefined ? json({ off:true }) : json(t === "ERROR" ? { error:"service" } : { text:t }); }); return;
  }
  const f = path.join(ROOT, u === "/" ? "index.html" : u); if (!f.startsWith(ROOT) || !fs.existsSync(f)) return r.writeHead(404).end();
  const d = fs.readFileSync(f), m = /bytes=(\d+)-(\d+)/.exec(q.headers.range || ""), h = { "content-type":TYPE[path.extname(f)] || "application/octet-stream" };
  m ? r.writeHead(206, { ...h, "content-range":`bytes ${m[1]}-${m[2]}/${d.length}` }).end(d.subarray(+m[1], +m[2] + 1)) : r.writeHead(200, h).end(d);
}).listen(0);

(async () => {
  // the visitor's voice: a sentence of 1.5 s, then quiet, over and over, with a little room noise
  const mic = path.join(os.tmpdir(), "kimmy-mic.wav");
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc=0.002*(random(0)-0.5)+between(t\\,1\\,2.5)*0.12*sin(2*PI*180*t)*(0.6+0.4*sin(2*PI*4*t)):s=48000:d=5", "-ac", "1", mic]);
  const browser = await chromium.launch({ args:["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${mic}`, "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const { defaultBrowserType, ...phone } = devices["iPhone 13"], errors = [];
  const context = await browser.newContext({ ...phone, deviceScaleFactor:1 }), p = await context.newPage(); p.on("pageerror", e => errors.push(e.message));
  await p.addInitScript(() => {
    const w = window.__w = { live:0, opens:0, plays:0, bad:[] }; let type = "auto";
    Object.defineProperty(navigator, "audioSession", { value:{ get type() { return type; }, set type(v) { if (v === "playback" && w.live) w.bad.push("loud speaker asked for with the microphone open"); type = v; } } });
    window.webkitSpeechRecognition = window.SpeechRecognition = class { constructor() { w.bad.push("Safari's own speech recognition was used"); } };
    const md = navigator.mediaDevices, gum = md.getUserMedia.bind(md);
    md.getUserMedia = async c => {
      const n = ++w.opens;
      if (type === "playback") { w.bad.push("microphone asked for in playback"); throw new DOMException("AudioSession category is not compatible with audio capture", "InvalidStateError"); }
      if (n === 3) throw new DOMException("busy", "NotReadableError");                                        // the phone is still switching
      let s = await gum(c);
      if (n === 5) { const a = new AudioContext(); s.getTracks().forEach(t => t.stop()); s = a.createMediaStreamDestination().stream; }   // open, but dead silent
      w.live++; const t = s.getAudioTracks()[0], stop = t.stop.bind(t); let on = true; t.stop = () => { if (on) { on = false; w.live--; } stop(); };
      if (n === 7) setTimeout(() => { if (on && t.onended) t.onended(); }, 300);                                // taken away by the phone
      return s;
    };
    const play = Audio.prototype.play;
    Audio.prototype.play = function () { if (!w.opens) return play.call(this); w.plays++; if (type !== "playback" || w.live) w.bad.push(`talked with ${type}, ${w.live} microphones open`); if (w.plays === 4) return new Promise(() => {}); return play.call(this); };   // once, play() hangs
  });
  await p.goto(`http://localhost:${server.address().port}/`); await p.waitForFunction(() => window.__kim, null, { timeout:60000 });
  await p.evaluate(() => { __kim.speed(12); cancelAnimationFrame(0); });
  await p.tap("#talkBtn"); await p.waitForSelector("#ask[open]"); assert.match(await p.textContent("#askP"), /Google/); assert.equal(await p.evaluate(() => __w.opens), 0, "nothing listens before the visitor agrees");
  await p.tap("#askYes");
  const start = Date.now();
  while (turn <= SAID.length && Date.now() - start < 170000) await new Promise(r => setTimeout(r, 500));
  const log = await p.evaluate(() => [...document.querySelectorAll("#log .me, #log .bot")].map(e => e.textContent)), w = await p.evaluate(() => __w);
  console.log(log.join("\n")); console.log(JSON.stringify(w), Math.round((Date.now() - start)/1000) + " s");
  const real = SAID.filter(t => t && t !== "ERROR").map(t => ({ "Hey Kimmy":"Kimmy", "Thank you Kimmy":"Thank you", "Hey Kimmy, tell me a joke":"tell me a joke", "Hey Kimmy, I feel a bit lonely today":"I feel a bit lonely today" })[t] || t);      // his name isn't shown
  assert.deepEqual(log.filter(t => t.startsWith("You ")).map(t => t.slice(4)), real, "every sentence arrives, in order");
  assert.ok(log.filter(t => t.startsWith("Kimmy ")).length >= real.length, "every sentence gets an answer");
  assert.deepEqual(w.bad, []); assert.deepEqual(errors, []);
  for (const b of wavs) { const s = (b.length - 44) / 32000; assert.ok(s > 1.5 && s < 3.5, `a recording of ${s} s`); }
  await p.waitForFunction(() => !document.getElementById("talkNote").classList.contains("hidden")); assert.match(await p.textContent("#talkNote"), /this month/, "says so when the limit is reached");
  assert.equal(await p.evaluate(() => __w.live), 0, "and lets go of the microphone");
  await browser.close(); server.close(); console.log("ears: all checks passed");
})().catch(e => { console.error(e); process.exit(1); });
