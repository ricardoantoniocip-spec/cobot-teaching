# 2026-12-25: the laptop does the computing first, the Jetson comes later

**What:** While the Kimmy arm is being built, all processing runs on Ricardo's Windows laptop (GTX 1650, 4 GB). He buys the Jetson once the arm is actually running.

**Why:** The Jetson costs about EUR 470 (hardware/arm-bom/2026-12-22-arm-v3-cost.md) and nothing in the build stages needs it. The arm software already talks to the servo adapters and the ESP32 over USB from the laptop.

**Good to know:** One extra 12 V servo adapter (EUR 5.75) for the first powered day and a powered USB hub (about EUR 27.50) before the camera and microphone. See hardware/first-week-kimmy-arm.md. Vision, speech and the language model have not been run together on the laptop.

**What would change it:** the laptop turning out too slow or short of graphics memory for the red cup test, or the arm needing to run away from the desk (wheelchair, care home).
