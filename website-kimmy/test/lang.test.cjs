// Which language is a sentence in? Whatever language the page is in, a clear sentence must be recognised, and his own language must never be left by accident.
const assert = require("node:assert"), fs = require("node:fs"), path = require("node:path");
const js = fs.readFileSync(path.join(__dirname, "../public/app.js"), "utf8"), cut = (a, b) => js.slice(js.indexOf(a), js.indexOf(b, js.indexOf(a)));
const plain = new Function(cut("function plain", "\n") + "; return plain;")();
const guess = new Function("plain", `let lang; ${cut("const HINTS", "let lang")} ${cut("function guessLang", "const { LINES")}; return (l, t) => { lang = l; return guessLang(t); };`)(plain);
const SAID = {                                              // [sentences that must switch to the language, sentences that must only not leave it]
  en:[["what is the weather like today", "bring me the banana", "tell me a joke about the sea", "what is the capital of Portugal"], ["who was Vasco da Gama", "how old is Lisbon", "I am in Porto", "do you like fado", "banana", "yes please"]],
  nl:[["wat is de hoofdstad van Portugal", "wat voor weer is het vandaag", "breng me de appel", "vertel eens een grap", "ik voel me een beetje alleen"], ["wie was Vasco da Gama", "in welk land ligt Porto", "hoe oud is Lissabon", "regent het in Den Haag", "banaan"]],
  pt:[["Qual é a capital de Portugal?", "Como está o tempo hoje?", "Quem foi o Vasco da Gama?", "traz-me a banana", "sinto-me um pouco sozinho"], ["Que tempo faz hoje?", "Vai chover em Lisboa?", "Quantos anos tem o Porto?", "Fala-me de Camões", "Qual é o maior rio de Espanha?", "Conta uma piada", "Sabes cantar o fado de Coimbra?", "banana", "Está frio na Holanda?"]],
};
for (const [l, [clear, short]] of Object.entries(SAID)) {
  for (const t of clear) for (const from of ["en", "nl", "pt"]) assert.equal(guess(from, t), l, `"${t}" while the page is in ${from}`);
  for (const t of short) assert.equal(guess(l, t), l, `"${t}" leaves ${l}`);
}
console.log("language: all checks passed");
