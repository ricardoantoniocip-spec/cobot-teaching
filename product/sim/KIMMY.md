# Kimmy: the arm's voice assistant

"Hey Kimmy, can you get me the glass?" and the arm brings the cup to the mouth marker and Kimmy answers.
He also chats ("how are you?"), speaks **English, Dutch and Portuguese**, and follows the language the person
uses. Everything runs offline: on the laptop now, on the arm's own Jetson Orin Nano Super later.

Code: `so101_sim/kimmy.py` (wake word, brain, languages), `so101_sim/ears.py` (microphone), built on the
assist demo (`assist.py`, `voice.py`, see ASSIST.md and VOICE.md).

## How it works

```
microphone ─┬─> Vosk, tiny grammar: only stop words ──────────────────────────> arm holds at once (no name needed)
            └─> loudness cutter ─> Whisper small: text + language (en/nl/pt)
                    └─> "Kimmy" in it? (or said within 8 s of the last exchange)
                          └─> brain ─> ONE fixed command: fetch X / put back / home / carry on / chat
                                 │         └─> assistant: find, plan, safety, move (assist.py)
                                 └─> reply ─> fixed line, translated (motion)  or  LLM text, checked (chat)
                                               └─> Piper voice for that language ─> speaker
```

**The brain** is word rules plus a small local LLM:

- Clear commands ("get me the glass", "pak het glas", "traz-me o copo", "thanks, put it back") go the fast way,
  through word lists in three languages: about 1 ms.
- Everything else goes to the LLM: free speech ("I'm thirsty, could you pass me something?"), sentences with
  "don't", questions, company ("I feel a bit lonely today"). It answers JSON with one action from the fixed
  list, an object, the language and what to say.
- The LLM never moves the arm. Its action must be on the list, its object must be something the camera sees,
  and its words are checked (no stop word, at most 30 words). Anything wrong, slow (6 s) or down: the rules
  answer instead.
- The LLM runs in a background thread. The 50 Hz control loop never waits for it.

**Safety rules for voice** (from VOICE.md, plus three new):

1. Stop words work **without** saying "Kimmy" and never go through the LLM.
2. Lines said while the arm moves are **fixed text** from a table (translated), not LLM text.
3. Kimmy never says a stop word in any language, so his own voice can't stop the arm. A test checks every line.
4. "Para" (Portuguese) and "wait" are everyday words too ("traz o copo **para** mim"). They only stop the arm in
   a short sentence ("Para, Kimmy!") or at the start. "Stop", "pare", "halt", "wacht" stop it anywhere. Voice is
   never the only stop: the ESP32 button stays.
