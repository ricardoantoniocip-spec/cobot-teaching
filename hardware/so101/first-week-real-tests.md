# First week of real arm tests (SO-101)

> Set aside on 24 Dec 2026: Ricardo wants the first week on the Kimmy arm instead, see [hardware/first-week-kimmy-arm.md](../first-week-kimmy-arm.md).
> Kept as an optional way to test the cup software on the small arm.

Written 23 Dec 2026 for the first week back at the desk after Madeira. Goal: move "get my red cup" from the twin
to the real SO-101, safely, in small steps. Each step has a clear pass or fail. A fail is not a problem: write it
down, it becomes a line in the redesign spec ([[notes/SO-101 tests|SO-101 tests]]).

About 11 hours: four weekday evenings of about 1.5-2 h, plus Saturday and Sunday.
Day numbers, not dates: start on the first evening you are at the laptop.

## Rules for every session

- **Hand on the emergency stop** (the red button in the servo power line, see shopping list). Press it for anything unexpected.
- Arm clamped. Nothing within 40 cm except the test object. Arm stays low over the table, a towel underneath.
- **Never a real face.** The drink goes to a marker on a stick. Not yours, not anyone else's.
- Fingers out of the gripper and joints while powered. Push the arm with a foam block, not your hand.
- One change at a time. Write the number before you change a setting.
- Film every test with your phone at 60 fps (slow-motion). The videos give the stop times.
- **After a safety stop the arm now holds where it stopped** (it no longer drops). It holds with the same capped
  torque as the run. The program asks: support the arm and press ENTER to let it go limp, or type `o` to open the
  gripper. Something caught against the arm: ENTER, or the red emergency stop. A normal end still goes limp as before.

## Before day 1 (from your phone)

