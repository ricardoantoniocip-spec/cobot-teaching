// Checks the chat function without any account: Claude and the ticket store are stand-ins.
import assert from "node:assert";
import { build } from "esbuild";

const fake = {
  name: "fake-store",
  setup(b) {
    b.onResolve({ filter: /^@netlify\/blobs$/ }, () => ({ path: "store", namespace: "fake" }));
    b.onLoad({ filter: /.*/, namespace: "fake" }, () => ({ contents: `
      const m = globalThis.__tickets = new Set();
      export const getStore = () => ({ list: async ({ prefix }) => ({ blobs: [...m].filter(k => k.startsWith(prefix)) }),
        set: async (k, v, o) => { if (o.onlyIfNew && m.has(k)) return { modified: false }; m.add(k); return { modified: true }; } });` }));
  },
};
await build({ entryPoints: ["netlify/functions/kimmy.mts"], bundle: true, platform: "node", format: "esm", outfile: "test/.build/kimmy.mjs", plugins: [fake], banner: { js: "import{createRequire}from'module';const require=createRequire(import.meta.url);" }, logLevel: "error" });
const kimmy = (await import("./.build/kimmy.mjs")).default;

let answer, sent, calls = 0;
globalThis.fetch = async (url, init) => {
  calls++; sent = JSON.parse(init.body);
  return Response.json({ id: "m", type: "message", role: "assistant", model: sent.model, stop_reason: answer.stop ?? "end_turn", content: [{ type: "text", text: JSON.stringify(answer) }], usage: { input_tokens: 1, output_tokens: 1 } });
};
const post = (body, origin = "https://site.test") => kimmy(new Request("https://site.test/api/kimmy", { method: "POST", headers: { origin }, body: typeof body === "string" ? body : JSON.stringify(body) }));
const json = async r => (await r).json();

// switched off by default, and costs nothing then
assert.deepEqual(await json(kimmy(new Request("https://site.test/api/kimmy"))), { chat: false });
assert.deepEqual(await json(post({ text: "hello" })), { off: true });
assert.equal(calls, 0);

process.env.KIMMY_CHAT = "on"; process.env.ANTHROPIC_API_KEY = "test"; process.env.KIMMY_MONTHLY_ANSWERS = "5";
assert.deepEqual(await json(kimmy(new Request("https://site.test/api/kimmy"))), { chat: true });
assert.equal((await post({ text: "hi" }, "https://other.test")).status, 403);
assert.equal((await post("{")).status, 400);
assert.equal((await post({ text: " " })).status, 400);
assert.equal((await post({ text: "x".repeat(7000) })).status, 413);
assert.equal(calls, 0);

// a normal answer; anything not on our lists is dropped
answer = { commands: [{ do: "fetch", object: "banana" }, { do: "mouth", object: "none" }, { do: "fetch", object: "knife" }, { do: "explode", object: "none" }], lines: ["nice", "made_up"], lang: "nl" };
assert.deepEqual(await json(post({ text: "iets lekkers graag", history: [{ who: "me", text: "hoi" }], holding: "apple" })), { commands: [{ do: "fetch", object: "banana" }, { do: "mouth" }], lines: ["nice"], lang: "nl" });
assert.match(sent.messages[0].content, /Kimmy holds: apple/);
assert.equal(sent.model, "claude-haiku-5-5");
assert.ok(sent.system.length < 12000, "the prompt stays small, so an answer stays cheap");

// a declined or cut-off answer falls back to the page's own lines
answer = { stop: "refusal", commands: [], lines: ["nice"], lang: "en" };
assert.deepEqual(await json(post({ text: "hm" })), { commands: [], lines: [] });

// the monthly limit holds, also when visitors ask at the same moment
answer = { commands: [], lines: ["nice"], lang: "en" };
const many = await Promise.all(Array.from({ length: 20 }, () => json(post({ text: "hello there" }))));
assert.equal(many.filter(v => !v.off).length, 3);
assert.equal(calls, 5);
console.log("chat function: all checks passed; prompt", sent.system.length, "characters");
