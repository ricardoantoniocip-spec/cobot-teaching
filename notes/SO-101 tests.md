---
tags: [hub, test]
---
# SO-101 tests

Up: [[Robotonic]] · Product: [[Assistive arm]] · Arm: [[Hardware]]

Rule (Ricardo, 2026-11-29): test everything on the current SO-101 **before** redesigning the arm. Every failure becomes a line in the redesign spec.

## Proposed tests (plan not written yet)
- [ ] **Fetch by name**: "get the cup", detector finds it, arm picks and brings it.
- [ ] **Drink**: bring a cup with a straw to a "mouth" marker. Never a real face.
- [ ] **Teach by showing**: a carer shows a task a few times; ACT first, then SmolVLA.
- [ ] **Voice + LLM**: request to task; stop word stops the arm in under 0.3 s.
- [ ] **Safety**: torque cap, slow zone near the "mouth" marker.

## Redesign spec (fill in from failures)
- Shoulder sags about 4 degrees under load (seen at bring-up 2026-11-22).
- Needs back-drivable joints and force sensing (see [[Home rehab (later)]]).

## Where the arm is today
Assembled, calibrated, bring-up passed 2026-11-22 (first move within 5 mm). See [[hardware/so101/first-power-up|First power-up]].

Tools for testing: [[Software]] (teach pendant, live mode, twin).
