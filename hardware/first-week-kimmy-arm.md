# First week on the Kimmy arm (v7)

25 Dec 2026. Goal of week 1: one printed shoulder gearbox that turns smoothly by hand, with the software practised at the desk. The full arm can't move yet, because it hasn't been built and its shoulder servo has not been ordered.

This is a day-by-day start on the [build book](https://claude.ai/artifact/XGnvSeiJ8U7PSZ6tXmMkR4), stage 0 and the first part of stage 1A. The build book stays the master for every later stage.

**v6 or v7?** v7 is the v6 arm (same shape, reach and three-finger gripper) with safety and fit fixes made on 24 December. Print from v7. The v6 plates have a wrong bolt pattern on the shoulder pulley and elbow plates.

## Rules

- No powered joint until it is clamped to the bench, with the supply's current limit set and a hand on its switch.
- Nobody else within reach. Never a real face, only a marker.
- 12 V goes to STS3250 servos only. It damages an STS3215.
- Mains wiring is for a qualified electrician.
- The whole arm gets no power before a qualified engineer has checked it.

## Your laptop runs the arm (the Jetson comes later)

All computing runs on your Windows laptop until the arm works. The Jetson is a later purchase, and nothing up to and including the red cup test needs it. Each device plugs into the laptop by USB:

| Device | Laptop port | Needed from | Do you have it? |
|---|---|---|---|
| Servo adapter for the 12 V servos | USB, shows as a COM port | First powered day | Buy one, EUR 5.75 |
| ESP32 (angle sensor now, stop box later) | USB, shows as a COM port | Stage 1A tests | Yes. Your Freenove board should do for the bench tests with its camera taken off (not tested). The stop box in stage 3 needs an ESP32 WROOM board |
| Servo adapter for the 7.4 V servos | USB, shows as a COM port | Stage 4 | Yes, the one on your SO-101 |
| Wrist camera | USB, works as a webcam | Stage 7 | Not yet |
| Microphone and speaker board | USB | Stage 7 | Not yet; the laptop's own mic and speaker do for first tests |

- **Ports:** similar HP Pavilion Gaming 15 models have [three USB ports](https://support.hp.com/ee-en/document/c07953709), one of them USB-C. Count yours. Three are enough until stage 7. The full arm uses five devices, so buy a powered USB hub then, about EUR 27.50.
- **Keep on the laptop itself, not on a hub:** the ESP32 and the 12 V servo adapter.
- **Sleep off:** before any powered test, plug the laptop in and set Windows sleep to "Never". If the laptop sleeps, the stop box cuts servo power.
- **Speed:** object finding takes about half a second on a processor alone, measured on another computer. Vision, speech and the small language model together should take about 3 of your 4 GB of graphics memory. That is an estimate, so expect slower answers than on a Jetson until we measure it.

## Before day 1 (on your phone, about 1 hour)

- [ ] Go through the 12 checks in the [design review doc](https://claude.ai/artifact/8JonZb1jFhGRxTjY4dEac1) and set each verdict. The arm parts wait for this; the gearbox doesn't.
- [ ] Decide on the "order first" rows in the shopping list. The servo and the angle sensor take longest.
- [ ] Merge [PR 70](https://github.com/ricardoantoniocip-spec/cobot-teaching/pull/70), the arm software. It has only run on simulated servos.

## Day 1 (evening, 1.5 h): software and servo size

1. `git pull` in `C:\dev\cobot-teaching`, turn the `teach` venv on, go to `product\arm`, run `pip install -r requirements.txt`.
2. Practise with no hardware: `python -m robotonic_arm startup --fake --joints shoulder --ratio 7 --bench`. **Pass:** `ALL 7 STEPS PASSED`.
3. Same options with `bench ratio`, `bench backlash` and `bench stop` instead of `startup`. **Pass:** each ends in `PASS`.
4. Unplug the SO-101, take out its gripper servo (easiest to reach) and measure it with calipers. **Pass:** within 0.3 mm of 45.2 x 24.7 x 35 mm, shaft 12.5 mm off the body centre, horn holes on a 13.9 mm circle. **Fail:** send me the sizes before you print the cradle.

## Day 2 (evening, 1 h + printing): gear fit in PLA

1. Calibrate the A1 for PLA in Bambu Studio.
2. Print `sun`, one `planet` and `ring_housing` from project files `gearbox-ra1/120-servo/stl/`. Gears at 0.12 mm layers.
3. Turn the planet around the sun inside the ring. **Pass:** no tight spot all the way round. **Fail:** note where it binds. I change the clearance and you print again.

## Day 3 (evening, 1 h + printing): print the real gears

1. Calibrate the A1 for PETG.
2. Print `sun` and 3 x `planet` in PETG: 0.12 mm layers, 6 walls, 100 % infill, flat with the teeth upright. The normal nozzle is fine for plain PETG.
3. **Pass:** clean teeth, no strings or blobs, and the planet still turns freely in the PLA ring.

## Day 4 (evening, 1 h + printing): print the housing

1. Print `ring_housing`, `carrier_lower`, `carrier_upper`, `top_cap` and `servo_cradle` in PETG: 4 walls, 40 % infill. Spread them over two nights if needed.
2. Test-fit the servo from day 1 in the cradle, then put it back in the SO-101. **Pass:** it slides in by hand and its 4 screw holes line up.

## Day 5 (Saturday, 3 h): hole test and bench rig

1. Hardened hotend here? Fit it, dry the PETG-CF (65 °C, 8 h) and print the coupon in `arm-full-cad/v7/plates/fit-test/`. Not here yet? Do this step in week 2.
2. Press in the inserts and bearings you have. **Pass:** the insert doesn't spin when the screw is tight. Write down which bearing seat fits best.
3. Drill the test lever: aluminium bar 30 x 5 x 400 mm, 6 holes of 3.2 mm on a 32 mm circle at one end, hanging holes at 100, 200 and 300 mm from the centre of that circle.
4. Screw a plywood board to the bench with clamps. **Pass:** it doesn't move when you lean on it.

## Day 6 (Sunday, 3 h): build the gearbox, no power

1. Needs the small bearings, dowels and large bearing. Not here? Move this day; nothing else in week 1 depends on it.
2. Press two 683ZZ into each planet and the 3 dowels into `carrier_lower`. Assemble gears, carrier, ring and top cap, without the servo.
3. Turn it by hand, 10 turns each way. **Pass:** smooth, no click, no tight spot.
4. Hold the sun still and rock the output. **Pass:** you feel only a hint of play. The real limit (1 degree) is measured in stage 1A.

## Day 7 (1 h): decide

Stage 1A may start when all of these are true:

- [ ] Servo size matches the CAD (check the STS3250 too when it arrives)
- [ ] Gearbox turns smoothly by hand
- [ ] Bearings and inserts fit
- [ ] All four `--fake` runs passed

Send me the sizes, photos of the teeth and anything that failed.

## First powered day (when the STS3250 arrives)

1. Fit the servo in the gearbox and clamp it to the board, axis level. Nothing in the lever's swing, safety glasses on.
2. Lab supply at 12.0 V with a 1 A limit. Only this servo on the new 12 V adapter, jumpers on B (USB). Never put 12 V on the SO-101's adapter while its servos are connected.
3. `python -m robotonic_arm set-id --port COM6 --new 2`, then `startup --port COM6 --joints shoulder --ratio 7 --bench`. Use your own port number.
4. **Pass:** all steps pass and the lever moves slowly, the right way, with no jump. Then follow the stage 1A test table in the build book.
5. The ratio, play and power-off sag tests also need the ESP32 and the AS5600 angle sensor.

## From here to the red cup

| Step | What it proves | Rough time |
|---|---|---|
| Week 1 (this plan) | Prints fit, gears turn | 1 week |
| 1A: gearbox with servo | Holds 2 kg at 300 mm, measured play and power-off sag | about 1 week after the servo arrives |
| 1B: full shoulder | Belt, springs, 500 cycles | about 2 weeks |
| 2 to 5: elbow, power and stop chain, assembly, gripper | Each part alone | about 4 to 6 weeks |
| Engineer check | Permission to power the whole arm | not known, nobody contacted yet |
| 6 and 7: full arm, camera, voice | Stop, sag and speed tests, then the red cup to a marker | after that |

The times are estimates at 10 to 15 hours a week. The red cup on this arm is therefore March at the earliest.

## Shopping list (25 Dec 2026, nothing ordered)

Prices were looked up from 23 to 25 December. "Not checked" means I could not confirm a price.

| What | For | Price incl. VAT | Where |
|---|---|---|---|
| **Order first:** 1 x Feetech STS3250-C002, 12 V (a second as spare if you like) | First powered day | EUR 93.45 each | [OpenELAB](https://openelab.io/products/feetech-sts3250-c002-servo-12v), sold out, pre-order; shipping restarts 7 Jan |
| **Order first:** 2 x AS5600 angle sensor with magnet | Stage 1A | EUR 3.00 each | [TinyTronics](https://www.tinytronics.nl/nl/sensoren/magnetisch-veld/as5600-magnetische-hoeksensor-encoder-module), out of stock, 2-4 weeks |
| 1 x Waveshare Bus Servo Adapter (A), takes 12 V | First powered day | EUR 5.75 | [TinyTronics](https://www.tinytronics.nl/en/mechanics-and-actuators/motor-controllers-and-drivers/servomotor-controllers/waveshare-serial-bus-servo-adapter-(a)), in stock in Eindhoven |
| 8 x 683ZZ bearing (3 x 7 x 3 mm), 3 dowel pins 3 x 30 mm | Day 6 | not checked | bearing shop |
| 1 x 6810-2RS bearing (50 x 65 x 7 mm) | Day 6 | EUR 65.09 at [RS](https://nl.rs-online.com/web/p/ball-bearings/0148762), 8 in stock | look for a cheaper one first; it is also sold as 61810 |
| PETG 1 kg, PETG-CF 1 kg, M2/M3 screws and inserts | Days 3-6 | not checked | what you have, or a webshop |
| Hardened 0.4 mm hotend, **A1 series** | Day 5 | about EUR 20, not confirmed | Bambu store. X1 and P1 hotends don't fit |
| Lab supply 0-30 V, 5 A or more | First powered day | about EUR 127 (5 A) or EUR 168 (10 A) | [Kiwi 5 A](https://www.kiwi-electronics.com/nl/dc-labvoeding-1-kanaals-0-30v-0-5a-20613), [Kiwi 10 A](https://www.kiwi-electronics.com/nl/dc-lab-voeding-met-lcd-display-0-30-vdc-0-10-a-11357), both out of stock |
| Aluminium bar 30 x 5 x 400 mm, plywood, clamps | Day 5 | not checked | hardware store |

Skip the EUR 5.50 emergency stop from the earlier list. The Kimmy arm needs one with two safety contacts, and that comes with the power box in stage 3.

Leave the belts, springs, other servos, power supply and camera until the shoulder has passed.

**Buy later, for the laptop setup:** a powered USB hub with 4 ports before stage 7, for example the [Nedis hub](https://www.123inkt.nl/Nedis-USB-hub-met-externe-voeding-zwart-4-poorts-UHUBU3420BK-i115395.html) at EUR 27.50. Check that its power adapter is in the box.

**Buy last:** the Jetson (about EUR 470, out of stock when checked on 22-23 December), once the arm runs on the laptop. The same USB plugs then move over to it. The 19 V converter in the build book is also only for the Jetson.
