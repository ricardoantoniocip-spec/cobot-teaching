// The free app on a make-believe iPhone: spoken sentences go into the microphone, the real speech model on the page turns them into text.
//   OUT can also be the address where the app is online: then it uses the real speech files (MODELS is not used).
//   node app/build.mjs public OUT; python test/make_app_sounds.py SOUNDS; node test/app.test.cjs OUT SOUNDS MODELS en|nl|pt [screenshot folder]
// MODELS holds the files named in app/models.js.
const assert = require("node:assert"), http = require("node:http"), fs = require("node:fs"), path = require("node:path"), { chromium, devices } = require("playwright");
const [ROOT, SOUNDS, MODELS, LANG = "en", SHOTS] = process.argv.slice(2);
const TALK = {
  en:[["en_michael_0", /Getting the red cup/], ["en_alba_4", /./], ["en_alba_8", /./], ["en_alba_9", /./], ["en_michael_2", /banana/], ["en_michael_6", /back/], ["en_alba_5", /I (can )?see/]],
  nl:[["nl_alba_0", /brillenkoker|Ik zie|draai/], ["nl_michael_4", /./], ["nl_michael_8", /./], ["nl_alba_9", /./], ["nl_alba_2", /banaan/], ["nl_alba_6", /terug/], ["nl_michael_5", /Ik zie/]],
  pt:[["pt_alba_0", /maçã/], ["pt_michael_4", /./], ["pt_alba_8", /./], ["pt_michael_9", /./], ["pt_alba_2", /banana/], ["pt_alba_6", /lugar/], ["pt_michael_5", /Vejo/]],
}[LANG];
const AI = {                                             // open questions, typed: [question, right answer online, made-up answer offline]
  en:["What is the capital of Portugal?", /Lisbon/, "The capital of Portugal is Lisbon.", "What is the weather like today?", /degrees/, /Funchal/, "Have you been there?"],
  nl:["Wat is de hoofdstad van Portugal?", /Lissabon/, "De hoofdstad van Portugal is Lissabon.", "Wat voor weer wordt het vandaag?", /graden/, /Funchal/, "Ben je er geweest?"],
  pt:["Qual é a capital de Portugal?", /Lisboa/, "A capital de Portugal é Lisboa.", "Como está o tempo hoje?", /graus?/, /Funchal/, "Já lá esteve?"],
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
  const context = await browser.newContext({ ...phone, timezoneId:"Atlantic/Madeira", ignoreHTTPSErrors:ONLINE && !!process.env.HTTPS_PROXY, deviceScaleFactor:SHOTS ? 2 : 1 }), p = await context.newPage(); p.on("pageerror", e => errors.push(e.message));
  p.on("request", r => { if (!r.url().startsWith(base) && !/^(blob|data):/.test(r.url())) outside.push(r.url()); if (/\/api\//.test(r.url())) outside.push(r.url()); });
  const asked = [];                                       // offline: a make-believe AI and forecast; what the page sent to them
  if (!ONLINE) {
    const mp3 = fs.readFileSync(path.join(ROOT, "audio/tugao.pt.mp3")).subarray(0, 7680).toString("base64"), json = { "access-control-allow-origin":"*", "access-control-allow-headers":"*" }; let job;
    await p.route("https://ricardocipriano-kimmy-chat.hf.space/**", async r => {
      const u = r.request().url(); if (r.request().method() === "OPTIONS") return r.fulfill({ status:204, headers:json });
      if (r.request().method() === "POST") { job = [u.split("/").pop(), JSON.parse(r.request().postDataJSON().data[0] || "{}")]; if (job[0] !== "hello") asked.push(job); return r.fulfill({ headers:json, json:{ event_id:"1" } }); }
      const [what, q] = job, v = what === "hello" ? { en:mp3, nl:mp3, pt:mp3 } : what === "weather" ? { lang:q.lang, say:`Funchal ${Math.round(q.now)}, ${Math.round(q.high)} ${{ en:"degrees", nl:"graden", pt:"graus" }[q.lang]}, ${q.sky}.`, audio:mp3 }
        : /weather|weer|tempo/.test(q.text) ? { lang:q.lang, weather:{ place:"Funchal", lat:32.67, lon:-16.93, day:"today" } } : { lang:q.lang, say:AI[2], audio:mp3 };
      if (what === "talk") await new Promise(f => setTimeout(f, 1500));
      const piece = (e, x) => `event: ${e}\ndata: ${JSON.stringify([JSON.stringify(x)])}\n\n`;       // an answer comes in two sentences
      r.fulfill({ headers:{ ...json, "content-type":"text/event-stream" }, body:"event: heartbeat\ndata: null\n\n" + (what === "talk" && v.say ? piece("generating", v) + piece("generating", { ...v, say:AI[6] }) + piece("complete", { ...v, say:AI[6] }) : piece("complete", v)) });
    });
    await p.route("https://api.met.no/**", r => r.fulfill({ headers:json, json:{ properties:{ timeseries:[0, 1, 2].map(i => ({ time:new Date(Date.now() + i * 60000).toISOString(), data:{ instant:{ details:{ air_temperature:17 + i } }, next_1_hours:{ summary:{ symbol_code:"rain" }, details:{ precipitation_amount:.4 } } } })) } } }));
  }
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
    await p.waitForTimeout(1500);                          // his answer has started by now: he doesn't listen while he talks
    await p.waitForFunction(() => __w.open && document.getElementById("talkBtn").classList.contains("listening") && !__kim.state().busy, null, { timeout:90000 });
    if (t0) { console.log(LANG, "ready after", Date.now() - t0, "ms"); t0 = 0; }
    const n = await p.locator("#log .bot").count(), t = Date.now(); await p.evaluate(b => __w.speak(b), sound(f));
    await p.waitForFunction(n => document.querySelectorAll("#log .bot").length > n, n, { timeout:30000 }); slow.push(Date.now() - t);
    const [me, bot] = await p.evaluate(n => [[...document.querySelectorAll("#log .me")].pop().textContent, document.querySelectorAll("#log .bot")[n].textContent], n);
    console.log(`${LANG}  ${me}  ->  ${bot}`); assert.match(bot, want);
  }
  // Nobody talks to him any more. What other people say in the room is not for him, until someone says his name.
  await p.waitForTimeout(1500); await p.waitForFunction(() => __w.open && !__kim.state().busy && !__kim.state().speaking && /Kimmy/.test(document.getElementById("talkBtn").textContent), null, { timeout:60000 });      // the button says how to call him
  const lines = () => p.locator("#log > *").count(), quiet = await lines(), sent = asked.length;
  if (SHOTS) await p.screenshot({ path:`${SHOTS}/app-${LANG}-wake.png` });
  for (const f of [TALK[2][0], TALK[4][0]]) { await p.evaluate(b => __w.speak(b), sound(f)); await p.waitForTimeout(6000); }
  assert.equal(await lines(), quiet, "nothing shown and nothing answered without his name"); assert.equal(asked.length, sent, "and nothing sent"); assert.equal(await p.inputValue("#say"), "");
  await p.evaluate(b => __w.speak(b), sound(TALK[0][0])); await p.waitForFunction(n => document.querySelectorAll("#log > *").length > n, quiet, { timeout:15000 }); console.log(LANG, "ignored two sentences without his name, answered the one with it");
  if (SHOTS) await p.screenshot({ path:`${SHOTS}/app-${LANG}-talk.png` });
  await p.tap("#talkBtn"); assert.equal(await p.evaluate(() => __w.open), false, "lets go of the microphone");
  // The AI: not a word goes out before a yes; after a no he uses his own sentences; after a yes he answers, in his own voice.
  const last = () => p.evaluate(() => [...document.querySelectorAll("#log .bot")].pop().textContent), bots = () => p.locator("#log .bot").count();
  const say = async (t, wait = 45000) => { const n = await bots(), at = Date.now(); await p.fill("#say", t); await p.click("#send"); return { answered:p.waitForFunction(n => document.querySelectorAll("#log .bot").length > n, n, { timeout:wait }).then(() => Date.now() - at) }; };
  const brainAwake = () => p.waitForFunction(() => document.getElementById("privacyChat").textContent, null, { timeout:30000 }), before = asked.length;
  await open(); await p.click(`#langs [data-l=${LANG}]`); await brainAwake();
  let a = await say(AI[0]); await p.waitForSelector("#ai[open]"); assert.match(await p.textContent("#aiP"), /AI|IA/); assert.match(await p.textContent("#aiP"), /16/); if (SHOTS) await p.screenshot({ path:`${SHOTS}/app-${LANG}-ai.png` });
  await p.waitForTimeout(400); assert.equal(asked.length, before, "nothing sent before the yes"); await p.click("#aiNo"); await a.answered; assert.doesNotMatch(await last(), AI[1]); assert.equal(asked.length, before, "nothing sent after a no");
  await open(); await p.click(`#langs [data-l=${LANG}]`); await brainAwake();
  a = await say(AI[0]); await p.click("#aiYes"); console.log(LANG, "AI after", await a.answered, "ms:", await last()); assert.match(await last(), AI[1]); if (!ONLINE) await p.waitForFunction(t => [...document.querySelectorAll("#log .bot")].pop().textContent.endsWith(t), AI[6], { timeout:9000 });
  a = await say(AI[3]); console.log(LANG, "weather after", await a.answered, "ms:", await last()); assert.match(await last(), AI[4]); assert.match(await last(), AI[5]);
  if (!ONLINE) assert.deepEqual(Object.keys(asked[before][1]).sort(), ["history", "lang", "now", "text", "zone"]);
  await p.waitForFunction(() => !__kim.state().speaking, null, { timeout:30000 }); assert.deepEqual(await p.evaluate(() => __kim.missed), [], "every sentence has his own voice");
  if (SHOTS) await p.screenshot({ path:`${SHOTS}/app-${LANG}-answers.png` });
  if (process.env.AGAIN) {                                       // the second visit: nothing to download, and another language asks again
    const seen = []; p.on("request", r => { if (/\/hf\//.test(r.url())) seen.push(r.url()); }); await open();
    await p.tap("#talkBtn"); await p.tap("#askYes"); await p.waitForFunction(() => __w.open, null, { timeout:60000 }); assert.deepEqual(seen, [], "the speech file is kept");
    await p.tap("#langs [data-l=pt]"); await p.waitForFunction(() => !__w.open); await p.tap("#talkBtn"); await p.waitForSelector("#ask[open]"); assert.match(await p.textContent("#askP"), /156 MB/); await p.tap("#askNo");
    await p.evaluate(() => localStorage.setItem("kimmy-ears-try", "2")); await open(); await p.tap("#talkBtn"); await p.waitForSelector("#ask[open]"); assert.doesNotMatch(await p.textContent("#askP"), /MB/, "after two crashes it leaves the big file alone");
  }
  assert.deepEqual(errors, []); assert.deepEqual(outside.filter(u => !ONLINE || !/^https:\/\/([\w-]+\.)*(huggingface\.co|hf\.co|hf\.space)\//.test(u)).filter(u => !/^https:\/\/(ricardocipriano-kimmy-chat\.hf\.space|api\.met\.no)\//.test(u)), [], "asks nothing of any other site"); assert.deepEqual(await p.evaluate(() => __w.bad), []);
  await browser.close(); server.close(); console.log(LANG, "app: all checks passed; answers after", slow.join(" "), "ms");
})().catch(e => { console.error(LANG, e); process.exit(1); });
