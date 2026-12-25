# Privacy, AI and consent: what EU law allows for Kimmy

Date: 2026-12-25. Thread "Plan safety and medical device rules". Written from the public law texts and public summaries listed at the end. Not legal advice. A privacy lawyer should check the items marked **Lawyer** before the first user trial and before the first sale.

## Short answer

Kimmy can see, listen and use AI in a home or a care home within EU law, if three things stay true:

1. **Pictures and sound stay on the arm.** They are handled in memory on the Jetson and never saved or sent out by default. That keeps most of GDPR's hardest duties away from Robotonic, and protects visitors, staff and other residents who never agreed to anything.
2. **Anything that leaves the arm is the user's choice.** The cloud companion chat sends text only, after the user (or their legal representative) agrees, to an EU region, with nothing kept.
3. **Kimmy is honest and does not read people.** He says he is an AI, does not recognise faces or voices, does not guess emotions from faces or voices, and never pushes people to buy or depend on him.

The web demo already follows most of this. The rules below (PR-01 to PR-20) turn it into design requirements, next to the safety rules SR-01 to SR-14.

## Which laws apply

| Law | What it means for Kimmy | When |
|---|---|---|
| GDPR (Reg 2016/679) | Pictures, voice and chat about a disabled person are **health data** (Art 9). Needs explicit consent or another Art 9 ground for anything Robotonic receives. Privacy by design (Art 25), information (Art 13), processors under contract (Art 28), impact assessment (DPIA, Art 35), transfers outside the EU (Art 44-46). | Now |
| GDPR household exemption (Art 2(2)(c)) | Covers the user's own private use, not Robotonic. A camera that films beyond the private home is not covered (CJEU Ryneš, C-212/13). A care home is never "household". | Now |
| AI Act (Reg 2024/1689) | Art 50: tell people they talk to an AI, from 2 Aug 2026, not delayed by the Digital Omnibus. Art 5(1)(b): no AI that exploits age or disability to distort behaviour. Art 5(1)(f): no emotion recognition in workplaces, and a care home is the staff's workplace. Art 4: support AI literacy of staff. High-risk only if the arm needs a notified body (see safety plan). | Art 5 and 4 since 2 Feb 2025; Art 50 since 2 Aug 2026 |
| ePrivacy Directive (2002/58) Art 5(3) | Storing or reading anything on a visitor's device (cookies, local storage) needs consent unless strictly needed. Web demo and future carer app. | Now |
| Data Act (Reg 2023/2854) | Connected products placed on the market from 12 Sep 2026 must give users access to the data they create (Art 3), with information before purchase. **Micro and small companies are exempt** from these duties (Art 7), but the exemption ends a year after growing past small, and buyers (care homes) will ask anyway. | Now (exempt for now) |
| Cyber Resilience Act (Reg 2024/2847) and RED cyber rules (Del Reg 2022/30) | **Do not apply** to a CE-marked medical device (CRA Art 2(2); Del Reg 2022/30 Art 2(1)). MDR's own cybersecurity rules apply instead (Annex I 17.2, 17.4; IEC 81001-5-1). They **do apply** to the research kit, which is not a medical device: RED cyber rules now, CRA from 11 Dec 2027. | Now / 2027 |
| MDR (Reg 2017/745) Annex I 17 | Software security, protection against unauthorised access. Already in the software plan. | At CE |
| Product Liability Directive (2024/2853) | Loss or corruption of the user's private data can count as damage. Another reason not to keep data. | Products placed after 8 Dec 2026 |
| NL Wzd (care and coercion act) | In dementia and learning-disability care, monitoring a resident who resists it can count as involuntary care with its own steps. **Lawyer**. | Now |
| NL WOR Art 27(1)(l) | A care home needs its works council's consent for systems that can monitor staff. Kimmy must not be such a system. | Now |
| UK GDPR, AU Privacy Act 1988, ZA POPIA | Same pattern: health data needs consent, local processing helps. Check each market before launch. **Lawyer**. | Before each market |

## Who is who

| Situation | Controller (decides) | Robotonic's role |
|---|---|---|
| Arm at home, everything on the Jetson | The user, for their own use (household) | Not a controller of data it never receives. Still must design for privacy (MDR, Art 25 spirit, PLD). |
| Cloud companion chat, carer app, remote help | Robotonic | Controller. Needs consent, privacy notice, DPA with AWS, DPIA. |
| Arm in a care home | The care home | Robotonic is processor for any cloud part (contract under Art 28), and gives the home a DPIA template. |
| Web demo robotonic.eu/kimmy | Robotonic | Controller. Netlify, Google and Anthropic are processors. |
| User trials and interviews | Robotonic (and the partner clinic) | Controller. Separate consent form. |

## Whose consent, and for what

