# Shopping list: vision and voice on the SO-101 (5 Dec 2026, updated 13 Dec 2026)

Short version (13 Dec): buy the wrist camera, a USB extension cable and the wrist distance sensor (about EUR 85). Use the webcam and laptop microphone you already have. No depth camera and no extra computer yet.

## Order now (exact names)

| What, exact name | Where | Price | Stock (13 Dec) |
|---|---|---|---|
| **Seeed Studio RGB USB Camera 100 Degree 720P OV9732 for SO-ARM101** | OpenELAB NL https://openelab.io/nl/products/seeed-studio-rgb-usb-camera-100-degree-720p-ov9732-so-arm101 | EUR 45.10 incl. VAT | Pre-order, ships in 10-20 days |
| **Pololu VL53L5CX Time-of-Flight 8x8-Zone Distance Sensor Carrier with Voltage Regulator, 400cm Max** (Pololu 3417) | Opencircuit NL https://opencircuit.shop/product/vl53l5cx-time-flight-8-8-zone-distance-sensor | EUR 28.30 incl. VAT | 176 in their outside warehouse, 5-7 days |
| Same sensor, second shop | EXP Tech DE https://exp-tech.de/en/products/vl53l5cx-time-of-flight-8-8-zone-distance-sensor-carrier-with-voltage-regulator-400cm-max | EUR 20.66 excl. VAT + shipping | 21 in stock |
| **USB verlengkabel 2 meter zwart** (USB 2.0 A male to A female, 2 m) | huismerken.nl https://huismerken.nl/en/products/bandridge-usb-2-0-a-male-naar-usb-2-0-a-female-2-m-zwart | EUR 10.99 | In stock, 2 working days |
| 4-wire cable for the sensor, about 1 m (shielded, or twist it yourself) | any shop, or wires from the Freenove kit | a few EUR (not checked) | |

Wiring and tests for the sensor: hardware/wrist-sensors.md. Servo upgrade: hardware/servo-upgrade.md.
Other VL53L5CX boards were out of stock on 13 Dec 2026: Pimoroni PIM622 (DigiKey NL 0 in stock) and SparkFun SEN-18642 (Antratek, out of stock).

## Full list (5 Dec)

| # | What | Why | Where (NL/EU) | Price | Buy now? |
|---|---|---|---|---|---|
| 1 | Wrist camera: Seeed RGB USB camera 720p, OV9732, 100 deg, made for the SO-ARM101. 38 x 38 x 16 mm, about 55 g with cable, USB 2.0 UVC, 2 m cable | Look-before-pick from right above the object. Same camera LeRobot users fit, so mounts exist | OpenELAB EU https://openelab.io/products/seeed-studio-rgb-usb-camera-100-degree-720p-ov9732-so-arm101 (pre-order, 10-20 days) | EUR 45.10 | **Yes** |
| 1b | Cheaper alternative: any 32 x 32 mm USB UVC camera board, 1080p, wide-angle M12 lens (AliExpress) | Same job. Pick one with a "UVC" / "driver-free" label | AliExpress | about EUR 10-25 (not checked) | Only if 1 is too slow to arrive |
| 2 | USB extension cable, 1-2 m, plus cable ties or spiral wrap along the arm | The wrist cable must follow the arm without pulling | Amazon.nl / Action | about EUR 5-10 (not checked) | Yes |
| 3 | Scene camera: the webcam you filmed take 1 with | Fixed view of the table plus the table ArUco marker gives true mm (tested: 2-3 mm in the twin) | already have | EUR 0 | Have |
| 3b | If you want a second fixed camera: Logitech C920s | Well supported, 1080p | Coolblue https://www.coolblue.nl/product/826965/logitech-c920s-pro-hd-webcam.html | about EUR 60-80 (price not shown on the page) | Later |
| 4 | Microphone: laptop mic or a headset to start | Enough to build and test speech to command | already have | EUR 0 | Have |
| 4b | Later: ReSpeaker XVF3800 USB 4-mic array (echo cancelling, noise removal, works across a room) | For the real device, where the user is a metre away and the robot makes noise | OpenELAB EU https://openelab.io/a/s/products/seeed-studio-respeaker-xvf3800-usb-4-mic-array-aec-agc-noise-suppression (sold out on 5 Dec) | EUR 56-60 | Later |
| 5 | Printed ArUco markers (table marker 0, 6 cm) and a chessboard (9 x 6 inner corners, 25 mm squares) glued to stiff board | Table marker = scene camera position. Chessboard = lens calibration | home printer | EUR 0 | Yes, print |
| 6 | Stop button, ultrasonic slow zone, joystick for push-to-talk | Safety and input, no LLM in the stop path | Freenove ESP32 kit you have | EUR 0 | Have |

## Not now, and why

- **Depth camera** (Intel RealSense D405, EUR 519 incl. VAT at RS NL https://nl.rs-online.com/web/p/depth-cameras/2650902; Orbbec Gemini 305g wrist version about USD 467 https://openelab.com/products/orbbec-gemini-305g-wrist-camera).
  - The plain wrist camera that looks twice already gets 4-5 mm in the twin.
  - Depth helps with tall or unknown objects, clutter and, later, measuring the distance to the mouth marker.
  - Decide after the first real tests. If those show height errors, the D405 is the one LeRobot and robot-learning people use most.
  - 13 Dec: the VL53L5CX distance sensor (EUR 28) now covers the height error cheaply. Buy a depth camera only once the Jetson is in and real tests still miss by more than about 1 cm. If so, get the D405 for the wrist, because it sees from about 7 cm. The Orbbec Gemini 2 (EUR 310 at OpenELAB https://openelab.io/products/orbbec-gemini-2-compact-3d-stereo-vision-camera-with-imu) is blind closer than 15 cm and 90 mm wide, so it only works as a fixed camera.
- **Jetson / mini PC** (Jetson Orin Nano Super 8 GB, EUR 387.49 excl. VAT at Kiwi Electronics, out of stock on 5 Dec, https://www.kiwi-electronics.com/en/single-board-computers-390/nvidia-jetson-orin-nano-super-developer-kit-11461).
  - The GTX 1650 laptop should run detector + speech + small LLM for development (see research/2026-12-05-vision-and-voice-local.md).
  - Buy a computer when you design the product and know the real load.
- **ESP32-CAM as the robot's eye.** Low resolution and WiFi delay. Fine for a remote "what does the robot see" view, not for picking.

## Wrist mount notes (for tonight)

- Camera under the wrist, 2-4 cm off the finger axis, about 7 cm back from the finger tips.
- Tilted 30-35 degrees further down than the fingers. The arm cannot point straight down from high up, so a camera looking along the fingers sees the far end of the table.
- Jaw tips just visible at the edge of the picture.
- Seeed camera: 38 x 38 mm board. Check its hole pattern on the part before printing. Leave room for the cable to bend at the wrist roll.
- After mounting, run `python -m retarget.find calibrate-camera` and then `calibrate-wrist`. Exact position and angle don't matter; the calibration measures them.
