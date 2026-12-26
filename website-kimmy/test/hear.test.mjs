// Checks the speech-to-text function without any account: Google and the ticket store are stand-ins.
import assert from "node:assert";
import { build } from "esbuild";

const fake = {
  name: "fake-store",
  setup(b) {
    b.onResolve({ filter: /^@netlify\/blobs$/ }, () => ({ path: "store", namespace: "fake" }));
    b.onLoad({ filter: /.*/, namespace: "fake" }, () => ({ contents: `
      const m = new Set();
      export const getStore = () => ({ list: async ({ prefix }) => ({ blobs: [...m].filter(k => k.startsWith(prefix)) }),
        set: async (k, v, o) => { if (o.onlyIfNew && m.has(k)) return { modified: false }; m.add(k); return { modified: true }; } });` }));
  },
};
await build({ entryPoints: ["netlify/functions/hear.mts"], bundle: true, platform: "node", format: "esm", outfile: "test/.build/hear.mjs", plugins: [fake], logLevel: "error" });
const hear = (await import("./.build/hear.mjs")).default;

let answer, sent, calls = 0;
globalThis.fetch = async (url, init) => { calls++; sent = { url, body: JSON.parse(init.body) }; return answer instanceof Response ? answer.clone() : Response.json({ candidates: [{ content: { parts: [{ text: JSON.stringify(answer) }] } }] }); };
const wav = (n = 32000) => { const b = Buffer.alloc(44 + n); b.write("RIFF", 0); b.write("WAVEfmt ", 8); return b; };
const post = (body = wav(), lang = "nl", origin = "https://site.test") => hear(new Request(`https://site.test/api/hear?lang=${lang}`, { method: "POST", headers: { origin }, body }));
const json = async r => (await r).json();

assert.deepEqual(await json(hear(new Request("https://site.test/api/hear"))), { hear: false });
assert.deepEqual(await json(post()), { off: true });
process.env.KIMMY_CHAT = "on";
assert.equal((await post()).status, 503, "no key: the page may ask again"); assert.equal(calls, 0);
setTimeout(() => { process.env.GEMINI_API_KEY = "test"; process.env.GOOGLE_GEMINI_BASE_URL = "https://gateway.test/"; }, 400);   // the key comes a moment later
process.env.KIMMY_MONTHLY_SENTENCES = "7"; answer = { speech: true, text: "hi" };
assert.deepEqual(await json(post()), { text: "hi" }); calls = 0;
Object.assign(process.env, { GEMINI_API_KEY: "test", GOOGLE_GEMINI_BASE_URL: "https://gateway.test/", KIMMY_MONTHLY_SENTENCES: "7" });
assert.deepEqual(await json(hear(new Request("https://site.test/api/hear"))), { hear: true });
assert.equal((await post(wav(), "en", "https://other.test")).status, 403);
assert.equal((await post(Buffer.alloc(5000))).status, 400);
assert.equal((await post(wav(500000))).status, 413);
assert.equal(calls, 0);

answer = { speech: true, text: " Pak de  rode beker " };
assert.deepEqual(await json(post()), { text: "Pak de rode beker" });
assert.match(sent.url, /^https:\/\/gateway\.test\/v1beta\/models\/gemini-[\w.-]+:generateContent$/);
assert.match(sent.body.systemInstruction.parts[0].text, /Dutch/);
await post(wav(), "constructor"); assert.match(sent.body.systemInstruction.parts[0].text, /English/);
answer = { speech: false, text: "Thank you for watching" }; assert.deepEqual(await json(post()), { text: "" });
answer = new Response("busy", { status: 429 }); assert.deepEqual(await json(post()), { error: "service" });

answer = { speech: true, text: "hi" };
const many = await Promise.all(Array.from({ length: 10 }, () => json(post())));
assert.equal(many.filter(v => v.text).length, 2, "the monthly limit holds"); assert.equal(calls, 6);
console.log("hearing function: all checks passed");
