# Rule-based baseline for testing AI decisions (25 Dec 2026)

This is for the local-AI thread. It covers how to run the free simulator, which scenes to use, today's rule-based numbers, and where each decision is made in the code. Everything here is in simulation of an unbuilt arm. Branch `claude/project-thread-wi34oe` (PR 69).

## Run it

MuJoCo, CPU only. Headless needs a virtual display: `Xvfb :99 &` then `DISPLAY=:99 MUJOCO_GL=glfw`.

```
cd product/sim
python -m robotonic_sim kitchen --cad cad/sim-export-v7.5 --look-pitch -45 --smart-pick --lift-v 0.03 \
  --grip robotonic_sim/grip_r3.json --trials 120 --start-seed 1000 --out base.jsonl
python -m robotonic_sim kitchen --summary --out base.jsonl
```

There's one line per pick in the jsonl: asked object, result, failure reason, position errors, grip used, and tilt.

## Fair scenes

- Seeds 1000-1149 are the round 3 tables (kind = seed % 5: mug, bowl, plate, banana, apple). Compare on these.
- Seeds 50,000+ are used by the grip trainer. Keep training of any AI on other seeds, such as 200,000+, so the test stays fair.
- `--scene hard` gives dim light, side light and clutter (seeds 3000+).

## Today's rule-based numbers (MuJoCo)

| Setup | Lifted |
|---|---|
| Round 2 software, 150 object tables | 17% |
| Round 3 smart pick (shape check, ask when unsure) | 28% |
| All round 3 fixes, Gemini camera, v7.5 pads | 33% (41% without plates) |
| + bowl size check | bowl questions 14 → 0 |
| + trained mug grip | mugs 53% → 65% (60 full picks) |

Top failures now: slips while lifting, fingers missing (banana), IK out of reach (near objects), and bowls hanging tilted. Wrong-object picks are rare (about 1-2%).

## Where the rules make decisions (candidates for AI)

| Decision | Code | Rule today |
|---|---|---|
| Which box is the asked object, or ask the person | `robotonic_sim/kitchen.py` `find_kind` | Detector scores for all names + size check; ask when it's too close to call |
| Where to look next (scan, close-up, look again) | `kitchen.trial`, `pickbench._learned_look`, `lookrl.look_pose` | Fixed scan poses, a learned close-up pose per distance band, 3 fallback looks |
| Which grip (side / above / rim, pitch, roll) | `kitchen.grip_options`, `kitchen.GRIP` | Fixed order per object kind, first one IK can reach |
| Grip and lift | `kitchen.grasp_and_lift` | Close, lift 8 cm in steps at 3 cm/s |

`kitchen.trial(seed, detector, sim_cls=...)` runs one whole pick. To try an AI policy, replace one of the functions above and keep everything else the same. Stop and safety limits stay rule-based.

## Result (25 Dec 2026)

The AI-against-rules test is in `robotonic_sim/decide.py`, with results in `findings/ai-decisions-vs-rules.md`. On 150 tables, the hybrid (rules for known jobs, local Qwen3 4B when the rules don't understand) was right 91% of the time, against 80% for rules alone. It lifted 24 of 150 requests, against 11 for rules alone. Pictures added almost nothing beyond the text list.
