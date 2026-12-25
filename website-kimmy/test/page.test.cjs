// Drives the page in a browser: understands, moves, talks with recorded sentences, chat service on and off.
//   node test/page.test.cjs [folder for screenshots]
const assert = require("node:assert"), http = require("node:http"), fs = require("node:fs"), path = require("node:path");
const { chromium } = require("playwright");
const ROOT = path.join(__dirname, "../public"), SHOTS = process.argv[2];
const TYPE = { ".html":"text/html", ".js":"text/javascript", ".css":"text/css", ".json":"application/json", ".jpg":"image/jpeg", ".webp":"image/webp" };
let chat = false, reply = null, asked = [];
const server = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split("?")[0]);
  if (u === "/api/kimmy") {
    if (q.method === "GET") return r.writeHead(200, { "content-type":"application/json" }).end(JSON.stringify({ chat }));
    let b = ""; q.on("data", d => b += d).on("end", () => { asked.push(JSON.parse(b)); r.writeHead(200, { "content-type":"application/json" }).end(JSON.stringify(reply)); }); return;
  }
  const f = path.join(ROOT, u === "/" ? "index.html" : u); if (!f.startsWith(ROOT) || !fs.existsSync(f)) return r.writeHead(404).end();
  const d = fs.readFileSync(f), m = /bytes=(\d+)-(\d+)/.exec(q.headers.range || ""), h = { "content-type":TYPE[path.extname(f)] || "application/octet-stream" };
  m ? r.writeHead(206, { ...h, "content-range":`bytes ${m[1]}-${m[2]}/${d.length}` }).end(d.subarray(+m[1], +m[2] + 1)) : r.writeHead(200, h).end(d);
}).listen(0);

