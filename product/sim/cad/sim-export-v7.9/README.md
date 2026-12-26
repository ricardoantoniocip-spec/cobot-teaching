# Sim export v7.9 (untested design)

Same as v7.8 except the wrist camera:
- Gemini 305 depth camera replaced by a Seeed OV9732 USB camera (100 deg diagonal, 720p, colour only) in a printed adapter with the Gemini's outer size, so the pod, lens cover, light and the tool mesh are unchanged.
- camera block in arm-sim.json updated (lens point, resolution, field of view); no depth.
- tool link mass 0.340 -> 0.301 kg; CoM and inertia kept from v7.8.
- Hand (v7.8 hooked thumb), grip cap 0.5 N m at the servo, servos unchanged.

Have a qualified person check the design before building.
- VL53L5CX distance sensor now mounted beside the camera (tof block in arm-sim.json).
