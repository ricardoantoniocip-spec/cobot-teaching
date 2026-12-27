# What the simulations say we should improve

Running list, started 24 Dec 2026. Source: the 4-hour cup-pick run on arm v7.2 in MuJoCo
(wrist camera + OmDet-Turbo detector + FastIK), the look-learning run, and the Isaac Sim test hour.
All numbers are from simulation, not the real arm. Biggest effect first in each group.

Final (11:57-15:57 UTC): 3,396 tries, 27.6% lifted. Found in scan 80%, right cup 95%, median
position error 3.7 mm, repeat spread 0.7 mm, IK ok 90%, lifted 69% when right cup + IK ok.
Learned look on the same 300 scenes: 23.7% -> 41.0% lifted (lost on close-up 109 -> 31).
Report deck: https://claude.ai/artifact/AhkqDEPoKcoKcVGuGuBQTW

| Why a try failed | Tries | Share |
|---|---|---|
| Lost the cup on the second (close-up) look | 1,129 | 33% |
| Didn't see the cup in the first scan | 692 | 20% |
| Fingers missed the cup (position error) | 188 | 6% |
| Cup slipped out of the fingers | 172 | 5% |
| No grip pose in reach (IK) | 158 | 5% |
| Cup tipped in the fingers | 62 | 2% |
| Picked the wrong cup | 57 | 2% |

## 1. How Kimmy behaves when looking (biggest effect)

1. **Don't give up after the second look.** 34% of tries end there. Try again from another
   height and angle (up to 3 looks), and fall back to the first-scan position if the close-up fails.
   The look learning already shows better poses: success of the look went from 9% to 48%
   (25-32 cm), 18% to 68% (32-38 cm) and 46% to 78% (38-43 cm). Beyond 43 cm the old look stays best.
2. **Close cups are the hard ones.** Success is 8% under 30 cm and 5% at 30-35 cm, but 46-57%
   beyond 40 cm. Close to the base the camera can't get far enough above and behind the cup.
   Behaviour fix: scan close cups from higher up, or move the hand back before looking.
3. **Scan the table in more than one sweep.** 20% of tries never see the cup at all
   (42% of the close ones). Add a second sweep at another height before saying "I can't find it".
