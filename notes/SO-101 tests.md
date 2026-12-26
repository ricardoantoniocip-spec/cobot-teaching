---
tags: [hub, test]
---
# SO-101 tests

Up: [[Robotonic]] · Product: [[Assistive arm]] · Arm: [[Hardware]]

Rule (Ricardo, 2026-11-29): test everything on the current SO-101 **before** redesigning the arm. Every failure becomes a line in the redesign spec.

## First week on the real arm
Current plan (24 Dec 2026): [[hardware/first-week-kimmy-arm|First week on the Kimmy arm]]. The SO-101 plan below is optional.

Step-by-step plan with pass/fail and shopping list: [[hardware/so101/first-week-real-tests|First week of real arm tests]] (23 Dec 2026).

## Proposed tests
- [ ] **Fetch by name**: "get the cup", detector finds it, arm picks and brings it.
- [ ] **Drink**: bring a cup with a straw to a "mouth" marker. Never a real face.
- [ ] **Teach by showing**: a carer shows a task a few times; ACT first, then SmolVLA.
- [ ] **Voice + LLM**: request to task; stop word stops the arm in under 0.3 s.
- [ ] **Safety**: torque cap, slow zone near the "mouth" marker.

## Twin results (2026-12-22)
"Get my red cup" demo in the twin: find, pick level, straw 6 cm from a mouth marker, stop word, slow zone, put back. All passed in simulation; real arm test steps in [[product/sim/ASSIST|ASSIST.md]].

## Redesign spec (fill in from failures)
- Level reach starts at about 28 cm: wrist_flex stops at 95 deg, so a cup held upright can't be grasped closer (twin, 2026-12-22).
- Jaws barely fit a 36 mm cup (1.6 rad open, 2 mm clearance); real cups need a bigger hand (twin, 2026-12-22).
- Side grip puts the finger tip nearest the mouth when serving; prefer a hand that holds the cup from behind (twin, 2026-12-22).
- Shoulder sags about 4 degrees under load (seen at bring-up 2026-11-22).
- Needs back-drivable joints and force sensing (see [[Home rehab (later)]]).

## Where the arm is today
Assembled, calibrated, bring-up passed 2026-11-22 (first move within 5 mm). See [[hardware/so101/first-power-up|First power-up]].

Tools for testing: [[Software]] (teach pendant, live mode, twin).
