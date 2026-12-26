# Grippers on the market: how they hold cups, bowls and bananas

Doc: https://claude.ai/artifact/TzBgvJNjrYahA8d5HzrHCo

26 Dec 2026. Asked by Ricardo (voice): what do others use, and how do they pick cups, bowls and bananas without slipping?

## Short answer

- Nobody serious holds things with bare hard plastic. The common trick is a **soft, grippy, shape-following contact**: cast silicone pads, Fin Ray fingers that wrap around, or soft rubber fingers.
- Assistive arms and cobot grippers use **self-shaping (underactuated) fingers**: one motor closes the finger, the finger curls around the object by itself. JACO does this with 2 or 3 fingers.
- Slip is stopped by **friction + contact area + the right squeeze**, not by squeezing harder. Silicone friction drops as you squeeze more.
- Our sim agrees: about 3 of 4 failed picks are slips or misses, a wider opening did not help, and a stronger grip helped bananas but hurt mugs.
- **For Kimmy (proof of concept first, his rule 26 Dec):** everything below can be printed or cast at home now; moulded parts come later with mass production. Keep the 3 fingers and the hooked thumb, change the contact. (1) Cast silicone pads (about Shore 30A) with a shallow grid texture. (2) Try Fin Ray fingertips for bananas. (3) Set grip force per object from the servo's load reading. Prove it on the bench in January.

## What is on the market

| Gripper | Type | How it holds | Lesson for Kimmy |
|---|---|---|---|
| Kinova JACO (assistive arm) | 2 or 3 fingers, underactuated, one motor per finger | Fingers curl round the object | Closest benchmark; 3 fingers are normal in this market |
| Robotiq 2F-85 (cobots) | 2 fingers, linkage | Finger base wraps round (power grip), tip stays parallel (pinch). Self-locking: keeps the grip if power is cut | One finger, two grip zones. Don't drop the cup when power fails |
| Robotiq 3F | 3 underactuated fingers, modes basic / wide / pinch / scissor, ~10 kg | Fingers adapt to shape | Modes per object type; expensive |
| Festo DHAS | Fin Ray fingers in food-safe TPE-U | Flexible ribs bend round the part | Shape-following without extra motors |
| OnRobot Soft Gripper | Electric, silicone tools, grip 11-118 mm, up to 2.2 kg, food-grade, dishwasher-safe | Silicone wraps the item | Soft grip works without an air pump |
| Soft Robotics mGrip | Air-inflated soft fingers | Fingers wrap round food | Needs compressed air: wrong for a wheelchair |
| UMI gripper (Stanford/Columbia research) | Printed parallel jaw with soft fingers | Cups on saucers 20/20 in lab, 71.7% on unseen places and cups; dish washing 70% | Soft fingers let a cheap gripper do kitchen tasks |
| Hello Robot Stretch (home robot) | 2 bendy fingers with suction-cup tips | Tips stick and grip; bend shows the force | Finger bend = free force sensor |
| Toyota TRI Soft Bubble (research) | Air bubbles with cameras inside | Feels slip and object pose | Built for assistive home robots; open source |
| Yale OpenHand T42 (open source) | 2 underactuated printed fingers, 2 servos, 10 N hold | Fingers adapt | Printed underactuated hands are proven |
| Preferred Networks F1 Hand (Toyota HSR) | 1 fixed + 1 moving finger | 94% vs 89% success, 77% lower peak force | Less force can be better |

Not published: Sielo's Arlo gripper and JACO's pad material. BATEO (ACCREA, sold by EXXOMOVE) has 3 silicone-tipped fingers (from our 23 Dec thread, not re-checked).

## How they stop slipping

1. **Grippy material.** Cast silicone (Dragon Skin 30A) measured static friction 1.17 to 6.1 on acrylic, against 0.3 to 1.4 for a human finger. Friction **falls as you squeeze harder**, so extra force gives less and less. (Leddy, Yale)
2. **Texture.** 37 silicone tip designs, 1,377 real grasps: best was Shore A30 with a shallow grid (0.76 mm deep, 0.95 mm wide grooves). On hard objects: 93.7% success vs 28.7% factory tips, 68.7% tape, 80% gecko. But four copies of the best tip scored 47-65%, so **casting quality matters**. (Guo, Berkeley 2017)
3. **Pad shape.** Flat or large-radius pads hold best; sharp edges give almost no friction. Round pad edges as much as you can and match the object's curve. (Leddy)
4. **Wrap around.** Fin Ray and underactuated fingers raise contact area. In TPU 95A Fin Ray fingers, wall thickness is the main lever: 1.5 mm walls = soft (16 N), 4 mm walls = stiff (94 N). (Fin Ray design study 2025)
5. **Right squeeze, no extra sensor.** On an SO-101 gripper, using only the servo position and motor effort to stop at a set squeeze: cherry tomatoes marked 1 of 10 vs 8 of 10 at a fixed 10 N, all 16 carried. (Strain-bounded grasping, 2026)
6. **Feel and adjust.** Research grippers with touch sensors set force just above the minimum; a banana showed no damage a day later only with that method (single example). Too costly for us now.
7. **Hold if power fails.** Robotiq's self-locking linkage keeps the object. Worth copying for drinks.

