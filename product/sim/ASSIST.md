# Assistive arm demo: "get my red cup" (twin first, real arm in January)

`python -m so101_sim assist` runs the whole assistive loop on the SO-101 digital twin:
**words → find the cup → pick it up level → bring the straw to a mouth marker → wait → put it back**,
with a safety check on every tick. Code: `so101_sim/assist.py` (loop, words, vision, safety),
`assist_scene.py` (table, cups, head marker), `assist_real.py` (real arm, not run on hardware yet).

## Run it (from product/sim)

```powershell
python -m so101_sim assist --demo --video assist_demo.mp4   # scripted demo + video, prints the safety numbers
python -m so101_sim assist                                  # type your own requests to the twin
python -m pytest -q tests/test_assist.py                    # 16 tests, a few seconds
```

Requests it understands (rules, offline, instant; an LLM comes later for free speech):
`get / bring / fetch / give me ... red cup`, `get my cup` (asks "which one?" if there are two),
`stop` / `wait` / `pare` (works at any moment, wins over anything else in the sentence),
`continue`, `thanks` / `put it back`, `go home`. In typed mode an empty line (just ENTER) is also stop.

## What the demo shows (scripted, 45 s)

| You say | Robot |
|---|---|
| "Get my cup" | "I see a red cup and a blue cup. Which one?" (never guesses) |
| "The red one" | finds it with the table camera, picks it up from the side, fingers level so the cup stays upright |
| "Stop!" (while carrying) | holds where it is |
| "Continue" | carries on, slows to 2.5 cm/s near the face, stops with the straw 6 cm from the mouth marker |
| "Thanks, put it back" | puts the cup back where it was, goes home |

## Safety rules in the loop (checked every 20 ms, before any command goes to the motors)

| Rule | Value | Twin result |
|---|---|---|
| Stop word: hold the pose measured at the stop | target under 0.3 s | still after 60 ms, moved 0.3 mm (from 17 cm/s) |
| Slow zone: within 14 cm of the mouth | 2.5 cm/s (20 cm/s elsewhere, slowing down before the zone) | fastest inside the zone 2.6 cm/s |
| Keep-out: nothing of the arm closer to the mouth | 5 cm (protective stop, voice can't resume it) | closest 5.2 cm (the finger tip) |
| Serving gap: straw tip to mouth | 6 cm (safety-plan thread: 5-8 cm) | as planned |
| Nothing touches the head | 1 cm | closest 4.0 cm |
| Every step reachable, joints under 90 deg/s | else protective stop | no stops |
| Gentle speed-up and slow-down | 0.5 m/s² (test with water on the real arm) | cup leans at most 6 deg, put back within 7 mm |

The 60 ms stop is the twin's servo model. Speed-up of 23 Dec 2026 (see SPEED.md): "get my red cup" to the drink at the
mouth went from 16.8 s to 12.2 s; 5.8 s of that is the slow zone, which stays as it is. On the real arm add the voice recogniser (Vosk partial result,
about 0.1-0.3 s, not measured yet) and the servo bus. That is the number to measure in January.

## What we learned for the redesign spec

1. **Level reach starts at about 28 cm.** With the fingers level (needed to keep a cup upright) the SO-101
   wrist_flex limit (95 deg) means it can't grasp a cup closer than about 28 cm from the base at table height.
   22 of 25 cup positions (27-35 cm, 5-60 deg) worked; the 3 at 27 cm are refused with "please slide it a
   little further away". Redesign: more wrist_flex range, or a wrist pitch joint after the roll.
2. **The jaw must open wide for a cup.** A 36 mm cup needs the jaw at 1.6 rad (the block demos use 1.2) and has
   only 2 mm clearance to the fixed finger on the way down. Real cups (70-80 mm) need a bigger hand: the 3-finger
   hand in the arm concept, or wider parallel jaws.
3. **The fingers point at the face when serving.** A side grip puts the finger tip closest to the mouth
   (5.2 cm). A hand that holds the cup from behind, with nothing in front of the cup, is safer.
4. **The two-finger grip lets the cup lean and slide.** The cup leans 5-6 deg as the jaw squeezes it and slides
   up to 2 cm deeper into the jaws. Gentle speed-ups (0.3 m/s²) stop it swinging. Pads with more grip area, or
   three fingers, would hold it straighter.

## Real arm in January (first time, about 1 hour)

Not run on hardware yet. The same loop and safety code drive the real arm; distances to the mouth are measured
on a mirror twin that follows the real joints.

1. **Bench.** Clear table. A 3D-printed or paper cup (empty first, then 2 cm of water) with a straw.
   A "mouth" marker on a stand (a bottle cap on a stick), at the position in `assist_scene.MOUTH_POS`
   (155 mm forward, 290 mm right of the base, 170 mm up). **Never a real face.**
2. **Cup position.** Put the cup at about 300 mm forward, 120 mm left and measure it (or read it from
   `python -m retarget.find look --object "red cup" ... --json` once PR #27 is merged).
3. **Dry run, no cup.** Hand on the power switch.
   `python -m so101_sim assist --port COM4 --cup-mm red:300,120 --open-pct 70`
   The arm goes home. Type `get my red cup`. Press ENTER (empty line = stop) halfway, then `continue`.
   Check: the fingers stay level, it slows near the marker and stops short of it.
4. **Gripper opening.** If the jaw does not open wide enough to pass the cup, raise `--open-pct` (0-100).
5. **With the cup**, empty, then with water. Then `thanks` to put it back.
6. **Measure** (phone video at 60 fps is enough): time from saying/typing stop to standstill, closest
   distance to the marker, cup tilt, where the cup ends up after "put it back".
7. **Voice (optional).** See [VOICE.md](VOICE.md). Talking back: `--speak system` (Windows voices) or
   `--speak piper --tts-voice en_US-lessac-medium.onnx`. Listening: `pip install vosk sounddevice`, download `vosk-model-small-en-us-0.15` (40 MB),
   then add `--voice path\to\vosk-model-small-en-us-0.15`. "stop" is acted on from the partial result,
   before the sentence ends.

Write the numbers in notes/SO-101 tests.md. Every failure is a line in the redesign spec.

## Not done yet

- Real camera on the real arm inside this command (it takes `--cup-mm` for now; PR #27 has the detector).
- The arm's own safety layer (PR #38, `retarget.safety.GuardedRobot`: wrist distance sensor, contact check,
  stop latch) is wired in but only active once #29 and #38 are merged: the stop word trips its StopLatch,
  "continue" calls `reset()` (refused while a source still says stop), the grasp runs inside `approach()`,
  and a stop from that layer pauses this loop too. The mouth slow zone and keep-out here stay as the layer above.
- A real face or mouth tracker. The marker stays until the safety plan says otherwise.
- An LLM for free speech. The rules above cover the demo; the stop word must never depend on the LLM.
