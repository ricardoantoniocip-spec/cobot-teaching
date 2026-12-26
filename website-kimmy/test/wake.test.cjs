// The wake word: which part of what the microphone heard is meant for Kimmy? Everything else must be dropped.
const assert = require("node:assert"), fs = require("node:fs"), path = require("node:path");
const js = fs.readFileSync(path.join(__dirname, "../public/app.js"), "utf8"), cut = (a, b) => js.slice(js.indexOf(a), js.indexOf(b, js.indexOf(a)));
const { forHim, set } = new Function(`let awakeUntil = 0, near = 0; ${cut("const WAKE_RE", "\n")} ${cut("const sentences", "\n")} ${cut("function forHim", "\nconst moving")}; return { forHim, set(a, n) { awakeUntil = a; near = n; } };`)();
set(0, 0);                                                  // he is waiting for his name
for (const [said, want] of [
  ["Hey Kimmy, can you get me the glass?", "can you get me the glass?"], ["Hey, Kimmy. Bring me the banana.", "Bring me the banana."], ["Fine. I would have. Hey, Kimmy, can you get me the glass? Put it back.", "can you get me the glass?"],
  ["Bring me the banana, Kimmy.", "Bring me the banana,"], ["Hey Kimmy.", "Kimmy"], ["Yes, fine. Kimmy!", "Kimmy"], ["Hoi Kimi, kun je mijn bril pakken?", "kun je mijn bril pakken?"], ["Hoikimi, kun je mijn bril pakken", "kun je mijn bril pakken"],
  ["Olá Kimmy, traga-me a maçã, por favor.", "traga-me a maçã, por favor."], ["Olá Kino, traga-me a maçã", "traga-me a maçã"], ["Olaquim, traga-me a maçã", "traga-me a maçã"], ["O laquim, traga-me a maçã", "traga-me a maçã"], ["Olá Kimim, traga-me a maçã", "traga-me a maçã"], ["O Joaquim traz a maçã", null], ["Olá Kim, estou com sede. Traz a água.", "estou com sede. Traz a água."],
  ["Bring me the banana.", null], ["Thank you, see you tomorrow.", null], ["Tim is my brother", null], ["O cinema era bom", null], ["the kimono is red", null], ["Vertel eens een grap.", null],
]) assert.equal(forHim(said), want, said);
const now = performance.now(); set(now + 5000, .08);         // a talk is going on
assert.equal(forHim("Tell me a joke.", { began:now, level:.07, room:.004 }), "Tell me a joke.");
assert.equal(forHim("Tell me a joke.", { began:now, level:.03, room:.004 }), null, "a voice much further away");
assert.equal(forHim("Tell me a joke.", { began:now, level:.05, room:.03 }), null, "no louder than the room");
assert.equal(forHim("Tell me a joke.", { began:now + 6000, level:.08, room:.004 }), null, "too late: he needs his name again");
assert.equal(forHim("Hey Kimmy, tell me a joke.", { began:now + 6000, level:.02, room:.03 }), "tell me a joke.", "his name always works");
console.log("wake word: all checks passed");
