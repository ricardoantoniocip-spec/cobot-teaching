// Kimmy's ears for iPhones, iPads and browsers that can't turn speech into text themselves.
// Safari's own speech recognition can go deaf after a few turns, until Safari is closed (https://bugs.webkit.org/show_bug.cgi?id=321436),
// and it keeps the phone in call mode, with the sound on the quiet earpiece. So here the page records one sentence at a time itself,
// lets go of the microphone completely while Kimmy talks, and has /api/hear turn the sentence into text.
//   const ears = Ears({ lang, onText, onVoice, onState, onFail }); await ears.open(); await ears.close();
"use strict";
const Ears = ({ lang, onText, onVoice, onState, onFail, trace = () => {} }) => {
  const QUIET_MS = 700, MIN_MS = 220, MAX_MS = 12000, PRE_MS = 350, RATE = 16000;
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const within = (p, ms) => Promise.race([p, wait(ms).then(() => { throw new Error("timeout"); })]);
  let turn = 0, stream = null, ctx = null, watch = 0, tries = 0;
  let pre = [], said = null, voiced = 0, quiet = 0, recent = [], floor = .004, pending = 0;

  function drop() {                                        // let go of the microphone and the sound engine
    clearInterval(watch); said = null; pre = []; recent = [];
    if (stream) { for (const t of stream.getTracks()) { t.onended = null; t.stop(); } stream = null; }
    if (ctx) { const c = ctx; ctx = null; return Promise.race([c.close().catch(() => {}), wait(500)]); }
    return Promise.resolve();
  }
  async function close() { turn++; tries = 0; trace("mic closed"); await drop(); }

  async function open() {
    const mine = ++turn; await drop(); if (mine !== turn) return;
    let s, c;
    try {
      s = await within(navigator.mediaDevices.getUserMedia({ audio:{ channelCount:1, echoCancellation:true, noiseSuppression:true, autoGainControl:true } }), 60000);   // time to answer the browser's question
      if (mine !== turn) { s.getTracks().forEach(t => t.stop()); return; }
      stream = s; ctx = c = new (window.AudioContext || window.webkitAudioContext)();
      await within(Promise.all([c.audioWorklet.addModule("ears-worklet.js"), c.resume()]), 4000);
      if (mine !== turn) return;
      const node = new AudioWorkletNode(c, "kimmy-ears"), mute = c.createGain(); mute.gain.value = 0;
      let last = performance.now(), alive = last;            // last sound data, and the last that wasn't dead silence
      node.port.onmessage = e => { if (mine !== turn) return; last = performance.now(); if (piece(e.data, c.sampleRate)) { alive = last; tries = 0; } };
      c.createMediaStreamSource(s).connect(node); node.connect(mute); mute.connect(c.destination);
      s.getAudioTracks()[0].onended = () => again(mine, "ended");
      watch = setInterval(() => {                          // a microphone that is open but gives nothing: open it again
        const now = performance.now(); if (c.state !== "running") c.resume().catch(() => {});
        if (now - last > 2000 || now - alive > 4000) again(mine, "silent");
      }, 500);
      trace("mic open " + c.sampleRate); onState("listening");
    } catch (e) {
      if (mine !== turn) return;
      if (e && (e.name === "NotAllowedError" || e.name === "SecurityError")) { await close(); return onFail("denied"); }
      again(mine, e && (e.name + " " + e.message));
    }
  }
  async function again(mine, why) {
    if (mine !== turn) return;
    turn++; const now = turn; trace("mic again: " + why); await drop();
    if (++tries > 4) { tries = 0; return onFail("mic"); }
    await wait(300 * tries); if (now === turn) open();
  }

  function piece(x, rate) {                                // one piece of sound, about 45 ms; false if it is dead silence
    let sum = 0; for (const v of x) sum += v * v;
    const rms = Math.sqrt(sum / x.length), ms = x.length / rate * 1000; if (!rms) return false;
    const loud = rms > Math.max(.006, floor * 3);
    if (!said) floor += (rms - floor) * (rms < floor ? .3 : .02);   // follows the noise of the room
    recent.push(loud); if (recent.length > 5) recent.shift();
    if (!said) {
      pre.push(x); while (pre.length * ms > PRE_MS) pre.shift();
      if (recent.filter(Boolean).length >= 3) { said = pre; pre = []; voiced = 3 * ms; quiet = 0; trace("voice"); onVoice(); }
      return true;
    }
    said.push(x); if (loud) { voiced += ms; quiet = 0; onVoice(); } else quiet += ms;
    if (quiet > QUIET_MS || said.length * ms > MAX_MS) {
      const all = said, ok = voiced > MIN_MS;
      if (said.length * ms > MAX_MS) floor = Math.max(floor, level(all));   // not a sentence but a noisy room: get used to it
      said = null; recent = []; if (ok) send(all, rate);
    }
    return true;
  }
  function level(pieces) {                                 // the quietest fifth of it
    const r = pieces.map(p => Math.sqrt(p.reduce((s, v) => s + v * v, 0) / p.length)).sort((a, b) => a - b); return r[r.length / 5 | 0];
  }
  function wav(pieces, rate) {                             // 16 kHz, one channel: small enough to send quickly
    const x = new Float32Array(pieces.reduce((n, p) => n + p.length, 0)); let o = 0; for (const p of pieces) { x.set(p, o); o += p.length; }
    const step = rate / RATE, n = Math.floor(x.length / step), v = new DataView(new ArrayBuffer(44 + n * 2)), s = (at, t) => [...t].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)));
    s(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); s(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, RATE, true); v.setUint32(28, RATE * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); s(36, "data"); v.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) {
      const a = Math.floor(i * step), b = Math.max(a + 1, Math.floor((i + 1) * step)); let m = 0; for (let k = a; k < b; k++) m += x[k];
      v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, m / (b - a))) * 32767, true);
    }
    return v.buffer;
  }
  let line = Promise.resolve();                            // sentences come back in the order they were said
  function send(pieces, rate) {
    const body = wav(pieces, rate), l = lang(), t0 = performance.now(); pending++; onState("thinking");
    const ask = () => fetch("/api/hear?lang=" + l, { method:"POST", headers:{ "content-type":"audio/wav" }, body, signal:AbortSignal.timeout(12000) })
      .then(r => r.json()).catch(() => ({ error:true }));
    const answer = ask().then(async v => { if (!v.error) return v; trace("asking again"); await wait(300); return ask(); });
    line = line.then(async () => {
      const v = await answer; pending--; trace(`heard "${v.text || ""}" ${v.off ? "off " : v.error ? "error " : ""}${Math.round(performance.now() - t0)} ms`);
      if (v.off) return onFail("off");
      if (v.error) return onFail("net");
      if (!pending) onState("listening");
      if (v.text) onText(v.text);
    });
  }
  return { open, close, midSentence:() => !!said };
};
