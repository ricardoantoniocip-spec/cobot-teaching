# Arm start-up software (v6 arm)

Power-up checks, calibration and bench tests for the new arm. You can use it from the first single shoulder joint
on the bench through to the whole arm. Commands for each stage of the build book (hardware/arm-v6-build/) are below.

> **Untested on hardware.** Written 23-24 Dec 2026, before any part of the v6 arm exists. Tested against fake
> servos that speak the real Feetech protocol, a fake safety box, and the MuJoCo model (52 tests). What still needs
> the bench is listed at the end. Keep a hand on the stop button (or the power switch) every time.

## Set up (Windows, PowerShell)

```powershell
cd C:\dev\cobot-teaching\product\arm
C:\dev\venvs\teach\Scripts\Activate.ps1     # the same venv as the SO-101 work is fine
pip install -r requirements.txt
python -m robotonic_arm startup --fake       # try every step at the desk, no hardware
```

`--fake` runs everything against a fake arm and box. Answer the questions as if the arm were there.

## Commands

All of them run from `product/arm` as `python -m robotonic_arm <command>`.

| Command | What it does | Build book stage |
|---|---|---|
| `scan --port COM6` | List the IDs, models, volts and mode on the bus | any |
| `set-id --port COM6 --new 2` | Give the only servo connected a new ID (new servos come as ID 1) | 1A, 2 |
| `box-check --box COM5` | The box alone, no servos: relay self-test with read-back, e-stop, hand stop, 0.5 s off-delay, 200 ms watchdog, rail volts | 3 |
| `calibrate --port COM6 --joints shoulder` | One time per joint: which way it turns, then jog it to its zero mark. Saved in `robotonic_arm_calibration.json` | 1A |
| `startup --port COM6 --box COM5` | The 7-step power-up check (below) | every power-up |
| `status --port COM6 --box COM5` | Read every joint's angle, no torque | any |
| `bench ratio` | Servo turns against the AS5600 over a 40° stroke. Pass: within 2 % | 1A, 1B, 2 |
| `bench backlash` | Same point approached from both sides. Pass: < `--max-deg` (default 1°) | 1A, 1B, 2 |
| `bench sweep --from -30 --to 90 --cycles 3` | No-load sweep, logs load, current and temperature | 1A, 1B, 2 |
| `bench hold --deg 45 --minutes 5` | Hold under load. Pass: drift < 0.5°, under 60 °C | 1A, 1B, 2 |
| `bench sag --deg 45 --seconds 60` | Cut servo power, log the AS5600 at 50 Hz. Pass: < `--max-deg` (default 2°) | 1A, 1B, 2 |
| `bench torque-cap` | Push into a fixed block. Pass: the load levels off at the cap | 1A, 1B, 2 |
| `bench stop --speed 15` | Pull the hand stop mid-move. Pass: stops within `--max-deg` (default 2°) | 1A, 1B, 2 |
| `bench endurance --cycles 500 --from -30 --to 90 --speed 15` | Repeated cycles, backlash checked every 50. Pass: all cycles done, backlash grows < 0.5° | 1B |
| `bench grip-force --joints grip` | Close on a part. Pass: ≤ 0.5 N·m at the thumb | 5 |
| `first-move --port COM6 --box COM5` | Whole arm, one joint at a time, to the ready pose and back | 6 |
| `limits [--payload 1]` | Torque caps compared with what the MuJoCo model needs to hold the arm | desk |
| `rest-plan [--holding]` | The power-cut route from the mouth marker to rest: steps, seconds, energy from the backup bank | desk |
| `power-cut --port COM6 --box COM5` | Power-cut drill: whole arm to the mouth marker, you pull the mains plug, it must reach rest on the bank. See hardware/power-loss/README.md | after 6 |

