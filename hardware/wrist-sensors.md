# Wrist sensors: camera + distance sensor (13 Dec 2026)

The camera finds the object by name. The distance sensor next to it says how far away it really is.

- **Wrist camera:** Seeed Studio RGB USB Camera 100 Degree 720P OV9732 for SO-ARM101.
- **Distance sensor:** Pololu VL53L5CX Time-of-Flight 8x8-Zone Distance Sensor Carrier with Voltage Regulator, 400cm Max (Pololu item 3417).
  - 8 x 8 zones, 45° x 45° view, 2 cm to 4 m, 13 x 18 x 3 mm.
  - Source: https://www.pololu.com/product/3417
- **Reader:** your Freenove ESP32 board. It already is the safety box (stop button), so the sensor joins it.

Where to buy is in hardware/vision-voice-shopping-list.md.

## What the distance sensor adds

1. **The object's height.** From above, the camera alone has to guess how tall the object is. On an object off to the side, that guess is the biggest error left after "look twice". With the sensor, `find look --tof` measures it.
   - Simulated test (tests/test_tof.py): a 10 cm block off centre under the camera goes from 18 mm wrong (height guessed) to 0 mm (height measured). That is an ideal scene; a real sensor adds a few mm of noise.
2. **The last few cm.** `tof.final_gap_mm` gives how much further to go until the object sits between the fingers.
3. **Safety.** Anything much closer than the object the camera found (a hand, a face) means stop: `tof.guard`. The ESP32 also prints `NEAR` by itself, under 50 mm.

## Mount

- Put the sensor right next to the camera lens, looking the same way. Above the lens is best, 20-30 mm away. Nothing in front of it: no finger tips, no cable.
- The Pololu board has 2 mounting holes. Print a small pocket for it in the camera mount.
- Keep the cover glass clean. Don't put clear plastic in front of it: the plastic reflects the laser.
- Write the offset to `tof.json` (in mm, camera frame: x right, y down, z forward):
  ```json
  {"xyz_mm": [0, -25, 0], "flip_rows": false, "flip_cols": false, "transpose": false, "depth": "perpendicular"}
  ```

## Wiring

| Pololu 3417 | Freenove ESP32-WROVER | Note |
|---|---|---|
| VIN | 3V3 | The board takes 2.5-5.5 V |
| GND | GND | |
| SDA | GPIO 13 | The camera on the ESP32 board uses GPIO 21/22 |
| SCL | GPIO 14 | |
| LPn | leave open | |

- The cable from the base to the wrist is about 70 cm. Twist SDA with a ground wire and SCL with a ground wire, or use 4-wire shielded cable.
- If the sensor doesn't start over the long cable, set `I2C_HZ` to 100000 in the sketch.
- Later, on the redesigned arm: put a small ESP32 (for example a XIAO ESP32-C3) at the wrist, and run only USB or CAN down the arm.

## Steps

1. Arduino IDE: install "SparkFun VL53L5CX Arduino Library". Open `hardware/esp32/wrist_tof/wrist_tof.ino`, pick your ESP32 board, upload.
2. Serial monitor at 115200: you should see `# ready`, then `TOF ...` lines.
3. Close the monitor. From product/teach: `python -m retarget.tof watch --port COM5 --clear`.
4. Move a hand from left to right, then top to bottom, in front of the camera. The numbers in the map must move the same way as in the camera picture. If they don't, set `flip_cols`, `flip_rows` or `transpose` in `tof.json`.
5. Flat board test: hold a book square in front of it at 20 cm.
   - If the corners read the same as the centre (±5 mm), keep `"depth": "perpendicular"`.
   - If the corners read about 5 % more, set `"radial"`.
6. Grasp distance: put the cup between the open fingers and note the centre reading. That is `grasp_mm` for `final_gap_mm`.
7. Look with both: `python -m retarget.find look --webcam 1 --object "red cup" --camera camera_wrist.json --wrist wrist_camera.json --port COM4 --tof COM5 --tof-mount tof.json`. The notes say "height NN mm from the distance sensor".

## Not tested yet

- Real sensor, real cables, Windows.
- The ESP32 sketch is written for the SparkFun library but was not compiled or run here (no ESP32 toolchain in the cloud).
- Whether the sensor reports perpendicular or radial distance: step 5 settles it.
- Shiny or black objects can read badly. Glass is often invisible to it.
- Not yet wired into the arm's motion loops: `guard` is ready, but live/teach mode don't call it yet. That is the next step.
