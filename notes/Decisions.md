---
tags: [hub, decision]
---
# Decisions

Up: [[Robotonic]]. One file per decision in `docs/decisions/` (what, why, what would change it).

## Current direction
- 2026-11-29 [[docs/decisions/2026-11-29-assistive-arm-pivot|Pivot: assistive arm first, home rehab later]] (in PR #24, link works once merged). Options looked at: [[Pivot options 2026-11-29]].

## Still valid (tech that carries over to the arm)
- 2026-12-13 [[docs/decisions/2026-12-13-sts3250-wrist-cam-tof|STS3250 on heavy joints, wrist cam + VL53L5CX distance sensor, no depth cam yet]]
- 2026-11-15 [[docs/decisions/2026-11-15-twin-checks-upright-and-look-before-pick|Twin checks the part stands; look before re-pick]]
- 2026-11-15 [[docs/decisions/2026-11-15-live-follow-mode|Live mode: your arm leads, SO-101 follows]]
- 2026-11-14 [[docs/decisions/2026-11-14-object-detector-for-demos|Object found by name is the main signal]]
- 2026-11-14 [[docs/decisions/2026-11-14-whole-hand-grasp-signal|Grasp signal: whole hand open or closed]]
- 2026-11-13 [[docs/decisions/2026-11-13-task-file-then-code|LLM fills a task file, fixed code writes the program]]
- 2026-11-12 [[docs/decisions/2026-11-12-video-arm-tracking|Plain video becomes robot training data]]
- 2026-11-07 [[docs/decisions/2026-11-07-follower-first|Build the SO-101 follower first]]

## Superseded (cobot teaching era)
- 2026-11-13 [[docs/decisions/2026-11-13-grids-and-signals-in-task-file|Kitting and machine tending as task-file skills]]
- 2026-10-31 [[docs/decisions/2026-10-31-llm-writes-robot-programs|LLM generates the cobot program (URScript)]]
- 2026-10-25 [[docs/decisions/2026-10-25-cobot-teaching|Cobot teaching is the single idea]]

See [[Cobot teaching (superseded)]].

New decision? Ask Claude to "log a decision" (skill `log-decision`), then add a line here.
