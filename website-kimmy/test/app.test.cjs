// The free app on a make-believe iPhone: spoken sentences go into the microphone, the real speech model on the page turns them into text.
//   OUT can also be the address where the app is online: then it uses the real speech files (MODELS is not used).
//   node app/build.mjs public OUT; python test/make_app_sounds.py SOUNDS; node test/app.test.cjs OUT SOUNDS MODELS en|nl|pt [screenshot folder]
// MODELS holds the files named in app/models.js.
const assert = require("node:assert"), http = require("node:http"), fs = require("node:fs"), path = require("node:path"), { chromium, devices } = require("playwright");
const [ROOT, SOUNDS, MODELS, LANG = "en", SHOTS] = process.argv.slice(2);
const TALK = {
  en:[["en_michael_0", /Getting the red cup/], ["en_alba_4", /./], ["en_alba_8", /robot|gripper/], ["en_alba_9", /./], ["en_michael_2", /banana/], ["en_michael_6", /back/], ["en_alba_5", /I (can )?see/]],
  nl:[["nl_alba_0", /brillenkoker|Ik zie|draai/], ["nl_michael_4", /./], ["nl_michael_8", /robot|grijper|hand/], ["nl_alba_9", /./], ["nl_alba_2", /banaan/], ["nl_alba_6", /terug/], ["nl_michael_5", /Ik zie/]],
  pt:[["pt_alba_0", /maçã/], ["pt_michael_4", /./], ["pt_alba_8", /robô|piada|garra/], ["pt_michael_9", /./], ["pt_alba_2", /banana/], ["pt_alba_6", /lugar/], ["pt_michael_5", /Vejo/]],
}[LANG];
const ONLINE = /^https:/.test(ROOT);
const TYPE = { ".html":"text/html", ".js":"text/javascript", ".mjs":"text/javascript", ".wasm":"application/wasm", ".css":"text/css", ".json":"application/json", ".svg":"image/svg+xml", ".png":"image/png" };
const server = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split("?")[0]);
  if (u === "/models.js") return r.writeHead(200, { "content-type":"text/javascript" }).end(fs.readFileSync(path.join(ROOT, "models.js"), "utf8").replaceAll("https://huggingface.co/", `http://localhost:${server.address().port}/hf/`));
  const f = u.startsWith("/hf/") ? path.join(MODELS, path.basename(u)) : path.join(ROOT, u === "/" ? "index.html" : u);
  if (!fs.existsSync(f)) return r.writeHead(404).end();
  r.writeHead(200, { "content-type":TYPE[path.extname(f)] || "application/octet-stream" }); fs.createReadStream(f).pipe(r);      // no byte ranges: some hosts don't have them
}).listen(0);

