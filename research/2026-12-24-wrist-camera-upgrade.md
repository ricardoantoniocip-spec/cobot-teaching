# Wrist camera upgrade for Kimmy (24 Dec 2026)

Why: in simulation, 54% of cup-pick tries fail at the camera stage (20% never seen in the scan,
34% lost on the close-up). See product/sim/findings/improvements-from-sim.md.
Current camera: Seeed OV9732 720p, 100 deg diagonal (about 87 x 49 deg), colour only, about EUR 45.

| Camera | Price | Size / weight | Depth range | Colour view (H x V) | Notes |
|---|---|---|---|---|---|
| Current Seeed OV9732 | ~EUR 45 | small board | none | ~87 x 49 | rolling shutter |
| **Orbbec Gemini 305** | EUR 297 [1] | 42x42x23 mm, 68 g [1] | 4 cm - 1 m, best 7-50 cm [1] | 94 x 68 [1] | made for wrists, USB-C, <2 W [2]; Linux ARM64 SDK, Jetson not named [2] |
| Intel RealSense D405 | $325 [3] | 42x42x23 mm, 60 g [3] | 7-50 cm [3] | 87 x 58 [3] | global shutter; colour comes from the depth sensor [3] |
| Luxonis OAK-D SR | not listed [4] | not listed | 10 cm - 1 m [4] | 80 x 55 [4] | 2 colour global-shutter sensors, own AI chip [4] |
| Arducam OV9782 USB | AU$105 [5] | 38x38 mm board [5] | none | 70 H [5] | global shutter only; narrower than now |

## Recommendation (not decided)
1. Software first, free: start-up table scan, re-look from another angle, learned look poses.
2. If a camera is bought: **Orbbec Gemini 305**. Its best range (7-50 cm) matches where cups are
   (25-50 cm from the base), it sees 39% more height than today (68 vs 49 deg) and it measures
   distance directly, so the close-up look that fails most often may not be needed.
   68 g at the wrist is small next to the 1 kg payload. Check on the bench: Jetson driver, cable
   through the wrist, colour quality on blue/green cups.
3. Second choice D405 (global shutter, but weaker colour). OAK-D SR if on-camera AI is wanted.
4. Test in simulation before buying: Gemini 305 view angles + depth in the cup-pick bench.

Sources
[1] https://eu.robotshop.com/products/orbbec-gemini-305-stereo-vision-camera
[2] https://wiki.seeedstudio.com/orbbec_gemini305/
[3] https://realsenseai.com/products/stereo-depth-camera-d405/
[4] https://docs.luxonis.com/hardware/products/OAK-D%20SR
[5] https://core-electronics.com.au/120fps-global-shutter-color-usb-camera-board.html
