---
tags: [hub, product]
status: current
---
# Assistive arm

Up: [[Robotonic]]

## What
A table-top arm under EUR 1,500-2,500 with a camera and a language model inside. The user says "get me the cup", it finds the cup and does it. A carer teaches new tasks by showing. Likely MDR class I (self-certified, to confirm). Ricardo redesigns the arm hardware later; the SO-101 is the prototype.

## Problem statement
People who can't use their arms need someone else for dozens of small tasks a day, like a sip of water. Arms that could help cost USD 20,000-35,000, take months to approve and are slow to steer with a joystick. Only a few hundred are in use out of about 150,000 Americans who could benefit ([Petrich et al.](https://arxiv.org/pdf/2101.02750)).

## How the assistant works
1. **Hear**: wake word, request in plain words. Stop word always works, without the LLM.
2. **Understand**: LLM picks one task from a fixed list (fetch, drink, eat, press) plus the object name. Unclear means a question back, never a guess.
3. **See**: camera finds the object by name (our open detector) and the mouth or hand.
4. **Act**: a learned skill (ACT, then SmolVLA) does the move inside hard speed, force and distance limits.

The LLM never steers the motors. Same pattern as the cobot task file, see [[Software]].

## Users
ALS, high spinal cord injury (C4-C6), SMA and muscular dystrophy, MS/stroke in care homes. Top tasks: drink, eat, reach phone, open doors, pick up dropped things.

## First task
Drinking at a table: frequent, safe to test with water and a straw, no wheelchair mount. Tested on the SO-101 against a "mouth" marker, never a real face. See [[SO-101 tests]].

## Must prove
1. Users and therapists want it at this price.
2. A learned arm does the top task reliably and safely near the face.
3. An insurer or a family pays.

## Links
- Market and rivals: [[Market research]]
- Later mode: [[Home rehab (later)]]
- Decision: [[docs/decisions/2026-11-29-assistive-arm-pivot|Pivot decision 2026-11-29]] (in PR #24)
- Page: [Assistive arm market research](https://claude.ai/artifact/GBK1atUGwehQX2MYC9AXoc)
