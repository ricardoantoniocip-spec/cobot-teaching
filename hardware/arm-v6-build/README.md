<!-- Copy of the Claude Doc https://claude.ai/artifact/XGnvSeiJ8U7PSZ6tXmMkR4 (edit the doc first; this file can lag) -->
# Kimmy arm v6 build book

Dec 23, 2026 · @Ricardo Cipriano

Build one shoulder joint on the bench first and test it hard. Build the rest of the arm only after it passes, after your own design check, and after a qualified engineer has looked at it.

## At a glance

Each stage ends in a test. Don’t start the next stage until that test passes. A failed test isn’t wasted: it becomes a line in the redesign spec.

| # | Stage | You need | Gate (must pass to go on) | Status |
| --- | --- | --- | --- | --- |
| 0 | Get ready | What you own now, plus a hardened hotend | Servos measured, fit-test prints fit | Not started |
| 1A | Shoulder gearbox alone | 1 STS3250, RA-1 prints, bearings | Ratio, backlash ≤ 1°, 5 min hold, power-off sag | Not started |
| 1B | Full shoulder, belt + springs | v6 shoulder prints, belt, springs | Sag test, 500 cycles, no belt skip | Not started |
| 2 | Elbow joint | 2nd STS3250, 2nd RA-1 | Same tests at elbow loads | Not started |
| 3 | Power board + stop chain | Brick, bucks, relay, timer, e-stop | Every rail and stop check, no servos connected | Not started |
| 4 | Base, arm, wrist assembled | All structure prints, wave 3 parts | Each joint moves by hand through its range, no cable pull | Not started |
| 5 | Gripper alone | g3 prints, 1 STS3215 | Grip force under cap, cup and fork hold | Not started |
| — | **Qualified engineer check** | Review pack + your bench data | Their sign-off on power, stop and structure | Not started |
| 6 | Full arm, first power | Everything, clamped to the table | One joint at a time, whole-arm sag test, stop distance | Not started |
| 7 | Camera, ToF, Kimmy audio | Wave 4 parts | Twin and real arm agree within 10 mm | Not started |

Rough time at 10 to 15 hours a week: stage 0 and 1A about 2 weeks, 1B about 2 weeks, 2 to 5 about 4 to 6 weeks. These are my estimates, not measured.

## What must wait

v6 is a planning design. Nobody has built it, and the stress numbers are estimates on single parts. Stage 0 and stage 1 can go ahead now because they make the data the reviewer needs. You work alone at low power, with the joint clamped to the bench.

