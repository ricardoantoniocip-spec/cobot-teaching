# EIC Accelerator short proposal: first draft (2026-12-24)

**Status: draft for Ricardo to read. Not submitted, no account or PIC created, nobody contacted.**

How to read it: **[GAP]** = something we don't have yet. **[ASSUMPTION]** = my guess, to check or replace. Every number has a source or is marked.

## Read this first: should we send it at all yet?

**My advice: not yet. Keep this draft and send it once the gates below are met, probably Q3 2027.**

- **Every rejection counts.** You get at most 3 unsuccessful EIC Accelerator applications under Horizon Europe, and a short proposal NO GO counts as one ([EIC FAQ](https://eic.ec.europa.eu/eic-frequently-asked-questions/faqs-eic-accelerator_en)). Horizon Europe ends in 2027; what the next programme allows is not known yet [ASSUMPTION].
- **What evaluators score at step 1:** breakthrough, timing and feasibility; scale-up and market fit; and whether the team can deliver. Four experts each give GO or NO GO, and you need 2 GOs ([FFG guide](https://www.ffg.at/sites/default/files/downloads/Guide-for-Applicants_V3.0.pdf)).
- **The EIC grant pays for TRL 6-8**, so a working prototype tested in a relevant setting ([EIC](https://eic.ec.europa.eu/eic-accelerator)). Today the assistive arm is at about TRL 3-4: it works in simulation, and the test arm (SO-101) moves, but the drink task hasn't run on real hardware [ASSUMPTION, my rating].
- **A solo, part-time founder with 0 interviews is the weakest point** for the "team" and "market fit" scores.

**Gates I'd set before sending:**
1. A KvK company exists (or you are ready to set one up before signing; natural persons may apply if they will set up an SME, [FFG guide](https://www.ffg.at/sites/default/files/downloads/Guide-for-Applicants_V3.0.pdf)).
2. The drink task works on the real test arm, ideally on the first own-design arm too.
3. At least 8-10 interviews done, with quotes we may use.
4. A second team member (ML co-founder) or at least named advisors (OT, ALS clinician, regulatory).
5. One letter of intent or pilot partner (care home, rehab centre or supplier).

What it costs to send: free. Needed: a PIC number (EU participant code), a 10-slide pitch deck (PDF) and a video of up to 3 minutes. The full proposal later has cut-offs on 20 Jan, 17 Mar, 1 Sep and 4 Nov 2027 ([EIC](https://eic.ec.europa.eu/eic-accelerator)).

---

## Proposal information

- **Acronym:** KIMMY [ASSUMPTION: you may prefer ROBOTONIC]
- **Title:** Kimmy: a low-cost assistive robot arm that people control by voice and carers teach by showing
- **Keywords:** assistive robotics; vision-language AI; disability and ageing
- **Abstract (draft, ~900 characters):**
  People who can't use their arms (ALS, spinal cord injury, stroke, frailty) depend on carers for every drink and every item they want. Assistive robot arms exist, but they cost about EUR 35,000-55,000 and take months to arrive, so few people get one. Kimmy is a robot arm for a table, bed or wheelchair at a target price of up to EUR 5,000. The user says "Hey Kimmy, get my red cup"; an on-board camera finds the object by name and the arm brings it, with a stop word and a slow zone near the face. Carers teach new tasks by showing them once instead of programming. The innovation is the combination of a spring-balanced low-cost arm, offline voice and vision AI, and teaching by demonstration. Robotonic will take Kimmy from prototype to a CE-marked class I medical device and first sales in the Netherlands and Portugal, then across Europe and Australia.

## 1. Problem and market opportunity

- **Users wait months, and some never get an arm.** In a German ALS study, 32 of 85 patients got an assistive arm; it took 197 days on average and 11 died before theirs came ([Neurological Research and Practice, 2024](https://doi.org/10.1186/s42466-024-00342-3)).
- **Arms are expensive.** The most popular assistive arm costs "nearly 55,000 Euros" ([ORTHOPUS](https://orthopus.com/focus-on-assistive-robotic-arms/)); JACO and iARM are quoted around USD 35,000 ([SIARA paper via RESNA](https://www.resna.org/sites/default/files/conference/2021/NewEmergingTechnology/73_Clou%C3%A2tre.html)). Fitting and years of service come on top.
- **Why no cheap arm exists:** insurers pay, volumes are tiny (about 150 arm devices a year in NL), and approval and service costs sit on few units (own analysis, research/2026-12-22-assistive-arm-market-deep-dive.md). Hobby arms (USD 200-2,000) are too weak, so there is nothing between about USD 2,000 and 35,000.
- **Carers are short of time.** Our estimate: about 100 minutes of care per care-home resident per week could be saved on drinks and fetching (range 18-230) [ASSUMPTION: modelled, not measured; research/2026-12-23-care-time-saved.md]. Australian data: 42% of 196,200 people in permanent aged care are "not mobile" ([GEN Aged Care Data, 2025](https://www.gen-agedcaredata.gov.au/getmedia/a7a058d4-6d91-410a-96d7-47bb1cec1316/People-s-care-needs-in-aged-care-fact-sheet-2025.pdf?ext=.pdf)).
- **[GAP]** No user, carer or OT quote yet. The short proposal is much stronger with 2-3 real quotes about waiting, cost or loss of independence.

## 2. The innovation

**What it is.** A 3D-printed, spring-balanced arm (0.5 m reach, 1 kg payload target) with a wrist camera and a three-finger gripper, run by an on-board computer. Kimmy, the voice assistant, understands spoken requests in several languages, finds objects by name with an open-vocabulary detector, and plans the move with fast inverse kinematics.

**What is new (USP):**
1. **Talk, don't steer.** Today's arms are driven with a joystick or app, joint by joint. Kimmy takes "get my red cup" and does it.
2. **Carers teach by showing.** A carer guides the task once (joystick or a small copy arm); the camera adapts it to where things are. Builds on the founder's earlier work on robot teaching by demonstration.
3. **Low cost by design.** Springs carry the arm's weight so smaller motors work; parts today about EUR 1,465 at one-off prices, with a route to EUR 700-800 (own parts list, design v4) [ASSUMPTION: volume prices not quoted].
4. **Safe near the face.** Stop word, slow zone near the face, stops a few cm short of the mouth so the user closes the gap.
5. **Offline first.** Arm commands run on the device; the cloud is optional, for longer conversation.

**Evidence so far (state it plainly):**
- Test arm (SO-101, open-source design) built; first move within 5 mm of target.
- In simulation, Kimmy fetches a cup by voice and brings it 6 cm from a mouth marker, with stop word and slow zone (fetch-to-drink 12.2 s after the speed work).
- Object finder on real photos and in the digital twin: 18 of 18 found, 2 mm median error in the twin.
- Own arm design v6: full CAD, FEM checks, parts list.
- **[GAP]** Drink task not yet run on real hardware. Own arm not yet built. No test with a user.

**TRL now:** about 3-4 [ASSUMPTION]. **TRL at end of EIC project:** 8 (CE-marked, used in homes and care homes).

**Why now:** strong smart servos cost EUR 20-100, cameras are cheap, and open vision-language models now let a robot find "the red cup" without programming. None of that was affordable five years ago.

## 3. Market and competition

**Who buys and who pays.**
- NL: arms fall under basic health insurance; the user mainly pays the yearly deductible, and sales go through contracted suppliers ([Interpolis](https://www.interpolis.nl/service/zorg/vergoedingen/armondersteuning-eetapparaat-robotmanipulator)).
- PT: the state SAPA scheme pays but is underfunded (own analysis).
- Care homes buy themselves, to save staff time [ASSUMPTION: first market still open; about 10 interviews decide between care homes, wheelchair users and stroke survivors].

**How many.** Strict wheelchair-user ceilings: PT 290-2,300, NL 490-3,900, EU 12,000-98,000 people (own scaling of French HAS estimates, [HAS 2025](https://www.has-sante.fr/upload/docs/evamed/CNEDIMTS-7742_JACO_7742_11%20mars%202025_avis.pdf); high end probably too high). Care homes and older people widen this a lot. **[GAP]** A care-home market size with a source.

**Business model.** Sell the arm at up to EUR 5,000, moving toward EUR 2,500 with cost-down; service plan and optional cloud conversation subscription [ASSUMPTION: subscription price not set]. Early income: a EUR 1,490 research and teaching kit for universities and therapy schools (decided 23 Dec 2026).

**Competition.**

| Product | Maker | Price | How Kimmy differs |
|---|---|---|---|
| JACO | Kinova, Canada | about USD 35,000-55,000 | a tenth of the price, voice instead of joystick |
| iARM | Assistive Innovations, NL | quote only (~USD 35,000) | same |
| Obi | DESIN, US | about USD 11,500-13,000 | eating only |
| Arlo | Sielo Robotics, Canada | not public; CA$1M seed Jul 2026 ([Dealroom](https://dealroom.co/news/140215-sielo-robotics-raises-ca-1m-for-arlo-assistive-robotic-arm/)) | main rival; no European sales found; Kimmy adds talk and carer teaching |

**[GAP]** Willingness to pay: no customer has named a price yet.

## 4. Broad impact

- Independence and dignity: drinking and fetching without waiting for a carer.
- Care staff time in a sector with staff shortages (estimate above, to be measured in trials).
- Faster access: a cheaper device fits the "simplest adequate device" rule insurers use in NL, so approval could be quicker [ASSUMPTION].
- European jobs in design and assembly (Eindhoven).
- **[GAP]** Gender balance and diversity of the team: today one founder.

## 5. Company

- **Robotonic**, Eindhoven, Netherlands. Website robotonic.eu.
- **[GAP] Not registered yet.** Plan: register before the full proposal or at the latest before signing.
- Vision: affordable robot help at home and in care, starting with drinking and fetching, later eating and home rehab on the same arm platform (decided 29 Nov 2026).
- Funding so far: none. Plan: EUR 400k pre-seed for 18 months (decided 23 Dec 2026), plus grants (ALS Nederland Care via a hospital partner, MIT Zuid), not secured.

## 6. Team

- **Ricardo Cipriano, founder.** Mechanical engineer with a robotics minor (kinematics, inverse kinematics); production engineer in high-tech manufacturing in Eindhoven (automation, Lean Six Sigma Green Belt); Formula Student autonomous team. Designed the arm and built the test arm and its software. Portuguese and South African.
- **[GAP] Part time today, full time when funded.** Evaluators will ask.
- **[GAP] Missing:** an ML and computer vision co-founder (CTO role), a business or clinical lead, and advisors (occupational therapist, ALS clinician, medical-device regulatory expert). The template asks for at least CEO, CSO and CTO.

## 7. Funding request (all numbers placeholders)

- **Type:** blended finance (grant + equity) [ASSUMPTION: grant only is also possible].
- **Grant:** about EUR 1.5-2.0M for 24 months to go from TRL 6 to 8 [ASSUMPTION]. Rough split: team of 5-6 for 2 years ~EUR 0.9-1.1M; CE class I, safety tests and usability study ~EUR 0.15-0.25M; 30-50 trial arms ~EUR 0.1M; tooling for small-series production ~EUR 0.15M; trials, travel, IP ~EUR 0.1M.
- **Equity:** EUR 1-2M for scale-up (sales partners in France or Germany, Australia) [ASSUMPTION].
- **Why EU support:** the payer, not the user, sets prices, and volumes per country are tiny, so private investors see a small market; one CE mark opens all EU markets at once, and EIC money bridges the gap until the price drop is proven.
- **[GAP]** The full budget needs real quotes (CE consultant, test lab, servo volume prices).

---

## Pitch deck for the short proposal (10 slides max)

Built from the investor deck (https://claude.ai/artifact/5bPAcVkoZ9fcEFueRsHYfK), cut to 10:
1. Kimmy in one line + photo of the arm
2. Problem: EUR 55k, 197 days, 11 of 85 died waiting
3. Why no cheap arm exists
4. Solution: talk, carers teach, safe near the face
5. Demo stills (simulation, labelled as such; real arm footage once it exists)
6. Technology and TRL path
7. Market and who pays
8. Competition (Sielo as main rival)
9. Team and the hires we need
10. Funding request and milestones

## Video (3 minutes max, up to 3 team members)

- 0:00-0:30 Ricardo on camera: who it's for and the 197-day wait.
- 0:30-1:30 The arm: "Hey Kimmy, get my red cup" on the REAL arm [GAP: needs footage], then the safety stop.
- 1:30-2:15 How a carer teaches a new task.
- 2:15-3:00 Price, plan, what EIC money does.
- No real faces near the arm in trials without consent; use the mouth marker.

## All gaps in one list

1. No registered company (KvK) and no PIC.
2. Drink task not run on real hardware; own arm not built; TRL ~3-4 vs 6 needed for the grant.
3. 0 interviews, 0 quotes, 0 letters of intent, no willingness-to-pay data.
4. Solo, part-time founder; no co-founder or advisors named.
5. Care-home market size not sourced.
6. Budget numbers are placeholders; no quotes.
7. Care-time saving is a model, not measured.
8. First market (care homes, wheelchair users or stroke) not chosen.
9. No real-arm video footage.
