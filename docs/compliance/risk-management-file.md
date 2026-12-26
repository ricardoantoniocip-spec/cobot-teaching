# Risk management file: Kimmy arm (ISO 14971 structure)

Version 0.1, 24 Dec 2026. Design state: arm v6 (CAD and simulation only, nothing built). Owner: Ricardo Cipriano.
Written from public summaries of ISO 14971:2019 and ISO/TR 24971:2020, not from the purchased text. A regulatory consultant should review it before user trials.

## 1. Plan

- **Device:** a table- or wheelchair-mounted robot arm that fetches everyday objects (a cup with a straw to a point in front of the mouth, a phone, a remote) for people with very weak arms. Voice control through Kimmy, camera to find objects, carers teach tasks by showing.
- **Intended use and users:** see [use-specification.md](use-specification.md).
- **Not intended:** feeding into the mouth, therapy or exercise, monitoring health, use by children, use without a carer having set it up.
- **Life cycle covered:** design, build, set-up, daily use, cleaning, transport on a wheelchair, repair, disposal.
- **Review:** at every design version, after every bench test, after user trials, and after any complaint or incident.
- **Who:** Ricardo (owner). Outside review by a consultant and the test lab before user trials.

## 2. Risk acceptability

Severity (S): 1 negligible (no injury), 2 minor (bruise, fright), 3 serious (burn, cut needing care, choking episode), 4 critical (eye injury, fracture, aspiration), 5 catastrophic (death).
Probability (P): 1 improbable, 2 remote, 3 occasional, 4 probable, 5 frequent.

| | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| S5 | ALARP | No | No | No | No |
| S4 | ALARP | ALARP | No | No | No |
| S3 | OK | ALARP | ALARP | No | No |
| S2 | OK | OK | ALARP | ALARP | No |
| S1 | OK | OK | OK | OK | ALARP |

OK = acceptable. ALARP = reduce as far as possible, then accept only with a written benefit-risk statement. No = not acceptable: redesign.
Control order: safe by design first, then protective measures (stops, limits, guards), then information (labels, instructions, training).

## 3. Hazards, controls and verification

S/P before = without controls. S/P after = with the listed controls, still an estimate until verified.

