# AI against rules: what should Kimmy pick? (25 Dec 2026)

Everything here is a MuJoCo simulation of an unbuilt arm (v7.5 CAD, OmDet-Turbo detector, round 3 grip). All speeds were measured on a 4-core cloud CPU with no GPU. They are **not Jetson speeds**.

## Short answer

- Your rule is the best setup: **rules for known jobs, AI only when the rules don't understand the request.** On 150 tables this was right **91%** of the time with the 4B model and **87%** with the 1.7B model. Rules alone got **80%**, and an AI alone got only **66-76%**.
- From hearing a request to lifting the object, the hybrid lifted **24 of 150** requests and rules alone lifted **11**, about twice as many. Most of what's left is now the grip, not the decision. The hybrid tried 91 picks and lifted 24 (26%).
- **Pictures added almost nothing.** With pictures on 30 tables, the 4B hybrid was right on 26 instead of 25. It was 2-3x slower, and it would mean room pictures leave the arm. So send the AI only a text list of what the camera saw.
- **Wrong picks:** rules made 0, hybrid 1.7B made 1, and hybrid 4B made 4 out of 150. When the AI made the choice, Kimmy should confirm first ("I'll bring the mug, OK?"). That turns a wrong pick into a question.
- Recommendation for the Jetson (Orin Nano 8 GB): **Qwen3 1.7B** as the helper. Kimmy's voice plan already loads this model, so it costs no extra memory, and it made the fewest wrong picks. Move to the 4B when there is a 16 GB Orin NX.

## The test

`python -m robotonic_sim decide ...` (code in `robotonic_sim/decide.py`, data in `findings/data/ai/`).

1. **Scan**: the fair round 3 tables (seeds 1000-1149). The wrist camera does the start-up scan (8 views) and the detector looks for all object names. Sightings are merged into a numbered list, for example `2: camera says cup 0.79, mug 0.68; colour red; about 95 mm wide; 35 cm from me`. The list keeps the detector's mistakes: bowls are called "cup", there are ghost boxes, and some things are seen twice.
2. **Request**: each table gets one request. The type depends on the seed, so every brain gets the same request:
   - direct: "Kimmy, can you get me the bowl?"
   - indirect, in en/nl/pt: "I'd love a coffee", "Ik heb honger, geef me wat fruit", "Traz-me a taça da sopa"
   - colour only: "pass me the red thing" (the YCB mug, bowl, plate and apple are all red)
   - missing: "my glasses", "o meu telemóvel"
   - generic: "something to drink from", "a piece of fruit"
3. **Decide**: each brain answers with pick N, ask, or not here.
   - A **right** answer is the right object, a question when two or more things fit, or "not here" when nothing fits.
   - A **needless question** is asking when exactly one thing fits.
   - A **wrong pick** is picking an object that doesn't fit.
4. **Pick**: a full MuJoCo pick (close-up looks, grip, lift 8 cm) starting from the brain's chosen object.

The models ran in llama.cpp `llama-server` with Q4/Q8 GGUF files, which is what the Jetson would run with CUDA. Temperature was 0, thinking was off, and every model got the same system prompt.

## Results: 150 tables, text list only

| Brain | Right | Right object picked | Wrong pick | Needless question | Said "not here" wrongly | Time per AI answer (cloud CPU) |
|---|---|---|---|---|---|---|
| Rules (word lists en/nl/pt + detector label + size check) | 80.0% | 56 | 0 | 30 | 0 | instant |
| Qwen3 1.7B alone | 66.0% | 42 | 15 | 25 | 11 | 2.8 s |
| Qwen3 4B alone | 76.0% | 64 | 24 | 10 | 2 | 5.6 s |
| **Hybrid: rules + 1.7B when unclear** | **86.7%** | 73 | **1** | 19 | 0 | 2.2 s |
| **Hybrid: rules + 4B when unclear** | **91.3%** | **87** | 4 | **9** | 0 | 4.9 s |

By request type, as right answers out of 30:

| | direct | indirect | colour | missing | generic |
|---|---|---|---|---|---|
| Rules | 30 | 17 | 20 | 30 | 23 |
| Hybrid 1.7B | 30 | 19 | 25 | 30 | 26 |
| Hybrid 4B | 30 | 23 | 26 | 30 | 28 |

In the hybrid, the AI was asked on 94 of 150 requests. That share comes from this test's mix of requests, not from real life.

