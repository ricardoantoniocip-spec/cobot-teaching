# 2026-12-26: Plain wrist camera instead of the depth camera

**What:** The Kimmy arm uses a EUR 45 colour wrist camera (Seeed OV9732, 100 deg) instead of the Orbbec Gemini 305 depth camera (USD 229, https://store.orbbec.com/products/gemini-305). Ricardo said yes on 26 Dec 2026 ("Sounds good").

**Why:**
- Saves about EUR 205 per arm (parts EUR 2,192 -> 1,987 incl. VAT), the biggest step towards the EUR 1,650 target (hardware/arm-bom/2026-12-26-arm-v7.8-cost.md).
- Depth gave no clear gain in simulation (26 Dec): 87 vs 81 of 240 lifts, and worse on crowded tables (34 vs 38 of 120).
- The VL53L5CX distance sensor on the wrist already covers the close-range distance check.

**Given up:** a ready-made way to see obstacles, measure distance to the mouth and handle crowded tables later.

**What would change it:** a test where depth clearly lifts more, or a safety need (obstacles, mouth distance) that the ToF sensor can't meet. The CAD camera pod (v7.4) was made for the Gemini 305 and needs a mount for the new camera.