5. First line after power-on: "Hi, I'm Kimmy, a robot helper." (EU AI Act Art. 50: say it's a machine.)

## Run it (from product/sim)

```powershell
python -m so101_sim kimmy                       # twin, type to Kimmy, word rules only
python -m so101_sim kimmy --demo --video kimmy.mp4

# with a local LLM (pick one):
#   llama.cpp:  llama-server -m Qwen3-1.7B-Q8_0.gguf --port 8080
#   Ollama:     ollama pull qwen3:1.7b
python -m so101_sim kimmy --llm http://127.0.0.1:8080/v1/chat/completions
python -m so101_sim kimmy --llm http://127.0.0.1:11434/v1/chat/completions --model qwen3:1.7b

# talk to him (microphone + voice):
pip install faster-whisper sounddevice vosk piper-tts
python -m so101_sim kimmy --llm ... --listen whisper --stop-model vosk-model-small-en-us-0.15 --speak piper --tts-voice en_GB-alan-medium.onnx
```

Type or say sentences with his name: "Hey Kimmy, can you get me the glass?", "Kimmy, hoe gaat het?",
"Kimmy, traz-me a garrafa amarela". An empty ENTER is STOP.

A cloud model can be plugged in the same way (any OpenAI-style chat API, `--api-key-env NAME`). The thread
"Choose Kimmy's cloud AI and languages" recommends cloud only for companion chat, never for arm commands.

## Phone simulation (talk hands-free)

https://claude.ai/artifact/BmDAMTNezo1L8MDvSxzQAw: tap "Talk to Kimmy" once, then just talk; he answers out loud
and listens again (he stops listening while he talks, so he doesn't hear himself; STOP button always works).
EN/NL/PT button = the language you speak.

| Where | Hands-free talking | Kimmy talks back |
|---|---|---|
| Claude app on a phone | **no**: the app doesn't give pages the microphone (use the keyboard's mic) | yes |
| Phone browser, Safari or Chrome, signed in to claude.ai | should work (browser speech recognition); not tested on a real phone | yes |
| Computer browser (Chrome, Edge, Safari) or Claude desktop app | yes | yes |

A fully hands-free version inside any app would need our own page outside claude.ai (e.g. on robotonic.eu) with
its own speech and LLM service, which costs money and makes the page public: Ricardo decides.

## Tested here (cloud computer, 4 CPU cores, no GPU)

| Test | Result |
|---|---|
| Twin demo: "Hey Kimmy, can you get me the glass?" | fetched the red cup (the only cup), "Okay, getting your red cup.", to the mouth marker, back within 15 mm, upright |
| Chat while the arm carries the cup | answered, arm kept moving (LLM in background) |
| Portuguese: "Kimmy, traz-me a garrafa amarela" | fetched the bottle, all replies in Portuguese |
| Brain, 18 test sentences en/nl/pt, Qwen3 1.7B + rules | **18/18** right; rules ~1 ms, LLM 3.4-5.5 s on this CPU |
| Same, Qwen3 1.7B alone | 15/18 (said "home" for "thanks, I'm done" in all 3 languages) |
| Same, Qwen3 4B alone | 15/18, warmer chat but more wrong actions (e.g. "pak het glas" -> put back); ~8-13 s here |
| Whisper small on Piper voices: en (2 voices), pt_PT, nl_NL pim and nl_BE nathalie | every sentence word-perfect or one word off, "Kimmy" heard every time, language right every time |
| Whisper on the nl_NL **mls** voice | gibberish: that voice is poor; use pim or nathalie for Dutch |
| Whisper on a lone "Stop!" | heard "sup". **This is why stop words use Vosk with a stop-word grammar, not Whisper.** |
| 43 unit tests (wake word, stop words, rules, bad LLM answers, translations, twin demo) | pass |

**Company (friendly talk), 4-turn chats in each language** ("I didn't sleep well", "I miss my daughter",
"tell me something nice", "thank you"):
- Qwen3 1.7B: polite but often off ("It's so heartwarming to hear that" to "I miss my daughter"; Dutch "good to
  hear you slept badly"). 3-12 s per answer on this CPU.
- Qwen3 4B: kinder and on topic in all 3 languages, but repeats itself and sometimes makes things up ("I just put
  a glass of water on the table"). ~11-16 s here.
- Verdict: small local models are fine for commands, not yet for real company. Options: a bigger local model
  (Jetson 8 GB tops out around 4B next to everything else), or the cloud model for companion chat only (thread
  "Choose Kimmy's cloud AI and languages"), which fits a paid "more conversation" plan. Commands stay local.
- Fixed: "thank you, you're kind" while holding nothing now gets "You're welcome!" instead of "I'm not holding anything".

## On the Jetson Orin Nano Super 8 GB (planned, not bought, NOT tested)

The 8 GB is shared by the system, the GPU and every model. The OS keeps about 1.5 GB; Gemma 3 4B (Q4) runs at
22.8 tokens/s with llama.cpp on CUDA ([source](https://specpicks.com/reviews/jetson-orin-nano-super-local-llm-tokens-per-second-2026)).

| Part | Model | Memory (my estimate, to measure) |
|---|---|---|
| Stop words | Vosk small, grammar of stop words | ~0.1 GB |
| Speech to text | faster-whisper small, int8, CUDA | ~0.6 GB |
| Brain | Qwen3 1.7B Q8 (or Q4 ~1.1 GB) via llama-server | ~2 GB |
| Voice | Piper, one voice per language | ~0.1 GB each |
| Eyes | OmDet-Turbo detector (PR #27) | ~0.5 GB |
| Total | | ~3.5 GB, leaves room for Qwen3 4B Q4 (+2.5 GB) for better chat |

Expected (to measure in January): a Kimmy answer in ~1-2 s on the Jetson GPU instead of 4 s on this CPU;
commands that match the rules start moving at once.

## Kimmy's voice (male)

Ricardo asked (23 Dec) for a calm, natural male voice, like the assistant voice on Claude voice calls, in every
language. Kimmy is "he" (masculine forms in Dutch and Portuguese).

- Phone simulation: a Voice button cycles four Claude voices and the phone's own male voice; the choice is
  remembered. Which Claude voices sound male isn't published, so pick by ear.
- Jetson (free, offline): Piper en_GB-alan or en_US-ryan, nl_NL-pim or ronnie, pt_PT-tugão. Nicer English
  later: Kokoro-82M male voices (am_michael, bm_george; Apache-2.0, English only). Check each voice's dataset
  licence before selling.

## Languages

| | English | Dutch | Portuguese |
|---|---|---|---|
| Word rules + fixed lines | yes | yes | yes (European) |
| Whisper | yes | yes | yes |
| Piper voice (male) | en_GB alan, en_US ryan | nl_NL pim, ronnie | pt_PT tugão (the only European Portuguese voice) |
| Stop words | stop, halt, wait* | stop, wacht | pare, para*, stop |

*only in short sentences or at the start. German, Spanish, French: Whisper and the LLM already understand them;
adding one = word lists + translated lines + a Piper voice. Afrikaans: Whisper knows it, Piper has no voice.

## Not done yet

- No real microphone or speaker test (the cloud has neither). The audio tests used Piper voices, which are much
  cleaner than a real person in a real room.
- Not run on a Jetson. Memory and speed above are estimates.
- Wake word comes from the Whisper text, so Whisper runs on every sentence. On the Jetson a small always-on wake
  word model would save power (train our own "Hey Kimmy": openWakeWord's ready-made models are non-commercial).
- "Jimmy"/"Timmy" are not accepted as the name (false wakes); check with real voices.
- Kimmy remembers the last 6 exchanges only while running. No recordings are kept.
- Licences to check before selling: piper-tts is GPL-3.0, each voice has its own dataset licence; Qwen3 is
  Apache-2.0; Whisper MIT; Vosk Apache-2.0.

- From the web demo (2026-12-26), to copy to the arm: the AI never promises to fetch, it asks and the person's yes moves the arm;
  many more ways to ask; a small dictionary after speech recognition; never give Whisper word hints (it invents commands from
  background talk). In quiet, Kroko understood more Dutch and Portuguese commands than Whisper small: test both.
  See docs/decisions/2026-12-26-dictation-stays-on-the-device.md.

## Test in January (laptop first, then Jetson)

1. Say "Hey Kimmy, can you get me the glass?" 20 times, laptop mic, normal room: how often he wakes, how often he
   fetches the right thing, time from end of sentence to first move.
2. Same in Dutch and Portuguese; same with TV on (false wakes in 10 minutes).
3. Stop: 20 x "stop" while the twin carries the cup, with Vosk on: time to "Holding still" (target < 0.3 s).
4. On the Jetson: memory with everything loaded (`tegrastats`), Whisper and LLM time per sentence.
