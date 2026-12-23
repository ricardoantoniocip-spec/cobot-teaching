# 2026-12-13 STS3250 on the heavy joints, Seeed wrist camera + VL53L5CX distance sensor, no depth camera yet

**What**
- Redesigned arm:
  - Feetech STS3250 (12 V, 4.9 Nm) on the shoulder, elbow and wrist pitch.
  - Keep the STS3215 on the base, wrist roll and hand.
  - Two supplies (12 V and 7.4 V) with a common ground.
- Wrist: Seeed 720p OV9732 USB camera, plus a Pololu VL53L5CX 8x8 distance sensor next to the lens, read by the ESP32.
- No depth camera until the Jetson is in and real tests still miss by more than about 1 cm. Then the D405.

**Why**
- Through the RA-1 ratios, the STS3215's rated torque is just enough for the shoulder, elbow and wrist. The STS3250 fits the same cradle and bus with about 2.5 times the torque, at EUR 93-104 each.
- Dynamixel XM430 costs 3 times as much for less torque. BLDC is back-drivable but needs CAN and tuning, so it stays the later step for rehab.
- The distance sensor (EUR 28) measures the object height that the camera alone has to guess, gives the last-cm distance, and adds a "something is too close" stop.

**What would change it**
- The STS3250 can't be bought for months, or is too weak in tests -> Dynamixel XH or BLDC earlier.
- The distance sensor fails on the real objects (glass, shiny, black) -> depth camera earlier.
- Rehab becomes the first product -> BLDC.

Details: hardware/servo-upgrade.md, hardware/wrist-sensors.md, hardware/vision-voice-shopping-list.md. Prices and sources are in those files.