(async () => {
  const browser = await chromium.launch({ proxy:ONLINE && process.env.HTTPS_PROXY ? { server:process.env.HTTPS_PROXY } : undefined, args:["--autoplay-policy=no-user-gesture-required", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const { defaultBrowserType, ...phone } = devices["iPhone 13"], errors = [], outside = [], base = ONLINE ? ROOT.replace(/\/*$/, "/") : `http://localhost:${server.address().port}/`;
  const context = await browser.newContext({ ...phone, ignoreHTTPSErrors:ONLINE && !!process.env.HTTPS_PROXY, deviceScaleFactor:SHOTS ? 2 : 1 }), p = await context.newPage(); p.on("pageerror", e => errors.push(e.message));
  p.on("request", r => { if (!r.url().startsWith(base) && !/^(blob|data):/.test(r.url())) outside.push(r.url()); if (/\/api\//.test(r.url())) outside.push(r.url()); });
  const sound = f => fs.readFileSync(path.join(SOUNDS, f + ".wav")).toString("base64");
  await p.addInitScript(() => {
    const w = window.__w = { bad:[], open:false }; let type = "auto";
    Object.defineProperty(navigator, "audioSession", { value:{ get type() { return type; }, set type(v) { type = v; } } });
    window.webkitSpeechRecognition = window.SpeechRecognition = class { constructor() { w.bad.push("Safari's own speech recognition was used"); } };
    navigator.mediaDevices.getUserMedia = async () => {       // a microphone we can speak into
      const a = new AudioContext(), out = a.createMediaStreamDestination(), hum = a.createBufferSource(), b = a.createBuffer(1, a.sampleRate, a.sampleRate), d = b.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = (Math.random() - .5) * .002; hum.buffer = b; hum.loop = true; hum.connect(out); hum.start();
      const t = out.stream.getAudioTracks()[0], stop = t.stop.bind(t); w.open = true; t.stop = () => { w.open = false; stop(); a.close(); };
      w.speak = async b64 => { const s = a.createBufferSource(); s.buffer = await a.decodeAudioData(Uint8Array.from(atob(b64), c => c.charCodeAt(0)).buffer); s.connect(out); s.start(); };
      return out.stream;
    };
  });
  const open = async () => { await p.goto(base); await p.waitForFunction(() => window.__kim, null, { timeout:60000 }); await p.evaluate(() => __kim.speed(12)); };
  await open(); await p.click(`#langs [data-l=${LANG}]`);
  if (SHOTS) await p.screenshot({ path:`${SHOTS}/app-${LANG}.png` });
  const shown = () => p.evaluate(() => ["pipFrame", "pipLabel", "swap", "overlay"].filter(i => document.getElementById(i).offsetParent)); assert.equal((await shown()).length, 4);
  await p.tap("#camBtn"); assert.deepEqual(await shown(), [], "his camera can be put away"); await p.waitForTimeout(500); if (SHOTS) await p.screenshot({ path:`${SHOTS}/app-${LANG}-nocam.png` });
  await open(); assert.deepEqual(await shown(), [], "and stays away on the next visit"); await p.evaluate(() => __kim.handle("show me the banana")); await p.waitForFunction(() => !__kim.state().busy && !__kim.state().speaking, null, { timeout:60000 });
  assert.deepEqual(await shown(), []); assert.match(await p.textContent("#log"), /banan/); assert.doesNotMatch(await p.textContent("#log"), /now big|nu groot|grande/);
  await p.tap("#camBtn"); assert.equal((await shown()).length, 4); await open(); await p.click(`#langs [data-l=${LANG}]`);
  await p.tap("#talkBtn"); await p.waitForSelector("#ask[open]"); assert.match(await p.textContent("#askP"), /\d+ MB/);
  if (SHOTS) await p.screenshot({ path:`${SHOTS}/app-${LANG}-ask.png` });
  let t0 = Date.now(); await p.tap("#askYes");
  const slow = [];
  for (const [f, want] of TALK) {
    await p.waitForFunction(() => __w.open && document.getElementById("talkBtn").classList.contains("listening") && !__kim.state().busy, null, { timeout:90000 });
    if (t0) { console.log(LANG, "ready after", Date.now() - t0, "ms"); t0 = 0; }
    const n = await p.locator("#log .bot").count(), t = Date.now(); await p.evaluate(b => __w.speak(b), sound(f));
    await p.waitForFunction(n => document.querySelectorAll("#log .bot").length > n, n, { timeout:30000 }); slow.push(Date.now() - t);
    const [me, bot] = await p.evaluate(n => [[...document.querySelectorAll("#log .me")].pop().textContent, document.querySelectorAll("#log .bot")[n].textContent], n);
    console.log(`${LANG}  ${me}  ->  ${bot}`); assert.match(bot, want);
  }
  if (SHOTS) await p.screenshot({ path:`${SHOTS}/app-${LANG}-talk.png` });
  await p.tap("#talkBtn"); assert.equal(await p.evaluate(() => __w.open), false, "lets go of the microphone");
  if (process.env.AGAIN) {                                       // the second visit: nothing to download, and another language asks again
    const seen = []; p.on("request", r => { if (/\/hf\//.test(r.url())) seen.push(r.url()); }); await open();
    await p.tap("#talkBtn"); await p.tap("#askYes"); await p.waitForFunction(() => __w.open, null, { timeout:60000 }); assert.deepEqual(seen, [], "the speech file is kept");
    await p.tap("#langs [data-l=pt]"); await p.waitForFunction(() => !__w.open); await p.tap("#talkBtn"); await p.waitForSelector("#ask[open]"); assert.match(await p.textContent("#askP"), /156 MB/); await p.tap("#askNo");
    await p.evaluate(() => localStorage.setItem("kimmy-ears-try", "2")); await open(); await p.tap("#talkBtn"); await p.waitForSelector("#ask[open]"); assert.doesNotMatch(await p.textContent("#askP"), /MB/, "after two crashes it leaves the big file alone");
  }
  assert.deepEqual(errors, []); assert.deepEqual(outside.filter(u => !ONLINE || !/^https:\/\/([\w-]+\.)*(huggingface\.co|hf\.co|hf\.space)\//.test(u)), [], "asks nothing of any other site"); assert.deepEqual(await p.evaluate(() => __w.bad), []);
  await browser.close(); server.close(); console.log(LANG, "app: all checks passed; answers after", slow.join(" "), "ms");
})().catch(e => { console.error(LANG, e); process.exit(1); });
