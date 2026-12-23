# 2026-12-12: Arm redesign targets 0.5 m reach, 1 kg, own printed 1:7 planetary gearbox

## What
- The redesigned assistive arm must reach 0.5 m and lift 1 kg, with a wrist camera and AI (vision) on board.
- Joints: brushless motors (8108 size for base, shoulder and elbow, 5010 for wrist pitch) with our own printed single-stage herringbone planetary, 1:7 ("RA-1"). Shoulder and elbow add a 1:2 timing belt (1:14 total). The elbow motor sits in the shoulder turret. Wrist roll and hand keep STS3215 servos.
- Drivers: MKS XDrive Mini (ODrive 3.6 clone) on CAN, 24 V supply, homing at power-up.
- Design note, calculations and CAD: hardware/gearbox/.

## Why
- 1 kg at 0.5 m needs about 8 Nm at the shoulder (12 Nm with margin). One STS3215 gives 1.9 Nm.
- A low ratio keeps the arm back-drivable: carers teach by pushing it, and it gives way on contact.
- Planetary is the simplest to print and the most back-drivable. Harmonic drives are costly and hard to back-drive.

## What would change it
- Bench tests fail: backlash above 0.3°, back-drive above 0.5 Nm, gears skipping or melting. Then try a printed cycloidal or a capstan drive.
- No 8108-size motor under about EUR 70: then look at skateboard motors for the base-turret joints.
- Users need more reach (wheelchair mounting) or less payload.

## Update 2026-12-13: keep the STS3215 servos
Ricardo wants to use the servos he has. The RA-1 gearbox now takes the STS3215 horn as input (servo cradle). Shoulder 1:14 (RA-1 + 1:2 belt), elbow and base 1:7, wrist pitch 1:3 belt, wrist roll and hand direct: 6 servos. Trade-off: not back-drivable (teach with pendant, leader arm or vision), needs 7.4 V supply and an AS5600 encoder on each geared joint. Brushless stays the upgrade path for the rehab mode.
