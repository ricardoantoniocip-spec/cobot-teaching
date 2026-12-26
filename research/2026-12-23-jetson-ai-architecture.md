# Kimmy on the Jetson: AI plan and software schematic (23 Dec 2026)

Full doc with the schematic: https://claude.ai/artifact/Mn3UtPeXVYHNSvCDeJp8hC

Recommendation, not decided yet. Nothing measured on a real Jetson yet.

## Short version
- Everything the user depends on runs **offline** on the Jetson Orin Nano Super 8 GB: stop word, commands, vision, voice, motion. Internet only adds longer companion chat, updates, the carer app and remote help.
- AI picks *what* to do from a fixed list of skills. Plain code decides *how* to move and checks reach, speed and the face zone. The ESP32 and a hardware button can cut servo power without the Jetson.
- Programs: Ears, Eyes, Brain, Safety, Skills, Motion, Voice, Cloud link, Learned moves (later). They talk only over a local MQTT bus, which also bridges to AWS IoT Core.

## Stage 1: laptop first, Jetson later (25 Dec 2026, Ricardo's decision)
The first Kimmy arm runs on the Windows laptop (GTX 1650, 4 GB). Same programs, same MQTT bus, so moving to the Jetson is a copy, not a rewrite.
- Runs on the laptop: Vosk + Whisper small (CPU), OmDet-Turbo (GPU ~0.5-1 GB), Qwen3 1.7B (GPU ~1.5-2 GB, CPU fallback), Piper (CPU), Skills + Motion 50 Hz over USB, Cloud link (off by default).
- Test only: Gemma 4 E2B (~2-3 GB, too tight next to OmDet).
- Not on the laptop: SmolVLA, Gemma 4 E4B, 7-8B models, Isaac Sim (cloud).
- Safety never depends on the laptop: ESP32 holds the arm if the laptop heartbeat stops for 200 ms; the red button cuts servo power. Windows sleep/auto-update off, mains power, ESP32 + button connected before any test. First test: frozen or unplugged laptop leaves the arm holding.
- Buy the Jetson when all four are true: (1) Kimmy arm built and picks a mug safely end to end from the laptop; (2) all programs run together, model set fixed (local AI decision test done), memory and latency measured; (3) stop tests pass ("stop" to torque off < 0.3 s, arm holds when laptop unplugged); (4) the arm must work without a laptop (wheelchair, user test, investor demo). Re-check price ($399 since Jul 2026) and stock then.

