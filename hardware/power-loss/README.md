# Kimmy in a power cut: rest, don't collapse

Ricardo's ask (26 Dec 2026): if the power is cut or anything fails, Kimmy always goes to his rest position and never
just collapses. This page shows how, and the one place where "always go to rest" would be unsafe.

Status: **proposal, on paper and in the fake arm only.** Nothing is built. The numbers are planning numbers.

## What Kimmy does

| What happens | Kimmy | Power after |
|---|---|---|
| Power cut (mains, or the wheelchair battery switched off) | Runs on a small backup bank. Backs out from the face along the way he came in, sets down what he holds (or keeps it level), goes to rest, brakes on. Says "The power is off. I'm moving slowly to my rest position." About 25 s. | Off at rest |
| Power comes back during that | Finishes the move to rest, then waits: "The power is back. Tell me when you want to carry on." | On |
| Stop button pressed | Stops within 0.5 s, power off, holds. **Does not move to rest by itself.** Rest only after the button is released and the person says "Kimmy, rest". | Off |
| "Kimmy, stop" | Stops and holds on the spot, powered. | On |
| Laptop or Jetson crashes | The ESP32 cuts servo power after 200 ms. Holds on gears, springs and brakes. | Off |
| Servo fault, overload, encoder mismatch | Stops and holds on the spot, asks for the carer. No automatic move. | On |
| Backup bank nearly empty | Finishes backing out of the face first (it has its own reserve), then stops, brakes on. | Off |