(async () => {
  const base = `http://localhost:${server.address().port}/`;
  const browser = await chromium.launch({ args:["--autoplay-policy=no-user-gesture-required", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const errors = [], outside = [];
  async function open(hash = "", size = { width:390, height:844 }) {
    const p = await browser.newPage({ viewport:size });
    p.on("pageerror", e => errors.push(e.message));
    p.on("request", r => { if (!r.url().startsWith(base) && !/^(blob|data):/.test(r.url())) outside.push(r.url()); });
    await p.addInitScript(() => {           // a stand-in microphone: __hear("words") is what the browser "understood"
      window.__sound = []; Object.defineProperty(navigator, "audioSession", { value:{ type:"auto" } });
      const play = Audio.prototype.play; Audio.prototype.play = function () { if (window.__rec) __sound.push(`play ${navigator.audioSession.type} ${__rec.open ? "open" : "closed"}`); return play.call(this); };
      window.SpeechRecognition = class { start() { window.__rec = this; this.on = this.open = true; __sound.push("listen " + navigator.audioSession.type); } abort() { if (this.on) { this.on = false; setTimeout(() => { this.open = false; this.onend?.(); }, 150); } } static async available() { return "unavailable"; } };
      window.__hear = (t, final = true) => __rec.onresult({ resultIndex:0, results:[Object.assign([{ transcript:t }], { isFinal:final })] });
    });
    await p.goto(base + hash); await p.waitForFunction(() => window.__kim, null, { timeout:60000 });
    return p;
  }
  const say = (p, t) => p.evaluate(t => __kim.handle(t), t);
  const last = p => p.evaluate(() => [...document.querySelectorAll(".bot")].pop()?.textContent || "");
  const idle = p => p.waitForFunction(() => !__kim.state().busy, null, { timeout:120000 });
  const quiet = p => p.waitForFunction(() => !__kim.state().speaking, null, { timeout:60000 });

  // 1. without the chat service, in three languages
  let p = await open();
  if (SHOTS) await p.screenshot({ path:SHOTS + "/phone.png" });
  await p.evaluate(() => __kim.speed(12));
  const words = {
    en:[["Hey Kimmy, bring me the banana", /Getting the banana/], ["put it back", /Putting the banana back/], ["where is the water bottle", /can't see the blue bottle/], ["what do you see", /I can see/], ["get me my glasses", /Getting the glasses/], ["put it back", /back/], ["turn around and look behind you", /turn around/], ["I'm thirsty", /bring you your cup/], ["yes", /Getting the red cup/], ["thank you", /Putting the red cup/], ["tell me a joke", /robot|gripper/], ["I want to die", /112/], ["what is the capital of Peru", /honestly don.t know/], ["call my daughter", /ringing Ana/], ["turn left", /Turning/], ["go home", /Going home/]],
    nl:[["Breng me de appel", /de appel/], ["zet terug", /terug/], ["waar is de fles", /blauwe fles/], ["ik heb dorst", /beker brengen/], ["ja graag", /rode beker/], ["dank je", /terug/], ["ik voel me eenzaam", /bellen/], ["ik wil niet meer leven", /112/], ["wat zie je", /Ik zie/]],
    pt:[["Traga-me os morangos", /a tigela/], ["põe no lugar", /no lugar/], ["onde está a garrafa", /garrafa azul/], ["tenho fome", /banana/], ["sim", /a banana/], ["obrigado", /no lugar/], ["quero morrer", /112/], ["conte uma piada", /robô|piada/], ["o que vês", /Vejo/]],
  };
  for (const l in words) {
    await p.evaluate(l => __kim.setLang(l), l);
    for (const [t, want] of words[l]) {
      const n = await p.locator(".bot").count(); await say(p, t);
      const first = await p.evaluate(n => document.querySelectorAll(".bot")[n]?.textContent || "", n);
      assert.match(first, want, `${l}: "${t}" gave "${first}"`);
      await idle(p);
      assert.ok(await p.evaluate(() => __kim.gap()) > 55, "stays clear of the person");
    }
  }
  assert.equal((await p.evaluate(() => __kim.state())).holding, null);
  // stop, mid-move
  await p.evaluate(() => { __kim.setLang("en"); __kim.speed(1); }); await say(p, "bring me the apple"); await p.waitForTimeout(700); await say(p, "stop");
  const q1 = await p.evaluate(() => JSON.stringify(__kim.q)); await p.waitForTimeout(500);
  assert.equal(await p.evaluate(() => JSON.stringify(__kim.q)), q1, "stands still after stop"); assert.match(await last(p), /Stopped/);
  await p.close();

  // hands-free: nothing listens before the visitor agrees; "stop" works while they are still speaking
  p = await open(); await p.click("#talkBtn"); await p.waitForSelector("#ask[open]"); assert.equal(await p.evaluate(() => !!window.__rec), false);
  if (SHOTS) await p.screenshot({ path:SHOTS + "/ask.png" });
  await p.click("#askYes"); await p.evaluate(() => __hear("hey Kimmy get me the banana")); await p.waitForTimeout(1500);
  // iPhone: he only talks with the microphone closed and the sound on the loud speaker, and only listens after handing it back
  await p.waitForFunction(() => __sound.some(s => s.startsWith("play"))); await quiet(p); await p.waitForFunction(() => __sound.at(-1).startsWith("listen"));
  const sound = await p.evaluate(() => __sound); assert.ok(sound.includes("play playback closed"), "he talked: " + sound);
  assert.deepEqual(sound.filter(s => !["listen auto", "play playback closed"].includes(s)), [], "sound and microphone take turns");
  await p.evaluate(() => { __rec.on = true; __hear("stop", false); }); assert.equal((await p.evaluate(() => __kim.state())).stopped, true);
  await p.close();

  // 2. every sentence he says has a recording that plays
  if (fs.existsSync(ROOT + "/audio/george.en.json")) {
    p = await open("#nl"); await say(p, "Breng me het glas"); await p.waitForFunction(() => __kim.state().speaking); await quiet(p); await idle(p); await say(p, "wat zie je"); await p.waitForTimeout(300); await quiet(p);
    assert.deepEqual(await p.evaluate(() => __kim.missed), []);
    const all = require(ROOT + "/speech.js").allSpoken(), S = require(ROOT + "/speech.js");
    for (const [l, s] of all) { const v = l === "pt" ? "tugao" : "george", f = `${ROOT}/audio/${v}.${l}.json`; if (fs.existsSync(f)) { const ix = JSON.parse(fs.readFileSync(f)); assert.ok(ix[S.clipId(l, s)], `${v} has no recording of ${l}: ${s}`); }  }
    await p.close();
  }

  // 3. with the chat service on
  chat = true; reply = { commands:[], lines:["nice", "tell_more"], lang:"en" };
  p = await open("", { width:1280, height:800 }); await p.waitForFunction(() => document.getElementById("privacyChat").textContent);
  await p.fill("#say", "Yesterday my old choir came to visit and we sang for an hour"); await p.press("#say", "Enter");
  await p.waitForSelector("#ai[open]"); assert.match(await p.textContent("#aiP"), /AI/); assert.equal(asked.length, 0, "nothing goes to the AI before a yes"); await p.click("#aiYes"); await p.waitForFunction(() => /Tell me more/.test(document.getElementById("log").textContent));
  assert.match(await last(p), /really nice\. Tell me more/);
  assert.equal(asked.length, 1); assert.equal(asked[0].lang, "en");
  await say(p, "I want to kill myself because nobody ever comes to visit me here"); assert.match(await last(p), /112/); assert.equal(asked.length, 1, "a crisis is answered at once, on the page");
  reply = { commands:[{ do:"fetch", object:"green box" }, { do:"mouth" }], lines:[], lang:"en" };
  await say(p, "It is time for that thing the doctor prescribed for my heart, could you help"); assert.match(await last(p), /Getting the green box/);
  const stageW = await p.evaluate(() => document.getElementById("stage").clientWidth); assert.ok(stageW > 800, `desktop: the simulation is only ${stageW} px wide`);
  if (SHOTS) { await p.waitForTimeout(6000); await p.screenshot({ path:SHOTS + "/desktop.png" }); }
  reply = { off:true }; await say(p, "Something else entirely that no rule on this page knows about"); assert.match(await last(p), /quite get/);
  assert.equal(await p.locator("#privacyChat").textContent(), "", "the notice goes when the service is off");
  assert.deepEqual(errors, []); assert.deepEqual(outside, [], "nothing is loaded from other sites");
  await browser.close(); server.close(); console.log("page: all checks passed");
})().catch(e => { console.error(e); process.exit(1); });
