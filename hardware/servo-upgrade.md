# Servo upgrade for the redesigned arm (13 Dec 2026)

**Plan:**
- Feetech STS3250 on the shoulder, elbow and wrist pitch (3 servos).
- Keep the STS3215 on the base, wrist roll and hand (3 servos).
- BLDC stays the later upgrade, for rehab (back-drivable).

The joint torques come from the arm redesign: shoulder 8 Nm, elbow 4.8, base 2.0, wrist 1.8 (0.5 m reach, 1 kg). Ratios come from the RA-1 gearbox (PR #28): shoulder 1:14, elbow and base 1:7, wrist pitch 1:3 belt.

## Options compared

| Servo | Torque | Volt | Body | Price (EU seller) | Fit |
|---|---|---|---|---|---|
| Feetech STS3215 (have) | 1.9 Nm stall | 7.4 V | 45 x 25 x 35 mm | have | Rated torque only just covers shoulder, elbow, wrist |
| **Feetech STS3250-C002** | 4.9 Nm stall, 1.57 Nm rated | 12 V (6-12) | 45.2 x 24.7 x 35 mm, same as STS3215 | EUR 93.45 incl. VAT, pre-order ([OpenELAB](https://openelab.io/products/feetech-sts3250-c002-servo-12v)) | Same bus and protocol; fits the RA-1 servo cradle |
| Feetech STS3250-C001 | same | 12 V | same | EUR 103.95, sold out ([OpenELAB](https://openelab.io/products/feetech-sts3250-c001-ttl-servo)) | same |
| Feetech HL-3930 | 3.4 Nm stall | 12 V | same | about USD 99, sold out ([rcdrone](https://rcdrone.top/products/feetech-hl-3930-servo-motor)) | Less torque for the same money |
| Dynamixel XM430-W350-T | 4.1 Nm | 12 V | different body | EUR 317.40 incl. VAT, stock end of Jan 2027 ([Generation Robotics](https://www.generationrobots.com/en/402710-dynamixel-xm430-w350-t-servo.html)) | Less torque than the STS3250, 3x the price |
| 8108 BLDC + MKS XDrive Mini | needs the gearbox | 24 V | 81 mm motor | driver about USD 62 ([p3d.mx](https://p3d.mx/products/makerbase-mks-xrive-mini-motor-controller-motherboard)); motor not priced | Back-drivable (rehab). CAN and tuning: later |

## Why the STS3250 on 3 joints

Through the RA-1 ratios, the STS3215's rated torque is just enough for the shoulder, elbow and wrist. The STS3250 has about 2.5 times more, so those joints get real margin. The base needs only 2 Nm, so it stays.

Speed stays the same: the gear ratio inside is 1:345 on both servos. The shoulder at 1:14 turns roughly 20°/s. That is fine, and safer, for an assistive arm.

## Power: two supplies

- 12 V, at least 10 A, for the 3 STS3250s. Each pulls 4.2 A at stall.
- 7.4 V for the 3 STS3215s, from a buck converter on the 12 V or your current supply.
- **Common ground.** One data line (the same bus board) can drive both kinds.
- **Never put 12 V on an STS3215 (7.4 V version).**
- Put each servo group on its own fuse.

## Before ordering

- Order 3 STS3250s plus 1 spare, early, because they are on pre-order.
- Check in your LeRobot version that the motor model `sts3250` is listed (lerobot/motors/feetech/tables.py). If it isn't, it reads like an STS3215 with the same register map. Test with one servo first.
- Give the new servos IDs with `hardware/so101/motor_setup.py`, as before.