**Why the stop button doesn't send him to rest:** someone pressed it because the motion was the danger. Moving again
on its own would undo that. The rules for machines agree: an emergency stop must remove power, either at once or
after a controlled stop (IEC 60204-1 stop categories 0 and 1, summary on
[Universal Robots' manual](https://www.universal-robots.com/manuals/EN/HTML/SW10_7/Content/prod-usr-man/complianceUR30/stop_categories_UR20_en.htm)).
So after a stop the arm must hold itself up with no power. That is the second layer below.

**Why faults don't go to rest:** a joint that just failed is the joint you least want to move.

## Three layers

1. **Backup bank (for the power cut).** Supercapacitors keep the 24 V rail up for the slow move to rest.
2. **Passive hold (for every case where power goes).** Springs, gear friction and, if the bench says so, spring-applied
   brakes keep the arm up with no power at all. This also covers the backup bank failing.
3. **Carer release.** A carer must be able to move the arm by hand with no power, in case someone is trapped. With brakes
   that means a manual release lever on each brake.

## 1. Backup bank

- 10 × 2.7 V 300 F supercapacitors in series = 30 F, with a balancing board.
- Charged from the 24 V rail through a 2 A current limiter (about 6 minutes from empty at switch-on). Charged to ~23.5 V.
- Feeds the 24 V rail through an ideal-diode module. When the main supply drops, the bank takes over with no gap.
- Usable down to 14 V, where the 12 V buck drops out: ½ × 30 × (23.5² − 14²) = **5.3 kJ**.

Why supercaps and not a battery: no charger chemistry, no fire-risk battery in a medical box, no wear-out in 2 years,
and they deliver the power at once. A battery DC-UPS (e.g. Mean Well DRC-100B, 27.6 V with AC-OK and battery-low
signals, [datasheet](https://docs.rs-online.com/27f2/A700000014725375.pdf)) is the fallback if the bank doesn't fit.

What it has to cover (from `python -m robotonic_arm rest-plan`, ~40 W draw, laptop on its own battery):

| Case | Time | Energy |
|---|---|---|
| Cut at the mouth, hand empty | 24 s | ~960 J |
| Cut at the mouth, holding a cup | 16 s | ~640 J |
| Worst corner of the workspace, with a set-down | 61 s | ~2.4 kJ |
| Same, Jetson on the same rail (+15 W) | 61 s | ~3.3 kJ |

So the bank covers the worst case with the Jetson, with margin. A 15 F bank would cover the normal cases only.

Size and cost (my estimate, check at order): 10 cans of about 35 × 62 mm, in a clip-on pack of about 170 × 190 × 45 mm
next to the control box (it doesn't fit inside). Caps ~€50-80, balancing board, ideal diode and limiter ~€25-40. About **€75-120** in total.

## 2. Passive hold: do we need brakes?

Torque each joint needs to hold still, worst pose, from the MuJoCo model with the v7.8 CAD masses and the shoulder
springs (elbow spring not in the model, so elbow is on the high side):

| In the hand | Shoulder | Elbow | Wrist |
|---|---|---|---|
| nothing | 3.5 N·m | 2.5 N·m | 0.7 N·m |
| 0.3 kg cup | 4.3 N·m | 3.6 N·m | 1.3 N·m |
| 1 kg | 6.5 N·m | 6.3 N·m | 2.8 N·m |

A brake works best on the fast side of the gear, where the torque is small. But the STS3250 has no rear shaft, so a
brake can't sit on the servo (CAD check, 26 Dec). The shafts that are free are the shoulder's small belt-pulley axis
(after the RA-1, 1:2 to the joint) and the elbow gearbox output (joint torque). Holding a 0.3 kg cup with 25 % margin
there needs about **2.7 N·m on the shoulder pulley axis and 4.5 N·m at the elbow**. Small 24 V spring-applied brakes for
NEMA 17 motors hold only 0.25 N·m and draw 5 W when released, about $100 each
([VXB](https://vxb.com/products/compact-24v-dc-electromagnetic-brake-compatible-wi),
[StepperOnline range](https://www.omc-stepperonline.com/nema-17-stepper-0-65nm-92oz-in-w-brake-friction-torque-0-25nm-35-4oz-in-17hs24-2104d-b025)).
So a brake strong enough would be a much bigger, heavier one, which goes against the slim, light arm. Nobody knows yet
how much the STS3250 and the printed RA-1 resist being turned with no power. It may well be enough with the springs.

**Proposal for the proof of concept:** don't build brakes in yet. Measure first (bench action A1 from the design
review):

1. Stage 1A/1B: `python -m robotonic_arm bench sag --deg 45 --seconds 60` on the shoulder and the elbow, with a 0.3 kg
   weight at the hand position. Pass: under 2° in 60 s.
2. If it passes: no brakes in v1. The ESP32 brake output stays unused.
3. If it fails: first stiffen the springs (cheapest), then look at a brake on the shoulder pulley axis and the elbow
   output, sized from the sag test.

Whatever the outcome, the arm should be designed so that if it does sink, it sinks **down and away from the face**,
towards rest. The elbow spring already pulls that way.

## 3. Electronics changes (ESP32 sketch v2, done in this PR)

- The 24 V rail divider (GPIO36) moves to the **main supply side** of the ideal diode, so it shows when the mains goes
  (below 21 V = gone, above 22.5 V = back). The box reports `MAINS 0/1` and logs it. It never acts on it alone: the
  laptop runs the move to rest and then sends `OFF`.
- New divider on the bank to **GPIO25**: `BANK <volts>`. If the bank drops below 13.5 V while armed, the box cuts the
  relays itself.
- Optional **brake output on GPIO26**: a MOSFET in series with the brake coils. The coils are fed from the 24 V
  **after** the two safety relays, so the brakes close whenever the relays drop, whatever the software does. GPIO26
  only adds "close the brakes now" (`BRAKE ON`) for holding at rest with the servos idle.
- Not compiled yet (no Arduino toolchain here). Compile and run `box-check` before trusting it.

## Software (product/arm, this PR)

- `robotonic_arm/safe_rest.py`: the reaction table, the route planner (back out along the breadcrumbs, set down or keep
  level, elbow folds first), energy check before every step, and the move itself.
- `python -m robotonic_arm rest-plan [--holding]`: prints the route, time and energy at the desk.
- `python -m robotonic_arm power-cut --port COM6 --box COM5`: the bench drill. Whole arm to the **mouth marker** (never a
  person), you pull the mains plug, Kimmy must reach rest. Pass: at rest, bank never below 15 V, within 45 s.
  `--fake` runs it at the desk.
- 14 new tests on the fake arm and box: route order, cup kept level, set-down, worst case fits the bank, estop wins
  during the move, mains back mid-move, small bank stops after clearing the face, sag without a hold.

The skill code (fetch, drink) has to add a breadcrumb at every waypoint, marked near-face inside the slow zone, and call
`watch_mains()` every tick. That wiring is for the Kimmy skills on the real arm.

## For the CAD thread

CAD checks done on v7.9 (26 Dec):
1. Rest path (elbow first, then shoulder, then wrist): no clash in 8 static poses along it.
2. The bank doesn't fit in the control box (49 mm under the lid). Plan: a separate clip-on pack of about
   170 × 190 × 45 mm in PC-FR, with a short lead. Drawn as a proposal: project files arm-full-cad/backup-pack-proposal/ (heat, insulation between cans, fuse and lead size not checked yet).
3. Brakes: no rear shaft on the STS3250. Only possible on the shoulder pulley axis or the elbow output, and too big for
   now. No brake space in v1; revisit only if the sag test fails.

## Open points

- The watchdog: today a laptop crash cuts power (layer 2 holds the arm). Once the passive hold is proven that is fine.
  If it isn't, a later option is that the servos keep their last position (they do that while powered) and the ESP32
  only cuts power when the brakes are on. That is a safety trade-off to decide with the sag results, not now.
- Supercaps lose charge slowly and age with heat. The box should not allow `ARM` until the bank is charged (to add after
  the bench).
- Medical rules: stored energy in the box counts in the risk file (docs/compliance/risk-management-file.md). Add a
  hazard line for the bank and for a brake that fails to release.
