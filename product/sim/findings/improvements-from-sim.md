# What the simulations say we should improve

Running list, started 24 Dec 2026. Source: the 4-hour cup-pick run on arm v7.2 in MuJoCo
(wrist camera + OmDet-Turbo detector + FastIK), the look-learning run, and the Isaac Sim test hour.
All numbers are from simulation, not the real arm. Biggest effect first in each group.

Snapshot at 14:35 UTC: 2,690 tries, 737 lifted (27%).

| Why a try failed | Tries | Share |
|---|---|---|
| Lost the cup on the second (close-up) look | 917 | 34% |
| Didn't see the cup in the first scan | 537 | 20% |
| Fingers missed the cup (position error) | 145 | 5% |
| Cup slipped out of the fingers | 133 | 5% |
| No grip pose in reach (IK) | 122 | 5% |
| Picked the wrong cup | 51 | 2% |
| Cup tipped in the fingers | 48 | 2% |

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

## 2. Camera position and angle

1. **The wrist limit (+/-100 deg) stops the camera pointing straight down** at cups that are
   close or at middle distance. Options: tilt the camera mount down a further ~15-20 deg, or give
   the wrist more range (CAD says +/-120 needs a shorter yoke).
2. **Colour matters to the detector.** Success by cup colour: yellow 38%, red 35%, white 31%,
   green 16%, blue 14%. Blue and green cups blend into the grey arm and dark table in the
   pictures. Test the real camera with blue and green cups early; fine-tune the detector on
   our own pictures if they stay weak.
3. **The camera must never see the arm's own parts.** The first run was void because it saw a
   red marker and blue arm parts and took them for cups. Keep the hand and arm parts in view
   matte grey/black, no red, blue or yellow parts in the camera's view.

## 3. Gripper design

1. **Wide mugs slip.** Slips cluster at 74-84 mm mugs (cup radius 37-42 mm = 117 of 133 slips).
   The v7.2 grip only opens to ~72 mm. v7.3 opens to 75 deg (~120 mm). Retest of 74-86 mm mugs on
   v7.3 runs after the cup run (result below when done).
2. **Softer, grippier pads.** Slips and tips with small cups too. Silicone or TPU pads
   with a ridge pattern would add friction; worth testing on the real arm.
3. **Approach low on the cup.** Tips happen when the fingers grip near the rim. Grip at
   about a third of the cup's height.

## 4. Code and structure

1. **One "look" module with clear steps** (scan, close-up, re-look, ask) and a reason code for
   every failure, so the real arm logs the same failure names as the sim.
2. **Learned look poses live in a file** (look_policy_v72.json) per arm version, not in code.
   Redo the look learning whenever the arm or camera mount changes.
3. **Sim before every hardware change.** The same bench (`python -m robotonic_sim pickbench`)
   runs on each new CAD export, so we see the effect of a design change in a few hours.

## Isaac Sim test hour

(Filled in when part 2 ends.)
