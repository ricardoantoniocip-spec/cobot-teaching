// Kimmy as a free app: the same page as robotonic.eu/kimmy, without any paid service behind it.
//  - open questions go to a free Space of ours (brain/) with an open AI model, after the visitor's yes. Until it is awake, and when it
//    fails, Kimmy answers with his own rules and recorded sentences;
//  - the weather comes from MET Norway (api.met.no), fetched by this page;
//  - on iPhones, iPads and browsers without speech recognition, the phone itself turns speech into text (listen-worker.js).
// Loaded before app.js, because app.js asks for both services when it starts.
"use strict";
(() => {
  const TRY = "kimmy-ears-try";                            // still set when the page starts: the phone closed the page while the model was loading
  let killed = false; try { killed = +localStorage.getItem(TRY) >= 2; } catch (e) {}
  const mark = v => { try { v ? localStorage.setItem(TRY, v + +(localStorage.getItem(TRY) || 0)) : localStorage.removeItem(TRY); } catch (e) {} };

  let worker = null, ready = "", getting = null, turn = 0;
  function get(lang, onProgress) {                         // the ears for one language; the previous ones go, to save memory
    if (ready === lang) return Promise.resolve();
    if (getting && getting.lang === lang) return getting.done;
    if (worker) worker.terminate();
    ready = ""; mark(1); const w = worker = new Worker("listen-worker.js", { type:"module" });
    const done = new Promise((ok, no) => {
      w.onerror = e => no(new Error(e.message || "worker"));
      w.onmessage = ({ data:m }) => {
        if (m.u) { if (m.u === turn && live.heard) live.heard(m); }
        else if (m.progress) onProgress(m.progress);
        else if (m.ready) { ready = m.ready; ok(); }
        else if (m.failed) no(new Error(m.failed));
      };
    }).finally(() => { mark(0); if (worker === w) getting = null; });
    getting = { lang, done }; w.postMessage({ load:lang }); return done;
  }
  const live = window.kimmyLive = {                         // ears.js hands over the sound while someone talks
    heard:null, begin() { turn++; if (ready) worker.postMessage({ begin:turn }); }, push(sound) { if (ready) worker.postMessage({ u:turn, sound }); }, peek() { if (ready) worker.postMessage({ u:turn, peek:true }); },
  };

  // ---------- the AI ----------
  const BRAIN = "https://ricardocipriano-kimmy-chat.hf.space/gradio_api/call/";
  async function* parts(name, data, signal) {              // Gradio: ask for a ticket, then read the answer as it comes, piece by piece
    const j = await (await net(BRAIN + name, { method:"POST", signal, headers:{ "content-type":"application/json" }, body:JSON.stringify({ data:data ? [JSON.stringify(data)] : [] }) })).json();
    const r = (await net(BRAIN + name + "/" + j.event_id, { signal })).body.getReader(), dec = new TextDecoder(); let t = "", had = "", any = false;
    for (;;) {
      const { done, value } = await r.read(); if (done) break;
      t += dec.decode(value, { stream:true });
      for (let m; (m = /event: (\w+)\s*?\ndata: (.*)\r?\n/.exec(t));) {
        t = t.slice(m.index + m[0].length); if (m[1] === "error") throw new Error("no answer");
        const v = m[1] === "heartbeat" ? null : JSON.parse(m[2]); if (v && v[0] && v[0] !== had) { had = v[0]; any = true; yield JSON.parse(had); }      // the last piece can come twice
        if (m[1] === "complete") return;
      }
    }
    if (!any) throw new Error("no answer");
  }
  async function call(...a) { for await (const v of parts(...a)) return v; throw new Error("no answer"); }
  const sound = b64 => b64 ? URL.createObjectURL(new Blob([Uint8Array.from(atob(b64), c => c.charCodeAt(0))], { type:"audio/mpeg" })) : null;
  let awake = false, app = null;
  (async () => {                                           // it sleeps when nobody has used it for two days: this wakes it
    for (let i = 0; i < 40 && !awake; i++) {
      if (i) await new Promise(f => setTimeout(f, 15000));
      const say = await call("hello", null, AbortSignal.timeout(12000)).catch(() => null);
      if (say) { awake = true; const go = () => { if (!app) return setTimeout(go, 200); for (const l in say) if (say[l]) app.withAnswer[l + app.thinking(l)] = sound(say[l]); app.setChat({ chat:true, open:true, ask:think }); }; go(); }
    }
  })();
  async function forecast(w, signal) {                     // the few numbers the sentence needs, for the visitor's today or tomorrow
    const r = await net(`https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=${w.lat}&lon=${w.lon}`, { signal }); if (!r.ok) throw new Error("weather " + r.status);
    const all = (await r.json()).properties.timeseries, day = new Date(); if (w.day === "tomorrow") day.setDate(day.getDate() + 1);
    let hours = all.filter(h => new Date(h.time).toDateString() === day.toDateString()); if (hours.length < 2) hours = all.slice(0, 6);
    const temp = hours.map(h => h.data.instant.details.air_temperature), next = h => h.data.next_1_hours || h.data.next_6_hours || h.data.next_12_hours || { summary:{}, details:{} };
    const at = w.day === "tomorrow" ? hours.find(h => new Date(h.time).getHours() >= 12) || hours[0] : hours[0];
    return { now:temp[0], high:Math.max(...temp), low:Math.min(...temp), rain:hours.reduce((n, h) => n + ((next(h).details || {}).precipitation_amount || 0), 0), sky:next(at).summary.symbol_code || "cloudy" };
  }
  async function think(q, signal) {                        // the first sentence, and next() for the ones after it
    const all = parts("talk", { text:q.text, lang:q.lang, history:q.history, now:q.now, zone:q.zone }), late = ms => new Promise((_, no) => setTimeout(no, ms, new Error("too late")));
    const next = async ms => { const { value:v } = await Promise.race([all.next(), late(ms)]); return v && { ...v, audio:sound(v.audio) }; };
    let v = await next(25000); if (!v) return null;
    if (v.weather) { v = await call("weather", { lang:v.lang, place:v.weather.place, day:v.weather.day, ...await forecast(v.weather, signal) }, signal); return { lang:v.lang, say:v.say, audio:sound(v.audio) }; }
    return { ...v, next:() => next(12000).catch(() => null) };
  }

  const answer = v => new Response(JSON.stringify(v), { headers:{ "content-type":"application/json" } }), net = window.fetch.bind(window);
  window.fetch = async (url, o = {}) => {
    const u = String(url);
    if (u.startsWith("/api/kimmy")) return answer({ chat:awake && !!app, open:true });
    if (!u.startsWith("/api/hear")) return net(url, o);
    return answer({ hear:!killed && !!window.Worker });
  };

  const SIZE = { en:71, nl:156, pt:156 };
  const TEXT = {
    en:{ ask:n => `Kimmy is an AI with a computer-made voice, not a person. He turns your voice into text on this device. Your voice never leaves it. The first time, he downloads a speech file of ${n} MB, so Wi-Fi is best.`, yes:"Agree and talk", get:p => `Getting Kimmy's ears ready… ${p}%`, almost:"Almost ready…", tap:"Ready. Tap Talk to Kimmy.", bad:"The speech file didn't arrive. Check your connection and tap Talk to Kimmy again. Typing works too." },
    nl:{ ask:n => `Kimmy is een AI met een computerstem, geen mens. Hij zet je stem op dit apparaat zelf om in tekst. Je stem gaat nergens heen. De eerste keer haalt hij een spraakbestand van ${n} MB op, dus liefst via wifi.`, yes:"Akkoord en praten", get:p => `Kimmy's oren worden klaargezet… ${p}%`, almost:"Bijna klaar…", tap:"Klaar. Tik op Praat met Kimmy.", bad:"Het spraakbestand kwam niet aan. Kijk of je verbinding hebt en tik nog eens op Praat met Kimmy. Typen werkt ook." },
    pt:{ ask:n => `O Kimmy é uma IA com voz de computador, não uma pessoa. Transforma a sua voz em texto neste aparelho. A sua voz nunca sai daqui. Da primeira vez descarrega um ficheiro de voz de ${n} MB, por isso é melhor usar Wi-Fi.`, yes:"Aceitar e falar", get:p => `A preparar os ouvidos do Kimmy… ${p}%`, almost:"Quase pronto…", tap:"Pronto. Toque em Falar com o Kimmy.", bad:"O ficheiro de voz não chegou. Veja a ligação e toque outra vez em Falar com o Kimmy. Escrever também funciona." },
  };
  const AI = {                                             // which AI gets the words, instead of the website's
    en:{ askChat:" What you say or type goes, as text, to an open AI model (Google's Gemma) that we run at Hugging Face, a company in the United States, where privacy rules are different, so Kimmy can answer. We don't keep it. Please don't share private or medical details. Under 16? Ask a parent first. You can stop at any time.", typeChat:"Kimmy asks before he uses AI. We keep nothing you say. " },
    nl:{ askChat:" Wat je zegt of typt gaat als tekst naar een open AI-model (Gemma van Google) dat we draaien bij Hugging Face, een bedrijf in de Verenigde Staten, waar andere privacyregels gelden, zodat Kimmy kan antwoorden. Wij bewaren het niet. Deel geen privé- of medische gegevens. Jonger dan 16? Vraag het eerst aan je ouders. Je kunt altijd stoppen.", typeChat:"Kimmy vraagt het eerst voordat hij AI gebruikt. We bewaren niets van wat je zegt. " },
    pt:{ askChat:" O que diz ou escreve segue, em texto, para um modelo de IA aberto (o Gemma, da Google) que usamos na Hugging Face, uma empresa dos Estados Unidos, onde as regras de privacidade são outras, para o Kimmy poder responder. Não o guardamos. Não partilhe dados privados ou médicos. Menos de 16 anos? Peça primeiro aos seus pais. Pode parar quando quiser.", typeChat:"O Kimmy pergunta antes de usar IA. Não guardamos nada do que diz. " },
  };
  const TRY_AI = { en:["What's the weather like today?", "What is the capital of Portugal?"], nl:["Wat voor weer is het vandaag?", "Wat is de hoofdstad van Portugal?"], pt:["Como está o tempo hoje?", "Qual é a capital de Portugal?"] };
  window.kimmyApp = K => {                                 // app.js calls this when it has started (build.mjs adds the call)
    app = K; for (const l in AI) Object.assign(K.UI[l], AI[l]); for (const l in TRY_AI) K.UI[l].chips = [K.UI[l].chips[0], ...TRY_AI[l], ...K.UI[l].chips.slice(1)];
    const { $, UI, note } = K, off = () => K.ownEars() && ready !== K.hear;
    for (const l in TEXT) UI[l].askOwn = TEXT[l].ask(SIZE[l]);
    $("talkBtn").addEventListener("click", () => { if (!K.convo && off()) K.askAgain(); }, true);         // a new language is a new download: ask first
    $("langs").addEventListener("click", () => { if (K.convo && off()) { K.stopTalk(); note(TEXT[K.hear].tap.replace(/^[^.]*\. /, "")); } });
    $("askYes").addEventListener("click", async e => {
      const l = K.hear; if (!off()) return;
      e.stopImmediatePropagation(); $("ask").close(); $("talkBtn").disabled = true;
      const show = p => { if (K.hear === l) note(p < 1 ? TEXT[l].get(Math.floor(p * 100)) : TEXT[l].almost); }; show(0);
      try {
        await get(l, show); $("talkBtn").disabled = false;
        if (K.hear !== l) note(""); else if (document.hidden) note(TEXT[l].tap); else $("askYes").click();       // now app.js opens the microphone
      } catch (x) {
        $("talkBtn").disabled = false; K.trace("ears failed: " + x.message); note(TEXT[K.hear].bad);
        if (!/download|fetch|network|load failed/i.test(x.message)) K.noEars();                               // this phone can't run it: use the browser's own, if it has one
      }
    }, true);
  };
})();
