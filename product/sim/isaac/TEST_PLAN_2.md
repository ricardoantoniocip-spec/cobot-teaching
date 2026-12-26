# Isaac Sim test plan 2: 2-hour sprint with real objects (24 Dec 2026)

Ricardo's ask (17:11): put the lessons from the first simulations in (CAD, software, camera),
rerun in Isaac Sim with real objects (mug, plate, bowl, banana, apple), a 2-hour sprint, new test plan.
He agreed (17:13) to: simulators agree first, look again, close objects as their own test,
a grip per object, realistic scenes (full mug, clutter, lighting), fair test with pass marks set now.

## What changes before the sprint
| Area | Change | Owner |
|---|---|---|
| Software | Start-up table scan (8 looks, 2 distances); look again from another angle when lost; learned look poses; grips prefer 0 to -30 deg, then from above, -45 deg last; straight in 45 mm along the hand axis | this thread |
| Software | Grip per object: mug side (or handle-free side), bowl and plate by the rim (from above, one finger under the rim), banana and apple from above | this thread |
| Simulator | Isaac fingers get the same convex-slice collision shapes as MuJoCo (not one hull per finger); balance-spring torque checked against MuJoCo | this thread |
| Simulator | Kimmy's whole loop runs inside Isaac: wrist camera render -> OmDet-Turbo (GPU) -> FastIK -> physics grip | this thread |
| CAD | v7.4 = v7.3 + Gemini 305 mount tilted ~45 deg down; maybe wider wrist (Ricardo decides) | CAD thread |
| Camera | Same scenes with: today's Seeed 100 deg, a 120 deg lens, Gemini 305 colour view (94 x 68 deg) | this thread |

Objects: NVIDIA's scanned YCB models in Isaac (025 mug, 024 bowl, 029 plate, 011 banana, 013 apple)
plus our plain cups. Arm: v7.4 if ready, else v7.3.

## Tests and pass marks (set before the run)
| # | Test | Pass mark |
|---|---|---|
| S1 | Simulators agree (short trial, before the 2 h): 1 kg stretched hold shoulder torque | within 15% of MuJoCo |
| S2 | Same 54 cup picks as test 1, replayed | Isaac within 15 points of MuJoCo, knock-overs 5% or less |
| S3 | Closed-loop cup and mug picks in Isaac (ask, scan, look, grip, lift) | lifted 45% or more (MuJoCo today: 41% with learned look) |
| S4 | Each object, 30+ tries each: found / lifted | found 80%+ each; lifted: mug 50%, apple 50%, banana 40%, bowl 40%; plate reported only |
| S5 | Close objects (under 35 cm), counted apart | lifted 25% or more (today 5-16%) |
| S6 | Camera comparison, same scenes | the Gemini view finds 10+ points more than today's camera to recommend buying it |
| S7 | Light (dim, normal, bright) and clutter (0-3 extra objects) | found drops 15 points or less from normal |
| S8 | Full mug carried 20 cm | tilt 15 deg or less the whole way (spill stand-in; liquid not simulated) |

A fail means "fix before the real arm", not that the arm can't do it.

## Run order and cost (HF Jobs, L40S, $1.80/h, billed per minute)
1. Free, in our cloud: build, MuJoCo checks of the new software.
2. Paid trial, about 10 min (~$0.30): Isaac starts, objects load, the loop runs 5 tries, S1 and S2.
3. Fix anything the trial shows, then the sprint, 120 min (~$3.60): S3-S8, results saved as it goes.
4. Spend cap for this round: $6 (left of the $10 after test 1: about $8.10). Cancel if a job hangs.

Results: bucket ricardocipriano/robotonic-isaac-test results/sprint2/, report + email after.