- Decide what to order (shopping list below). Nothing is ordered for you.
- First day back in Eindhoven: pick up the emergency stop at TinyTronics (in stock in Eindhoven).
- Print on the Bambu: a 22 mm hole box for the emergency stop, and a **red cup, 36 mm across, 60 mm high, 2 mm walls**
  (the twin's cup size; normal cups are too wide for the SO-101 jaws).

## Day 1 (evening, 1.5 h): wake the arm up

1. `git pull` on main in `C:\dev\cobot-teaching` (all PRs up to #62 are merged). Venv on.
2. Tests: `python -m pytest -q` in `product\teach` and in `product\sim`.
   **Pass:** everything passes (or only the two OpenGL video tests fail).
3. Twin safety check: `python -m so101_sim safety-test` (from `product\sim`).
   **Pass:** every line passes.
4. Wire the emergency stop: cut the **+ wire** of the 5 V servo supply, put the button's NC contact in between.
   Arm powered, press it. **Pass:** the servos go limp at once; twist the button to release.
5. Bring-up again: `python -m retarget bringup --port COM4` (from `product\teach`).
   **Pass:** all 4 steps pass and the first move is within 5 mm (22 Nov: aimed 180/80, got 180/85).
   **Fail:** run `lerobot-calibrate` again and repeat.

## Day 2 (evening, 2 h): torque limit and contact stop

1. Work out the limits from the twin. Your servos run on 5 V, weaker than the 1.9 Nm the tool assumes at 7.4 V,
   so tell it (1.3 Nm is my estimate, scaled by voltage, not measured):
   `python -m so101_sim torque-limits --full-nm 1.3 --write`
2. Open `product\teach\so101_safety.json`. Set `"load_stop_pct": 60`.
3. Connect with any command (for example the teach pendant `python -m so101_sim view --port COM4`).
   It prints `torque limits: ...`. **Pass:** the numbers read back are the ones in the file (no WARNING line).
4. Hold test: in the teach pendant, move the arm half stretched, hold 30 s.
   **Pass:** no visible sag beyond the known ~4 degrees on the shoulder, no servo error.
   **Fail:** that joint's limit is too low. Raise it by 10 and repeat.
5. Contact stop: replay a slow move you already have (`python -m retarget replay my_task.csv --port COM4 --max-speed-deg 20`).
   Halfway, hold a foam block in the forearm's path.
   **Pass:** `SAFETY STOP: contact ...` and the arm holds, within about half a second (count video frames: 30 frames).
   **Fail, no stop:** lower `load_stop_pct` by 10. **Fail, stops for nothing:** raise it by 10.
   Do 5 runs at the setting that works.
6. Hold after the stop: when the program ends after the contact stop, it says `The arm is HOLDING`.
   **Pass:** the arm stays put for 30 s (no sag, no creep), `o` opens only the gripper, ENTER makes it go limp.

## Day 3 (evening, 2 h): ESP32 stop button

New tonight: the ESP32 sketch now runs **without the distance sensor** ("button only" mode), so you can test the
button before the sensor arrives.

1. Big button from the Freenove kit between **GPIO 15 and GND**.
2. Upload `hardware\esp32\wrist_tof\wrist_tof.ino` (Arduino IDE). Serial monitor at 115200:
   **Pass:** `# VL53L5CX not found ... Button only mode` and then `ALIVE` lines.
   Close the serial monitor before the next step.
3. `python -m retarget.tof watch --port COM5` (your ESP32 port).
   **Pass:** `heartbeat ok -> ok`, and `STOP (button)` while you press.
4. In `so101_safety.json` set `"tof_port": "COM5"` and `"button_only": true`.
5. Slow replay as on day 2, press the button halfway.
   **Pass:** `SAFETY STOP: distance sensor: STOP button or NEAR line` and the arm holds within 0.3 s (18 video frames). 10 of 10 presses.
6. Same, but pull the ESP32's USB cable halfway.
   **Pass:** the arm holds (`no heartbeat`). An unplugged stop box must never let the arm keep going.

## Day 4 (evening, 2 h): distance check while moving

Needs the VL53L5CX sensor. Not here yet? Skip to day 5 and do this when it arrives.

1. Wire it as in `hardware\wrist-sensors.md` (SDA 13, SCL 14, 3V3, GND). Reset the ESP32.
   `watch` now shows the 8 x 8 map. Set `"button_only": false`.
2. Hand at 30, 12 and 4 cm from the sensor. **Pass:** OK, SLOW, STOP.
3. Tape the sensor to the wrist, looking along the fingers. Slow replay. Move a flat board into the path.
   **Pass:** slows below 15 cm, stops below 6 cm, 5 of 5. Then the same with a foam block.
4. Unplug the sensor cable during a move. **Pass:** the arm holds.

## Day 5 (Saturday, 3 h): dry run to the mouth marker, no cup

1. Mouth marker: a bottle cap on a stick, at **155 mm forward, 290 mm right, 170 mm up** from the centre of the
   arm's base (the twin's `MOUTH_POS`). Measure with a ruler.
2. `python -m so101_sim assist --port COM4 --cup-mm red:300,120 --open-pct 70` (from `product\sim`), no cup on the table.
   Type `get my red cup`.
3. Checks, 5 runs:
   - fingers stay level the whole way;
   - it slows down clearly before the marker (video);
   - it stops with the fingertip **6 cm (5-7) from the marker**, ruler; no part of the arm closer than 5 cm;
   - halfway, press ENTER on an empty line (stop): **holds within 0.3 s**; `continue` carries on;
   - `thanks` brings it back home.
   **Pass:** all checks in 5 of 5 runs.

## Day 6 (Sunday, 3 h): the red cup

1. Printed red cup at 300 mm forward, 120 mm left. Empty. 10 runs: `get my red cup`, wait, `thanks`.
   **Pass:** 8 of 10 picked, brought to the marker and put back within 1 cm of the start, no drop.
   **Fail at the grasp:** raise `--open-pct` by 5.
2. Same with 2 cm of water, over a towel, 5 runs. **Pass:** no spill, cup leans less than 10 degrees (video).
3. If time: find the cup with the camera instead of the ruler. Webcam fixed above the table, table marker 0 printed.
   `python -m retarget.find calibrate-camera` once (chessboard), then
   `python -m retarget.find look --object "red cup" --camera camera.json --markers markers.json`.
   **Pass:** within 10 mm of your ruler, 5 positions.

## Day 7 (any evening, 1 h): write it up

- Numbers into [[notes/SO-101 tests|SO-101 tests]]: stop times (keyboard, button, contact, sensor), closest distance to the marker,
  cup success rate, put-back error, every fail.
- Send me the numbers and two or three videos. I turn the fails into redesign spec lines and next week's plan:
  wrist camera, spoken stop word (Vosk) timing on the real arm, then Kimmy on the real arm.

## Shopping list (prices checked 23 Dec 2026; nothing ordered)

| What | Need | Price | Where, stock |
|---|---|---|---|
| Emergency stop, push-to-stop, twist-to-release, NC contact, 22 mm | **Must, day 1** | EUR 5.50 | [TinyTronics](https://www.tinytronics.nl/nl/schakelaars/manuele-schakelaars/drukknoppen-en-schakelaars/auspicious-noodstopschakelaar-druk-draai), 50+ in stock in Eindhoven. Current rating not on the page; check the contact block covers your 5 V 4 A supply |
| VL53L5CX distance sensor (Pololu 3417) | Day 4 | EUR 38.00 (was EUR 28.30 on 13 Dec) | [Opencircuit](https://opencircuit.shop/product/vl53l5cx-time-flight-8-8-zone-distance-sensor), 115 in outside warehouse, 5-7 days |
| Seeed wrist camera, 720p OV9732, for SO-ARM101 | Week 2 | EUR 45.10 | [OpenELAB](https://openelab.io/nl/products/seeed-studio-rgb-usb-camera-100-degree-720p-ov9732-so-arm101), pre-order, 10-20 days; their warehouse ships again from 7 Jan, so expect late January |
| USB extension 2 m (for the wrist camera) | Week 2 | about EUR 11 (13 Dec price, not rechecked) | any shop |
| Straws, foam block, towel, bottle cap + stick | Days 2-6 | a few EUR | at home or Action |

Must-have for week 1: **EUR 5.50**. Everything: about **EUR 100**.
If you want the camera in week 2, it has to be ordered now because of the pre-order wait and the holiday pause.
