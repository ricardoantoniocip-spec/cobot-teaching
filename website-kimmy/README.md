# Kimmy on the website

A page where visitors talk to Kimmy in a simulation, in English, Dutch and Portuguese. **Live since 2026-12-24 at https://robotonic.eu/kimmy** (docs/decisions/2026-12-24-kimmy-on-website.md). The arm is CAD v7.2 with the three-finger gripper; after changing the arm or the table, run `node test/arm-clearance.cjs OUT_DIR`.

## How it works
- `public/` is the whole page. It loads nothing from other sites, sets no cookies and works without any account.
- `public/speech.js` holds every sentence Kimmy can say. `tools/make_voice.py` records them with an open voice model, so talking costs nothing per visit. Change a sentence, then run the script again (`--fix` listens to a finished pack and re-records only the unclear sentences). The recordings are not in git (project files, `kimmy/website-voice/`).
- `public/app.js`: clear requests and simple chat are understood by word rules on the page. "Stop" always works.
- `netlify/functions/kimmy.mts` is the optional chat service, off by default. Claude Haiku 5.5 picks which recorded sentence fits and which checked arm command to run. It can't write its own text, so a visitor can't make Kimmy say something we didn't write.
- Someone who talks about suicide or an emergency gets a fixed answer with 112 at once, without the chat service.

## Limits and privacy
- Monthly limit: `KIMMY_MONTHLY_ANSWERS` (default 1000). After that the page uses its built-in answers. Also 15 requests a minute per visitor and 40 answers per visit.
- The browser turns speech into text, on the device where it can, otherwise at Google or Apple. On iPhones and iPads, and in browsers without speech recognition, `ears.js` records each sentence and `netlify/functions/hear.mts` has Google's Gemini turn it into text (Ricardo said yes on 24 Dec 2026). Reason: Safari's own recognition goes deaf after a few turns (https://bugs.webkit.org/show_bug.cgi?id=321436). Limit: `KIMMY_MONTHLY_SENTENCES`, default 1500. The page asks before it uses the microphone.
- Something wrong on a phone? Open the page with `?trace` at the end of the address: it shows what the microphone and the sound do.
- We don't store or log what people say. `public/privacy.html` explains it to visitors.

## Going live (only after a yes)
1. Put the recordings of the chosen voice (`VOICE` in `app.js`: george, "voice 2") in `public/audio/`.
2. Run `sh website-assistive/build_site.sh OUT_DIR`. It puts the home page, the videos and Kimmy together; always deploy that whole folder.
3. Remove `noindex` from `index.html`, and link the page from robotonic.eu.
4. For the chat: set `KIMMY_CHAT=on` in Netlify. On credit plans Netlify supplies the Claude key itself (AI Gateway).
5. Try it on a real iPhone and Android phone, with the microphone, in all three languages.

**24 Dec 2026: all 300 credits are used, no uploads until 20 January or a paid plan.** Live is the version from 7861de6. Waiting to go up: the retry for freshly started functions (`hear.mts`, `kimmy.mts`, `ears.js`). Without it, the first request to a new function sometimes says that listening or chat is off. Don't test against the live AI services meanwhile.

Watch out: the Netlify free plan has 300 credits a month, shared with robotonic.eu, and every site on the account goes offline when they run out (https://docs.netlify.com/manage/accounts-and-billing/billing/billing-for-credit-based-plans/how-credits-work/). One release costs 15 credits, 1 GB of traffic 20, and $1 of Claude 180.

## Tests
`npm install`, then `npm test` (needs Playwright). iPhones play sound through the quiet earpiece while the microphone is open, so `loud()` in `app.js` closes the microphone and asks for the loud speaker before he talks; the test checks the order, only a real iPhone shows the sound. Not tested: an Android phone, Netlify itself.

## The free app (`app/`) and its AI (`brain/`)
https://ricardocipriano-kimmy.static.hf.space (a public static Space on Hugging Face, free). The same page without any paid service. `app/app-mode.js` answers both service calls on the page itself.
- **Open questions** go, after the visitor's yes, to `brain/`: the free Space `ricardocipriano/kimmy-chat`, with Google's open Gemma 4 and a voice. `rules.py` is what Kimmy may say, `think.py` runs the model, `app.py` finds weather questions and places. It sleeps after two quiet days; the page wakes it. The answer comes sentence by sentence (`talk`), so he starts talking before it is finished.
- **Weather** comes from MET Norway (api.met.no), fetched by the page.
- **Listening:** on iPhones, iPads and browsers without speech recognition `app/listen-worker.js` turns speech into text on the device, with the free Kroko models (71 MB English, 156 MB Dutch or Portuguese, downloaded once). It listens while someone speaks (`live` in `ears.js`).
- **Wake word:** `forHim()` in `app.js` decides what is meant for Kimmy: after his name, or for a few seconds after a tap or his own words. The rest is dropped. `test/wake.test.cjs` has the spellings of his name that speech recognition makes up; add new ones there. Why: docs/decisions/2026-12-26-wake-word-no-voiceprint.md.
- **Asking for things:** `localParse()` in `app.js` knows the ways to ask, in three languages; only that moves the arm. What it misses goes to the AI, which can't move the arm and so must ask ("Shall I bring you the banana?"): `honest()` in `brain/rules.py` turns a promise into that question, and `offered()` lets the visitor's yes do it. Add new phrasings to `test/ask.test.cjs` first.
- **Dictionary:** `mend()` in `app.js` corrects nearly right words ("banan") and known slips after speech recognition. Never give the words to a speech model as hints: it then invents commands (docs/decisions/2026-12-26-dictation-stays-on-the-device.md).
- **Portuguese voice** (from Portugal): the build makes it with `app/voice-pt.mjs` and keeps sentences that are online already.
- Make it: `cd app && npm i && node build.mjs ../public OUT`. On Hugging Face the build takes the big files from the app that is online now, or else from robotonic.eu/kimmy.
- Update it: `python tools/make_patches.py FOLDER` compares `public/` with the files online (downloaded to FOLDER) and writes `app/patches.json`, with checksums: a build with a wrong copy fails and the online version stays. Then put the text files of `app/` in the Space `ricardocipriano/kimmy`, build.mjs last. For the AI, put the files of `brain/` in `ricardocipriano/kimmy-chat`.
- Test it: `python test/make_app_sounds.py SOUNDS`, then `node test/app.test.cjs OUT SOUNDS MODELS en` (also nl, pt; `AGAIN=1` for repeat visits), or with the online address instead of OUT. With OUT the AI and the weather are imitations.
- Not tested: a real iPhone, Android.