| Step | Waits for | Why |
| --- | --- | --- |
| Order wave 2 and print the rest of the structure | Your own check of the 12 points in the [v6 review doc](https://claude.ai/artifact/8JonZb1jFhGRxTjY4dEac1) **and** stage 1 passing | The shoulder results may change the design (brake, gear material, spring size). Printing \~2.5 kg of PETG-CF first could waste it. |
| Print the rest of the arm | v7 print plates (coming from the CAD thread) | v7 corrects the RA-1 bolt pattern, adds belt covers, makes the base plate fit the A1 and adds the safety changes. v4 plates have the old gripper and base. |
| Connect the 24 V brick to the full arm (stage 6) | A qualified engineer’s check of the [design review pack](https://claude.ai/artifact/HAw5HKget6U65M8tD31BJw), wiring and stop chain | 280 W, six servos and a 55 N·m stall at the shoulder. A wiring or stop mistake can hurt someone. |
| Anyone other than you within reach of the moving arm | That same check, plus stage 6 passing | Reach is about 0.58 m. Keep everyone else outside it. |
| Anything near a face, the “mouth” task on a person | Engineer check, a risk file, and the medical device route ([regulatory plan](https://claude.ai/artifact/9Aacy6dJtxfKSL1V9xJYbo)) | Use the mouth marker only, never a real face. |
| Wheelchair mount, chair power | A seating technician fits the bracket, and the chair’s dealer fits the power lead | Every chair is different, and chair batteries are high current. |

Rules for every stage:

- Wear safety glasses whenever springs or cords are loaded. A 1.7 N/mm spring at 75 mm stretch holds about 130 N.
- Clamp the base or rig to the table. The printed arm tips over without clamps.
- Keep your fingers out of the belts and gears while power is on.
- Never wire mains yourself. v7 puts a medical power supply inside the control box, fed from a filtered IEC inlet. That mains side must be wired or checked by a qualified electrician before it’s plugged in. Until then, run the bench on a lab supply.
- Never put 12 V on an STS3215. Only the STS3250s run on 12 V.

## Stage 0: get ready

This stage costs almost nothing, and you can do it the week you’re back from Madeira.

- [ ] **Measure an STS3215** from your SO-101 with calipers. The CAD assumes a body of 45.2 × 24.7 × 35 mm, the shaft 12.5 mm off the body centre, horn holes on a 13.9 mm circle, and 4 × M2 on the top face. If anything is off by more than 0.3 mm, the servo pockets need changing before you print. Repeat this on the first STS3250 when it arrives.
- [ ] **Fit the hardened-steel hotend on the A1.** On the A1 this is a whole hotend swap, not just a nozzle. PETG-CF wears a brass nozzle out in a few hundred grams.
- [ ] **Run the A1 calibrations** (flow dynamics, plus a flow-rate test in Bambu Studio) for each filament: PLA, PETG, PETG-CF and TPU.
- [ ] **Fit test in PLA:** print the RA-1 `sun`, one `planet` and the `ring_housing` from project files `gearbox-ra1/120-servo/stl/`. The planet should turn round the sun inside the ring with no tight spot. A 683ZZ should press into the planet by hand or with a vise, and not fall out.
- [ ] **Insert test:** print a small block with M3, M4 and M5 holes in PETG-CF. Use the v6 fit-test coupon (arm-full-cad/v6/plates/, fit-test folder): 6810 seats at 65.0 and 65.2 mm, 6802 seats at 24.0 and 24.2 mm, a 61816 section and insert holes. Note which seat size fits best and tell the CAD thread. Press heat-set inserts at about 240 °C, then screw in and tighten firmly. Pass: the insert doesn’t spin or pull out.
- [ ] **Bench power:** a lab supply with a current limit (0-30 V, 10 A) is the safest way to run one servo. It shows the current, and it cuts off before anything burns. A plain 12 V 10 A supply with an 8 A inline fuse also works.
- [ ] **Bus adapter:** check that your Waveshare-style board is rated for 12 V. If it isn’t, use a 12 V-rated one for the STS3250. Keep the jumpers on B (USB) as on COM4.
- [ ] **Software:** in the `C:\dev\venvs\teach` venv, check that LeRobot lists `sts3250` in `lerobot/motors/feetech/tables.py`. Have `hardware/so101/motor_setup.py` ready to set IDs. The bench test programs come from the thread [Write the arm start-up software](#cmsg_01Hd4cw4g6Pjwn8Ck1JbJtArHi8Ja5ZzVjVk21QFZw7oRs).
- [ ] **In parallel:** go through the 12 checks in the [v6 review doc](https://claude.ai/artifact/8JonZb1jFhGRxTjY4dEac1) and set each verdict.

**Gate:** servo sizes match the CAD, the PLA gears turn freely, bearings and inserts fit.

## What to order and when

Order in four waves, so money only goes out once the stage before has passed. Nothing has been ordered. Shops and prices come from the [pricing doc](https://claude.ai/artifact/8pBU3Cu8B5ZsRCTB2KctMW), checked 22-23 Dec. Lead times marked “est.” are my guesses. Expect slow shipping until about 4 Jan.

### Wave 1: shoulder bench (order as soon as you’re back)

| Part | Qty | Where | Lead time |
| --- | --- | --- | --- |
| Feetech STS3250-C002, 12 V | 2 (1 + spare) | OpenELAB EUR 93.45, or a Feetech AliExpress store USD 48-55 | OpenELAB pre-order ships from 7 Jan. AliExpress 2-4 weeks. **Longest lead time: order first.** |
| 6810-2RS bearing (50 × 65 × 7) | 3 (1 RA-1 top cap + 2 shoulder housing) | Simply Bearings or a local bearing shop | est. 3-7 days |
| 683ZZ bearing (3 × 7 × 3) | 8 (6 + 2 spare) | same | est. 3-7 days |
| 3 mm steel dowel pin, 30 mm | 3 | same, or a webshop | est. 3-7 days |
| HTD 500-5M-20 belt (100 teeth, 20 mm wide) | 1 | Klium.nl | est. 2-4 days |
| AS5600 board + 6 × 2.5 mm diametric magnet | 2 | Tinytronics, Eindhoven (pick up) | same day |
| Extension spring \~1.7 N/mm, 25-75 mm stretch, \~130 N max | 2 | Tevema or Lee Spring catalogue | est. 1 week |
| Dyneema 2 mm cord, 2 × 624ZZ, M4 pins | 1 set | webshop / hardware store | est. 3-5 days |
| Heat-set inserts M3/M4/M5, cap screws M2-M5 kit, plus M5 × 60 (4), M3 × 40 (6), M3 × 35 (3), M3 × 20 (12) | 1 kit | webshop | est. 3-5 days |
| A1 hardened-steel hotend | 1 | Bambu EU store, \~EUR 20 | est. 1 week |
| PETG-CF 1 kg, PETG 1 kg | 1 each | Bambu EU store | est. 1 week |
| Lab supply 0-30 V 10 A (if you don’t have one), luggage scale | 1 each | webshop | est. 2-5 days |

### Wave 2: elbow and wrist (after stage 1 passes and your design check)

- 2 more STS3250 (elbow and wrist pitch). Four in total, counting the spare.
- For the elbow RA-1: 1 × 6810, 6 × 683ZZ, 3 dowels.
- HTD 240-3M-15 belt (wrist), 2 × 6802 (wrist yoke), 2 × 6805 (pivot caps), 1 × 61816 (base turntable).
- About 1.5 kg more PETG-CF, TPU 95A (finger pads), teal PETG for the light ring.

### Wave 3: power, safety and control (before stage 3)

- v7 changes this wave: a medical-rated power supply inside the box with a filtered IEC inlet (replaces the GST280A24 brick), two monitored relays, an ISO 13850 e-stop, a separate 4-pin power cable to the base, and 18 AWG power pairs. Take the exact parts from the v7 Build it list, and have the pricing thread re-price them before you order.
- 3 × XL4016 buck (12 V, 7.4 V, plus 19 V only if you add the Jetson), fuse holders + fuses 12 / 8 / 8 / 3 / 2 A, rocker switch.
- **2 relay modules with opto drivers and read-back, 24 V off-delay timer relay, 22 mm ISO 13850 e-stop (red on yellow, latching, positive-opening NC contacts)**, 3.5 mm jack + hand stop (NC).
- ESP32 DevKit **WROOM** (not WROVER), second bus adapter, 12-pin round cable + sockets, 18 AWG silicone wire, 24 AWG 4-core shielded cable, pogo pins.
- Tinytronics stocks the relay, e-stop, XL4016 and AS5600.

### Wave 4: sensors and Kimmy (after stage 6)

- Seeed OV9732 wrist camera, VL53L5CX ToF (Pololu 3417), WS2812B strip.
- ReSpeaker XVF3800 (OpenELAB sold out 21 Dec, so try Seeed direct), 40 mm 4 Ω speaker, 16 mm mute button, USB-C panel lead.
- Jetson Orin Nano Super last. It’s out of stock in NL and costs about EUR 470. Use the laptop until then.

## Printing on the A1

Print the RA-1 gearbox first: its files exist now. The arm parts are in project files arm-full-cad/v7/plates/ (the v6 plates are superseded; the fit-test coupon and gripper are unchanged). The base plate is now laser-cut 6 mm aluminium, not printed (files in laser-cut/). The control box and lid are now flame-retardant PC, which the open A1 can’t print: use a print service, or a metal box. Walls and infill below are the CAD’s values. Bambu Studio shows the time and grams for each plate.

### Settings per material

| Material | Nozzle | Bed / plate | Dry before | Notes |
| --- | --- | --- | --- | --- |
| PETG-CF (structure) | 240-270 °C, hardened 0.4 mm | 65-75 °C, textured PEI + glue stick | 65 °C, 8 h | Fan 0-60 %, under 200 mm/s ([Bambu data sheet](https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PETG-CF_Technical_Data_Sheet.pdf)). Use the “Bambu PETG-CF” profile. |
| PETG (gears, shells, covers) | Bambu PETG profile | 70 °C, textured PEI | 65 °C, \~6 h if it strings | Gears at 0.12 mm layers |
| TPU 95A (finger pads) | Bambu TPU profile | textured PEI | if it pops | Feed directly, not through the AMS lite. Print slowly. |
| PLA (fit tests, jigs) | default | default | no | Fit tests only, never load-bearing |

Layer height is 0.2 mm unless the table says otherwise. Use 0.12 mm for every gear and pinion. No supports, unless Bambu Studio flags an overhang on the plate.

### Print order

1. Stage 0 fit test (PLA): RA-1 `sun`, one `planet`, `ring_housing`.
2. Stage 1A, RA-1 shoulder gearbox in PETG, from `gearbox-ra1/120-servo/stl/`:
   - `sun`, `planet` × 3: 0.12 mm layers, 6 walls, 100 % infill, flat with the teeth upright.
   - `ring_housing`, `servo_cradle`, `carrier_lower`, `carrier_upper`, `top_cap`: 4 walls, 40 % gyroid.
3. Stage 1B, v6 shoulder in PETG-CF (needs the v6 export): `turret`, `gearbox_pod`, `shoulder_bearing`, `pivot_cap` × 2, `fork_plate` L + R (shoulder), `pulley` 30T, `pulley_spoked` 60T, `upper_beam`.
4. Stage 2: second RA-1 (elbow), `fork_plate` L + R (elbow), `forearm_beam`.
5. Also print in PETG: shoulder\_guard and wrist\_guard (belt covers, stages 1B and 4), servo\_pillar (stage 4). Stage 4: `wrist_yoke`, `wrist_pin` × 2, wrist pulleys 20T + 60T, `tool_flange`, `camera_pod`, `base_plate`, `base_shell`, `yaw_gear`, `pinion`, light ring, `control_box`, `control_lid`.
6. Stage 5: gripper `g3_*` parts and the TPU pads.

### Per part (v6 CAD values)

| Part | Material | Walls | Infill | Orientation |
| --- | --- | --- | --- | --- |
| turret | PETG-CF | 6 | 70 % | as exported |
| gearbox\_pod | PETG-CF | 6 | 70 % | as exported |
| upper\_beam | PETG-CF | 6 | 60 % | lying on a plate face, so bending runs along the layers |
| fork\_plate (× 4) | PETG-CF | 5 | 60 % | flat |
| base\_plate | PETG-CF | 5 | 100 % | flat |
| tool\_flange | PETG-CF | 5 | 60 % | as exported |
| wrist\_pin (× 2) | PETG-CF | 6 | 100 % | standing |
| pulley 30T, 20T, 60T wrist | PETG-CF | 4 | 60 % | on the hub face, teeth upright |
| pulley\_spoked 60T | PETG-CF | 4 | 60 % | on the hub face |
| pivot\_cap (× 2) | PETG-CF | 4 | 50 % | flat |
| shoulder\_bearing, wrist\_yoke | PETG-CF | 4 | 40 % | as exported |
| forearm\_beam | PETG-CF | 4 | 30 % | as exported |
| camera\_pod | PETG-CF | 3 | 20 % | as exported |
| g3\_finger\_pair, g3\_thumb | PETG-CF | 6 | 60 % | standing on the gear, so the fingers lie in the layers |
| g3\_palm | PETG-CF | 3 | 25 % | as exported |
| g3\_guard / g3\_cover | PETG-CF | 3 | 40 % / 30 % | as exported |
| yaw\_gear | PETG | 4 | 60 % | flat, 0.12 mm |
| pinion, g3\_pinion | PETG | 4 | 100 % | flat, 0.12 mm |
| base\_shell, control\_box | PETG | 3 | 15 % | open side up |
| control\_lid | PETG | 3 | 20 % | flat |
| g3\_pad (× 3) | TPU 95A | 3 | 30 % | flat |

After printing, press all heat-set inserts before you assemble. Check each printed pulley by test-fitting its belt: teeth that bind or skip mean reprint.

## Stage 1A: shoulder gearbox on the bench

One STS3250 inside one RA-1 (1:7) drives a lever with weights on it. This tests the printed gears before anything else depends on them.

### Build the rig

1. Before fitting the servo, assemble the gears by hand (RA-1 steps 3-5 in `hardware/gearbox/README.md`). Turn the carrier by hand. **Pass:** smooth all the way round, no tight spot.
2. Fit the servo: push it up into `servo_cradle`, fix it with 4 × M2 × 6, then screw `sun` onto the horn (4 × M3 × 10 self-tapping). Bolt on `ring_housing` (6 × M3 × 40), the carrier, then `top_cap` with its 6810.
3. Clamp the gearbox to a plywood board with the axis level, so the lever swings up and down like the shoulder.
4. Lever: an aluminium flat bar, 30 × 5 × 400 mm. Drill 6 × 3.2 mm holes on a 32 mm circle, the first at 30°, at one end. That’s the RA-1 output pattern: 6 × Ø2.5 mm holes, 8 mm deep, on its Ø50 mm hub. Fix the bar with M3 self-tapping screws, no more than 8 mm into the hub. A paper template is fine, plus hanging holes at 100, 200 and 300 mm. Torque (N·m) = kg × 9.81 × metres from the axis. 1 kg at 300 mm = 2.9 N·m. The bar itself adds about 0.3 N·m.
5. Glue the AS5600 magnet on the lever’s outer face, exactly on the axis. Hold the AS5600 board 1-3 mm from it on a bracket clamped to the board. Wire it to the ESP32 with 3.3 V, ground, and the AS5600’s analog OUT to GPIO32 (the elbow’s goes to GPIO33). Flash hardware/esp32/arm\_safety.

### Wiring checks before power

- [ ] Supply off. Set it to 12.0 V with a 1 A current limit for the first run. Raise it to 5 A only for the hold and sag tests.
- [ ] Multimeter on the adapter’s power terminals: + is + (red), and no short between + and ground.
- [ ] Only this servo on the bus. Laptop USB to the adapter. ESP32 and adapter share ground.
- [ ] Plain 12 V supply instead of a lab supply: 8 A blade fuse in the + lead.
- [ ] Nothing in the lever’s swing, safety glasses on.

### Tests

Run from `product/arm`: `python -m robotonic_arm <command> --port COM6 --joints shoulder --ratio 7` --bench (add `--box COM5` for the ESP32). Logs go to `product/arm/logs/`, each with a pass/fail summary. Command names are from [Write the arm start-up software](#cmsg_01Hd4cw4g6Pjwn8Ck1JbJtArHi8Ja5ZzVjVk21QFZw7oRs) (final in PR 70, full table in product/arm/README.md). Add --fake to try any command at the desk first.

| Test | Command | Load | Pass |
| --- | --- | --- | --- |
| Find the servo | `scan`, then `set-id --new 2` | none | Reads as STS3250 at \~12 V, ID 2 |
| Zero and direction | `calibrate` | none | Lever up = positive angle |
| Ratio | `bench ratio` | none | Measured 1:7 within ± 1 % |
| Backlash | `bench backlash` | none | ≤ 1.0° at the output (5 mm at 300 mm) |
| Sweep | `bench sweep` | lever only | Smooth, no current spikes over 2× average, < 10 °C rise in 10 min |
| Hold | `bench hold --minutes 5 --deg 45` | 2 kg at 300 mm (5.9 N·m) | Encoder stays within 0.5° of goal, servo < 60 °C (stop at 65 °C), no cracking noise |
| Torque cap | `bench torque-cap` | push with a luggage scale | Force × distance within ± 20 % of the set cap |
| **Power-off sag** | `bench sag --seconds 60` | 1 kg, then 2 kg, at 300 mm, lever level | 1 kg: ≤ 2° drop in 60 s. 2 kg: record it. |
| Stop distance | `bench stop` | 1 kg at 300 mm | Needs the ESP32 box. If it isn’t built yet, do it in 1B. |

For the sag test, the program holds the lever level, then you cut the 12 V (switch the supply off, or pull the hand stop if the box is built). The AS5600 logs the angle for 60 s. Keep your hand under the weight.

Afterwards, open the gearbox. **Pass:** no white stress marks, melting or worn tips on the teeth.

**If it fails:** backlash over 1° means tighter `backlash`/`clearance` in `cad/ra1_120.py`, or the printed cycloidal plan B. Heat or tooth wear means a PETG-CF ring or nylon gears. If the 1 kg sag fails, a brake or a self-locking stage goes on the redesign list.

## Stage 1B: full shoulder with belt and springs

Now the real v6 shoulder: turret, gearbox pod, 1:2 belt (1:14 overall), bearing housing, both shoulder plates, the upper arm and the balance springs. Weights hang on the elbow ring in place of the rest of the arm.

### Build

1. Clamp the `turret` to the board by its pedestal. The base isn’t needed yet.
2. Press the two 6810s into `shoulder_bearing` and fit it in the turret. Screw on the `pivot_cap`.
3. Bolt `gearbox_pod` to the back of the turret (4 × M5 × 60 into inserts), loose for now. Move the RA-1 from 1A into the pod.
4. Bolt the 30T `pulley` to the RA-1 output (no set screw). In v6 the pulley and fork plate holes (40 mm circle) don't match the real RA-1 hub (32 mm circle), so use the v7 plates for this stage. Bolt the 60T `pulley_spoked` to the outside of the left shoulder plate with 6 × M3 × 20.
5. Assemble left plate, `upper_beam`, right plate (3 × M4 per plate, 8 mm deep inserts).
6. Loop the 500-5M-20 belt over both pulleys. Slide the pod back to tension it, then tighten the 4 M5s. Rule of thumb: you can twist the long span about 90° by hand, and no further.
7. Springs: Dyneema cord from each spring over the turret pulley (70 mm from the axis) to the plate pin (30 mm from the axis). **The spring anchor under the pod isn’t drawn in the CAD yet.** Make a temporary anchor and note where it ended up. Safety glasses on.
8. Magnet on the free-side pivot cap, AS5600 on a bracket fixed to the turret.
9. Paint-pen mark across the belt and both pulleys.

The elbow axis is about 200 mm from the shoulder axis (check on your print). Loads hang there:

- **L1 = 3 kg** ≈ the arm’s own weight (5.9 N·m with the upper arm level).
- **L2 = 5.5 kg** ≈ own weight plus 1 kg in the hand (10.8 N·m).
- **L3 = 7.5 kg** ≈ a spring has broken while carrying 1 kg (14.7 N·m). Short tests only, springs off.

Water bottles in a bag work well. The rated torque at 1:14 is about 16.7 N·m.

### Wiring checks before power

Same as 1A, plus: the AS5600 lead is tied clear of the belt, and the servo lead has slack through the full -30° to 90° swing. Move it by hand once with power off (the servo resists, so turn slowly at the plate, never at the belt).

### Tests

Same commands as 1A, without `--ratio 7`. The shoulder default is 1:14.

| Test | Command | Load | Pass |
| --- | --- | --- | --- |
| Ratio | `bench ratio` | none | 1:14 within ± 1 % |
| Backlash | `bench backlash` | none | ≤ 1.0° at the joint (3.5 mm at the elbow ring) |
| Spring balance | `bench hold --minutes 1 --deg 45`, springs on, then off | L1 | Servo load with springs is under half the load without |
| Hold | `bench hold --minutes 5 --deg 45` | L2, springs on | Within 0.5° of goal, servo < 60 °C |
| **Power-off sag, own weight** | `bench sag --seconds 60` at 45°, then at 90° | L1, springs on | ≤ 2° drop in 60 s |
| **Power-off sag, with payload** | `bench sag --seconds 60` | L2, springs on | Record. Never faster than 5°/s. A drop over 10° goes on the redesign list (brake). |
| **Power-off sag, spring broken** | `bench sag --seconds 60` | L1, springs off | Record only: this is what happens if a spring fails |
| Power back on | `startup` | L1 | Arm moves < 1° when torque comes back on |
| Belt skip | `bench hold --minutes 0.2 --deg 90` | L3, springs off | Paint marks still line up, encoder and servo agree within 1° |
| Stop distance | `bench stop` at 25°/s | L2 | Stops within 5° |
| Endurance | `bench endurance --cycles 500 --from -30 --to 90 --speed 15` | L2, springs on | Backlash grows < 0.3°, servo < 60 °C, belt tension unchanged |

Afterwards, check the turret, pod, plates and pulley teeth for white stress marks or cracks.

**Keep every log.** The sag, hold and endurance logs are the most useful thing you can hand the reviewing engineer. They replace guesses in the design review pack with measurements.

**If it fails:** belt skip means aluminium pulleys or a wider belt. Sag with payload means a brake, worm stage or stronger springs. Weak springs or a moving anchor mean redrawing the spring routing in CAD.

## Stage 2: elbow joint

The elbow is a second RA-1 at 1:7, sitting directly in the upper arm’s elbow ring, with **no spring**. That makes its power-off sag test the one most likely to fail.

1. Build the second RA-1 exactly as in 1A (STS3250, ID 3). Rerun the 1A ratio, backlash and sweep tests on the plywood rig with `--joints elbow`.
2. Fit it in `upper_beam` from the -Y side, with the `pivot_cap` on +Y. Bolt on the elbow `fork_plate` L + R and the `forearm_beam`, without the wrist servo for now.
3. Clamp the upper arm level in the 1B rig, or vertical if the shoulder stage is still bolted up. Hang weights on the forearm 300 mm from the elbow axis.

Loads at 300 mm: **E1 = 0.8 kg** (2.4 N·m, about the forearm and hand’s own weight) and **E2 = 2 kg** (5.9 N·m, own weight plus 1 kg). The rated torque at 1:7 is about 8.8 N·m.

| Test | Command | Load | Pass |
| --- | --- | --- | --- |
| Ratio, backlash | `bench ratio`, `bench backlash` | none | 1:7 ± 1 %, ≤ 1.0° |
| Hold | `bench hold --minutes 5 --deg 0` (forearm level) | E2 | Within 0.5°, servo < 60 °C |
| **Power-off sag** | `bench sag --seconds 60` | E1, then E2 | E1: ≤ 2° in 60 s. E2: record, never faster than 5°/s. |
| Endurance | `bench endurance --cycles 500 --from -120 --to 30 --speed 20` | E2 | Backlash grows < 0.3°, < 60 °C |

**If the E1 sag fails:** the elbow needs a balance spring or a brake before the arm goes anywhere near a person. That’s a CAD change, so stop and redesign before stage 4.

## Stage 3: power board and stop chain, no servos

Build the controller box electronics on the bench and prove every rail and every stop path, **with no servo connected**. Follow `the v7` Build it tab of the [CAD](https://claude.ai/artifact/Tp45Zq8BMQJfR29z5naDyj). In place of the servos, use a 12 V 21 W car bulb on each servo rail: it shows at a glance when the rail is live.

### Before mains is plugged in

- [ ] Continuity: each fuse holder is in the right rail (12 A main, 8 A on 12 V, 8 A on 7.4 V, 3 A on 19 V, 2 A on 5 V).
- [ ] No short: the meter beeper stays silent between every rail and ground, and between rails.
- [ ] The relay sits on the 24 V line ahead of the 12 V and 7.4 V bucks. Pins as in hardware/esp32/arm\_safety (these replace the v4 diagram): relays on GPIO27 and GPIO4, relay read-back on GPIO18, rail sense on 36/39/35. The ESP32 drives the relay modules’ inputs, never a coil.
- [ ] E-stop: contact 1 in series with the off-delay timer supply, contact 2 to GPIO34 with a 10 kΩ pull-up.
- [ ] Hand-stop loop runs through the 3.5 mm plug. Pulling the plug opens it.
- [ ] The servo bus runs on the USB bus adapters, not the ESP32. The ESP32 is a WROOM.
- [ ] Mains side (IEC inlet, filter, medical PSU) wired or checked by a qualified electrician, protective earth tested. You don’t touch it.

### Set the bucks first

With the e-stop pressed and the bucks’ outputs disconnected, power up and set each buck with the meter: **12.0 V, 7.4 V** (and 19 V only if a Jetson is fitted). Then power off, connect the outputs and the bulbs.

### Checks

Run `python -m robotonic_arm box-check --box COM5` with nothing on the servo bus.

| Check | Pass |
| --- | --- |
| Rails at no load | 12.0 ± 0.2 V, 7.4 ± 0.1 V, 5.0 ± 0.25 V |
| Rails with bulbs on | Drop under 0.3 V |
| Power on with the e-stop pressed | Servo-rail bulbs stay off |
| Release e-stop | Bulbs light only once the ESP32 enables the relay |
| Press e-stop | ESP32 sees it on GPIO34 at once, bulbs go out 0.4-0.8 s later (box-check’s relay read-back, plus a phone slow-motion video) |
| Pull the hand-stop plug | Same as the e-stop |
| Unplug the ESP32 USB while running (a hung ESP32) | Heartbeat lost: bulbs go out within 0.4 s, and the e-stop still cuts them |
| 15 min with bulbs on | Bucks and relay cool enough to hold a finger on (< 60 °C) |

**Gate:** every row passes. This stop chain is what the qualified engineer must check before stage 6.

## Stage 4: base, arm and wrist assembled

Follow the order in the CAD’s Build it tab (also shown in the assembly video `arm-full-cad/v6/kimmy-arm-assembly.mp4`). Leave the Kimmy audio parts for stage 7.

1. Press inserts into every printed part first.
2. Base shell, then the e-stop in the back wall, then the light ring strip in its groove.
3. Press the 61816 into the shell top and drop the turret in. Turn it over and screw on `yaw_gear`.
4. Base servo STS3215, **ID 1**, set to the middle position before fitting the 14-tooth pinion. Screw it to the plate pillar.
5. Wire the base to the back of the 12-pin socket. Push the arm cable up through the turret hub. Close the base: the pinion meets the ring gear, then screw the plate on from below.
6. Fit the controller box from stage 3. Join it to the base with the 12-pin cable.
7. Move the shoulder (1B) and the elbow (2) onto the turret.
8. Forearm: wrist STS3250, **ID 4**, in its pocket from +Y. 20T pulley on the horn with 4 × M2 × 16, then the elbow plates.
9. Wrist: a 6802 in each yoke cheek, slide the yoke on, glue the two printed pins in. 60T pulley on the outer cheek (4 × M3), then the 240-3M-15 belt.
10. Roll STS3215, **ID 5**. Then the tool flange and camera pod, with the camera itself in stage 7.
11. Run the arm cable: turret side hole, behind the shoulder plate, upper arm, forearm, wrist, flange. Leave a loose loop at every joint.

**Gate:** before each servo’s pulley or pinion is bolted on, swing that joint by hand through its full range: shoulder -35° to 100°, elbow -140° to 38°, wrist ±100°, roll ±170°. Nothing rubs and no cable goes tight. Then tie the cables.

### Wire gauge and strain relief

Each wire must carry at least the current its fuse lets through. Sizes are for short runs of silicone wire inside the box and arm. They’re my proposal, for the engineer to confirm.

| Circuit | Max current (fuse) | Wire | Note |
| --- | --- | --- | --- |
| 24 V inlet, main fuse, switch, relay, buck inputs | 12 A | 16 AWG (1.3 mm²) | The BOM says 18 AWG: buy 16 AWG for this run |
| 12 V rail to the bus board | 8 A | 18 AWG (0.8 mm²) |  |
| **12 V and ground up the arm** (3 × STS3250) | 8 A | 18 AWG pair | **Change:** the BOM’s 4-core 24 AWG cable is rated only about 2-3 A. Use 24 AWG for data only, plus a separate 18 AWG power pair. |
| 7.4 V rail and up the arm (3 × STS3215) | 8 A | 18 AWG | Same: separate power pair |
| 19 V Jetson | 3 A | 20 AWG | Only with a Jetson |
| 5 V ESP32 and light ring | 2 A | 22 AWG |  |
| Servo data, AS5600, e-stop sense, hand stop, ToF | < 0.1 A | 24-26 AWG, shielded for the bus |  |

Strain relief:

- A cable tie to a printed tie point on **both sides of every joint**, so the loop between them takes all the movement and the connectors take none.
- Loops no tighter than 10 × the cable diameter. Spiral wrap wherever a cable passes a printed edge.
- Cable glands or clamps where the 24 V lead, the 12-pin cable and the camera USB enter the box and the base.
- After stage 6, run 1,000 full-range cycles, then check every loop for chafing.

The arm cable change has been passed to the CAD thread.

## Stage 5: gripper alone

Build and test the three-finger gripper on the bench before it goes on the arm.

1. STS3215, **ID 6**, in the middle position, onto its ledges through the open front. 12-tooth pinion on the horn, front cover on.
2. Thumb in from the front at its cup position (38.5°), then the finger pair from the front-left so the gears mesh.
3. Turn the palm over, push the two 4 mm pivot pins up through the knuckles, and screw the gear guard on underneath (2 × M2.5). Glue on the TPU pads.
4. Bench power at **7.4 V**, never 12 V, for this servo.

| Test | Command / method | Pass |
| --- | --- | --- |
| Full travel | open to -6°, close to 55° | No rubbing, the thumb passes between the fingers |
| Grip force | `bench grip-force` --joints grip, fingertip on a kitchen scale | ≤ 15 N at the 0.5 N·m cap (the fingers were stress-tested at 15 N, factor only 2.0) |
| Real objects | by hand in the teach mode | Holds an 80 mm cup with 300 g of water, a fork, a phone |
| Cycles | 200 open/close at the cap | No cracks or white marks at the finger roots |
| Quick change | click on, press both buttons, off | Latches every time. All 5 pogo contacts read on the meter. |

## Safety tests with written results

These come from the [standards gap list](https://github.com/ricardoantoniocip-spec/cobot-teaching/pull/68) (`docs/compliance/standards-gap-analysis.md`). Write the measured value and date in the Result column, and keep the log or video. Pass limits marked “proposal” are my reading of the standards from public summaries. The engineer or a test lab must confirm them.

| # | Test | When | Method | Pass | Result |
| --- | --- | --- | --- | --- | --- |
| S1 | Power-off sag, 1 kg at full reach | Stage 6, **before anyone sits near the arm** | Arm stretched, 1 kg in the gripper, `bench sag --seconds 60` on every joint, ruler under the hand | Hand drops ≤ 50 mm in 60 s and never faster than 20 mm/s (proposal). Otherwise nobody sits in front of it. |  |
| S2 | Stop time, button to standstill | Stage 6 | `bench stop` at full speed, arm stretched, plus a 240 fps phone video | Motion stops before the relay cuts at 0.5 s. Record the time and the hand travel. |  |
| S3 | Relay weld fault | Stage 3, once the second relay is in the design (gap 4) | Power off, bridge one relay’s contacts with a wire to fake a weld, power on | Start-up self-test flags the stuck relay and refuses to enable. The e-stop still cuts the servo rails through the second relay. |  |
| S4 | Force at the face marker | Stage 6 | Digital push-pull force gauge (about EUR 30-60) clamped at the mouth marker. The arm runs its slow-zone approach and touches it on purpose. | Peak force 10-20 N (proposal; users can’t pull away). 65 N (ISO/TS 15066 face, healthy workers) is only the outer reference. Final value from the engineer or lab. |  |
| S5 | Tool speed in the slow zone | Stage 6 | Log the tool point from the twin and the encoders during the cup approach | ≤ 50 mm/s inside the slow zone (proposal, to fix in the software spec) |  |
| S6 | Surface temperature after 1 h | Stage 6 | 1 h of repeated cup moves, then a kitchen IR thermometer on the servo cases, the base shell and the control box lid | Surfaces a hand may touch ≤ 48 °C, surfaces the user may rest on ≤ 43 °C (IEC 60601-1 values as I recall them, to confirm) |  |
| S7 | Tip test, table clamp | Stage 6 | Arm stretched with 1 kg, push 50 N down then 25 N sideways at the hand with the luggage scale | Base doesn’t lift or slide |  |
| S8 | Tip test, wheelchair bracket | Only with a seating technician present | Same pushes with the arm on the bracket, chair brakes on, then the chair on a 10° slope with the arm folded | Bracket doesn’t move, chair stays stable |  |

**The stop chain and all wiring need a qualified engineer’s review before the first power-up near a person.**

## Engineer check (gate before stage 6)

Send the reviewer the [design review pack](https://claude.ai/artifact/HAw5HKget6U65M8tD31BJw), the stage 1-5 logs, and photos of the box wiring. Don’t power the full arm until they’ve signed off on the power, the stop chain and the structure.

## Stage 6: full arm, first power

1. Clamp the base to the table with 4 clamps. Nobody else within 1 m.
2. Power up with the e-stop pressed and check each rail. Release.
3. `python -m robotonic_arm startup --port COM6:2,3,4 --port COM4:1,5,6 --box COM5`. It reads every AS5600 before torque goes on, checks directions and makes a slow first move.
4. `first-move`: one joint at a time, at 10°/s first. The shoulder never goes over 25°/s for now.

| Test | Pass |
| --- | --- |
| Each joint, slow, full range | Software limits stop it before any hard stop |
| Whole-arm power-off sag: folded, cup-at-marker pose, stretched; 0 kg and 1 kg | Own weight: hand drops ≤ 20 mm in 60 s. 1 kg: record it, never a free fall. |
| Stop at 25°/s, arm stretched | Hand travels ≤ 50 mm after the e-stop. Record it. |
| Fetch-cup move from the twin, at low speed | Matches the twin path within 10 mm. 12 V rail under 6 A on average. |
| 30 min of repeated cup moves | All servos < 60 °C |

## Stage 7: camera, ToF and Kimmy audio

- Camera in the flange pod, about 35° below the fingers. VL53L5CX behind its small window. Run `find look` / `vision-test` against table-marker points. **Pass:** twin and real arm agree within 10 mm on 10 points.
- Kimmy audio in the base wall that faces the person: mute switch, ReSpeaker on its 4 bosses (check the real board’s hole positions first), speaker in its ring with a dab of glue, USB-C panel socket. **Pass:** the stop word heard over the arm’s own noise, every time in 20 tries.
- Wheelchair mount only once a seating technician fits it. The arm on a chair is a new risk assessment, not a stage of this book.

## Files and open questions

### Files

| What | Where | Ready? |
| --- | --- | --- |
| RA-1 120 mm gearbox STLs (stage 0-2) | project files `gearbox-ra1/120-servo/stl/` | Yes |
| v6 assembly STEP, render, assembly video | project files `arm-full-cad/v6/` | Yes |
| **v6 print plates (3MF + STL)** | `arm-full-cad/v6/plates/ (one 3MF + STL per part, in stage folders, plus a fit-test folder)` | **Superseded by v7. Use arm-full-cad/v7/plates/ (README there lists what changed), plus laser-cut/ for the aluminium base plate. The fit-test coupon and gripper plates are unchanged from v6. Exported by** the CAD thread [Design the full robot arm in CAD](#cmsg_01Hd4cw4g6Pjwn8Ck1JbJtArNVtmy3yQhZ9LU26RQASmQi) . Don’t print the v4 plates: they have the old gripper and base. |
| Wiring diagram | project files `arm-full-cad/wiring-diagram-v4.png` | Yes (v4 wiring still applies) |
| Bench test programs | repo `product/arm`, from [Write the arm start-up software](#cmsg_01Hd4cw4g6Pjwn8Ck1JbJtArHi8Ja5ZzVjVk21QFZw7oRs) | In progress |

### Open questions for the design check

I found these while writing the book. They’re for you and the reviewer to decide, so I haven’t changed anything.

- [ ] **Gear stress with the STS3250.** The RA-1 120 teeth were sized at about 10 MPa for an STS3215 stall (1.9 N·m). An STS3250 stalls at 4.9 N·m, which is roughly 2.6× that (my estimate). Only the software torque cap (32 %, about 1.57 N·m) keeps the PETG gears safe. Ask the reviewer whether that’s acceptable, or whether the gears should be nylon or PETG-CF.
- [ ] **STS3250 fit.** The RA-1 cradle was measured from an STS3215 STEP. The STS3250 is said to share the same body: measure it in stage 0.
- [ ] **Base plate (fixed in v7).** Now laser-cut 6 mm 6061-T6. After cutting, countersink the 2 pillar holes, tap the shell holes M4 and deburr. Still open in v7: the box layout for the PSU, the second base socket, and the elbow spring cord route.
- [ ] **Bench lever bolt pattern (answered).** The real RA-1 hub has 6 × Ø2.5 mm on a 32 mm circle, not the 40 mm drawn in the arm CAD. The CAD thread is correcting the fork plates in v7. The stage 1A lever uses 32 mm.
- [ ] **Spring anchor** under the pod isn’t drawn. Stage 1B finds where it goes.
- [ ] **Elbow has no balance spring.** The stage 2 sag test decides whether it needs one.
- [ ] **Gripper fingers** pass the stress test at factor 2.0 only. Stage 5 caps grip force at 15 N.
- [ ] **Base inlet hole** for the 6-pin Molex socket is “cut to suit”. Check it against the real socket before printing the base.
- [ ] **ReSpeaker board holes** in the base wall are estimates. Check them against the real board.

### Sources

- v6 design and Build it steps: [Robotonic assistive arm CAD](https://claude.ai/artifact/Tp45Zq8BMQJfR29z5naDyj)
- [v6 review doc (12 checks)](https://claude.ai/artifact/8JonZb1jFhGRxTjY4dEac1) and [design review pack](https://claude.ai/artifact/HAw5HKget6U65M8tD31BJw)
- Prices, shops, stock: [arm pricing doc](https://claude.ai/artifact/8pBU3Cu8B5ZsRCTB2KctMW)
- Stress and belt numbers: project files `arm-full-cad/fem-and-hand-checks.md`
- RA-1 gearbox: repo `hardware/gearbox/README.md`. Servo plan: `hardware/servo-upgrade.md`
- PETG-CF settings: [Bambu PETG-CF technical data sheet](https://cdn.shopify.com/s/files/1/0380/5149/files/Bambu_PETG-CF_Technical_Data_Sheet.pdf)
- Safety and medical route: [regulatory plan](https://claude.ai/artifact/9Aacy6dJtxfKSL1V9xJYbo)