Options used with every command:
- `--joints shoulder` (or `shoulder,elbow`) picks the joints. The default is all six.
- `--ratio 7` overrides the gear ratio for one joint. Use it for stage 1A, where the RA-1 runs without the 1:2 belt.
- `--port COM6:2,3,4 --port COM4:1,5,6` splits the servos across two bus adapters (the 12 V and 7.4 V chains).
- `--bench` means the joint is on the bench, not in the arm.
- `--rest` says the arm is on its rest marks and `--zero` says it is on its zero marks, so it doesn't ask.
- `--no-relay` is for when the stop chain doesn't switch servo power yet.

### First bench day: one shoulder (stage 1A)

```powershell
python -m robotonic_arm set-id --port COM6 --new 2                         # only the STS3250 connected
python -m robotonic_arm startup --port COM6 --box COM5 --joints shoulder --ratio 7 --bench
python -m robotonic_arm bench ratio --port COM6 --box COM5 --joints shoulder --ratio 7
```

Without the box yet: leave out `--box`. Steps 3 and 4 are then skipped, and you confirm your hand is on the power
switch.

## Teach by hand (`teach`)

Push Kimmy's arm where you want it, record the waypoints, play them back. Unlike the SO-101 Freedrive, **the motors
stay on and keep holding the whole time**, so the arm never drops when you let go.

How it feels the hand: each servo reports how hard it works (Present_Load). A gravity model (the MuJoCo model of the
arm) says how hard it should work just to hold the arm in this pose. The difference is your hand. Each joint then
moves its goal in the direction of the push, at about 20 mm/s per newton at the grip point, capped at 200 mm/s. When
you let go, the difference drops inside a small deadband, the speed goes to 0 and the servos hold the arm right there.

```powershell
python -m robotonic_arm teach learn --port COM6 --box COM5     # once: 5 slow poses, hands off. Fits the gravity model to the real servos, measures noise, sets the deadband
python -m robotonic_arm teach --port COM6 --box COM5           # guide + record
python -m robotonic_arm teach play pick1 --port COM6 --box COM5
python -m robotonic_arm teach --fake --rest                    # at the desk: type `g`, then `push elbow 10`, `push off`, `w`
python -m robotonic_arm teach-sim [--payload 0.5]              # the MuJoCo test below
```

In the session: `g` guiding on/off, `w` waypoint, `o`/`c` open/close the hand, `u` undo, `l` list, `p` play,
`s NAME` save (`paths/NAME.kimmy-path.json`), `load NAME`, `q` quit.

Safety on every tick (50 Hz): only moves while guiding is on (or the enable button is held, once the box has one).
It stops and holds on: the stop button, a servo fault, over 60 °C, the AS5600 disagreeing with the servo, a push over
60 N at the grip point (a bump, not a guide), a servo at its torque cap, or a power cut (it hands over to the
power-cut code, `safe_rest.watch_mains`, when that is installed). It slows down over the last 12° before a joint
limit and stops 2° short. While nobody is guiding it relearns the model error and estimates what the hand is holding,
so a cup in the hand doesn't make the arm creep.

**MuJoCo test (26 Dec 2026, CAD masses, gravity model 10 % off on purpose, 1 % load noise).** A pretend person takes
the hand and leads it 160 mm at 80 mm/s in 5 directions, then lets go:

| Lead | Arm followed | Pull needed (peak / mean) | Drift 2 s after letting go |
|---|---|---|---|
| forward | 100 mm | 31 / 17 N | 0.02 mm |
| down | 160 mm | 9 / 7 N | 0.01 mm |
| up | 150 mm | 7 / 4 N | 0.01 mm |
| left | 149 mm | 10 / 5 N | 0.05 mm |
| back and up | 114 mm of 120 | 8 / 6 N | 0.05 mm |

With 0.5 kg in the hand (unknown to the software) the result is the same. With **1 kg** the wrist already sits near its
torque cap just holding it, so a push down trips the cap and the arm stops and holds. Guide with the hand empty, or
raise the wrist cap (CDR action A10). Forward is the heaviest direction because the shoulder runs at its 20°/s teach speed.

What only the bench can tell: how noisy and how linear the STS3250 Present_Load is behind the printed gears, and
its sign. `teach learn` measures all three before the first guide. Start with one joint (`--joints elbow`).

