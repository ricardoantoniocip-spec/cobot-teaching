# Vision and voice for the assistive arm, all on the laptop (5 Dec 2026)

Goal: "get me the red cup" works offline. The camera finds the cup, the arm knows where it is in mm, a fixed program picks it. Voice gives the command; a stop word and a button stop the arm.

## 1. Vision: what is built now

`python -m retarget.find look` (product/teach). Give it a picture, a video or a webcam and a name. It returns the object's box, its position in robot-base mm and whether to ask the user to confirm.

**Detector.** New default: OmDet-Turbo tiny (Apache-2.0, 115 M parameters, https://huggingface.co/omlab/omdet-turbo-swin-tiny-hf). Timed in the cloud on a 4-core CPU:

| Model | Licence | Take 1 frame (1280x720) | Twin frame (640x480) | Found the carton |
|---|---|---|---|---|
| OmDet-Turbo tiny (new default, `--model fast`) | Apache-2.0 | 0.6 s | 0.6 s | yes, score 0.6-0.7 |
| LLMDet tiny (PR #18, `--model accurate`) | Apache-2.0 | 4.6 s | 1.4 s | yes, score 0.8 |
| MM-Grounding-DINO tiny | Apache-2.0 | 4.3 s | 1.2 s | yes, score 0.96 |

On a GPU these get much faster. That is not yet measured on your GTX 1650 (one command to time it, see the README).
Excluded again: YOLO-World / YOLOE (Ultralytics, AGPL), HaMeR / WiLoR (non-commercial).

**From box to mm.**
- Fixed camera from the side, with the table marker (as before): **2 mm** median, 4 mm worst, over 12 random part positions in the twin.
- Fixed camera from above: **3 mm** median, 5 mm worst. It found the part 11 of 12 times; the one miss was a part the arm hid.
- Wrist camera (example mount): first look **14 mm** median, 18 mm worst. Then the arm moves the camera right above the part and looks again: **4 mm** median, 5 mm worst (12 of 12 found).

The wrist camera uses the arm's joint angles and forward kinematics (which the robot already knows), plus a one-time calibration of where the camera sits on the gripper.

**Why look twice.** From above, the camera sees the top of the object, but it does not know how tall the object is. The further the object is from the middle of the picture, the bigger that error. Right above the object the error almost goes away. So no depth camera is needed for objects on a table.

**Wrist mount advice (for tonight's design).**
- The SO-101 cannot point its fingers straight down from high up. It reaches only about 45-50 degrees down at 20 cm height (checked with the IK).
- So tilt the camera about **30-35 degrees further down than the fingers**. Put it under the wrist, a few cm off the finger axis and about 7 cm back from the finger tips.
- That is the example mount the twin uses, and the "look from above" step finds a pose for it.
- Keep the jaw tips just visible at the edge of the picture. That helps later when checking the grasp.

**Safety checks.** Open-vocabulary detectors always return their best guess. On take 1, "red cup" returns the red juice carton. So:
1. Colour words are checked in the box ("white carton" on the red carton is dropped).
2. Boxes bigger than 30 % of the picture are dropped.
3. A second detector run with about 16 other object names asks "does this look more like something else?". On take 1 this flagged "red cup" and "bottle" as "looks more like a box" in 2 of 3 frames. It missed once each, so treat it as a hint only.
4. **Product rule: before the first pick of an object, the arm shows or says what it found and the user confirms (yes / no, or a button).** Later: "my cup" memory. The carer shows the cup a few times and the arm matches it by appearance, not by name.

**Calibration commands (for hardware day):**
- `calibrate-camera`: lens calibration with a printed chessboard, about 15 pictures.
- `calibrate-wrist`: torque off, move the arm by hand to 6-10 poses where the wrist camera sees the table marker. It saves where the camera sits on the gripper. Under 10 mm spread is good.

**Twin test:** `python -m so101_sim look --view all --trials 12` (product/sim).

**Not tested:**
- your real webcam or wrist camera
- Windows
- the GPU
- small or shiny parts, clutter, real lighting

## 2. Voice plan (next step, not built)

Three separate paths. Only the first may stop the arm, and nothing the LLM says can move the arm freely.

1. **Stop, under 0.3 s, no LLM.**
   - First the physical button on the ESP32 box (already planned). Then the ultrasonic slow zone.
   - Spoken "stop": Vosk (Apache-2.0, https://github.com/alphacep/vosk-api) with a grammar of only `["stop", "[unk]"]`, streaming on the CPU. It listens all the time, apart from the command recogniser.
   - Measure the delay from the word to torque-off on the laptop before trusting it.
   - Not openWakeWord: its ready-made models are CC BY-NC-SA, non-commercial (https://huggingface.co/davidscripka/openwakeword).
2. **Command to text.**
   - faster-whisper (MIT, https://github.com/SYSTRAN/faster-whisper), "small" or "base" int8 on the CPU. Their benchmark gives small on CPU at about 1/8 of real time, so a 3 s command takes well under 1 s.
   - Push-to-talk (button or joystick on the ESP32) is safer than always listening.
   - English first. Dutch and Portuguese work with the same model.
3. **Text to a fixed command.**
   - Simple phrases go through plain rules first ("get / bring me the X" -> `fetch X`).
   - Only what the rules cannot read goes to a small local LLM: Qwen3 1.7B (Apache-2.0, 1.4 GB, https://ollama.com/library/qwen3:1.7b) through Ollama. Its structured outputs force a JSON schema (https://docs.ollama.com/capabilities/structured-outputs).
   - Allowed commands only: `fetch {object}`, `drink`, `put back`, `go home`, `pause`, `slower`, `stop`, `ask` (repeat the question).
   - Anything else gets "Sorry, I can only ...". Every command goes through the same checks as a task file (reach, speed, slow zone).

## 3. Does the GTX 1650 laptop run all of it?

Yes for development, probably tight:
- Detector on the GPU (about 1 GB).
- Qwen3 1.7B on the GPU (about 2 GB with its working memory). If the GPU is too full, put it on the CPU (a few seconds per command).
- Whisper and Vosk on the CPU.

That is about 3 of 4 GB of graphics memory. Buy nothing for computing now. Measure first (README has the commands). The product will need its own small computer later (for example a Jetson Orin Nano 8 GB, about EUR 390 excl. VAT, https://www.kiwi-electronics.com/en/single-board-computers-390/nvidia-jetson-orin-nano-super-developer-kit-11461). Decide that when the arm is redesigned.
