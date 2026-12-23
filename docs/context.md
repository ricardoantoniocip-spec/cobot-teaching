# Project context (read this first)

Shared facts for every agent and skill. Last updated 2026-12-23.

## PIVOT (2026-11-29)
- Decisions 2026-12-23 (newer than the lines below; files in docs/decisions/2026-12-23-*): arm price around EUR 5,000 (up to); raise EUR 400k; full time when funded; wheelchair mount as a design goal; robot called Kimmy for now. Research kit prices agreed: docs/decisions/2026-12-23-research-kit-prices.md.
- Working direction 2026-12-23: keep the arm, aim it at more people, conversation is a feature of the arm, sell the starter kit first, about ten interviews pick the first market (STILL OPEN). Claude's recommendation: test care homes first, design with wheelchair users, stroke third. See research/2026-12-23-first-market-comparison.md.
- Platform path (chosen 2026-11-29): one back-drivable arm, sold first as the assistive arm, home rehab mode later with a clinic partner (rehab deep dive https://claude.ai/artifact/Txrhnkw3PrvCn2W1gS6Xqp).
- New direction: a low-cost assistive arm (target EUR 1,500-2,500) with a camera and an LLM inside, for people who can't use their arms (ALS, spinal cord injury, SMA, MS). "Get me the cup" -> finds it -> learned skill does it; carers teach new tasks by showing. First task: drinking at a table. Ricardo redesigns the hardware later. See docs/decisions/2026-11-29-assistive-arm-pivot.md and the market page https://claude.ai/artifact/GBK1atUGwehQX2MYC9AXoc.
- Arm redesign (2026-12-12): 0.5 m reach, 1 kg payload, wrist camera. Own printed 1:7 herringbone planetary (RA-1). 2026-12-13: driven by his STS3215 servos (shoulder 1:14 with belt, elbow/base 1:7, wrist 1:3 belt), AS5600 joint encoders, 7.4 V supply; not back-drivable. 8108 brushless = later upgrade. Not printed or tested yet. See hardware/gearbox/README.md and docs/decisions/2026-12-12-arm-reach-payload-gearbox.md.
- Arm cost (2026-12-22, v4): prototype cash ~EUR 1,545 (~EUR 1,075 without Jetson); parts per arm ~EUR 1,465 incl. VAT, too high for the EUR 1,500-2,500 target (needs ~EUR 500-650). Jetson (EUR 470, out of stock) and servos are over half. See hardware/arm-bom/2026-12-22-arm-v3-cost.md.
- Market: USD 13.6M in 2025, about 12% growth (https://www.gminsights.com/industry-analysis/wheelchair-mounted-robotic-arm-market), arms USD 20-35k; NL insurance pays (about 150 devices a year). Newest full report: research/2026-12-23-market-and-competitor-report.md. Main competitor since 2026-12-23: Sielo Robotics (Arlo); focus markets Europe, Australia, South Africa: research/2026-12-23-sielo-and-three-markets.md. Camera alerts for choking: not in version 1 (Ricardo, 23 Dec); start with "Kimmy, call the nurse" (proposal). Gripper changes from two to three fingers (Ricardo, 23 Dec). First prototype has no sliding lift; the lift is a next step (Ricardo, 23 Dec). Rivals: Yuna Robotics (voice + AI wheelchair arm, waitlist, closest to us), Kinova JACO, Assistive Innovations iARM (NL), Obi, Bestic; vision/voice: Sielo Robotics (Canada), VoiceGuard paper (SmolVLA on SO-101), Hello Robot Stretch 4.
- Vision for the assistive arm (2026-12-05): `python -m retarget.find look --object "red cup"` finds an object by name, offline. It uses OmDet-Turbo, Apache-2.0, about 0.6 s on a CPU, and gives its position in robot mm from a fixed camera with the table marker or from a wrist camera via the arm's FK. In the twin: fixed cameras 2-3 mm; wrist camera 14 mm, then 4 mm after a second look from above. The user confirms before the first pick, because small detectors guess. No depth camera or extra computer yet. Voice plan: Vosk stop word + ESP32 button (no LLM), faster-whisper, rules + Qwen3 1.7B via Ollama, fixed JSON commands only. See docs/decisions/2026-12-05-fast-detector-look-twice.md, research/2026-12-05-vision-and-voice-local.md, hardware/vision-voice-shopping-list.md.
- Vision on the Jetson (2026-12-23): keep OmDet-Turbo for Kimmy (real photos: cups 100 %, bottles 87 %, 0.46 s CPU, ~0.5 GB). OWLv2 is the backup (91 % overall but 5x slower). v4 wrist camera in the twin: 18/18 found, 2 mm median, 5 mm worst after looking closer. `python -m so101_sim vision-test`; `assist --webcam N --camera --wrist` on the real arm. Still needs the real camera: real cups and glasses, calibration, Jetson timing, light. See docs/decisions/2026-12-23-omdet-on-jetson.md, research/2026-12-23-vision-model-choice-jetson.md.
- Arm hardware (2026-12-13): Feetech STS3250 (12 V, 4.9 Nm, EUR 93-104 at OpenELAB) on shoulder, elbow, wrist pitch; STS3215 stays on base, roll, hand; 12 V + 7.4 V supplies, common ground. Wrist: Seeed 720p OV9732 camera (EUR 45.10, OpenELAB) + Pololu VL53L5CX 8x8 distance sensor (EUR 28.30, Opencircuit) on the ESP32 (`--tof COM5` measures object height). No depth camera until Jetson + real errors >1 cm. See docs/decisions/2026-12-13-sts3250-wrist-cam-tof.md.
- Real-arm safety (2026-12-22): every command to the SO-101 passes one check (retarget/safety.py, via robot.connect): wrist distance sensor, stop word latch, contact stop, fail safe on no data; torque limits from the twin (`python -m so101_sim torque-limits`). Twin test: `python -m so101_sim safety-test`. First real test January. See docs/decisions/2026-12-22-one-safety-path.md.
- Research/teaching kit: AGREED 2026-12-23: Starter SO-101 lab kit EUR 1,490, Robotonic arm kit EUR 4,900 after design check, teaching pack EUR 590; for labs and OT schools, not for patients (no MDR). See research/2026-12-22-research-kit-offer.md.
- Care time saved (2026-12-23, ESTIMATE, research/2026-12-23-care-time-saved.md): net ~100 min/week per care home resident (range 18-230), ~140 min/week at home (28-330), from drinks + fetching only. Payback of EUR 5,000: ~2 yr NL/AU, 4.5-6 yr PT, never ZA. Maheu 2011 JACO 41% was modelled, not measured.
- Market deep dive (2026-12-22, research/2026-12-22-assistive-arm-market-deep-dive.md): no cheap arm exists because insurers pay (little price pressure, our reading), volumes are tiny (~150 arm devices/yr in NL), and fitting + 6 years of service come on top of arms quoted at USD 35k to EUR 55k. EU arm makers: Kinova JACO, Assistive Innovations iARM (NL), ACCREA BATEO (PL/DE); eating: Obi, Bestic, iEAT. NL: Zvw pays via contracted suppliers (Focal Meditech, Sarkow, Assistive Innovations), "simplest adequate device" rule. PT: SAPA pays in full but is underfunded (Social Security share EUR 28.2M in 2024). Buyer pool ceilings: PT 290-2,300, NL 490-3,900, EU 12,000-98,000 (own scaling of the French 2024 and 2025 estimates; high end probably too high) plus ALS; on the low figures, PT+NL alone ~20-45 arms/yr by year 3, so EU scale or a wider group is needed.
- The cobot-teaching sections below are kept as history and reusable tech; they are no longer the offer.

## Ricardo
- Production engineer in Eindhoven, mechanical engineering background, robotics minor (kinematics, IK). Python, Lean/LSS, OEE.
- Portuguese and South African. English native, Afrikaans, basic Portuguese.
- Part time, about 10-15 h/week next to a full-time job (unconfirmed). Solo now; an ML / computer vision co-founder is the gap.
- Reads on his phone. Short sentences, results first.

## The offer
- Fixed-price "new task in a week" deployment for system integrators and high-mix SMEs, built on open models (LeRobot).
- First task type: kitting and pick-and-place, then machine tending.
- Working prices (Ricardo sets the final number): EUR 7,500 per task in NL, EUR 5,000 in PT, first 3 PT pilots EUR 3,000. Support EUR 300 (NL) / EUR 200 (PT) per cell per month. Ideas from the competitor scan: a retrain price and a success clause.
- Sell hard-to-program tasks only (varying parts, kitting, flexible parts). Simple fixed tasks are cheaper to program the normal way.
- Stay robot-agnostic: UR, Doosan, FANUC CRX already installed at the customer.
- How (2026-11-13): the vision LLM only names and labels demo steps; a brand-neutral task file (pick/place/move, mm) plus a cell file go through a fixed generator to URScript or an SO-101 trajectory, checked offline, in URSim and in the twin. product/teach/taskprog; take 1 passes all three. See docs/decisions/2026-11-13-task-file-then-code.md.
- Task format 0.2 (2026-11-13): grid locations (tray, pallet), set_output, wait_input with timeout, repeat. Kitting and machine tending examples pass URSim (machine simulated). See docs/decisions/2026-11-13-grids-and-signals-in-task-file.md.
- Vision (2026-11-14): the moved object is found by name with an open detector (LLMDet tiny, Apache-2.0) and followed; grasp, release and repeated moves come from the object, the hand track checks them. `from-video --object "juice carton"`. Take 1: both moves found, twin SUCCESS, URSim PASS. See docs/decisions/2026-11-14-object-detector-for-demos.md and research/2026-11-14-vision-models.md.
- Requirement (2026-10-31): an LLM writes the native robot program (URScript first, then FANUC, Doosan) from the labelled demo steps, checked in sim and approved by an engineer. Learned policies only where variation needs them. See docs/decisions/2026-10-31-llm-writes-robot-programs.md.

## The product
- Capture: operator sensor sleeve (IMU + ArUco marker pods on torso, upper arm, forearm, back of hand; EMG for grip timing; FSR fingertip pads; 2 webcams). The back-of-hand pod matters most: the robot follows the hand in task space.
- SO-101 follower = real-world test of video and digital-twin training (built first). Leader arm optional later as baseline and sleeve calibration. Then PAROL6, then a real cobot via ROS 2.
- Biggest technical risk: the gap between a human hand and a robot gripper. Answer: co-train with leader-arm demos.
- Parts for the sleeve about EUR 450-650. SO-101 pair: self-print on the Bambu, buy servos and electronics: about EUR 226 China route or EUR 376 Eckstein (hardware/so101/build-parts-list.md). Decision 2026-11-07: build the follower first (about EUR 124); leader optional later.
- Code: product/teach/retarget turns a video (ArUco marker on the hand) or a hand-pose CSV into an SO-101 joint trajectory and replays it (README there). Not yet tested on the real arm.
- Digital twin (2026-11-08): product/sim is a MuJoCo SO-101 with a pick-and-place table. Scripted demo -> retarget -> twin replay succeeds 20/20; episodes export to a LeRobotDataset for ACT training and `evaluate` scores a trained policy in the twin (README there). Not yet run on the laptop.
- Video app (2026-11-12): `python -m so101_sim from-video my_task.mp4` tracks the operator's arm in a plain video (MediaPipe, CPU), maps the pinch point to SO-101 joints, replays in the twin and saves a LeRobot episode if it succeeds. Default "body mode" scales his arm to the robot (not true mm); table-marker mode gives true positions. Tested on made-up landmarks only, not yet on a real pick-and-place video (product/sim/README.md, decision 2026-11-12).
- Grasp signal (2026-11-14): the video app reads a grasp from the whole hand, open = not holding, closed = holding (any grip), not from a thumb-and-index pinch. Only a clearly closed hand counts. If the hand never clearly closes (wide part), the app falls back to the object's motion by itself. On take 1 (wide carton) the hand only half closes, so the fallback is used. Not yet tested on a real video of a small part (decision 2026-11-14).
- Live mode (2026-11-15): `python -m so101_sim live` makes his arm the leader and the SO-101 the follower, picture by picture (webcam, twin, later `--port` for the real arm), and shows all body and object tracking in one window for troubleshooting. Tested on take 1 as a recorded video and made-up data; not yet on a live webcam or hardware. First power-up steps: hardware/so101/first-power-up.md (`python -m retarget bringup`). Decision 2026-11-15.
- Twin correction (2026-11-15): the block was tipping over at every release and the twin's score did not check it. Fixed (finger backs off 8 mm, score needs the part upright; 20 of 20 again). Sim training data and the ACT model from before this date must be remade. `taskprog twin --look` re-picks from the part's real position (take 1's two moves now succeed). With a table marker the video app gives the object's pick and place spot in true mm (geometry tested only). Decision 2026-11-15-twin-checks-upright-and-look-before-pick.
- Assistive arm demo in the twin (2026-12-22): `python -m so101_sim assist --demo` (product/sim/ASSIST.md). Words (offline rules) -> table camera finds the cup -> level side grasp -> straw 6 cm from a mouth marker -> put back. Safety every 20 ms: stop word (twin: still in 40 ms), slow zone 2.5 cm/s within 14 cm of the mouth, keep-out 5 cm. 22 of 25 cup positions work; closer than ~28 cm is out of level reach. Real arm (`--port COM4 --cup-mm`) not run on hardware yet.
- Kimmy voice assistant (2026-12-23): `python -m so101_sim kimmy` (product/sim/KIMMY.md). "Hey Kimmy, can you get me the glass?" -> fetch in the twin. Wake word from Whisper text, stop words via Vosk without the name, word rules (en/nl/pt) for clear commands, local LLM (Qwen3 1.7B via llama.cpp/Ollama) for free speech and chat, picks only fixed commands. Tested in the cloud: 18/18 test sentences with rules + LLM, Whisper small right on synthetic en/nl/pt voices. Not tested: real mic, Jetson.
- Whole-project review (2026-11-14): research/2026-11-14-project-review.md. Top gaps: true positions in mm, robot looks before each pick, a 20-take test set, real hardware, a product surface (upload, review, deliver), 0 interviews.
- Patents: the broad sleeve idea is prior art. Keep methods as trade secrets, publish no method details. Possibly protectable later: calibrating the sleeve against the leader arm.

## Plan and gates
- Sleeve build: 12 weeks, 2 Nov 2026 to 24 Jan 2027.
  - Gate A (week 7): IMU + camera fusion within 10 mm.
  - Gate B (week 9): EMG grip detection.
  - Gate C (week 11): retarget and replay on the arm.
  - Gate D (week 12): ACT trained on leader-only vs sleeve vs mix, 20 trials each.
- Company gates:
  - G0, 30 Nov 2026: employment contract checked (IP, side activities, non-compete).
  - G1, 31 Jan 2027: pain proven. At least 5 of 15 interviews say a new task takes 40+ hours. Fewer than 3 of 15 means rethink.
  - G2, 30 Jun 2027: demo (task set up in under 40 h) and 1 pilot agreed.
  - G3, 31 Dec 2027: co-founder signed, 2-3 paid pilots, real-cobot demo.

## Customers and leads
- Portugal first for users and pilots, Netherlands for funding and co-founder, South Africa later, US after proof.
- Lead lists: customers/pipeline-2026-10-27.csv (30 PT + NL integrators), customers/pipeline-pt-2026-10-29.csv (15 PT leads), customers/pipeline-za-2026-10-31.csv (4 SA integrators). Interviews go into customers/pipeline.csv.
- Assistive arm interviews (2026-12-15): 0 done. Drafts (PT + EN) and 8-question guide in customers/outreach/2026-12-15-assistive.md; leads in customers/pipeline-pt-assistive-2026-12-15.csv (APELA, Associação Salvador, Sem Limites, APD Madeira, APCM, ESS Alcoitão OTs, ANCI). Target 5-8 talks by 7 Jan 2027. Europe list (2026-12-22): customers/outreach/2026-12-22-assistive-europe.md and customers/pipeline-eu-assistive-2026-12-22.csv (NL robot-arm provision researchers first: OMARM study team; BE, DE, DK, ES, UK). Email (2026-12-22): APELA and Associação Salvador sent in English from ricardo.cipriano@robotonic.eu; 20 more (America and Europe) sent the same day after his yes (18 delivered, 2 bounced), texts in customers/outreach/2026-12-22-email-global.md, status in customers/pipeline-global-email-2026-12-22.csv. Round 2 (2026-12-23): 12 more drafted in customers/outreach/2026-12-23-email-round-2.md, approved by Ricardo on 2026-12-23, to be sent on 11 January 2027. Care homes (2026-12-23): 4 emails in customers/outreach/2026-12-23-care-homes.md, approved by Ricardo, to be sent on 11 January 2027. All outreach in English.
- Outreach to 100 (2026-12-23): 22 sent, 22 scheduled for January, 58 more drafted for Europe, the UK and Australia in customers/outreach/2026-12-23-email-round-3.md. They go out from 4 to 15 January, 6 or 7 a day. Same day he asked for a lot more: 36 more emails and 12 LinkedIn contacts in customers/outreach/2026-12-23-email-round-4.md, planned for 18 to 22 January, 138 in total. He approved both batches and the 20 LinkedIn requests on 23 December (day by day in customers/outreach/2026-12-23-send-plan.json). MND Association replied that it can't help.
- Contacts come from public sources only (company sites, press). Don't scrape LinkedIn and don't use Ricardo's own connections (his choice, 2026-10-31).
- Door openers in PT: Universal Robots Portugal, Growskills (UR distributor), INESC TEC CRIIS, PRODUTECH DIH.
- Sales argument in PT: customers can get part of their robot investment subsidised through PT2030 programmes (check the current call).
- Key hypothesis to test: programming time is a top-three barrier to more automation. Also ask integrators their day rate and hours per new task.
- Outreach: week-1 drafts in customers/outreach/2026-10-31.md (4 PT first, plus NL and SA); drafts and LinkedIn links for the 15 "connect next" people in customers/outreach/2026-11-07.md. Target 4 per week. Nothing sent yet as of 2026-11-07.

## Competitors (details and sources in the competitor scan, research/ once saved)
- Closest in Europe: Micropsi (Berlin), Mimic Robotics (Zurich, operator wearables; bought by Black Forest Labs 10 Dec 2026, nine-figure deal, https://tech.eu/2026/12/10/black-forest-labs-buys-mimic-robotics-in-a-nine-figure-deal/), RoboTwin (Prague). Others: Wandelbots, RobCo, Standard Bots, T-Robotics, Physical Intelligence ($1.5B at $20.6B, pi1 model, 16 Dec 2026, https://siliconangle.com/2026/12/16/physical-intelligence-a-startup-building-ai-brains-for-real-world-robots-raises-1-5b-in-funding/).
- New in Oct 2026: Machenta (London, $40M seed, one-shot task learning trained in sim) and Bleu Robotics (France, EUR 5M pre-seed, few-example learning for humanoids). See research/briefs/2026-11-02-market-brief.md.
- New in Nov 2026: Tutor Intelligence (US, $75M Series B) sells robot work by the hour or pick, trained from human demos, own robots in US warehouses. See research/briefs/2026-11-09-market-brief.md.
- Portugal: INESC TEC + Europneumaq MOBOT 2.0 (AR-glasses task teaching for a mobile manipulator, ~EUR 1.5M, 3 yrs). Possible partner or rival. See research/briefs/2026-11-16-market-brief.md.
- New Nov 2026: Genesis AI (Paris/CA, $500M Series A, gloves + cameras + touch capture of workers' hands, own robots rented) is the closest big rival to the sleeve. Humyn Labs ($47M) sells human-demo data capture. See research/briefs/2026-11-23-market-brief.md.
- Assistive arm rival: Sielo Robotics (Ottawa, Arlo; voice + select-object control, 'a third' of rival prices, ~CA$1M seed, home beta end 2026). See research/briefs/2026-11-30-market-brief.md.
- No one found that sells a fixed price per task in PT or NL.

## Funding
- See funding/grants-2026-10-27.md for amounts, deadlines and source links.
- NL: WBSO 2027 deadline 20 Dec 2026 (needs an eenmanszaak + eHerkenning; the payout probably needs more hours than he has). MIT Zuid feasibility next round expected around April 2027. HighTechXL for co-founder matching.
- PT: nothing fits until there is a PT Lda. Tech Foundry Portugal expected around June 2027. INESC TEC as R&D partner later.
- EU: EIC Accelerator aimed at 2028, not the 3 Feb 2027 cut-off.
- Without funding (22 Dec 2026): an eenmanszaak gives VAT back, costs/losses against salary and KIA (if seen as entrepreneur), free credits (NVIDIA Inception, SOLIDWORKS for Startups, AWS). Starter deductions need 1,225 h. Check employment terms first. See funding/startup-benefits-no-funding-2026-12-22.md.

## Hard rules (from CLAUDE.md)
- Nothing from his employer in this repo: no code, data, documents or internal system names.
- Never send, post or schedule messages. Draft only.
- Source URL for every number about markets, funding or competitors.
- Never invent traction, interview results or quotes.

## Notes in Obsidian (2026-11-29)
- The repo root is an Obsidian vault. Start note: notes/Robotonic.md; pivot map: notes/Pivot map.canvas; guide: docs/obsidian.md.
- When adding a report, decision or guide, add a link to it in the matching hub note in notes/ (Decisions, Software, SO-101 tests, Market research, Customers and outreach, Funding, Learning, Hardware, Artifacts).
