// Kimmy as a free app: the same page as robotonic.eu/kimmy, without any paid service behind it.
//  - no chat service: Kimmy answers with his own rules and recorded sentences;
//  - on iPhones, iPads and browsers without speech recognition, the phone itself turns speech into text (listen-worker.js).
// Loaded before app.js, because app.js asks for both services when it starts.
"use strict";
(() => {
  const TRY = "kimmy-ears-try";                            // still set when the page starts: the phone closed the page while the model was loading
  let killed = false; try { killed = +localStorage.getItem(TRY) >= 2; } catch (e) {}
  const mark = v => { try { v ? localStorage.setItem(TRY, v + +(localStorage.getItem(TRY) || 0)) : localStorage.removeItem(TRY); } catch (e) {} };

  let worker = null, ready = "", getting = null, ids = 0; const waiting = new Map();
  function get(lang, onProgress) {                         // the ears for one language; the previous ones go, to save memory
    if (ready === lang) return Promise.resolve();
    if (getting && getting.lang === lang) return getting.done;
    if (worker) { worker.terminate(); for (const f of waiting.values()) f({ error:true }); waiting.clear(); }
    ready = ""; mark(1); const w = worker = new Worker("listen-worker.js", { type:"module" });
    const done = new Promise((ok, no) => {
      w.onerror = e => no(new Error(e.message || "worker"));
      w.onmessage = ({ data:m }) => {
        if (m.id) { const f = waiting.get(m.id); waiting.delete(m.id); if (f) f(m.failed ? { error:true } : { text:m.text }); }
        else if (m.progress) onProgress(m.progress);
        else if (m.ready) { ready = m.ready; ok(); }
        else if (m.failed) no(new Error(m.failed));
      };
    }).finally(() => { mark(0); if (worker === w) getting = null; });
    getting = { lang, done }; w.postMessage({ load:lang }); return done;
  }
  const hear = (lang, sound) => ready !== lang ? Promise.resolve({ error:true }) : new Promise(f => { waiting.set(++ids, f); worker.postMessage({ id:ids, sound }, [sound.buffer]); });

  const answer = v => new Response(JSON.stringify(v), { headers:{ "content-type":"application/json" } }), net = window.fetch.bind(window);
  window.fetch = async (url, o = {}) => {
    const u = String(url);
    if (u.startsWith("/api/kimmy")) return answer({ chat:false });
    if (!u.startsWith("/api/hear")) return net(url, o);
    if (o.method !== "POST") return answer({ hear:!killed && !!window.Worker });
    return answer(await hear(new URLSearchParams(u.split("?")[1]).get("lang"), Float32Array.from(new Int16Array(o.body, 44), v => v / 32768)));
  };

  const SIZE = { en:71, nl:156, pt:156 };
  const TEXT = {
    en:{ ask:n => `Kimmy turns your voice into text on this device. Your voice never leaves it. The first time, he downloads a speech file of ${n} MB, so Wi-Fi is best.`, yes:"Agree and talk", get:p => `Getting Kimmy's ears ready… ${p}%`, almost:"Almost ready…", tap:"Ready. Tap Talk to Kimmy.", bad:"The speech file didn't arrive. Check your connection and tap Talk to Kimmy again. Typing works too." },
    nl:{ ask:n => `Kimmy zet je stem op dit apparaat zelf om in tekst. Je stem gaat nergens heen. De eerste keer haalt hij een spraakbestand van ${n} MB op, dus liefst via wifi.`, yes:"Akkoord en praten", get:p => `Kimmy's oren worden klaargezet… ${p}%`, almost:"Bijna klaar…", tap:"Klaar. Tik op Praat met Kimmy.", bad:"Het spraakbestand kwam niet aan. Kijk of je verbinding hebt en tik nog eens op Praat met Kimmy. Typen werkt ook." },
    pt:{ ask:n => `O Kimmy transforma a sua voz em texto neste aparelho. A sua voz nunca sai daqui. Da primeira vez descarrega um ficheiro de voz de ${n} MB, por isso é melhor usar Wi-Fi.`, yes:"Aceitar e falar", get:p => `A preparar os ouvidos do Kimmy… ${p}%`, almost:"Quase pronto…", tap:"Pronto. Toque em Falar com o Kimmy.", bad:"O ficheiro de voz não chegou. Veja a ligação e toque outra vez em Falar com o Kimmy. Escrever também funciona." },
  };
  window.kimmyApp = K => {                                 // app.js calls this when it has started (build.mjs adds the call)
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
