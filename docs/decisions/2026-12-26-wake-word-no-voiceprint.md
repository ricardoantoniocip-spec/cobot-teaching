# Kimmy listens for his name, and does not recognise who is speaking

**What:** Ricardo decided on 26 December: "Let's use wake words and not voiceprint". He had tried the free app in a noisy place: Kimmy was slow and could not tell who was talking to him.

**How it works now in the free app**
- Kimmy answers after his name: "Hey Kimmy", "Hoi Kimmy", "Olá Kimmy".
- After a tap on the talk button (10 seconds) or after his own answer (8 seconds) the talk goes on without the name. That only works for a voice about as loud as the one that called him, and clearly louder than the room.
- Anything else is dropped on the page: not shown, not kept, not sent to the AI.
- "Stop" works for anyone, without the name, while the arm moves.
- He listens while you speak. Words tell him you are done, not silence, because a busy room is never silent.

**The same rules for the real arm, not built yet**
- Wake word plus a short follow-up time, and the stop word without a name (product/sim/KIMMY.md has both; the loudness check is new).
- Microphones that point at the chair: a four-microphone array such as the ReSpeaker XVF3800 picks out one direction, cancels Kimmy's own voice and reaches up to 5 metres (https://thepihut.com/products/respeaker-xmos-xvf3800-ai-powered-4-mic-array-for-clear-voice-even-in-noise). It is already on the "later" list in hardware/vision-voice-shopping-list.md. Test it before choosing it.
- In very loud rooms: a small clip-on microphone or headset, or a talk button.
- A voice command alone never proves who gave it. The arm keeps its own safety limits, whoever speaks.

**Why no voiceprint:** recognising a person by voice is biometric data under European privacy law. It needs explicit consent, and it also processes the voices of bystanders who never agreed (EDPB guidelines 02/2021, paragraphs 31, 81-82 and 128-132: https://www.edpb.europa.eu/system/files/2021-07/edpb_guidelines_202102_on_vva_v2.0_adopted_en.pdf). It also fits rule PR-08 in docs/compliance/privacy-and-ai-law.md (PR 74): no recognition of who is speaking.

**Measured in the cloud, 26 December** (made-up voices, background talk mixed in, no real phone)
| | Before | Now |
|---|---|---|
| Last word to understood, quiet | 0.8 to 1.2 s | 0.5 to 1.1 s |
| The same, with people talking 10 dB softer | about 9 s, later short sentences missed | mostly 1 to 2 s, worst 4.4 s |
| Question to first spoken sentence, AI part | 4 to 6 s | 2 to 3.5 s |

**Limits:** anyone who says "Hey Kimmy" gets an answer, a visitor or the television too. When the talk around is almost as loud as you (5 dB softer), English still mostly works; Dutch and Portuguese often go wrong. Dutch already mishears words at 10 dB.

**What would change it:** tests with real users where other people's commands cause trouble. First try a better microphone, then a wake word of the user's own choice. Voice recognition only with a new decision and explicit consent.