## The 7 steps of `startup`

1. **Power.** Checks the clamp is closed and runs the relay self-test with read-back. Then servo power goes on, and every servo must answer at the right voltage (STS3250 10.8-12.9 V, STS3215 6.5-8.4 V). An STS3215 on the 12 V chain is caught here.
2. **Servos, one at a time.** Checks model, temperature and fault bits, and sets multi-turn mode. Writes the torque cap. Torque stays off.
3. **Sensors.** Each AS5600 must read steadily (spread < 1°). The wrist distance sensor must be sending.
4. **Stop button.** Press it: the box sees it and servo power drops. Release it: power comes back. Then the heartbeat stops and the box must drop the relays within 0.4 s by itself. Settings are written again after every power cut.
5. **Angles.** Each joint's angle is found before any torque. The AS5600 is the truth on the shoulder and elbow. On the other joints you confirm the rest or zero mark. If a joint was never calibrated, it offers to calibrate it now.
6. **Directions.** Torque goes on with goal = where the joint already is, so nothing jumps. Each joint moves 5° and back, and you confirm it went the right way. If the AS5600 disagrees, it says so and saves the fix.
7. **First move.** Whole arm: slowly, one joint at a time, to the ready pose and back. One joint: a slow ±15° sweep, twice.

### Why multi-turn, and why the AS5600 is read first

At 1:14 the servo turns about 5 times over the shoulder's range. Its own encoder only knows where it is within one
turn, and its turn count restarts at every power-up. So at power-up the software takes a guess (the AS5600, or a
mark you confirm). The servo's position within its turn then pins down the exact angle. The guess only has to be
within half a servo turn: shoulder ±12.9°, elbow ±25.7°, yaw ±30°, wrist ±60°. Every joint runs in multi-turn
position mode (both angle limits 0), so no joint has a seam at servo 0/4095.

## Limits it uses

From the CAD v6 export and the wiring diagram. Everything is in `robotonic_arm/config.py`.

| Joint | Servo ID | Servo | Gear | Range | Start-up / normal speed | Torque cap |
|---|---|---|---|---|---|---|
| yaw | 1 | STS3215 7.4 V | 1:6 | ±170° | 10 / 45 °/s | 30 % |
| shoulder | 2 | STS3250 12 V | 1:14 (1:7 on the bench) | -35..100° | 5 / 25 °/s | 32 % ≈ rated 1.57 N·m |
| elbow | 3 | STS3250 12 V | 1:7 | -140..38° | 10 / 60 °/s | 32 % |
| wrist | 4 | STS3250 12 V | 1:3 belt | ±100° | 15 / 60 °/s | 32 % |
| roll | 5 | STS3215 7.4 V | direct | ±170° | 30 / 180 °/s | 30 % |
| grip | 6 | STS3215 7.4 V | 12T/20T | 0..61° (0 = fingers touching) | 30 / 108 °/s | 16 % ≈ 0.5 N·m at the thumb |

`limits` result (MuJoCo, CAD masses, springs on, 1 kg in the hand, worst pose): the shoulder needs 6.0 N·m against
17.6 N·m at the cap (2.9x). The elbow needs 5.9 against 8.8 (1.5x) and the wrist 2.6 against 3.8 (1.5x). The caps
hold 1 kg anywhere and stay at or below each servo's rated torque, which protects the PETG gears.

Every move is checked on every tick. It holds the arm and stops if:
- the stop chain opens
- the clamp opens
- a joint lags its goal by more than 3° for 0.5 s
- the load stays at the torque cap for 0.6 s
- the servo and the AS5600 disagree by more than 3°
- a servo reports a fault or goes above 60 °C
- you press Ctrl-C

## Logs