| Person | What they agree to | How |
|---|---|---|
| User who can decide | Using Kimmy at all (on-device, no consent under GDPR needed if nothing leaves). Each cloud feature separately: chat, carer app, remote help, data donation. | Spoken and written at setup, in their language, easy-read. Can say "Kimmy, stop the cloud" at any time. |
| User who cannot decide (late-stage disease, dementia) | Same, by their legal representative (NL: curator, mentor, or family under the WGBO). If the person resists, stop: Wzd rules in care. | Representative signs; Kimmy still asks the person in simple words and respects a "no". |
| Carers and care staff | Nothing is collected about them. Kimmy does not log who helped, when, or how. | Notice on the arm and in the care home's staff information. |
| Visitors, other residents, children | Nothing is collected about them. | Camera light, sticker, short notice. Privacy mode closes the camera. |
| Trial participants | Being observed, notes, any recordings. | Separate trial consent form (consent-forms.md). Ethics review first (see below). |

**Children:** the web demo is not aimed at children. In NL, consent for online services needs a parent under 16 (UAVG Art 5).

**User trials:** testing a not-yet-CE arm on people to show it is safe and works is a clinical investigation under MDR Art 62 or 82. In NL that needs a medical ethics committee (METC) under the WMO. Interviews and the web demo do not. **Lawyer** before any trial with the real arm.

## Privacy rules for Kimmy (PR-01 to PR-20)

Status: **Built** = in code or CAD now. **Planned** = written as a rule and sent to the owning work, not built. **Check** = needs a lawyer or test.

| # | Rule | Owner | Status |
|---|---|---|---|
| PR-01 | Camera and microphone data stay in memory on the Jetson. No pictures or sound are saved, unless the user turns on a named feature. | Jetson AI | In the Jetson AI plan (PR 66), not built |
| PR-02 | Nothing seen or heard leaves the arm by default. If the AI needs cloud help, it sends a **text description** made on the arm (object names and positions), never the picture or sound. | Jetson AI, local AI tests | In the Jetson AI plan (PR 66), not built |
| PR-03 | A cloud picture feature, if ever added, is off by default, asks each time or per feature, blurs faces on the arm first, uses an EU region, and keeps nothing. | Jetson AI | In the Jetson AI plan (PR 66), not built |
| PR-04 | Camera and microphone each have a light wired to their power, so software cannot hide that they are on. | CAD | Built in CAD v7.7, untested (camera LED on USB-C 5 V, mic LED on mic 5 V) |
| PR-05 | Privacy switch on the arm: a sliding camera cover on the wrist camera and a microphone mute button with light. | CAD | Built in CAD v7.7, untested (sliding cover with detents, mute button with red ring) |
| PR-06 | If the microphone is hard-muted, the voice stop word is gone, so the arm only moves when a physical stop switch is connected and tested. Otherwise it holds. (Links to SR rules on the stop.) | Start-up software, Jetson AI | CAD v7.7 has the 2-pole hard mute with ESP32 input; software rule planned |
| PR-07 | Wake word and stop word run on the arm. No sound is streamed anywhere. The listening buffer is at most 2 seconds and overwritten. | Jetson AI | In the Jetson AI plan (PR 66), not built |
| PR-08 | No face recognition, no voice recognition of who is speaking, no reading of emotions from face or voice. Companion replies may react to words ("I feel lonely"), which is not emotion recognition under the AI Act. | Jetson AI | In the Jetson AI plan (PR 66), not built |
| PR-09 | The camera only looks at the reach zone. Pixels outside the table and reach area are blacked out on the arm before any AI sees them. | Jetson AI | In the Jetson AI plan (PR 66), not built |
| PR-10 | Kimmy says he is an AI at first use, at the start of each companion chat and whenever asked. His voice is described as computer-made. | Jetson AI, web demo | Built in the free app (25 Dec, PR 73); robotonic.eu after the move; arm not built |
| PR-11 | No manipulation: Kimmy never sells upgrades, never claims to love the user, never discourages human contact, and suggests people (family, carer) when someone is lonely. Paid plans are bought by the user or family in an app, not pitched by Kimmy's voice. | Jetson AI, Kimmy voice | Planned |
| PR-12 | Safety event log holds event codes, times and values only: no words, no pictures. | Start-up software | Built (PR 70 events.jsonl holds codes and numbers) |
| PR-13 | Companion chat history stays on the arm, encrypted, kept 30 days by default. "Kimmy, forget today" and "forget everything" delete it. | Jetson AI | In the Jetson AI plan (PR 66), not built |
| PR-14 | Each cloud feature has its own yes at setup and can be turned off by voice or app. The arm records who agreed (user or representative) and when. | Jetson AI, carer app | Planned |
| PR-15 | Carer app shows status and help requests only. No live camera view in the first version. | Carer app (later) | Planned |
| PR-16 | No user data is used to train models without a separate data-donation yes, with faces removed. | Jetson AI | In the Jetson AI plan (PR 66), not built |
| PR-17 | Security: encrypted storage, signed updates, no open network ports, a unique password per arm, updates never while moving (IEC 81001-5-1, EN 18031 for the research kit). | Jetson AI | In the Jetson AI plan (PR 66) and software plan, not built |
| PR-18 | The user can export their data (logs, chat, settings) as a file, Data Act style. | Jetson AI | In the Jetson AI plan (PR 66), not built |
| PR-19 | Web demo: AI disclosure before talking, legal basis, transfers to the US and their safeguards, age line, how to withdraw. | Kimmy voice (web) | Built and live in the free app (25 Dec, PR 73); robotonic.eu text ready, goes up around 10 Jan or after 20 Jan |
| PR-20 | Care home pack: DPIA template, staff notice, residents' notice, works-council note that Kimmy does not monitor staff. | Robotonic | Draft written (dpia-kimmy.md, notices) |

