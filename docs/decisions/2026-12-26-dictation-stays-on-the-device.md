# Speech to text stays on the device: no Wispr Flow for Kimmy (recommendation)

**What:** Ricardo asked on 26 December to try "Whisper Flow, or some type of diction", keeping EU law and the real arm in mind. This is Claude's recommendation; Ricardo hasn't confirmed it.
- The free app keeps turning speech into text on the phone (Kroko models) and got a small dictionary of its own.
- The arm turns speech into text on its own computer. No sound goes to a cloud service.

**Why not Wispr Flow**
- It has no version that runs on the arm: it "processes dictated audio in the cloud" and "processes and stores customer data in the United States" (https://docs.wisprflow.ai/articles/3467817258-security-and-compliance-faq).
- That breaks our own rules PR-02 (nothing heard leaves the arm by default) and PR-07 (no sound streamed for the wake and stop words) in docs/compliance/privacy-and-ai-law.md. Consent (PR-14) could allow it for one person, but bystanders in the room can't give it.
- It is paid: billed by use, no price published (https://api-docs.wisprflow.ai/usage_billing.md). Without internet Kimmy would be deaf.
- It was not tested here, so nothing below says how well it hears.
- What makes it good can be copied: a list of the words that matter (https://api-docs.wisprflow.ai/request_schema.md).

**Measured, 26 December.** 72 sentences, two computer-made voices, three languages, in the cloud. "Right" means that the arm would do the right thing (38 of the 72 are commands). Noise is other people talking, 10 dB or 5 dB softer.
| On the device | Quiet | People talking, 10 dB softer | 5 dB softer |
|---|---|---|---|
| Kroko (in the app) | 37 of 38 | 27 of 38 | 17 of 38 |
| **Kroko + the new dictionary (in the app now)** | **38 of 38** | **31 of 38** | **17 of 38** |
| Whisper small | 32 | 25 | 16 |
| Whisper large turbo (too slow for a phone: about 10 s a sentence on this processor) | 33 | not run | 20 |
| NVIDIA Nemotron 3.5, 0.6B, 560 ms | 25 | 17 | 5 |

- The dictionary was made with slips from these same sentences, so real people will gain less than the table shows.
- Real voices, real microphones and older people's speech are not tested. That matters more than any row above.
- Nemotron lost short Dutch sentences completely; its published scores are for long read-out sentences (https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b). Worth one retry later with a longer look-ahead.

**A trap we found:** giving Whisper the important words as a hint makes it look better in noise, but it then invents commands. With only other people talking it wrote "Hé Kimmy, pak de banke, de banaan" and "Põe no lugar". An arm must never move on that. So: no word hints for the speech model; correct the text afterwards with fixed rules.

**The same rules for the real arm**
1. Only fixed rules move the arm. The AI can talk, never move, and must not promise: it asks "Shall I bring you the banana?" and the person's own "yes" moves the arm. This was the fault of 26 December: he said "I will get the banana" and nothing moved, because 45 of 73 ways of asking went to the AI.
2. The sentence that he understood is shown (and he says what he is going to do), so a mistake is seen before it matters. "Stop" works for anyone, without his name.
3. Speech to text on the arm: start with Whisper as planned, and test Kroko beside it on the laptop in January. In quiet it understood more Dutch and Portuguese here, and it is much smaller (156 MB). Its licence for selling must be checked first.
4. EU rules (docs/compliance/privacy-and-ai-law.md): sound stays on the arm and the listening buffer is 2 seconds at most, then overwritten (PR-02, PR-07); no recognising who speaks (PR-08); he says he is an AI (PR-10); each cloud feature has its own yes (PR-14); nothing people say is used to train models (PR-16). The web demo keeps up to 9 seconds in the phone's memory while someone talks. That is fine for a demo on one's own phone, but the arm must do better.
5. A lawyer checks this before real people use the arm.

**What would change it:** a cloud service with processing in the EU, a data processing agreement and no storage, and tests with real users where on-device listening isn't good enough. Then only for open conversation, only after a separate yes, never for commands or stop.
