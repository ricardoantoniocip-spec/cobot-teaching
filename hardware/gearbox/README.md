# Robotonic arm: joints and gearbox (v0.1, 2026-12-12, servo version 2026-12-13)

Design note for the assistive arm redesign. Status: first design, not printed or tested yet.

**2026-12-13: Ricardo wants to keep his STS3215 servos.** The same RA-1 gearbox now takes the servo horn as input (`input="servo"`, default). See section 4a. The brushless plan (4b) stays as the later upgrade.

## 1. Requirements (Ricardo, 2026-12-12)
- Reach 0.50 m, payload 1.0 kg (a full 0.5 l bottle, a plate).
- Wrist camera and AI on board (vision picks, carer teaching by moving the arm).
- Back-drivable: a carer can push the arm by hand to teach it, and it gives way when it touches a person. (Dropped for the servo version, see 4a; comes back with brushless.)
- Quiet enough for a living room, safe near the face, low cost (product price EUR 1,500-2,500).

## 2. Torque per joint
From `joint_torque.py` (arm stretched out horizontally, 1 kg in the hand, hand + camera 0.3 kg, 1.5x margin).

| Joint | Load (Nm) | Design peak (Nm) |
|---|---|---|
| Base yaw | 2.0 | 2.9 |
| Shoulder | 8.0 | 12.0 |
| Elbow | 4.8 | 7.3 |
| Wrist pitch | 1.8 | 2.7 |

For comparison: one STS3215 gives 1.9 Nm at stall (19.5 kg·cm), and less on 5 V. That is why the SO-101 shoulder sags.