| ID | Hazard and situation | Harm | S/P before | Controls (type) | Verification | S/P after |
|---|---|---|---|---|---|---|
| H1 | Arm or cup hits face or eye (wrong mouth position, overshoot) | Eye injury, bruising | 4/3 | Arm stops 5-8 cm short of the mouth, user closes the gap (design); slow zone near face, force and torque caps (protective); keep-out zone around eyes (protective) | Force at face marker; slow-zone speed log; keep-out tests in twin and on bench | 4/1 |
| H2 | Hand or fingers trapped in joints, belts or gripper; user cannot pull away | Crush, cut | 3/3 | Belt covers, safe gap sizes (design); gripper force cap (protective); contact stop on servo load (protective) | Gap check on built arm; grip force measured | 3/1 |
| H3 | Hot drink spilled | Burn | 3/3 | Lidded cup with straw recommended; cup kept level; max drink temperature in IFU (information) | Cup-level test in twin and bench | 3/2 (ALARP) |
| H4 | Drinking too fast or when not ready | Choking, aspiration | 4/2 | User controls every sip; arm never tips the cup into the mouth (design) | Task design review | 4/1 |
| H5 | User cannot stop the arm (weak voice, no hand function) | Any of H1-H4 | 4/3 | Two independent stops: stop word and hardware stop chain; hands-free switch input (head, chin, sip-and-puff); carer button (protective) | Stop-time test; stop word under noise; switch input test | 4/1 |
| H6 | Stop circuit fails (welded relay, ESP32 hangs) | Any of H1-H4 | 4/2 | 0.5 s hardware off-delay timer independent of the ESP32; two relays in series with read-back; power-on self-test (protective) | Fault injection on bench; safety-engineer review | 4/1 |
| H7 | Power loss mid-move | Arm or cup drops onto user | 3/3 | Shoulder springs; elbow balance or self-locking stage (design) | Power-off sag test with 1 kg | 3/1 |
| H8 | Wrong object or wrong target from vision | Fright, spill, sharp object handed over | 3/3 | Confirm before first pick; blocked-object list (knife, scissors, glass bottle); target must lie in the work area (protective) | Vision tests on real objects | 3/1 |
| H9 | AI misreads speech or invents a command | Unwanted motion | 3/3 | Fixed command list; confirm before moving; LLM never sends joint angles; cloud has no motion path (design) | Software tests; threat model | 3/1 |
| H10 | Mute button pressed, then stop word ignored | Can't stop by voice | 4/2 | Since CAD v7.7 mute is a hard mute (2-pole switch cuts mic power, second pole to ESP32): arm may only move while muted if a physical stop input is connected and healthy, else it holds (design, PR-06; replaces the v7 rule "mute never cuts the stop word") | Software test; switch test | 4/1 |
| H11 | Arm or wheelchair tips | Fall, bruising | 3/2 | Clamp or bracket required; reach and payload limits; unclamped use forbidden (design, information) | Tip test on table and two wheelchairs | 3/1 |
| H12 | Electric shock or leakage current via mains supply | Shock | 4/2 | Medical-rated supply with 2 x MOPP (design) | Lab leakage test | 4/1 |
| H13 | Fire in control box (buck converter, relay, battery) | Burns, smoke | 4/2 | Fuses per rail; V-0 or metal enclosure; no own battery in version 1 (design) | Lab check; temperature test | 4/1 |
| H14 | Spill into electronics | Shock, malfunction | 3/3 | Drip-proof box, openings facing down (design) | IP test | 3/1 |
| H15 | Hot servo or buck surfaces | Burn | 2/3 | Covers, vents; surface limits (design) | Surface temperature after 1 h | 2/1 |
| H16 | Electromagnetic interference makes the arm move or ignore a stop | Unwanted motion | 4/2 | Filtering, shielding, ground plan (design); stop chain is hard-wired (protective) | EMC pre-scan and lab test | 4/1 |
| H17 | Carer teaches an unsafe path | H1, H2 | 4/3 | Taught paths checked against keep-out zones before saving; teach at low speed (protective); carer training (information) | Software tests; usability test with carers | 4/1 |
| H18 | Person with dementia or confusion in a care home | Misuse, fright, grabbing the arm | 3/3 | Contact stop; slow speeds; staff decide who may use it (information) | Care-home usability study | 3/2 (ALARP) |
| H19 | Camera and cloud data leak | Privacy harm | 2/3 | Vision on the device, no images saved by default; cloud companion opt-in, chat only; cloud AI gets text descriptions, never pictures (design, PR-01 to PR-03) | Threat model; data-flow review | 2/1 |
| H20 | Unhygienic surfaces shared between residents | Infection | 2/3 | Wipe-clean surfaces, cleaning instructions, materials resistant to alcohol wipes (design, information) | Cleaning test | 2/1 |
| H21 | Hard mic mute removes the voice stop | Can't stop by voice | 4/2 | Arm holds unless a physical stop switch is connected and tested (PR-06) | Software test | 4/1 |
| H22 | Kimmy pushes a lonely or confused user (sales, dependency) | Psychological harm, money | 3/2 | No upsell by voice, AI disclosure, points to people (PR-10, PR-11) | Script review; usability test | 3/1 |
| H23 | Visitors, staff or other residents filmed without knowing | Privacy harm, complaints | 2/3 | Camera light wired to power, cover, reach-zone masking, nothing saved, notices (PR-04, PR-05, PR-09, PR-20) | Data-flow review; light test | 2/1 |

## 4. Overall residual risk

Not yet evaluated. It can be judged only after the bench tests, the lab tests and a first usability study. Expected benefit: drinking and fetching without waiting for a carer, independence and dignity (literature on JACO and iARM users, see research/2026-12-23-rival-arm-users.md).

## 5. Production and post-market

Log every stop, cap trip and fault on the device. Record complaints and incidents, feed them back into this file, and report serious incidents to the authorities as the MDR requires.

## 6. Change log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-24 | First version from the v6 design and the gap analysis |