4. **Ask the person when unsure** (coordinator's idea). If the detector score is low, or two
   cups look alike, Kimmy says "Do you mean the blue one on your left?" instead of guessing.
   Wrong-cup picks are only 2%, but asking also covers "not found".
5. **Check the grip before lifting.** Close slowly, check the finger angle (cup present) and
   lift 1 cm first; if the cup moves or tips, put it down and re-grip. Covers most of the 7%
   slips and tips.

6. **Scan the table when a conversation starts** (Ricardo's idea, 24 Dec). On "Hey Kimmy", sweep
   the table once and keep a list of what is where. When asked for a cup he goes straight to its
   last known place for the close-up, and re-scans only if it's gone. Should cut "not found"
   (20%) and make the close-up start in the right spot. Still needs the close-up before gripping,
   because things move.

## 2. Camera position and angle

1. **The wrist limit (+/-100 deg) stops the camera pointing straight down** at cups that are
   close or at middle distance. Options: tilt the camera mount down a further ~15-20 deg, or give
   the wrist more range (CAD says +/-120 needs a shorter yoke).
2. **Colour matters to the detector.** Success by cup colour: yellow 38%, red 35%, white 31%,
   green 16%, blue 14%. Blue and green cups blend into the grey arm and dark table in the
   pictures. Test the real camera with blue and green cups early; fine-tune the detector on
   our own pictures if they stay weak.
3. **Camera upgrade options** (Ricardo's question, 24 Dec), cheapest first: a wider lens
   (120 deg instead of the current 100 deg, both diagonal seller figures: about 113 x 80 deg instead
   of about 87 x 49 deg, so about 2x the table area per look) helps the scan and close cups;
   a second fixed camera on the base or a small mast that sees the whole table, so the scan needs
   no arm movement; a depth (stereo) camera that measures distance directly. Test the wider lens
   in sim first, it costs nothing.
4. **The camera must never see the arm's own parts.** The first run was void because it saw a
   red marker and blue arm parts and took them for cups. Keep the hand and arm parts in view
   matte grey/black, no red, blue or yellow parts in the camera's view.

## 3. Gripper design

1. **Wide mugs slip.** Slips cluster at 74-84 mm mugs (cup radius 37-42 mm = 117 of 133 slips).
   The v7.2 grip only opens to ~72 mm, v7.3 opens to 75 deg (~120 mm). **Retest result: no change.**
   74-86 mm mugs, about 270 tries each: v7.2 slipped 30% (lifted 60%), v7.3 opened to 72.5 deg
   slipped 31% (lifted 57%). By width (v7.2 / v7.3): 72-75 mm 9% / 11%, 76-79 mm 26% / 23%,
   80-83 mm 34% / 38%, 84-87 mm 35% / 33%.
   **Correction (24 Dec 16:50): it isn't squeeze or friction.** Grip levers on v7.3, 100 tries each,
   same scenes: servo cap 0.8 N m slipped 35%, 1.0 N m 35%, friction 0.5 28%, grip 15 mm lower 42%,
   baseline 30%. None helps. About half of the "slips" were cups knocked over (tilt 90 deg, never
   lifted) when the hand came in tilted 45 deg down: grips at 0 to -30 deg lifted 79-92%, at -45 deg
   46% with 32% knocked over (wide mugs). In the 4-hour run, 86 of the 172 "slips" were knock-overs.
   Fix: flatter approach (planner prefers -30 or flatter, more reach/wrist range near the base), or
   finger shape that doesn't hit the mug side at 45 deg. pickbench now labels these separately.
2. **Pads.** The sim finger contact is friction 1.5 (MuJoCo takes the higher surface), so the "cup friction 0.5" run changed nothing and tested nothing. The sim is generous on grip; real printed fingers will slip more. Pads stay a must-test on the bench.
   Still check real pad grip on the bench.
3. **Approach low on the cup.** Tips happen when the fingers grip near the rim. Grip at
   about a third of the cup's height.

## 4. Code and structure

1. **One "look" module with clear steps** (scan, close-up, re-look, ask) and a reason code for
   every failure, so the real arm logs the same failure names as the sim.
2. **Learned look poses live in a file** (look_policy_v72.json) per arm version, not in code.
   Redo the look learning whenever the arm or camera mount changes.
3. **Sim before every hardware change.** The same bench (`python -m robotonic_sim pickbench`)
   runs on each new CAD export, so we see the effect of a design change in a few hours.

## Isaac Sim test hour (NVIDIA Isaac Sim 6.3, L40S GPU, about 61 min, about $1.90)

| Test | Pass mark | Result | Pass? |
|---|---|---|---|
| T1 masses | within 1% | 6.495 kg in both | yes |
| T2 joints follow | lag 5 deg or less | worst 8.1 deg | no |
| T3 1 kg stretched hold | torque within 15% of MuJoCo | elbow and wrist within 3%, shoulder +35% | no (shoulder) |
| T4 cup to mouth | hand within 20 mm | 17.8 mm (MuJoCo 14.2), 35 s in both | yes |
| T5 7 care jobs | same verdict as MuJoCo | 6 of 7 agree, all under motor rating | no (1 job) |
| T6 54 cup picks | success within 15 points | Isaac 4, MuJoCo 35 | no |
| T7 camera pictures | found 90%+, median 5 mm or less | found 22 of 32 (69%), median 0.5 mm; same shots in MuJoCo: 13 of 32 (41%) | no |

What it tells us:
1. **The two simulators agree on the elbow and wrist, not the shoulder.** Isaac needs 35-120%
   more shoulder torque in every job. Most likely the balance spring is modelled differently.
   Even so every joint stays under its rating. Check on the bench: measure shoulder torque
   holding 1 kg stretched (CAD estimate 6.1 N m with springs).
2. **Isaac knocks cups over where MuJoCo lifts them.** In most failed Isaac picks the arm
   was on target (0.2 deg error) but the cup fell over (tilted 90 deg) as the fingers came in.
   Most likely Isaac wraps each finger in one convex shape that fills the gap between thumb and
   finger, so the "fingers" hit the cup. Not proven. Next time: split the finger meshes
   (convex decomposition) before blaming the gripper. Real-arm test decides.
3. **The detector finds cups more often in realistic pictures** (69% vs 41% in MuJoCo's flat
   pictures, same shots). So the MuJoCo cup-pick numbers are probably pessimistic on finding cups.
   Still under the 90% mark: points 1.2-1.3 above stay.

Pictures: project files arm-sim/isaac-test/pictures/ (grid + 32 wrist-camera pictures).

## Round 2 (24 Dec evening): lessons applied, real objects, 2-hour Isaac sprint

Test plan: isaac/TEST_PLAN_2.md (pass marks set before the runs). Data: findings/data/round2/.

**Changes and what each did (MuJoCo, same scenes):**
- Start-up scan of the table: 65 → 82 lifted of 150, found 77% → 99%. Keep.
- Flatter grips first, 45° tilt only as last resort: 28 → 37 of 100, knock-overs 12 → 5. Keep.
- Look again from other angles before giving up: in the totals below. Keep.
- Hand, camera pod and wrist now solid in both sims (was fingers only): 37 → 35 of 100.
  The old MuJoCo numbers were only a little optimistic; slips turn into knock-overs.
- 120° lens with today's learned look: 65 → 50 of 150 (loses the cup up close). Drop.
- Wrist ±120° as a joint limit (v7.4, near mugs): 7 vs 5 of about 37. Not worth a new roll housing.
- **All software fixes together, cups, v7.3: 53% lifted (130 of 244), was 28% this morning.**

**Near mugs (under 35 cm):** about 5 of 35 lifted in v7.3 and v7.4 alike. About 20 of 37 lose the
cup on the close-up look: the camera can't get straight above a cup that close to the base.
Software fix next: look from the side for near cups.

**Simulators agree now (Isaac):**
- S1 shoulder: without the spring Isaac and MuJoCo agree within 6% (10.9 vs 11.6 N m). Isaac's
  "measured" joint torque includes the balance spring's share, which explains round 1's "+35%".
  Read correctly, the motor's part is 5.8 N m in Isaac vs about 6.5 in MuJoCo.
- S2 MuJoCo picks replayed in Isaac: 30 vs 29 of 39 lifted, 34 of 39 same outcome. PASS
  (round 1: 4 vs 35). The fix was giving both sims the same convex hand pieces.
- S3 whole loop in Isaac (Isaac camera, detector on GPU, same program): 40% (71 of 178) vs MuJoCo
  53% on the same scenes. Just under the 45% mark. Isaac loses more cups on the close-up look
  (53 vs about 28): the learned look poses were learned on MuJoCo pictures.

**Real objects (YCB mug, bowl, plate, banana, apple), MuJoCo 350 scenes:** 23% lifted. Apple 49%,
mug 43%, banana 21%, bowl 0%, plate 0%. Main fails: fingers miss or slip (98), no grip pose in
reach (70), slipped while lifting (55), detector picked the wrong red object (46: YCB mug, bowl,
plate and apple are all red). Dim light 22%, side light 20%, clutter 14%. Full mug tilt while
lifting: median 13° (spill limit about 15°).

**Camera, MuJoCo, same 110 scenes, plain look:** Gemini 305 on the v7.4 mount 21% vs today's
camera 18%. Small gain, under the +10 mark. Mugs 41% vs 32%.

**Isaac sprint, the rest (about 111 min on an L40S, round 2 total about $4.40):**
- S4 real objects, whole loop in Isaac, 228 scenes: 34% lifted. Banana 53%, bowl 44% (rim
  pinch), apple 40%, mug 33%, plate 0%. Found 100%. Wrong red object 50, slipped while lifting 36.
  Isaac lifts bowls and bananas that MuJoCo drops: thin and curved contact differs between the
  sims, so the bench decides those.
- S5 near objects (under 35 cm) in Isaac: 35%. Near cups stay about 15% (MuJoCo).
- S7 dim light 27%, side light 32%, clutter 16%: 25% overall, a 9-point drop. PASS.
- S6 camera, plain look: today's camera 37% (20 of 54) vs Gemini 305 on the v7.4 mount 35%
  (21 of 60). With MuJoCo (21% vs 18%): the wider colour view alone changes nothing.
  The Gemini's value would be its depth, which this test didn't use.
- S8 full mug tilt while lifting: median 10° (Isaac), 13° (MuJoCo). PASS.
- Test plan 2: 5 of 8 pass (S1 on the corrected reading, S2, S7, S8, S4 half).

**Next:** keep round-2 software as default; tell red things apart (shape words, ask when unsure);
grip pads + firmer squeeze on the bench; near cups look from the side; re-learn the close-up
look on Isaac or real pictures; Gemini only if we use depth; plates need another tool.

## Round 3 (24 Dec, 20:30-21:30): fixes for the top failures

Same object scenes as round 2 (seeds 1000+). MuJoCo on the cloud CPU, then 32 min of Isaac Sim (~$0.96). Grip stays at 0.5 N m at the servo: the CAD thread says that is the highest safe value (thumb gear crushes at +60%). Data: `findings/data/round3/`.

| Change | Test | Result |
|---|---|---|
| Pick the right object: ask the detector with all object names at once, skip a box another name claims, ask the person when it's too close to call (`kitchen --smart-pick`) | MuJoCo v7.3, 150 scenes vs round 2 | Lifted 25 -> 42 (17% -> 28%). Wrong object 48 -> 11. Asked the person 14 times |
| Slower lift, 5 -> 3 cm/s (`--lift-v 0.03`) | MuJoCo v7.4, 120 scenes | 28 -> 33 lifted |
| v7.5 ribbed pads (thicker, smaller opening) | MuJoCo, 120 scenes, slow lift both | 34 vs 33: no harm. Sim can't judge pad grip: bench test |
| Depth camera (Gemini 305): measure the object's height instead of assuming it (`--depth`) | MuJoCo v7.4, 120 scenes | Position error mug 17 -> 12 mm, banana 12 -> 9 mm, but lifted 28 -> 26: position wasn't the bottleneck |
| Re-learn the close-up look (`lookrl --band`) | 4 of 5 rounds per band | Far band (43-50 cm) better on training tables; near band no better than before. Combined run: near mugs 1/6 both, far 4/18 both. Near mugs stay unsolved |
| All four together (v7.5 pads, Gemini camera) | MuJoCo, same 120 scenes | **28 -> 39 lifted (23% -> 33%)**; without plates 29% -> 41%. Wrong object 17 -> 6 |
| All fixes, Isaac Sim, Gemini camera | Isaac, 58 base vs 75 fixes | 34.5% -> 36.0%. Without bowls 33% -> 45%. Apple 45 -> 73%, slips while lifting 26% -> 12%, wrong object 9 -> 2. **Bowls 42% -> 0%: the shape check is unsure about bowls and asks every time** |

What to do next:
1. DONE (bowl fix, MuJoCo, same 150 scenes): the detector calls a bowl a "cup" more strongly than "bowl". Now, when the measured width fits the asked object (bowl 120-220 mm; measured 160, real 159), a rival name only counts if the width fits it too. Asks about bowls 14 -> 0, bowls reaching the right bowl 2 -> 26 of 30, wrong picks 11 -> 13 (two bowls taken for the plate), apples unchanged. Bowls then slip in MuJoCo (0/30); Isaac lifted 42% of bowls in round 2, so check there next time credit is used. A first version applied the size rule to every box and lost 3 apples (widths from slanted views were 200+ mm), so the rule only applies when the width fits the asked object.
2. Keep the slower lift. Do the pad bench test (mug, apple, banana x 10 lifts, v7.4 vs v7.5 pads).
3. Depth: worth it for safety and for unknown objects, not for pick rate in these scenes. Still decide the Gemini 305 on that basis.
4. Near mugs (<35 cm): a camera look doesn't fix them. Next idea: have the arm ask the person to slide the object out a little, or pick from the side with the wrist turned.
5. Plates: leave for later (needs a different tool).

## Overnight 24-25 Dec: vision or training?

Ricardo asked whether to improve the machine vision or train more. Review of all round 3 data, plus a check of 57 mug picks with round 3 software (Gemini camera, smart pick, learned look): the mug was in view and seen in 168 of 171 close-up pictures, none lost. Most remaining failures happen at the grip. So the night went to grip training on the free cloud CPU (no GPU, the home PC couldn't be connected): `python -m robotonic_sim griptrain` (cross-entropy search over where and how to grip each kind, 0.5 N m grip, practice tables seeds 50,000+). Fair test = full picks with camera and detector on tables it never practised on. Data: `findings/data/overnight/`.

| Object | What training changed | Fair test (full picks, 60 each) |
|---|---|---|
| Mug | Grip at 59% of height (was 55%), 3 mm deeper | **32 -> 39 lifted (53% -> 65%)**. IK fails 8 -> 4. Saved as `robotonic_sim/grip_r3.json` (`kitchen --grip`) |
| Apple | Slightly higher, 18 mm deeper | 52 -> 51: no change, keep the old grip |
| Bowl | Nothing helps | Lifted clear of the table, but a rim pinch lets it hang ~45 deg (it would spill). 0% level before and after. Needs a different grip or hand, not training. (The sim was scoring bowls wrong before: fixed, judged by table contact and tilt.) |
| Banana | No hand angle helps | Today 14, turned -20 deg 13, +20 deg 16, 90 deg 5. Practice picks and full picks disagreed, so only full picks count. Fingers miss the thin, curved banana: a hand question for the bench |

Conclusion: vision is good enough in sim for now. Training gave one real gain (mugs). Bowls and bananas need hand changes, tested on the bench, not more sim training. The run finished after ~2 h of the 8 allowed because the searches settled.

## 25 Dec: camera angle and stronger servos (free simulator)

Same 120 object tables (seeds 1000-1119), full picks with camera and detector, smart pick + size check, slow lift, trained mug grip, v7.5 hand. Data: `findings/data/dec25/`.

| Camera tilt below the fingers | Lifted | Notes |
|---|---|---|
| 30° (higher) | 37 (31%) | Fewer slips, more wrong-object picks |
| **45° (today)** | **36 (30%)** | Same as 30° within noise |
| 55° (most the current pod allows) | 23 (19%) | More misses and IK fails |
| 60° (new pod) | 20 (17%) | Worse again |

Keep 45° (30° is equal, so there's no reason to change). Tilting further down hurts.

Grip servo torque cap (60 practice tables each, only possible with stronger fingers): 0.5 / 0.65 / 0.8 / 1.0 N m gives mug 39/35/31/26, banana 14/17/21/26, apple 51/50/51/50, bowl 0 at every value. Overall flat, so it isn't worth redesigning the fingers for torque. Bananas and bowls look like hand-shape problems.

v7.6 (stronger STS3250 servos at the base turn and wrist roll): the joint caps are unchanged, so the sim behaves the same. The gain is real-world margin (rated torque above the caps), not pick rate. Grips were not retrained, because neither the hardware nor the camera angle changed in the sim.

Fingertip trials from the CAD thread (25 Dec), 0.5 N m, the same 60 practice tables per object, v7.6 / curl / hook / long: mug 39/23/40/37, apple 51/52/53/52, banana 14/14/1/10, bowl 0/0/1/0. After retuning the grips for each shape: bowl still 0 on hook and on today's tips; banana on curl 23% -> 35% on practice tables, but in full picks only 18 vs 14 of 60 (within noise), and curl costs mugs (39 -> 23). No winner. Bowls fail because a one-point rim pinch lets them swing; that needs two contacts, not a tip shape. Also fixed: flat collision slices from new meshes (cad._solid).

**Two-contact bowl grip (25 Dec, trial thumb from the CAD thread `sim-trial-fingertips/bowl-thumb`): first real fix for bowls.** The thumb has a 9 mm hook. The pose is the hand rolled 90° with the thumb under the near rim and the fingers on the inside wall, approached at -30 to -75° pitch because the near rim is close to the base (`kitchen.GRIP["bowl"]` with `side=1`; settings in `robotonic_sim/grip_bowlthumb_trial.json`: z_off 0, inset 28 mm). Bowls lifted level, 60 new practice tables: 0 -> 35 (same pose with today's thumb: 16, so the hook matters). Full picks with camera and detector: **32 of 60 (53%)**, was 0. Mugs 39 and apples 52 of 60 with the new thumb (unchanged); bananas 9 vs 14 (slightly worse, maybe noise). Remaining bowl failures: still tilting past 25° (25 of 60). The hook's strength is not yet checked.

v7.8 (hooked thumb is now the main design, strength 2.08): bananas in full picks 8 of 60 (v7.6: 14). Retraining the banana grip for the new thumb gained little (practice tables 11 -> 13 of 60), and turning the hand 180° didn't help (9 vs 11). Net trade against v7.6 in full picks: bowls +32, bananas -6 of 60. Worth it. Bananas stay a bench question (pads, fingertip shape).

## 26 Dec: does the depth camera help Kimmy pick things up? (free simulator, ~2.3 h)

Ricardo's ask: use the Gemini 305's depth for finding objects and distances, rerun the sims, review every hour. v7.8 hand, 45° camera, smart pick, slow lift, trained grips. Same scenes with and without depth each time. Data: `findings/data/dec26_depth/`.

New in `kitchen.py` (all off by default): `--depth3d` (3D points from the depth picture give the object's middle on the far look, its height close up, and the banana's direction), `--depth-size` (grip at the measured height), `--size-var 0.2` (objects up to 20% bigger or smaller, like real mugs and bowls).

| Hour | Test | Lifted without depth | With depth |
|---|---|---|---|
| 1 | Middle, size and banana direction from depth, 120 scenes | 46 | 46 |
| 2 | Fix: ignore points nearer than 9 cm (the arm's own fingers); depth only on the far look | 46 | 47 |
| 3 | Objects ±20% in size; grip at depth height + width / height only | 45 | 40 / 42 |
| 4 | 240 new scenes, ±20% sizes, depth on the far look | 81 (34%) | 87 (36%), won 13 lost 7, p≈0.26 |
| Extra | Crowded tables (5-6 objects), 120 scenes | 38 | 34 (wrong object 9 -> 15) |

What we learned:
- Depth finds objects 20-40% more accurately on the first look from far away (mugs, bowls, apples). Close up the picture is already within ~8-10 mm, and that's enough.
- It measures height within ~3 mm. Widths are unreliable (only part of a bowl's rim shows) and made grips worse.
- On crowded tables a neighbour in front gets mixed into the depth points, so it picks the wrong object more often. Needs the object's outline (segmentation), not just its box.
- The Gemini 305 sees from 4 cm ([Orbbec](https://store.orbbec.com/products/gemini-305)), so its depth picture includes Kimmy's own fingers. The software must mask them (done: nearer than 9 cm is ignored).
- Verdict: **don't switch depth on for picking yet**. About 3 of 4 failures are slips and missed grips, so the next gains are in the grip (pads, finger force, grip training with real objects), not the camera.

Hardware: no CAD change from this test. Keep the Gemini 305 for later depth uses (obstacles, the mouth/face distance, crowded tables with segmentation).

### 26 Dec, last 1 h: the grip (free simulator)

Where the 240-scene failures are: plates slip (92; no plate grip was ever designed), bananas missed (74), bowls tip in the fingers (36), mugs slip while lifting (19).

| Change | Result |
|---|---|
| Mug lift at half speed (60 mixed-size mugs) | 29 vs 31: no help |
| Retrain mug and bowl grips for v7.8 on mixed sizes (`griptrain --grip --size-var`) | Mug practice tables 57% -> 65% (grip ~9 mm deeper, `grip_v78b.json`); bowl 45% -> 45% |
| 9 extra mug grip poses (`kitchen --more-poses`) | Mugs with no reachable grip 11 -> 3 of 60 |
| Both, same 60 mugs | 31 -> 36 |
| Both, the same 240 mixed scenes as hour 4 | **81 -> 82**: the mug gain doesn't hold up on new scenes |

Verdict: software tuning of the grip has reached its limit in the sim. Rescued poses mostly still slip. The next gains need the real hand on the bench: pad material and friction on real mugs, a plate method (slide to the table edge, or a flat finger under the rim), and banana fingertips. Both options stay in the code, off by default.

## 27 Dec: learned camera look for the v7.9 camera (free simulator)

Retrained the second look (`lookrl --band ... --cad cad/sim-export-v7.9`, ~23 min per band, 4 in parallel) and saved it as `robotonic_sim/look_policy_v79.json`. Finding the cup on practice tables, learned vs the plain look: 25-32 cm 50% vs 5%, 32-38 cm 53% vs 12%, 38-43 cm 82% vs 37%, 43-50 cm no better (keeps the plain look).

Same 120 kitchen tables, v7.9, v7.8 grips:

| Second look | Lifted | Wrong object |
|---|---|---|
| None (plain look) | 41 | 10 |
| Learned for the old camera (`look_policy_r3.json`) | 45 | 6 |
| Learned for the new camera (`look_policy_v79.json`) | 44 | 6 |

A learned look takes the wrong-object picks back to where they were with the Gemini camera (6 vs 5), and the new camera matches the Gemini's 46 lifts within noise. Retraining for the new camera gave no gain over the old policy, so `look_policy_r3.json` stays the standard `--look`. Note: the 26 Dec v7.9 check (41) ran without `--look`.