- `logs/YYYYMMDD-HHMMSS-<test>-<joint>.csv` has the columns `t_s, joint, goal_deg, servo_deg, encoder_deg, load_pct, current_ma, temp_c, volts, estop`.
- `...-summary.json` holds pass/fail, the limits and the measured values.
- `logs/events.jsonl` is the event log. It only grows. It records every stop, cap trip, fault, self-test, watchdog test, start-up result and box firmware version. The box also keeps its own last 32 events in flash (send `EVENTS`).

## Safety requirements and the hazards they cover

Hazard IDs are from docs/compliance/risk-management-file.md. Tests are in `tests/test_arm.py`.

| ID | Requirement | Hazards | Shown by |
|---|---|---|---|
| SR-01 | Servo power only after the relay self-test (each relay switched alone, read-back checked) passes | H6 | `box-check`, startup step 1; `test_welded_relay_or_open_clamp_refuses_power`, `test_box_check_and_watchdog` |
| SR-02 | An open stop chain cuts servo power in 0.4-0.8 s without software; the laptop holds the arm at once | H5, H6 | startup step 4, `bench stop`; `test_stops_when_stop_button_never_seen`, `test_stop_button_during_a_move_holds_the_arm` |
| SR-03 | No heartbeat for 200 ms: the box drops the relays by itself | H6, H16 | startup step 4, `box-check`; `test_startup_single_shoulder_uncalibrated_with_box`, `test_box_check_and_watchdog` |
| SR-04 | Joint angle found before torque; torque on with goal = present (no jump after power-up or a power cut) | H1, H2 | step 5; `test_resolve_*` |
| SR-05 | Torque caps written at every power-up and after every power cut; STS3250 cap at or below rated | H2, H7 | steps 2 and 4, `limits`; `test_torque_caps_hold_the_arm_with_1kg` |
| SR-06 | Start-up and bench moves at start-up speed, never above the normal cap | H1, H17 | `move()`; every move test |
| SR-07 | Stop when blocked (lag) or at the torque cap (contact) | H2, H18 | `test_low_torque_cap_stops_the_move_instead_of_forcing` |
| SR-08 | Stop when servo and AS5600 disagree by more than 3° (belt skip, slip, loose magnet), and flag a wrong direction | H7, H1 | `test_as5600_disagreement_stops`, `test_as5600_catches_a_flipped_direction` |
| SR-09 | No power and no motion while the clamp switch is open (when fitted) | H11 | step 1, `Watch`; `test_welded_relay_or_open_clamp_refuses_power` |
| SR-10 | Wrong voltage or wrong servo model: no torque | H13 | steps 1 and 2; `test_wrong_voltage_stops_before_torque` |
| SR-11 | Targets outside the joint range are refused; an angle found outside the range means calibrate again | H1, H2 | `Arm.command`, `Arm.resolve` |
| SR-12 | Power-off sag measured with load | H7 | `bench sag` |
| SR-13 | Persistent event log on the laptop and in box flash | all (IEC 62304 problem resolution) | `events.py`, sketch `logEvent` |
| SR-14 | SOUP versions pinned: ESP32 core 3.0.7, SparkFun VL53L5CX 1.0.3, pyserial 3.5 | all (IEC 62304 8.1.2) | sketch header, `requirements.txt` |

Not covered yet: force at the face marker and tool speed (mm/s) in the slow zone (H1). Both need the assistant
moves and a force gauge, so they belong with the assist bench tests.

## What is untested until the bench

- Real STS3215/STS3250 firmware in multi-turn mode with both angle limits at 0. That the turn count restarts inside one turn at power-up (the code works either way, as long as the count stays within ±32 000).
- Present_Current units (taken as 6.5 mA per unit) and the load sign on the real servos.
- Bus timing on Windows. One telemetry read per joint per tick at 50 Hz is fine for one joint. For six joints it may need a lower rate.
- The ESP32 sketch: pins, relay timing, AS5600 analog accuracy (the ADC is about ±1°, plenty to pick the servo turn), and 460800 baud.
- Gear efficiency (0.8 assumed) in the torque estimates. `bench torque-cap` with a lever and scale will measure it.
- The fake servos have no PID behaviour, friction or heat. Passing here proves the logic, not the arm.
