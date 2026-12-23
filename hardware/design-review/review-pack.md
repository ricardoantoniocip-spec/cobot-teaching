# Robotonic assistive arm: design review pack

22 Dec 2026, arm v4 (design version 1797981692-e26e). Live copy: https://claude.ai/artifact/HAw5HKget6U65M8tD31BJw

We ask for an independent check of a 3D-printed assistive robot arm before it is built and powered up near a person. We want a short written review with a list of must-fix items, ideally in 1 to 3 days of work.

## Product and intended use
The arm sits on a table or wheelchair tray and fetches everyday objects for a person with very weak arms (ALS, high spinal injury): a cup with a straw towards the mouth, a phone, a snack. A carer teaches tasks by showing; the user gives voice commands.
- Planned EU route: medical device class I, self-declared. No therapy, rehab or monitoring claims.
- Target price: EUR 1,500 to 2,500.
- Stage: design and simulation only. Nothing of this version is printed or powered yet.
- Safety design-ins: stop 5 to 8 cm short of the mouth, slow zone near the face, independent safety controller with 200 ms watchdog, torque and grip caps, hard-wired stops.

## Design at a glance
0.5 m reach, 1 kg payload, about 6.6 kg, all made parts printed, base must be clamped.

| Joint | Servo (supply) | Reduction | Range (deg) |
|---|---|---|---|
| Base yaw | STS3215 (7.4 V) | 1:6 printed ring gear | not limited |
| Shoulder | STS3250 (12 V) | printed 1:7 planetary + HTD5M 20 mm belt 1:2 = 1:14 | -35 to 100 |
| Elbow | STS3250 (12 V) | printed 1:7 planetary | -140 to 38 |
| Wrist pitch | STS3250 (12 V) | HTD3M 15 mm belt 1:3 | -100 to 100 |
| Wrist roll | STS3215 (7.4 V) | direct | -170 to 170 |
| Gripper | STS3215 (7.4 V) | direct, opens 90 mm, 0.3 N·m cap | - |

- PETG-CF structure, gears, pulleys, base plate, flange, pins; PETG covers; TPU jaw pads.
- Shoulder gravity balance: 2 extension springs (about 1.4 N/mm) on cords over turret pulleys 70 mm from the axis to pins 30 mm from it, about 6 N·m lift at full lean. Elbow not balanced.
- Servo back-drive through the gearing: unknown.

## Loads and margins (own estimates, unchecked)
| Joint | Needed (N·m) | Rated after gearing (N·m) | Margin |
|---|---|---|---|
| Shoulder, with springs | 6.1 sim; about 8.8 by hand | about 16.7 | 1.9 to 2.8 |
| Elbow | 7.0 | about 8.8 | 1.26 |
| Wrist pitch | 2.8 | about 4.5 | 1.6 |

FEM (PETG-CF, single parts, rigid supports): wrist yoke 9.2, tool flange 8.5, shoulder plate 4.4, upper arm 3.7, jaw 3.2, gearbox pod 3.2, turret 2.4, forearm 2.3.

Hand checks: shoulder belt factor about 2.8 (PU HTD 5M data, https://www.tyma.eu/pdf/elatech-htd-5m-timing-belts.pdf), wrist belt about 2.3 (scaled), 3x M4 inserts about 140 N worst screw, bolted pulleys, pod 4x M5. Unclamped the arm tips about 34 deg with 1 kg. Cup task shoulder peak 2.2 N·m.

Not analysed: creep, fatigue, printed gear teeth, servo heat, impact.

## Power and stop circuit
- 24 V 280 W brick, 12 A main fuse, XL4016 bucks (8 A) with fuses 8/8/3/2 A: 12 V (STS3250 + fan), 7.4 V (STS3215), 19 V (Jetson Orin Nano Super), 5 V (ESP32 WROOM + lights). About 260 W at rail limits.
- Relay module with opto driver and flyback diode on the 24 V servo feed (about 7 A), GPIO27.
- E-stop with 2 NC contacts: one tells the ESP32 to brake and hold; the other plus the hand stop (loop through the plug) start a 0.5 s off-delay timer that drops the relay.
- Servo buses share one UART on GPIO25/26. Sensors: 2x AS5600, VL53L5CX, stop sense inputs.

## Questions for the reviewer
Must answer before first power-up:
1. Power loss near the face: what does each joint do after the relay drops? Elbow is unbalanced, shoulder has about 6 N·m left with 1 kg. Brakes, elbow spring or self-locking stage?
2. Stop sequence: is controlled brake then 0.5 s timed cut sound? Right delay? Stop category and performance level?
3. Shoulder springs: fatigue, cord or spring failure.
4. Power and fusing vs servo stall and inrush.
5. PETG-CF creep and long-term strength; which parts should be metal?

Should answer:
6. Printed planetary gears (m1.5, 12/30/72) and printed HTD pulleys: strength and wear.
7. Heat-set inserts in PETG-CF: pull-out and creep.
8. FEM set-up and missing load cases.
9. Pinch and crush points; gripper cap.
10. Clamping vs heavier base.
11. Wiring: gauge, shared UART, ground loops, cable wear.
12. Which standards to follow now (ISO 14971, IEC 60601-1, ISO 13482) and first pre-compliance tests.

## What we ask back
Findings marked red / amber / green, must-fix list, limits for first tests, bench test plan (2x static load 1 h, 24 h shoulder creep, power-off sag, stop time, belt skip, power log), fixed price and lead time.

Files: v4 STEP and print plates, wiring diagram v4, stress test notes, simulation results. Simple NDA possible.