Springs at the shoulder can cancel about 2.1 Nm (the arm's own weight). The payload must still come from the motor.

## 3. Which gearbox type

| Type | Back-drivable | Backlash (printed) | Printable | Verdict |
|---|---|---|---|---|
| Harmonic (strain wave) | Poor | Near zero | Hard (flexspline) | No. Costly, stiff to push by hand. |
| Cycloidal 1:10-15 | Fair | Low (0.1-0.3°) | Yes, needs tight tolerances | Plan B if backlash fails. |
| **Planetary, 1 stage, 1:5-8** | **Good** | 0.3-0.8° | **Easy** | **Pick for v0.1.** |
| Planetary, 2 stage / compound | Poor | Higher | Yes | No. Too much friction. |
| Capstan (cable) | Very good | Zero | Yes, big drum | Worth a test later for the shoulder. |
| Timing belt 1:2 | Very good | Low | Pulleys printable | Use as the second stage at shoulder and elbow. |

Why planetary first: one simple module, easy to print on the A1, very back-drivable at 1:7, and proven in open printed actuators. Caden Kraft's printed planetary reached 14 Nm peak holding torque for about $40 of parts ([hackster](https://www.hackster.io/news/caden-kraft-s-3d-printable-quasi-direct-drive-actuators-cost-as-little-as-40-each-b1f5fa7376d7)). A study of printed actuators found only 26 mrad (1.5°) more backlash and 2% less efficiency after 420k cycles, under $200 per actuator ([arXiv 2202.12395](https://arxiv.org/abs/2202.12395v1)).

## 4a. Plan per joint with the STS3215 servos (current)
STS3215 at 7.4 V: stall 19.5 kg·cm (1.9 Nm), rated 5 kg·cm (0.49 Nm), 52 rpm, 1:345 inside, 12-bit encoder ([Waveshare](https://docs.waveshare.com/ST3215_Servo)). "Hold" below = about half of stall: fine for minutes, the servo gets warm.

| Joint | Drive | Stall / hold / rated (Nm) | Speed | Need (load / peak) |
|---|---|---|---|---|
| Base yaw | RA-1 1:7 | 11.4 / 5.7 / 2.9 | 45°/s | 2.0 / 2.9 |
| Shoulder | RA-1 1:7 + 1:2 belt = 1:14, plus springs | 21.6 / 10.7 / 5.5 | 22°/s | 8.0 / 12.0 |
| Elbow | RA-1 1:7 in the shoulder turret, belt 1:1 to the elbow | 11.4 / 5.7 / 2.9 | 45°/s | 4.8 / 7.3 |
| Wrist pitch | printed 1:3 belt | 5.4 / 2.7 / 1.4 | 104°/s | 1.8 / 2.7 |
| Wrist roll | direct | 1.9 | 312°/s | low |
| Hand | direct, tendon spool | 1.9 | - | - |

That is 6 servos, the same count as the SO-101.

**Check (2026-12-22):** holding 1 kg stretched out is a static load the servo must carry for many seconds (a cup at the mouth), so it has to stay under the *rated* torque, not just the stall torque. With STS3215 the elbow (4.8 Nm static vs 2.9 rated), wrist (1.8 vs 1.4) and shoulder (8.0, or 5.9 with springs, vs 5.5) all run above rated. The STS3250 plan from 13 Dec (`hardware/servo-upgrade.md`: shoulder, elbow, wrist pitch) passes: 17.7 / 9.3 / 4.5 Nm rated. `joint_torque.py` now checks both and prints HOT when the static load is above rated. With the STS3250 the shoulder stalls at about 55 Nm, far more than needed: set the servo torque limit in software before it goes near a person.

What changes compared with brushless:
- **Not back-drivable.** The servo has 1:345 inside, so nobody can push the arm by hand. Teach with the teach pendant mode, the leader arm or vision instead. Use the servo's load reading and torque limit to stop on contact.
- **Run them at 7.4 V** (6-8.4 V supply, about 10 A for all six). On 5 V they lose a lot of torque, which adds to the shoulder sag you see now.
- **Position after the gearbox.** The servo encoder only covers one servo turn, but at 1:7 the servo turns 3.5 times for 180° of joint. Add a cheap AS5600 magnetic encoder (about €2) on each geared joint, read by the ESP32. Put its magnet on the free side of the joint (the clevis pivot opposite the gearbox).
- Shoulder and elbow get warm if the arm holds 1 kg stretched out for long. Springs at the shoulder and elbow are needed, and the software should carry heavy things close to the body.
- Upgrade path: the 12 V STS3215 (30 kg·cm stall, 10 kg·cm rated, same size) doubles the rated torque. Brushless motors (4b) give back-drivability for the rehab mode later. The gearbox stays the same, only the input part changes.

## 4b. Plan per joint with brushless motors (later upgrade)

| Joint | Motor | Drive | Output peak / continuous | Notes |
|---|---|---|---|---|
| Base yaw | 8108 BLDC, 100 KV | RA-1 1:7 | 7.1 / 3.0 Nm | Lots of margin, same module |
| Shoulder | 8108 BLDC | RA-1 1:7 + 1:2 belt = 1:14 | 13.6 / 5.7 Nm | Plus 2 springs |
| Elbow | 8108 BLDC, **in the shoulder turret** | RA-1 1:7 + 1:2 belt to the elbow | 13.6 / 5.7 Nm | Motor mass off the arm |
| Wrist pitch | 5010 BLDC, 360 KV | RA-1S (same design, smaller) 1:7 | 2.7 / 1.2 Nm | Tight, check in test |
| Wrist roll | STS3215 servo | built-in | 1.9 Nm | Low load, keep servo |
| Gripper / hand | STS3215 servo | tendon spool | - | As in the concept |

Putting the elbow motor at the shoulder removes about 0.25 kg from the moving arm. That lowers shoulder torque and makes the arm safer in a bump.

Back-drive estimate at 1:14: about 1 Nm at the joint, so about 2 N at the hand. Easy to push by hand. Measure it (test 3).

Holding 1 kg fully stretched for a long time is above the continuous rating. The software should carry heavy things close to the body and only stretch out briefly.

### Motor data
- Hobbywing M8108 100 KV: 87.1 x 26.9 mm, 271 g, 0.163 Ω, stator 4 x M4 on D36, rotor 4 x M3 on D20 ([Hobbywing](https://www.hobbywing.com/en/products/m8108)). Retail can be high (one shop: $208, [ozrobotics](https://ozrobotics.com/shop/quadrocopter-motor-8108-eee-100kv/)). Look for cheaper 8108-size clones. Base-turret joints could also use a cheap skateboard motor (weight does not matter there). Price not checked yet.
- Torque numbers in `joint_torque.py` are estimates (Kt ≈ 8.27 / KV). Measure on the test rig.

### Driver and sensors
- MKS XDrive Mini (ODrive 3.6 clone), about $35, CAN bus to an ESP32-S3 ([hackaday](https://hackaday.io/project/204985-mks-xdrive-mini-guide-set-up-tuning-arduino)). One per BLDC joint.
- SimpleFOC Mini ($5.90, 2.5 A, [DFRobot](https://www.dfrobot.com/product-3013.html)) is too weak for these motors. It is fine for a small gimbal motor test.
- Motor encoder: AS5047P or MT6701 magnet on the motor back. At 1:7 the motor turns 7 times per joint turn, so v0.1 homes once at power-up (slow move to a soft stop at low current). v0.2: second absolute encoder on the output.
- Current sensing in the driver = force sensing. Use it for contact detection and to limit force near the face.
- Power: 24 V supply. When power fails, the driver shorts the motor phases (dynamic braking) so the arm sinks slowly instead of dropping. The springs help too.

## 5a. RA-1 120 mm version for the STS3215 (current, 2026-12-13)
Ricardo's size: **120 mm outside diameter, ring gear inner (tooth tip) diameter 105 mm.**

![RA-1 120 mm, exploded, with the STS3215](img/ra1_120_exploded.png)

- Module 1.5, 25° pressure angle, sun 12 / 3 planets 30 / ring 72 teeth: **1:7**. Ring pitch 108 mm, tip 105 mm, root 111.75 mm. Face width 20 mm.
- Bigger teeth than v0.1, so about 10 MPa tooth stress at servo stall (v0.1: 14 MPa).
- Only about 4 mm of wall is left outside the teeth. So the ring is **one piece with straight (spur) teeth**: every part slides in from the top, with no split ring and no screws through the thin wall. All screws go into the solid zones above and below the teeth (6 x M3 on a 100 mm circle).
- Servo numbers were measured from `STS3215_03a v1.step`. Shaft is 12.5 mm off the body centre. The horn is a 20 mm disc with 4 holes on a 13.9 mm circle (2.5 mm, for M3 self-tapping screws). The top face has 4 x M2 holes at 8.3 and 29.0 mm from the shaft, ±10.2 mm. The servo hangs from the cradle deck with 4 x M2 screws.
- Checked in CAD: gears mesh with 0 overlap, and no part touches another or the real servo model.
- Height: cradle 42 mm + ring housing 32 mm + top cap 9 mm, about 85 mm in total (the servo sits inside the cradle).
- Source: `cad/ra1_120.py` (`python cad/ra1_120.py OUTDIR [STS3215.step]`, about 30 s). Files: project files `gearbox-ra1/120-servo/` (STL per part + STEP assembly with the servo).

Parts: `servo_cradle`, `sun`, `planet` (x3), `carrier_lower`, `carrier_upper`, `ring_housing`, `top_cap`.

Assembly:
1. Push the servo up into `servo_cradle` and fix it with 4 x M2x6 through the deck into its top face.
2. Screw `sun` onto the horn: 4 x M3x10 self-tapping, from above.
3. Bolt `ring_housing` onto the cradle: 6 x M3x40 from below.
4. Press two 683ZZ into each planet and 3 dowels (3x30 mm) into `carrier_lower`. Drop the carrier in, then slide the planets onto the dowels.
5. Put `carrier_upper` on the dowels and join the halves with 3 x M3x35.
6. Press the 6810 into `top_cap`, slide it over the carrier hub, and fix it with 6 x M3x10.

## 5. RA-1 gearbox v0.1 (herringbone, 124 mm, first design)
![RA-1 servo version, exploded](img/ra1_servo_exploded.png)

Printed files are in the project files folder `gearbox-ra1/` (not in git): `stl-servo/` + `ra1_servo_assembly.step`, and `stl-bldc/` + `ra1_bldc_assembly.step`. Source: `cad/planetary.py` (CadQuery, all numbers in the `P` dict). `input="servo"` gives a sun hub that bolts to the STS3215 horn and a `servo_cradle` that holds the servo on the gearbox axis. `input="bldc"` gives the 8108 `motor_can` and `back_plate` instead. Measure the horn screw circle and the servo ears first (`SERVO_*`, placeholders now). `python cad/planetary.py OUTDIR` checks the gear mesh, writes one STL per part and a STEP assembly for SOLIDWORKS. `python cad/render.py OUTDIR out.png` makes the exploded picture.

- Herringbone planetary, module 1.25, 25° pressure angle, helix 25°.
- Sun 12 teeth (input, bolts to the motor rotor), 3 planets 30 teeth, ring 72 teeth fixed in the housing. Carrier = output. Ratio 1 + 72/12 = **1:7**.
- Face width 20 mm, 0.15 mm backlash allowance per gear, 0.25 mm gap between moving parts.
- Housing 124 mm diameter, about 80 mm long including the motor can and output hub. About 300-450 g of PETG per actuator, depending on infill.
- Mesh check: 0.000 mm² overlap between sun, planets and ring (bottom, middle and top of the helix).
- Gear tooth stress (Lewis, 3 planets): about 9 MPa at the 8108 peak (1.2 Nm), about 14 MPa at the servo stall (1.9 Nm). PETG is fine for tests but set the servo torque limit to about 70%. Plan nylon gears later.

Parts (print 1 each, 3 planets): `servo_cradle` (or `back_plate` + `motor_can` for brushless), `ring_lower`, `ring_upper`, `sun_lower`, `sun_upper`, `planet`, `carrier_lower`, `carrier_upper`.

Buy per actuator (about EUR 15, prices not checked): 6 x 683ZZ (3x7x3), 1 x 6810-2RS (50x65x7), 3 x 3 mm steel dowel 30 mm, 3 x M3x35 (carrier), 1 x low-head M3x12 (sun), 6 x M3x~100 or threaded rod (housing), 6 x M3 (output), 4 x M4 (stator), 4 x M3 (rotor), 6x2.5 mm diametric magnet if you add an output encoder.

### Print
- PETG, 0.4 mm nozzle. Gears at 0.12 mm layers, 6 walls, 100% infill. Housing 4 walls, 40% gyroid.
- Print everything flat, teeth vertical. No supports needed.
- PETG softens near 75 °C: keep the motor away from the gears (the motor can has an air gap) and watch test 5.

### Assembly
Herringbone teeth cannot slide straight into each other, so the ring and the sun are both split at the middle. Each half is a plain helical gear that screws in.
1. Press two 683ZZ into each planet. Press the 3 dowels into `carrier_lower`.
2. Servo: screw the STS3215 into `servo_cradle` (M2 through the ears), bolt `sun_lower` to its horn, add `ring_lower`. (Brushless: bolt `sun_lower` to the rotor, the stator to `back_plate`, add `motor_can` and `ring_lower`.)
3. Drop `carrier_lower` in (it sits around the sun hub).
4. Lower each planet onto its dowel. It turns as it goes in, meshing with `sun_lower` and `ring_lower`.
5. Put `sun_upper` on the hex post (it turns into the planets) and clamp it with a low-head M3x12.
6. Screw `ring_upper` on the same way. Press the 6810 into it.
7. Put `carrier_upper` on the dowels, join the carrier halves with 3 x M3x35 from the top, bolt the housing together.

Try the fit first with a quick PLA print. If it will not go together, set `helix=0` (plain spur gears) for a first test.

## 6. Test plan (do on the bench before building the arm)
| # | Test | How | Pass |
|---|---|---|---|
| 1 | Fit | Turn input by hand | Smooth, no tight spot over 7 turns |
| 2 | Backlash | Lock motor, ±1 Nm on a 300 mm lever, laser pointer on a wall 2 m away | ≤ 0.3° (≈ 10 mm on the wall). At 0.5 m reach, 0.3° = 2.6 mm at the hand |
| 3 | Back-drive (brushless only) | Unpowered, luggage scale on a 100 mm lever | ≤ 0.5 Nm (≤ 5 N on the scale) |
| 4 | Peak torque | Ramp current, 100 mm lever on a scale | 7 Nm with no skipped tooth. Break a spare set to learn the limit |
| 5 | Heat | Hold 3 Nm for 10 min | Motor < 70 °C, gears < 50 °C |
| 6 | Wear | 20,000 moves of ±90° at 2 Nm | Backlash grows < 0.2° |
| 7 | Noise | Phone dB app at 1 m, 60°/s | < 45 dB(A) |
| 8 | Power cut | 1 kg on the arm, cut power | Arm sinks slowly, no drop |

If backlash fails (test 2): tighten `backlash` and `clearance` in `P`, or switch to a printed cycloidal (plan B). If heat fails: PETG-CF ring, bigger motor or more spring.

## 7. What this means for vision and AI
- Backlash turns into pointing error for the wrist camera and the gripper. Keep joint backlash ≤ 0.3° and use look-before-pick (look again close up before grasping).
- The motor encoder through 1:7 gives very fine joint angles, which helps camera calibration.
- Leave a 10-14 mm cable path in each joint (v0.1 runs cables outside, joint range < 360°). The wrist camera cable is USB.
- Compute (laptop now, Jetson later) sits in the base, next to the 24 V supply and the shoulder turret motors.

## 8. Rough cost per arm (actuators only, unverified prices)
Servo version: the 6 servos you have, plus per geared joint (3x) bearings and screws ~EUR 15 and filament ~EUR 5, 3 x AS5600 ~EUR 6, belts, pulleys and springs ~EUR 45, 7.4 V 10 A supply ~EUR 25. About EUR 140 extra.

Brushless version:
- 3 x 8108 joints: motor EUR 60-200, driver ~EUR 35, bearings and screws ~EUR 15, filament ~EUR 5.
- 1 x 5010 wrist joint: motor ~EUR 25, driver ~EUR 35, parts ~EUR 10.
- 2 x STS3215, belts and pulleys, springs: ~EUR 60.
- Total about EUR 420-860. The motor price decides it. Target: below EUR 500, so find a cheap 8108-size motor.

## Next
1. Print the 120 mm version (`gearbox-ra1/120-servo/`) in PETG and run tests 1, 2, 4 and 5.
2. Print one RA-1 and run tests 1-4.
3. Then the belt stage and the shoulder turret.
