# Standards gap analysis: Kimmy arm v6

24 Dec 2026. Covers the v6 arm design (STEP in project files arm-full-cad/v6), the wiring diagram (arm-full-cad/wiring-diagram.png), the stop circuit in hardware/design-review/review-pack.md, the safety code (product/teach/retarget/safety.py), the Jetson AI plan (https://claude.ai/artifact/Mn3UtPeXVYHNSvCDeJp8hC) and the repo's documents.

**How this was checked:** I did not buy the standards. I worked from public summaries, scope pages, regulator pages and manufacturer datasheets, and from general knowledge of these standards. Clause numbers and limits should be confirmed against the full text (NEN sells them) or by a test lab before anyone relies on them.

**Status words:**
- **Fixed on paper**: the document or design change exists now. It still has to be proven.
- **Needs a test**: only a measurement on the built arm can close it.
- **Needs an outside party**: a test lab, a notified or recognised body, or a qualified engineer must do or sign it.

Nothing is "compliant" until it has been tested. Today the arm exists only as CAD and simulation.

**Update, CAD v7 (24 Dec, version 1798073218-d159), all untested:** medical supply Mean Well RPS-400-24-C (2 x MOPP, IEC 60601-1; 250 W with convection only, close to the 260 W rail maximum, so keep software power caps or add a fan; does not fit the box yet) behind a filtered medical inlet (gaps 2, 11); box and lid in V-0 flame-retardant PC (gap 3); two force-guided relays in series with mirror-contact read-back and an ISO 13850 e-stop (gap 4); elbow balance spring, cord route not drawn (gap 5); belt guards, finger gaps not yet measured (gap 6); clamp-sense switch (gap 7); sealed lid and membranes, aim IPX2 (gap 9); label recess (gap 17); mute to the ESP32, chat only (gap 14); 18 AWG power pairs and 16 AWG 24 V input (gap 22).

## Which standards apply

NEN standards are the Dutch editions of the same EN, ISO and IEC standards (for example NEN-EN-IEC 60601-1). The only Dutch-only ones that matter are NEN 3140 (safe operation of electrical installations, for care homes' own maintenance) and NEN 1010 (building wiring, not our product). The full list, with editions and stages, is in the safety plan: https://claude.ai/artifact/9Aacy6dJtxfKSL1V9xJYbo

| Standard (NEN edition) | Why it applies | Legally required? |
|---|---|---|
| NEN-EN-ISO 14971 | Risk management | Usual way to meet MDR Annex I |
| NEN-EN-IEC 60601-1 (+ -1-2 EMC, -1-11 home) | Mains-powered medical equipment used at home and in care homes | Usual way; lab test report expected |
| NEN-EN-IEC 80601-2-78 | Medical robots that compensate for loss of movement; scope to confirm with a lab | Usual way, if in scope |
| NEN-EN-IEC 62304 | Software in a medical device | Usual way |
| NEN-EN-IEC 62366-1 | Usability | Usual way |
| NEN-EN-ISO 13485 | Quality system | QMS required by MDR; certificate only for South Africa |
| NEN-EN-ISO 12100, NEN-EN-ISO 13849-1, NEN-EN-IEC 60204-1, NEN-EN-ISO 13850 | Machinery safety rules apply to a moving arm through MDR Article 1(12): risk assessment, safety-function reliability, stop categories, e-stop design | Usual way |
| NEN-EN-IEC 81001-5-1 | Cybersecurity (Wi-Fi, cloud companion) | Usual way |
| NEN-EN-ISO 20417, NEN-EN-ISO 15223-1 | Labels, symbols, instructions | Usual way |
| NEN-EN-ISO 21856, ISO 7176 series | Assistive products; wheelchair mount | Usual way |
| NEN-EN-IEC 62353 | Periodic safety test after repair or yearly in care homes | Needed for the service plan |

## Gaps found in v6

| # | Area (standard) | What the standard expects (public summary) | v6 today | Fix | Status | Owner |
|---|---|---|---|---|---|---|
| 1 | Risk file (ISO 14971) | Plan, hazard list, risk controls, verification, residual risk | Hazard table only, in a doc | [risk-management-file.md](risk-management-file.md) written | Fixed on paper | This thread |
| 2 | Power supply (IEC 60601-1) | Mains supply must give 2 means of patient protection (2 x MOPP) and pass medical leakage limits | Mean Well GST280A24 is an industrial adapter approved to IEC 62368-1, not IEC 60601-1 ([datasheet](https://www.meanwell.com/Upload/PDF/GST280A/GST280A-SPEC.PDF)) | Use a medical-rated supply. Mean Well's GSM medical adapters stop at 160 W ([Mouser](https://www.mouser.co.za/mean-well-gsm-medical-adaptors)), so either a medical open-frame supply inside the box or cap peak power below 160 W | Design change sent; then lab leakage test | CAD |
| 3 | Fire enclosure (IEC 60601-1) | Parts that can overheat or catch fire need a fire enclosure of flame-retardant material (UL 94 V-1 or better) unless power is limited | Control box and base printed in PETG / PETG-CF, normally rated UL 94 HB (burns) | Print the control box in a V-0 filament (for example flame-retardant PC) or use a metal box; keep bucks and relay inside it | Design change sent; lab check | CAD |
| 4 | Stop circuit (ISO 13849-1, IEC 60204-1, ISO 13850) | A safety stop must still work after one fault, and the fault must be found. E-stop button red on yellow, latching, positive-opening contacts | One relay, no read-back. A welded relay contact would go unnoticed. The timed cut after 0.5 s is good (stop category 1) | Two relays in series (or a safety relay) with a feedback contact read by the ESP32; stop-chain self-test at every power-on; e-stop to ISO 13850 | Firmware done in PR 70 (relay self-test at boot and every ARM, read-back drops relays, watchdog test); relay hardware change sent; then bench test; performance level by a safety engineer | CAD, start-up software |
| 5 | Power loss (IEC 60601-1 mechanical, ISO 14971) | Loss of power must not drop the arm or the cup on the user | Shoulder balanced by springs; elbow not balanced; servo back-drive unknown | Elbow balance spring or self-locking stage; power-off sag test with 1 kg before anyone sits near it | Design change sent; bench test | CAD, build book |
| 6 | Pinch and crush (IEC 60601-1, ISO 13854) | Gaps where fingers or a hand can be trapped must be avoided or guarded | Belt runs and joint gaps not yet checked for finger traps; covers listed as a later improvement | Belt covers now; check every gap is either too small for a finger or wide enough not to trap it (sizes in ISO 13854) | Design change sent; check on the built arm | CAD |
| 7 | Stability (IEC 60601-1) | Equipment must not tip over in normal use and on a small slope | Tips 22 to 34 degrees unclamped with 1 kg; relies on a clamp | Clamp or wheelchair bracket required; software refuses to move if the base-mounted sensor says unclamped (or the IFU forbids unclamped use); tip test | Clamp input in firmware (PR 70); switch hardware sent; tip test | CAD, start-up software |
| 8 | Speed and force near the face (80601-2-78, ISO 10218 values as reference) | Limited speed and force where the robot can touch the user | Slow zone in software (15 deg/s), stop 5 to 8 cm short of the mouth, torque caps | Define limits in mm/s at the tool and N at contact; measure with a force gauge | Needs a test | Start-up software, build book |
| 9 | Spills (IEC 60601-1-11) | Home equipment needs basic water protection (IP rating) | Electronics box open; microphone and speaker openings in the base | Drip-proof lid, openings facing down or with a membrane; aim IPX2 | Design change sent; lab IP test | CAD |
| 10 | Hot surfaces (IEC 60601-1) | Limits on surface temperature for parts the user can touch | Servos and bucks heat up; not measured | Measure after a 1 h duty cycle; add vents or covers | Needs a test | Build book |
| 11 | EMC (IEC 60601-1-2) | Home-use emission and immunity limits (including static discharge) | Cheap XL4016 bucks, long servo cable, Jetson Wi-Fi | Mains filter, ferrites, short shielded runs, ground plan; pre-scan at a lab before the real test | Design change sent; needs a lab | CAD, outside lab |
| 12 | Software (IEC 62304) | Development plan, requirements, architecture, list of third-party software (SOUP), safety class, tests, problem log | Good safety code and tests for the SO-101; nothing written down as a plan; v6 ESP32 safety firmware not written yet | [software-plan.md](software-plan.md) written: plan, class B, SOUP list, rules for the ESP32 firmware | Fixed on paper; ESP32 firmware with SR-01 to SR-14 linked to hazards in PR 70, tested on fake hardware only | This thread, start-up software |
| 13 | AI and cloud (IEC 81001-5-1, AI Act Art. 50) | Threat model, secure updates, no remote control of a hazardous function; tell users they talk to an AI | AI plan keeps motion local and layered; cloud companion not yet fenced | Cloud link has no motion commands at all; signed updates; software bill of materials; Kimmy says he is an AI | Change sent | Jetson AI |
| 14 | Mute button vs stop word | Muting must never disable a safety function | v6 has a red mute button in the base | Mute stops chat only; the stop word and the stop buttons always work | Change sent | Jetson AI, CAD |
| 15 | "Call the nurse" | A medical alarm system brings IEC 60601-1-8 and monitoring claims (higher class) | Planned as a voice request | Call it a help request, not an alarm; no guarantee wording | Change sent | Jetson AI |
| 16 | Usability (IEC 62366-1) | Use specification, user-interface risks, formative and summative tests | None | [use-specification.md](use-specification.md) written | Fixed on paper; user tests needed | This thread |
| 17 | Labels and IFU (ISO 20417, ISO 15223-1) | Label with maker, model, serial, UDI, ratings, symbols; instructions for lay users | None | Label area on the base; IFU draft before user trials | Design change sent; IFU later | CAD, this thread |
| 18 | Wheelchair mount (ISO 7176) | Accessory must not make the chair unstable; transport in vehicles | Bracket exists, not tested | Test on 2 common power chairs; IFU: remove or fold for car transport | Needs a test | CAD, build book |
| 19 | Materials touching skin (ISO 10993-1) | Biological evaluation of user-contact parts | TPU pads, PETG-CF surfaces; cups are the user's own | Use materials with supplier biocompatibility data; supply no mouth-contact parts in version 1 | Fixed on paper (decision) | This thread |
| 20 | Quality system (ISO 13485) | Document control, design control, suppliers, complaints | Git history and decision log only | [README.md](README.md) starts the design history file and document list | Fixed on paper (starter only) | This thread |
| 21 | Service testing (IEC 62353) | Electrical safety test after repairs and periodically | No service procedure | Write after the lab test, using the lab's values | Needs an outside party | Later |
| 22 | Cables and wiring (IEC 60601-1, IEC 60204-1) | Strain relief, wire gauge for the current, wear at moving joints | Planning diagram, "not a checked schematic" | Wire-gauge table and strain relief in the build book (PR 67). Found: the 4-core 24 AWG arm cable carries 12 V servo power, so it needs separate 18 AWG power pairs; 24 V input run 16 AWG. Engineer review | Needs an outside party | Build book, outside engineer |

## What only an outside party can do

1. **Electrical safety and EMC tests** to IEC 60601-1, -1-2 and -1-11 at a lab (for example TUV, Kiwa, DEKRA). A cheaper EMC pre-scan first.
2. **Safety-function review** of the stop circuit (ISO 13849-1 performance level) by a functional-safety engineer.
3. **Mechanical review** of printed load paths, creep and the power-loss case by a qualified mechanical engineer (the design review pack is ready to send).
4. **Scope call** on IEC 80601-2-78 with the lab.
5. **Regulatory consultant** to confirm class I and act as the outside regulatory person until the company has one.

## Next physical tests (build book)

Power-off sag with 1 kg, stop time from button to standstill, relay weld fault (stop must still cut power and the self-test must flag it), force at the face marker, surface temperature after 1 h, tip test clamped and on the wheelchair bracket.