## Models
| Job | Pick | Notes |
|---|---|---|
| Stop word | Vosk small, grammar | CPU, Apache-2.0, built (ears.py) |
| Speech to text + language | Whisper small (whisper.cpp / faster-whisper, CUDA) | MIT |
| Brain | Qwen3 1.7B (llama.cpp CUDA); test Gemma 4 E2B | Gemma 4 E2B: 21 tok/s on Orin Nano, 43 with MTP ([NVIDIA](https://www.jetson-ai-lab.com/models/gemma4-e2b)); E4B only 9.5 tok/s ([NVIDIA](https://www.jetson-ai-lab.com/models/gemma4-e4b)) |
| Find object by name | OmDet-Turbo tiny FP16 (backup OWLv2) | see docs/decisions/2026-12-23-omdet-on-jetson.md |
| Voice | Piper | old repo MIT, new piper1 repo GPL-3.0: check before selling |
| Learned moves (later) | ACT, then SmolVLA | SmolVLA ~825 ms per request FP16 on Orin Nano ([paper](https://arxiv.org/pdf/2611.36267)) |
| Companion chat (online) | Claude Haiku 4.5, Bedrock Frankfurt | earlier recommendation, not decided |

## Memory (estimates)
OS 1.2 + speech 1.0 + Qwen3 1.7B 2.0 + OmDet 0.5 + programs 1.0 = ~5.7 of 8 GB. Speed drops sharply above ~6.5 GB ([SpecPicks](https://specpicks.com/reviews/jetson-orin-nano-super-local-llm-tokens-per-second-2026)), so SmolVLA only loads while it is used, or stay with ACT. Step up if needed: Orin NX 16 GB.

## Runtime
JetPack 7.2.1 supports the Orin family: Ubuntu 24.04, CUDA 13.2 ([NVIDIA](https://developer.nvidia.com/embedded/jetpack/downloads/archive-7.2.1)). Build llama.cpp for the Jetson GPU; stock Ollama runs CPU-only (~6x slower, SpecPicks).

## First Jetson tests
1. "stop" to torque off < 0.3 s
2. end of command to arm moving < 2 s
3. Qwen3 1.7B vs Gemma 4 E2B on the 18 test sentences (EN/NL/PT)
4. OmDet on GPU + all programs together < 6.5 GB
5. 1 hour in the closed base: heat and power

Jetson dev kit price went from $249 to $399 in July 2026 ([Notebookcheck](https://www.notebookcheck.net/Nvidia-quietly-increases-Jetson-prices-by-up-to-101.1348323.0.html)).

## Rules from the standards check (24 Dec 2026, see docs/compliance/standards-gap-analysis.md, PR #68)
1. Cloud chat cannot move the arm: opt-in, text only; the bus refuses motion topics from the Cloud link.
2. Mute silences chat and cloud only; stop word, button and ESP32 inputs always stay live.
3. "Kimmy, call the nurse" is a help request, not an alarm: no guarantee or monitoring wording (an alarm system brings in IEC 60601-1-8 and a higher class).
4. Kimmy says he is an AI (EU AI Act Art. 50), at power-on and when asked.
5. Cybersecurity to IEC 81001-5-1: short threat model, signed updates that never install while the arm moves or holds something, SBOM per release, no camera images saved by default.
6. Models pinned for the SOUP list (docs/compliance/software-plan.md); exact library versions and file hashes recorded at the first Jetson install, any change needs a new test run:
   - Vosk: vosk-model-small-en-us-0.15 + small NL and PT models
   - faster-whisper: Whisper small, CTranslate2 conversion
   - Qwen3: Qwen3-1.7B GGUF, one quantisation (Q8_0 or Q4_K_M)
   - OmDet-Turbo: omlab/omdet-turbo-swin-tiny-hf
   - Piper voices: en_GB alan, nl pim, pt_PT tugao

## Privacy and AI law requirements (25 Dec 2026, see docs/compliance/privacy-and-ai-law.md, PR #74)
| ID | Requirement | Enforced by |
|---|---|---|
| PR-01 | Frames and sound in memory only; never saved unless a named feature is on | Ears, Eyes |
| PR-02 | Nothing seen or heard leaves the arm by default; cloud gets an on-arm text description (object names, positions), never picture or sound | Cloud link |
| PR-03 | Future cloud picture feature: off by default, faces blurred on the arm, EU region, nothing kept | Cloud link, Eyes |
| PR-06 | Mic hard-muted: arm moves only with a tested physical stop switch, otherwise holds | Safety |
| PR-07 | Wake and stop word on the arm, buffer max 2 s | Ears |
| PR-08 | No face recognition, speaker recognition or emotion reading from face/voice (AI Act Art. 5(1)(f)); reacting to words is fine | Eyes, Ears, Brain |
| PR-09 | Black out pixels outside the reach zone before any model sees them | Eyes |
| PR-10 | Says he is an AI at first use, each chat start and when asked | Brain, Voice |
| PR-11 | No upsell by voice, no love claims, point lonely users to people | Brain |
| PR-13 | Chat history on the arm, encrypted, 30 days; "forget today/everything" | Brain, settings store |
| PR-14 | Separate yes per cloud feature, recorded with who agreed | Cloud link, carer app |
| PR-16 | No training on user data without a separate data-donation yes | Cloud link, learned moves |
| PR-17 | Security as in the software plan (IEC 81001-5-1) | all |
| PR-18 | Data export as a file | settings store, carer app |

PR-06 tightens compliance rule 2: hard mute keeps button and ESP32 live; without a tested physical stop the arm holds.
