---
tags: [hub, software]
---
# Software

Up: [[Robotonic]] · Tested on: [[SO-101 tests]]

## For the assistive arm
| Tool | What it does | Guide |
|---|---|---|
| Teach pendant | `python -m so101_sim view`: waypoints, freedrive, o/c gripper, save/load, replay on twin and real arm | [[product/sim/README|Sim README]] (PR #23) |
| Live mode | `python -m so101_sim live`: your arm leads, SO-101 follows, tracking view | [[docs/decisions/2026-11-15-live-follow-mode|Decision]] (fixes in PR #22) |
| Object detector | finds an object by name (LLMDet tiny) | [[research/2026-11-14-vision-models|Vision models]] |
| Video app | `python -m so101_sim from-video VIDEO`: video to SO-101 moves and a LeRobot episode | [[product/sim/README|Sim README]] |
| Digital twin | MuJoCo SO-101, pick-and-place table, episodes to LeRobot, policy scoring | [[product/sim/README|Sim README]] |
| Retarget + bring-up | `python -m retarget bringup --port COM4` | [[product/teach/README|Teach README]] |
| Demo capture | phone page to film a demo | [[product/capture/README|Capture README]] |

## Parked (cobot teaching)
- Task file and URScript generator: [[product/teach/taskprog/README|taskprog]], [[product/teach/taskprog/TASK_FORMAT|Task format]]

## Engineering help
- [[docs/engineering-skills|Engineering skills]]
- Learning the models: [[Learning]]
