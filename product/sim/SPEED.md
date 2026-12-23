# How fast is the assistive arm, and where does the time go? (23 Dec 2026)

Ricardo's worry: "I do not want it to take long." So first we measured all of it in the SO-101 twin
(`python -m so101_sim assist --demo`), then made the slow parts faster. The stop word and the slow zone near
the face are safety features and were not touched.

## 1. Measured: the IK was never the slow part

| Step | Before | After | Notes |
|---|---|---|---|
| One IK solve (level hand, roll 90 deg) | ~650-750 us | **~7 us** | closed form in one pass, 2 um worst error (`python -m retarget.fastik bench`) |
| All IK in one fetch-and-return | 130 ms | 5 ms | 197 solves |
| Plan one move (3 key poses + curve) | n/a | 3.3 ms | done once per move, not per tick |
| Per 20 ms tick: look up the next pose | n/a | 2 us | |
| **The motion itself, "get my red cup" -> drink at the mouth** | **16.8 s** | **13.6 s** | twin, cup 30 cm away |
| Put back and go home | 16.3 s | 13.4 s | |

Measured on a 4-core cloud CPU (x86). The Jetson Orin Nano Super has 6 Arm Cortex-A78AE cores at 1.7 GHz
([NVIDIA](https://www.nvidia.com/en-gb/autonomous-machines/embedded-systems/jetson-orin/nano-super-developer-kit.md)).
Guess, not measured: Python runs 2-4x slower there, so ~15-30 us per IK solve and ~10 ms per planned move.
That is still far under one 20 ms tick, on the CPU, with no GPU and no C++.

## 2. Where the time went (twin, SO-101, first version at 12.2 s)

| Phase | Before | After | What changed |
|---|---|---|---|
| To above the cup (jaws open on the way) | 3.7 s | 1.8 s | 20 cm/s, jaws open during the move |
| Down, close the jaws (0.8 s) | 1.7 s | 1.5 s | |
| Lift 7 cm | 0.9 s | 0.7 s | |
| Carry, away from the face | 4.3 s | 2.5 s | 20 cm/s, sweeps round the via point without stopping |
| **Inside the slow zone (2.5 cm/s within 14 cm of the mouth)** | **5.8 s** | **5.8 s** | **safety, unchanged** |

Settings changed in `so101_sim/assist.py`: free speed 10 -> 20 cm/s (the Kinova JACO assistive arm's maximum is
also 20 cm/s, [Kinova spec sheet](https://brussels.autonomia.org/pdf/docs/605/KINO-2018-TechSpecs-07-Jaco6DS-EN-Web.pdf)),
acceleration 0.3 -> 0.5 m/s², one planned curve through the via point instead of stop-and-go.
Twin checks still pass: fastest in the slow zone 2.6 cm/s, closest to the mouth 5.1 cm, cup leans at most 4.9 deg,
stop word: still after 60 ms from 17 cm/s.

Correction (23 Dec, later): carrying a cup at 20 cm/s let it slide ~2 mm further in the jaws per trip, so after two
trips (Kimmy demo) it was put back 16.7 mm off its spot (limit 15 mm). With a cup in the hand the arm now moves at
12 cm/s and 0.3 m/s² (empty: still 20 cm/s and 0.5 m/s²), and goes down onto the cup and sets it down at 10 cm/s
at most. That gives 13.6 s to the drink and 14.0 mm after two trips (main was 13.4 mm).

Tried and dropped: closing the jaws in 0.5 s instead of 0.8 s (the cup sits ~1 mm closer to the mouth and trips
the 5 cm keep-out stop), and a straight last approach to the mouth (the SO-101 can't reach it with a level hand).

## 3. How the IK works (for the kinematics minor)

Both the SO-101 and the redesigned arm are a turning base plus a planar 3-link arm plus a wrist roll. With the
pitch and roll of the hand given (level fingers, jaws sideways), that has a closed-form answer:

1. Pan = atan2 of the target seen from above, corrected for the arm's small sideways offset.
2. Wrist point = tool point minus the last link. Pitch and roll are fixed, so that link is a fixed vector.
   New: its offset from the roll axis is taken at the asked roll (the old code took it at roll 0 and polished
   with 6-20 Jacobian steps, which was 99 % of the time).
3. Shoulder and elbow = law of cosines on the triangle shoulder-elbow-wrist (elbow up or down).
4. Wrist flex = asked pitch minus shoulder minus elbow. Roll = asked.

It picks the answer inside the joint limits closest to the current pose, so it never flips elbow-up/down mid-move.
Out of reach is reported, not guessed. Code: `product/teach/retarget/fastik.py`; tests `tests/test_fastik.py`.

New arm dimensions: everything is read from a URDF. `robotonic_v4_urdf()` is the redesigned arm with the CAD
numbers (23 Dec: yaw at z 110 mm, shoulder at 215, upper arm 200, forearm 170, wrist pitch to grip point 208, v4 limits):
exact to the micrometre, ~12 us per solve. For other dimensions use `planar_arm_urdf(...)` or export a URDF.

Redesigned arm speed: in the CAD model the shoulder (STS3250 through 1:14) is capped at 15 deg/s, which is only
~15 cm/s at the tip at full reach. 20 cm/s needs ~20 deg/s at the shoulder: check on the bench. The caps per joint
are in `fastik.ROBOTONIC_V4_MAX_SPEED_DEG_S` and the move code accepts one cap per joint.

## 4. What else decides how long it feels (owned by other threads, numbers from them)

| Step | Now | Recommendation |
|---|---|---|
| Stop word (Vosk, offline) | ~0.1-0.3 s, not measured | keep; at 20 cm/s the hand travels up to 6 cm before the stop starts, but only further than ~21 cm from the mouth (near the face: under 1 cm) |
| Understand the request | rules: instant; local LLM ~4 s on a 4-core CPU (Kimmy thread) | clear commands ("get my cup") by rules, LLM only for chat or unclear words |
| Find the cup | OmDet-Turbo ~0.6 s on CPU (vision thread) | start moving towards the table while the camera looks |
| Say "Okay, getting your cup" | runs at the same time as the move | keep |

## 5. What would make it faster still (safety decisions for Ricardo, not changed)

- **The slow zone is now half the time.** Biggest lever: let the arm move away from the face at normal speed
  (the zone would only limit approach speed). Saves ~5 s on every put-back. Needs his decision and the risk file.
- The redesigned arm (longer reach) can come straight in to the mouth, so less distance inside the zone,
  perhaps ~2 s saved. Check when the CAD numbers are final.
- On the real arm, measure in January: servo bus time per tick, stop distance at 20 cm/s, a full cup of water
  at 0.5 m/s² (the twin's cup is solid, so sloshing is not simulated).

Update 23 Dec (redesigned arm in its own MuJoCo stand-in, PR 55): with the CAD's 15 deg/s shoulder, cup to mouth
takes 27.5 s; 30 deg/s gives 16.5 s, 45 deg/s 14.9 s (then hand 20 cm/s and pan 45 deg/s limit). No joint hits its
torque limit with 1 kg. **On the new arm the shoulder drive's speed is the real speed lever, not the IK.**