A small model on its own is worse than the rules, because it trusts the camera's first label too much ("get me the bowl" -> "there is no bowl"). With the rules handling clear requests and the AI handling the rest, the hybrid beats both.

## Pictures: do they help? (30 tables, the first 30 with all request types)

| Brain | Right | Wrong pick | Needless question | Time per AI answer (cloud CPU) |
|---|---|---|---|---|
| Rules | 76.7% | 0 | 7 | instant |
| Hybrid + 4B, text list | 83.3% | 3 | 2 | 4.6 s |
| Hybrid + Qwen3-VL 2B, text + pictures | 86.7% | 1 | 3 | 5.3 s |
| Hybrid + Qwen3-VL 4B, text + pictures | 86.7% | 4 | 0 | 9.6 s |

The gap is one table out of 30, which is within noise. On 60 tables the 2B picture model alone asked needless questions 24 times. The picture models cost 800 input tokens per request instead of 520 and were 2-3x slower. **The text list is close enough. Don't send pictures to the AI**, locally or to the cloud.

## End to end: request -> lifted (150 tables)

| | Picks tried | Lifted | Of all 150 requests | Wrong object | Should have picked but didn't |
|---|---|---|---|---|---|
| Rules | 56 | 11 | 7.3% | 0 | 30 |
| Hybrid + 4B | 91 | 24 | 16.0% | 4 | 9 |

Lifted out of picks tried is 20-26%. That is below the kitchen bench (33%) because these picks start from the merged scan position, not from a fresh detection. It is the same for both brains. The grip (slips, bowls, bananas) is now the limit, not the decision.

## Problems found (both brains)

