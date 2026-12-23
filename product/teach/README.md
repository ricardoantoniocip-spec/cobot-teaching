# Teaching pipeline (product/teach)

**New (13 Nov 2026):** [taskprog](taskprog/README.md) turns demo steps into a task file and a native
robot program (URScript, SO-101), checked in URSim and the twin.

## retarget: from operator video to SO-101 motion

This is the bridge from "operator does the task" to "arm repeats it".

```
video (or sleeve)  ->  hand pose + grip  ->  tool pose  ->  IK  ->  joint trajectory  ->  replay on the arm
     video                demo.csv                convert              traj.csv              replay
```

| Command | What it does | Needs the arm? |
|---|---|---|
| `example OUT.csv` | Makes a synthetic pick-and-place hand demo | No |
| `video VIDEO markers.json OUT.csv` | Tracks an ArUco marker on the back of the hand against a table marker | No |
| `pose VIDEO OUT_DIR` | Tracks your arm in a plain video (MediaPipe, no markers on you). Easiest through `so101_sim from-video`, see product/sim/README.md | No |
| `convert DEMO.csv OUT.csv` | Hand path to SO-101 joint angles (IK from the official URDF), smooths, caps speed, reports reachability | No |
| `check --port COM5` | Reads the arm's joints and prints where the code thinks the gripper tip is | Yes |
| `replay TRAJ.csv --port COM5` | Plays the trajectory, slowly, after you type `yes` | Yes |

### Grasp and release from the object (13 Nov 2026)

`python -m retarget.object_motion VIDEO --debug check.jpg` finds when the object is lifted and
set down by watching the object, not the hand, and prints `--grips 4.67-7.78` for the video app.
Needs a fixed camera and hands away from the object in the first half second. Take 1: lift at
about 4.9 s and set-down at about 7.6 s, right by eye in the frames; it also sees that the
carton is moved a second time and uses the first move. Tested on take 1's tracked video (with
the overlay drawn on it) and a made-up video; not yet on a raw video or a small part that the
hand covers completely.

### Run it on the laptop (Windows, PowerShell)

```powershell
cd C:\dev\cobot-teaching\product\teach
py -3.12 -m venv C:\dev\venvs\teach
C:\dev\venvs\teach\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q tests

# 1. Without the arm
python -m retarget example demo.csv
python -m retarget convert demo.csv traj.csv

# 2. From your own video: print markers 0 (table, 6 cm) and 1 (hand, 4 cm) from DICT_4X4_50,
#    tape marker 1 to the back of your hand, film with a fixed webcam.
#    grips.csv has columns t_close,t_open (seconds) for each grasp, until EMG/FSR is ready.
python -m retarget video my_task.mp4 retarget\markers.example.json demo.csv --grip-events grips.csv
python -m retarget convert demo.csv traj.csv

# 3. On the arm (install lerobot==0.6.1 in the same venv, arm calibrated with LeRobot first)
python -m retarget check --port COM5
python -m retarget replay traj.csv --port COM5 --max-speed-deg 20
```

### Before the first replay
1. Run `check` in 3-5 poses and measure the real gripper tip with a ruler. If a joint is off, the
   URDF zero and the LeRobot calibration zero differ: set its sign or offset in `JointMapping` (robot.py).
2. Measure where the table marker sits in the robot base frame and put it in `markers.json`.
3. Calibrate the webcam (OpenCV chessboard) and pass `--camera camera.json`. Without it, positions
   can be off by centimetres.
4. Keep `--max-speed-deg` at 20-30. LeRobot also clips every step to 5 degrees.
5. Ctrl+C stops the replay. The arm goes limp when the script exits, so support it.

## Safety on the real arm: one check before every command (22 Dec 2026)

Every program that moves the real SO-101 connects through `retarget.robot.connect`, which now wraps the arm in
`retarget/safety.py` (`GuardedRobot`). Before each command it asks every safety source and the worst wins:

| Source | Says | What the arm does |
|---|---|---|
| Wrist distance sensor (`tof_port`) | thing nearer than 60 mm, STOP button, NEAR line, or no new frame for 0.5 s | stop: holds where it is now, gripper keeps its grip |
| Wrist distance sensor | thing nearer than 150 mm | slow: every joint at most 15 deg/s |
| Stop word / key (`StopLatch`) | stop | stop |
| Contact (`load_stop_pct`) | a servo above 60 % load and not moving for 0.2 s | stop |
| A check that crashes | - | stop |

