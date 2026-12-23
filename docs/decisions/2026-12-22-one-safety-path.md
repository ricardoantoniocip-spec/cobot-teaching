# 2026-12-22: one safety check in front of every real-arm command

**What:** every program that moves the real SO-101 goes through `retarget.robot.connect`, which wraps the arm in
`retarget/safety.py`. Before each command: wrist distance sensor, stop latch (stop word, key), contact (servo
load while stuck) and a crash in any check all lead to stop (hold, latched until reset) or slow (15 deg/s).
Torque limits are written to each servo on connect, from `python -m so101_sim torque-limits`.

**Why:** the code review found the distance-sensor check was never called while the arm moved, and nothing limited
servo torque. Putting the check at the one place every command passes means replay, bringup, teach pendant, live
mode and the assistant demo are all covered, and a new program can't forget it. No data means stop.

**What would change it:** a separate safety controller (ESP32 cutting servo power) once the arm is near real
users; then this stays as the second layer. If the real arm can't lift with the limits on, raise them per joint.
Back-drivable motors (rehab mode) would change the contact check.
