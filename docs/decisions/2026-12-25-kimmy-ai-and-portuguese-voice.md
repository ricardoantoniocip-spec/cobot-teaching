# Kimmy answers open questions, and speaks Portuguese from Portugal

**What:** in the free app (https://ricardocipriano-kimmy.static.hf.space) Kimmy now answers open questions and tells the weather. Ricardo asked for both on 25 December, with a cheap AI that need not be Anthropic's.
- AI: Google's open model Gemma 4 (26B), on a free Space of ours at Hugging Face (`ricardocipriano/kimmy-chat`, code in website-kimmy/brain/). No key, no bill.
- Weather: MET Norway, fetched by the page itself. Without a place name he takes the biggest town in the visitor's time zone.
- Portuguese voice: Tugão (Piper, pt-PT) instead of George, whose Portuguese is Brazilian. So Kimmy has another voice in Portuguese.
- Consent: he asks before the first sentence goes to the AI, says he is an AI with a computer-made voice, and says it runs in the United States. After a no, nothing is sent (docs/compliance/privacy-and-ai-law.md, PR-10, PR-11 and PR-19, in PR 74).

**Why:** it costs nothing, uses no Netlify credits, and one visitor at a time gets an answer in about 3 to 6 seconds, voice included (up to 18 seconds with three talking at once in our tests). Free Spaces: https://huggingface.co/docs/hub/spaces-overview. Weather licence: https://api.met.no/doc/License.

**Limits:** the Space sleeps after two quiet days, so the first visitor then gets Kimmy's own simple answers while it wakes. It is one free machine: many visitors at once have to wait. The AI can be wrong. It can't move the arm. It suits a demo, not a product.

**Licence note:** Tugão's recordings are in the public domain, but the voice was trained further from an American voice ("lessac") whose own terms are less clear. Fine for a free demo; check it or replace it before selling anything with it.

**What would change it:** more visitors than one free machine can serve, or real users at home. Then use a paid AI in Europe with a data processing agreement.