## Per object

- **Cups and mugs:** power grip with the finger bases, low on the cup (below the centre of mass), grippy pads. Most grippers do this.
- **Bowls:** hard for everyone; a pinch on the rim works best. Our hooked thumb under the rim does this (sim: bowls 0 -> 32 of 60).
- **Plates:** almost no gripper picks a flat plate off a table. Our sim: 0% everywhere. Needs a thin "fingernail" tip that slides under the rim, or tipping the plate against something first (our reasoning, not checked in a source). Leave for later.
- **Bananas:** low force, big soft contact in the middle. Our sim: stronger grip helps bananas (14 -> 26 of 60 at 1.0 N·m) but the thumb gear limits us to 0.5 N·m. Softer, wider pads give the area without the force.

## What this means for Kimmy

Our sim already showed (improvements-from-sim.md): about half of the cup "slips" were cups knocked over by a 45° downward approach, and flatter grips fixed many. A stronger grip or more friction did not help in sim, but sim finger friction is set high (1.5), so it can't judge real pads. Real printed fingers will slip more: that is what this list is for.

All of these fit a 3D-printed prototype now:

1. **Swap TPU pads for cast silicone** (about Shore 30A), shallow grid texture, rounded edges. Moulds print on the Bambu A1; silicone casts at home in a day.
2. **Bench-test Fin Ray tips in TPU** on the finger pair; keep the rigid hooked thumb for bowls.
3. **Grip by servo load:** close until the load rises (contact), then add a set extra per object (more for a full mug, less for a banana). Position creep while lifting = slip warning, squeeze a little more or set down.
4. **Check the hand holds when power is cut** (drinks).
5. **Skip:** air-powered soft grippers, suction, gecko pads (pump, noise, smooth surfaces only).
6. **Bench test in January:** 6 objects (mug, glass, bowl, plate, banana, apple) x 20 picks x 3 pads (current TPU, silicone grid, Fin Ray). Count slips while lifting and during a 30° tilt.

## Not checked

- No freedom-to-operate check on Fin Ray or pad designs.
- Prices of the market grippers were not looked up (makers mostly don't publish them).

## Sources

- JACO gripper specs: https://wevolver.com/specs/jaco
- Robotiq 2F finger working: https://blog.robotiq.com/bid/55922/How-Do-Fingers-on-the-2-Finger-Adaptive-Robot-Gripper-Work
- Robotiq 3F modes: https://blog.robotiq.com/why-use-a-robot-gripper-with-3-fingers
- Festo DHAS datasheet: https://ftp.festo.com/public/PNEUMATIC/SOFTWARE_SERVICE/Documentation/2023/EN/DHAS_EN.PDF
- OnRobot Soft Gripper: https://onrobot.com/en/products/soft-gripper
- Soft gripper overview (mGrip etc.): https://www.asme.org/Topics-resources/content/seven-big-advances-in-soft-robotic-grippers
- UMI paper: https://arxiv.org/html/2402.10329v3
- Stretch compliant gripper: https://docs.hello-robot.com/stretch4_compliant_gripper
- TRI Soft Bubble: https://www.therobotreport.com/tri-shares-design-soft-bubble-gripper-advance-technology/
- Yale OpenHand T42: https://www.eng.yale.edu/grablab/openhand/model_t42.html
- F1 Hand: https://ar5iv.arxiv.org/html/2205.07066
- Silicone pad friction (Leddy): https://www.eng.yale.edu/grablab/pubs/Leddy_RAL2020.pdf
- Tip texture study (Guo 2017): https://goldberg.berkeley.edu/pubs/gripper-tip-surface-design-icra-2017-camera-ready.pdf
- Fin Ray TPU design study: https://arxiv.org/pdf/2506.00494
- Sensorless strain-bounded grasping (SO-101): https://arxiv.org/pdf/2608.23983
- Material-aware grip force: https://arxiv.org/pdf/2610.11221
- Sielo Arlo (no gripper details): https://www.eweek.com/news/ai-robotic-arm-new-zealand-apac/