## Web demo check (robotonic.eu/kimmy and the free app)

- **Free app (Hugging Face):** speech runs on the phone. Since 25 Dec an optional AI (on Hugging Face, US) answers only after a yes; nothing is sent after a no. The page says he is an AI with a computer-made voice, names Hugging Face and the US, says nothing is kept, asks for no private or medical details, has the under-16 line, and the privacy page gives consent as legal basis, explicit consent for the US transfer, and how to withdraw. Kimmy's rules: no selling, no love claims, suggests friends or family when someone is lonely (tested). Weak point: no signed data processing agreement with Hugging Face; fine for a demo, not for real users.
- **Website version:** mic only after a yes; the consent box names Google (speech on iPhone) and Claude (chat, US); no cookies, no statistics; asks people not to share health details. Good.
- **Missing:** the words "Kimmy is an AI" (Art 50); legal basis (consent for the mic and chat, legitimate interest for the monthly counts); how US transfers are protected (EU-US Data Privacy Framework or standard clauses, to confirm for Netlify, Google and Anthropic); not for under 16 without a parent; the voice is computer-made; how to withdraw (close the mic, stop typing). Sent to the Kimmy voice thread.
- **To check:** that Gemini is used on the paid API terms the page quotes. On Google's free tier, inputs can be used to improve products.

## Built, planned, lawyer

- **Built:** free app: AI disclosure, no selling, consent before any AI, US-transfer and age wording (PR-10, PR-11, PR-19, 25 Dec); web demo consent before the mic, no cookies, privacy page; free app with all speech on the phone; Jetson plan keeps pictures and sound on the device; safety log without personal content (PR 70).
- **In CAD v7.7, untested:** camera and mic lights wired to power, sliding lens cover, 2-pole hard mute, sticker recess.
- **Planned (this PR and the owning threads):** PR-01 to PR-20, DPIA draft, consent forms, notices.
- **Lawyer:** Hugging Face as processor without a signed DPA (before real users), care home roles and contract, Wzd, user trial route (METC), UK/AU/ZA privacy, US transfers, wording of consent forms.

## Sources

- GDPR: https://eur-lex.europa.eu/eli/reg/2016/679/oj
- AI Act: https://eur-lex.europa.eu/eli/reg/2024/1689/oj ; Art 5: https://artificialintelligenceact.eu/article/5/
- Digital Omnibus, Art 50 not delayed (summary): https://www.gibsondunn.com/eu-ai-act-omnibus-agreement-postponed-high-risk-deadlines-and-other-key-changes/
- Emotion recognition at work (summary of Commission guidelines): https://fpf.org/blog/red-lines-under-eu-ai-act-unpacking-the-prohibition-of-emotion-recognition-in-the-workplace-and-education-institutions/
- Data Act: https://eur-lex.europa.eu/eli/reg/2023/2854/oj ; Art 7: https://prighter.com/resources/laws/data-act/articles/article-7 ; medical devices and access by design: https://www.matheson.com/insights/the-data-act-access-by-design-requirement-comes-into-force-for-medical-devices/
- RED cyber rules, medical devices excluded (Art 2(1)): https://eur-lex.europa.eu/eli/reg_del/2022/30/oj/eng
- Cyber Resilience Act: https://eur-lex.europa.eu/eli/reg/2024/2847/oj
- CJEU Ryneš C-212/13: https://www.hoganlovells.com/en/publications/cctv-cjeu-narrows-the-scope-of-the-household-exemption
- EDPB guidelines on voice assistants 02/2021: https://www.edpb.europa.eu/system/files/2021-07/edpb_guidelines_202102_on_vva_v2.0_adopted_en.pdf
- NL Wzd explanation: https://www.dwangindezorg.nl/binaries/dwangindezorg/documenten/publicaties/implementatie/wzd/diversen/wet-zorg-en-dwang-artikelsgewijze-toelichting-vanaf-2020/Toelichting+Wzd+incl+wijzigingen+sinds+1+januari+2020.pdf
- NL works council and camera monitoring: https://www.rendement.nl/or-en-digitale-veiligheid/nieuws/instemmingsrecht-or-bij-geheim-cameratoezicht.html
