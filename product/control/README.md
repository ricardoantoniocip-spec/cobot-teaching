# Kimmy control app

A control screen for Kimmy: camera pictures, a big STOP, buttons for his skills, a jog pad, and an optional
**Claude Opus test pilot** that looks through the cameras and chooses what Kimmy does next. It runs on the
laptop; the iPhone opens the same screen in Safari over Wi-Fi. Today it drives the **simulator** (the Kimmy arm
isn't built yet). The real arm plugs in after the January bench tests.

```
iPhone Safari ─┐                         ┌─> simulator (MuJoCo, now)
laptop browser ┴─> python -m kimmy_control ─┤
                     │  checked skills      └─> real Kimmy arm (product/arm + ESP32 safety box, later)
                     └─> Opus pilot (optional, cloud) picks ONE checked skill at a time
```

## Start it (Windows laptop)

```
cd C:\dev\cobot-teaching
git pull
cd product\control
pip install -r requirements.txt
python -m kimmy_control
```

The browser opens at http://127.0.0.1:8765. Try: tap **red cup**, then **Bring to mouth**, then **Put back**.

| Option | What it does |
|---|---|
| `--lan` | iPhone on the same Wi-Fi can open it too. The laptop prints the address and a 6-digit PIN. |
| `--camera 0` | adds a USB webcam picture (e.g. the wrist camera) next to the simulator's two cameras |
| `--seed 7` | moves the objects a little, for a different table |
| `--real` | the real arm: refused on purpose until it's connected (see `kimmy_control/real.py`) |

## iPhone

1. On the laptop: `python -m kimmy_control --lan`. It prints e.g. `http://192.168.1.23:8765   PIN 482913`.
2. On the iPhone (same Wi-Fi), open that address in Safari and type the PIN.
3. Share button > **Add to Home Screen**: Kimmy gets an app icon and opens full screen.

STOP works from any device that can reach the page, without the PIN. Everything else needs the PIN.

Not built yet, on purpose: a native iOS app (App Store, TestFlight) and use from outside the home Wi-Fi. A
native app adds little until the real arm exists, and remote control of a real arm from another country isn't
safe. For the simulator only, a private network like Tailscale would let the iPhone reach the laptop from
anywhere; ask first if that's wanted.

## The Opus test pilot (tab "Opus pilot")

Type a task ("get me the red cup so I can drink, then put it back"), choose:

- **Brain**: *Practice* is a fixed script, no AI, free: it tries the screen and the approval flow. *Claude Opus*
  is the real AI (`claude-opus-5-6`), paid.
- **Moves**: *Ask me first* shows Allow / Deny for every motion. *Auto* runs motions without asking and only
  works in the simulator.
- **Spending cap** (default USD 0.50) and **step cap** (default 20): the run stops at either.

What Opus gets: the wrist and room pictures (512x384), the arm's state and the object list, and a tool for each
skill. Fixed code plans and checks every move, exactly as for a screen button. A refused move goes back to Opus
as an error; it's told not to work around it. Opus has no tool for resetting STOP, changing limits or speeds, or
the ESP32. STOP also ends the run. Each run's text log is saved to `product/control/logs/` (pictures are never
saved).

**To use Opus** you need an Anthropic API account (separate from claude.ai):

```
ant auth login        # or: set ANTHROPIC_API_KEY=sk-ant-...
```

ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart . Start the app after signing in.

**Cost estimate (not measured yet):** about USD 0.10-0.40 per task. Opus 5.6 costs USD 4 per million input
tokens and USD 20 per million output tokens, cache reads USD 0.20 (https://platform.claude.com/docs/en/about-claude/pricing).
A picture at 512x384 is about 260 tokens; a fetch-drink-put-back run is 6-10 calls. The screen shows the running
cost, worked out from what the API reports.

Other API settings: thinking "adaptive", effort "medium", prompt caching on, and `fallbacks: "default"` (if Opus
declines a request, the API retries it on a fallback model). Opus 5.6 needs the account's 30-day data retention.

**Privacy:** camera pictures go to Anthropic. That's allowed for these tests only (Ricardo's request, 26 Dec 2026),
never for users: the product keeps pictures on the arm (docs/compliance/privacy-and-ai-law.md). Use the simulator,
or the real arm with no people in the camera view.

## Safety (software, for tests)

Every move from any source passes `kimmy_control/safety.py` before the arm moves, for the whole path:

- STOP latch: everything holds until a person taps **Reset stop** twice on the screen.
- Workspace box, at least 30 mm above the table. Unreachable targets are refused, not "stretched towards".
- Face: never closer than 50 mm to the mouth marker; 50 mm/s within 150 mm of it.
- Speed: 200 mm/s free, 120 mm/s holding something, per-joint caps from the arm model. Nudges at most 50 mm.

On the real arm, STOP and the power relays belong to the ESP32 safety box and work without this program, the
laptop or the AI; this app only asks.

## What the simulator does and doesn't do

- Arm: the stand-in Kimmy model from `product/sim/robotonic_sim` (old v4 geometry, boxes), fast IK from
  `product/teach/retarget/fastik.py`, hand kept level. With a level hand it reaches about 380-540 mm out at table
  height, so the objects sit there.
- Joints follow the plan exactly: no torques, no sag.
- Grasp: the hand "holds" an object if it closes within 25 mm of the grip point. Real finger contact is in
  `robotonic_sim pickbench`.
- Object finder: true positions plus 3 mm noise, standing in for OmDet-Turbo.

## Next

- Teach by hand screen (free-drive, record waypoints, play back) on top of `product/arm/robotonic_arm/handguide.py`
  and `teach.py` (draft PR 80), once that and the real-arm backend are in.
- Real-arm backend through `product/arm` (PR 70) after the January bench tests; Opus then only in "ask me first".
- The newer arm geometry (v7.x CAD) in place of the stand-in.

## Tests

```
python -m pytest tests -q
```

15 tests: safety rules, fetch-drink-put-back in the simulator, STOP latch, the Opus loop with a fake client
(request shape, pictures sent, refusals, Deny, spending cap, STOP), the practice pilot, and the web API (PIN,
STOP without PIN). No API key or cost needed.