- Ghost boxes (the arm's shadow, the table edge) and things seen twice cause "which red thing?" questions when there is only one. A better merge in the scan would remove most of the remaining needless questions.
- The detector calls bowls "cup". The size check (rules) and the size line in the prompt (AI) both help.

## Local vs cloud

| Option | What leaves the arm | Consent needed | Expected cost |
|---|---|---|---|
| Local only (recommended) | nothing | no extra consent (normal product privacy notice) | 0 |
| Cloud, text list only (rule PR-02) | request text + object list (names, colours, sizes, distances), no pictures or audio | yes: the request text from a person's home can be health data. Needs explicit consent, a processor agreement, an EU region and no retention | Haiku 5.5 ~$0.00007, Sonnet 5.6 ~$0.0013 per decision |
| Cloud with pictures | room pictures (people, visitors, staff in view) | yes, explicit consent + DPIA; Robotonic becomes responsible for those pictures | Sonnet 5.6 ~$0.0025 per decision |

Prices are from the Claude API price list (https://platform.claude.com/docs/en/about-claude/pricing): Haiku 5.5 $0.10/$0.50 and Sonnet 5.6 $2/$10 per million input/output tokens. Token counts are the measured ~520 input tokens and ~25 output tokens, plus ~600 more input tokens for the picture board. Bedrock Frankfurt prices can differ. Privacy rules are in `docs/compliance/privacy-and-ai-law.md` (PR 74).

**A cloud test in the simulator** costs under $1 for all 150 tables, with both Haiku and Sonnet, text and pictures. Simulator pictures aren't personal data. It needs an Anthropic API key in the environment and your yes. The code is ready (`--brain cloud-text|cloud-pictures`) and has not been run.

What to expect: a big cloud model should understand indirect requests better than the 1.7B (indirect is where the hybrid still misses 7-11 of 30). Since pictures add almost nothing, text-only cloud would get almost all of that gain without pictures leaving the home.

## AI for movement (next, not built)

You asked for the AI to work out moves for new things. Proposed split: the AI chooses **what and how in words**: which object, which grip type (side / above / rim), the hand angle, and the steps (move the cup aside first, then pick). The fast solver (closed-form IK, ~7 µs) calculates the joint angles, and the safety layer checks speed, torque and the slow zone. The AI never sends joint angles. Test it the same way: new objects the trained grips don't know, with AI-chosen grip and steps compared against the fixed grip order (`kitchen.grip_options`).

## Jetson speed (estimate, not measured)

Prompt ~520 tokens and answer ~25 tokens. On an Orin Nano Super with llama.cpp CUDA, a 1.7B Q8 should answer in about 1 s, and a 4B Q4 in about 2-3 s. This is a guess from the earlier Jetson research (a 2B-class model at ~21 tokens/s on the Orin Nano) and needs measuring on the real board.

## Run it again

```
cd product/sim; export PYTHONPATH=../teach:.   # headless: Xvfb :99 & export DISPLAY=:99 MUJOCO_GL=glfw
python -m robotonic_sim decide scan --start-seed 1000 --count 150 --out findings/data/ai/scenes.jsonl
python -m robotonic_sim decide judge --scenes findings/data/ai/scenes.jsonl --brain rules --out findings/data/ai/rules.jsonl
llama-server -m Qwen3-4B-Q4_K_M.gguf --jinja --port 8080 &
python -m robotonic_sim decide judge --scenes findings/data/ai/scenes.jsonl --brain hybrid --ai llm --model qwen3-4b-q4 --out findings/data/ai/hybrid-qwen3-4b-q4.jsonl
python -m robotonic_sim decide pick --scenes findings/data/ai/scenes.jsonl --decisions findings/data/ai/hybrid-qwen3-4b-q4.jsonl --out findings/data/ai/pick-hybrid.jsonl
python -m robotonic_sim decide compare findings/data/ai/{rules,qwen3-4b-q4}.jsonl findings/data/ai/pick-*.jsonl
```

The scan pictures with numbered boxes (`boards/`) are in the project files under `ai-decisions/boards/`, not in the repo.

# Part 2: can the AI plan the grip for something new? (25 Dec, afternoon)

The test is `python -m robotonic_sim aigrip` (`robotonic_sim/aigrip.py`, data in `findings/data/aigrip/`). It uses the same 100 fair tables (seeds 1000-1099, 20 each of mug, bowl, plate, banana and apple), the v7.5 hand with today's thumb, and a gentle 0.5 N·m grip.

Each object is treated as **new**. Its name is hidden, and the arm measures it instead. It looks straight down, then the colour and depth pictures give its width, length, height, long-axis direction, whether the top is open, and whether it fits between the fingers. The measurements were good: mug 85×101×84 mm, bowl 136×149×57, plate 163×243×30, banana 58×170×41, apple 65×67×75. The local model (Qwen3 4B) then chooses in words the approach, the hand pitch, the grip height or edge inset and which way the fingers close, giving 3 options in order. The fast IK turns these into joint angles and checks reach, and the safety layer is unchanged. The AI never sends joint angles.

| Planner | Lifted / 100 | Mug | Bowl | Plate | Banana | Apple |
|---|---|---|---|---|---|---|
| Trained grips (knows the name) | **32** | 8 | 0 | 0 | 6 | 18 |
| Plain fallback: generic cup grip at the measured height, no AI | **29** | 6 | 0 | 0 | 7 | 16 |
| AI designs the grip from the measurements (Qwen3 4B) | 14 | 1 | 0 | 1 | 1 | 11 |
| AI picks which trained grip fits the shape (Qwen3 4B) | 19 | 3 | 0 | 0 | 6 | 10 |

**The small local model can't plan grips.** It lifted half as many as the plain fallback grip with no AI at all. It used nearly the same pitch every time (-45 side or -75 rim) and pinched mugs by the rim even when told they fit in the hand. Its "OK?" sentences asked the person to choose between technical options ("rim, side or side_rim?"), which is no use to a user.

**Allowing it to reason first** took ~9 minutes per answer on this CPU and ran out of room before answering, so it was dropped. On a Jetson that is still far too slow.

**Picking a trained grip by shape** was worse too (19). The model put 19 of 20 mugs and all plates in the "open container" skill and 17 of 20 apples in "long thin". Only bowls and bananas were matched right.

What this means:
1. For an unknown object, the **plain fallback grip plus the measured height** is the best local option today, at 29 vs 32 for the trained grips. It's a few lines of code and needs no AI.
2. Planning a grip needs more reasoning than a 4B model has. That job fits the **cloud model** (text-only: the measurements, never pictures), with the fast IK and the safety layer unchanged. It goes into the paid test Ricardo is asked about. It would cost about the same as the decision test (~600 input tokens per plan).
3. When the AI chose (an object or a grip), Kimmy says one plain sentence and waits for a yes ("I'll lift it from the side, OK?"). The sentence should come from a template filled from the plan, not the model's free text.
4. The grip itself is still the main limit (32% even when the arm knows the name). The new hooked thumb from the sim thread (bowls 0 -> 32/60) is the kind of hardware change that moves this. The AI doesn't.