A stop is latched: the arm stays still until the program calls `robot.reset()` (on a person's say-so) and every
source is ok again. After a slow spell or a reset the speed cap rises back over 1 s, so the arm never jumps to catch
up. `move_to` and `play` stop their plan on a stop and finish their last pose after a slow spell. While the fingers
go to an object on purpose, wrap that move in `with robot.approach():` so near readings slow the arm instead of
stopping it.

Torque limits: `connect` writes each servo's Torque_Limit (RAM, % of full torque) every time. Work them out from
the twin: `python -m so101_sim torque-limits --payload-g 250` (add `--write` to save `so101_safety.json`).
For the STS3215 these are about shoulder 100 %, elbow 95 %, wrist 45 %, pan and roll 30 %, gripper 50 %: the
shoulder and elbow need almost all their torque to lift a 250 g cup, so the limit cuts little. The contact stop
does most of the work. With the STS3250 run it again with `--full-nm 4.9`.

Settings: copy `so101_safety.example.json` to `so101_safety.json` (no file = no torque limits, no sensor; the stop
latch, speed caps and fail-safe still work). Test in the twin: `python -m so101_sim safety-test` (from product/sim).

Twin results (`safety-test`): sensor unplugged -> stop 0.53 s later, arm still within one tick, 0 mm coast; hand at
10 cm -> joints held to 15 deg/s, move still finishes within 2 mm; table push 43 N at full torque, 31 N with the
limits, 17 N peak with the contact stop. The twin's servos stop harder than real ones: expect a few mm of coast
on the real arm.

First real test (January, marker on a stand, never a face):
1. `copy so101_safety.example.json so101_safety.json`, keep `tof_port` null. Run `python -m retarget check --port COM4`:
   it prints the torque limits read back from the servos.
2. `python -m retarget bringup --port COM4`: all 4 steps must still pass with the limits on. If a joint can't
   lift, raise its % by 10 and try again.
3. Push the gripper down onto a kitchen scale with the teach pendant: note the kg with and without
   `load_stop_pct`. Then set `tof_port`, run `python -m retarget.tof watch`, and pull the USB cable during a slow
   replay: the arm must stop within about half a second.

## Look before pick: find an object by name, get its position in mm (5 Dec 2026)

For the assistive arm: "get me the red cup" -> the camera looks -> position in robot-base mm (x forward, y left) -> a task file the arm can run. Offline, on the laptop. Background and test numbers: research/2026-12-05-vision-and-voice-local.md. What to buy: hardware/vision-voice-shopping-list.md.

```powershell
cd C:\dev\cobot-teaching\product\teach
pip install -r requirements-vision.txt

# 1. Try it on take 1 (a video: --at = which second). Prints the box; no mm without a table marker.
python -m retarget.find look path\to\take1.mp4 --at 6 --object "juice carton" --debug look.jpg

# 2. Fixed webcam + table marker 0 (6 cm) at the place written in markers.json: live window with mm
python -m retarget.find look --webcam 0 --object "red cup" --markers retarget\markers.example.json --live

# 3. Wrist camera, once it is mounted (one-time calibration first)
python -m retarget.find calibrate-camera --webcam 1 --out camera_wrist.json        # printed chessboard 9x6, 25 mm squares
python -m retarget.find calibrate-wrist --webcam 1 --camera camera_wrist.json --markers retarget\markers.example.json --port COM4
python -m retarget.find look --webcam 1 --object "red cup" --camera camera_wrist.json --wrist wrist_camera.json --port COM4

# 3b. Same, with the wrist distance sensor (VL53L5CX on the ESP32, COM5): the height is measured, not guessed
python -m retarget.tof watch --port COM5 --clear          # first: wave a hand, check the map moves like the picture
python -m retarget.find look --webcam 1 --object "red cup" --camera camera_wrist.json --wrist wrist_camera.json --port COM4 --tof COM5 --tof-mount tof.json

# 4. Turn what it found into a task file and check it like any other
python -m retarget.find look --webcam 0 --object "red cup" --markers retarget\markers.example.json --task fetch.json --place-mm 200,-100
python -m taskprog check fetch.json --cell taskprog\cells\so101_twin.json

# Time it on the graphics card (prints "seconds")
python -m retarget.find look path\to\take1.mp4 --at 6 --object "juice carton" --device cuda
```

What it prints: `found` (box, `xyz_mm`, `size_mm`, `method` = from above / from the side, `confirm`), `notes`, `seconds`.
`confirm: true` means "not sure enough, ask the user". The colour in the name is checked ("white carton" will not match a red one). Boxes covering most of the picture are dropped. A second run asks the detector whether the box looks more like something else. Use `--no-cross-check` to skip that and save about 0.6 s.

Limits: one camera, so the height is a guess unless you give `--height-mm`, look again from right above the object (the wrist camera does this) or use the distance sensor (`--tof`, wiring in hardware/wrist-sensors.md). Tested in the twin and on take 1 only, not yet on your cameras, Windows or the GPU.

### Status (31 Oct 2026)
- Tested here: 10 unit tests (FK/IK against the URDF, retarget on a synthetic demo, speed cap,
  a synthetic two-marker video giving about 5 mm error with one camera).
- Not tested: the real arm, a real video. `robot.py` is written against LeRobot 0.6.1 but has not
  touched hardware.
- Not built yet: `hand_to_tool` calibration with the leader arm, EMG/FSR grip, the relabel step
  (record the robot's own camera and joints during replay as LeRobot episodes, then train ACT).

Robot model: `hardware/so101/so101_new_calib.urdf` (official, see its README).
