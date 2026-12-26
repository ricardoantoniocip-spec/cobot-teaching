# Isaac Sim test hour: arm v7.2

24 Dec 2026. One paid hour on a rented L40S graphics card. It checks the v7.2 arm in a second simulator (NVIDIA PhysX and RTX), next to our free MuJoCo results. Everything that needs no graphics card is prepared beforehand, so the paid time is spent only on physics and rendering.

**What it can prove:** whether two different physics engines agree on torques, speed, reach and cup grips. It also shows whether the cup detector still works on realistic, ray-traced camera pictures. **What it can't prove:** anything about the real servos, belts, friction or the real camera. Those still need the bench.

## The tests

Every test replays the same joint targets that MuJoCo used: same IK, same timing, 2 ms physics steps, the same servo stiffness and torque caps, and the shoulder spring (6.5 N·m × sin). A test passes when Isaac agrees with MuJoCo within the margin below.

| # | Test | What runs | Pass if | MuJoCo today |
|---|---|---|---|---|
| T1 | Import | v7.2 URDF + CAD meshes → USD, 7 joints, finger contact pieces | All joints present, arm mass within 1% of CAD | 6.43 kg |
| T2 | Joint sweep | Each joint from end to end at its speed cap | No joint held back by more than 5° (a self-collision would hold it) | Not tested |
| T3 | Stretched hold, 1 kg | Out to 52 cm at shoulder height, hold 5 s | No joint at its torque limit; shoulder, elbow and wrist torque within 15% of MuJoCo | Shoulder 8.0, elbow 7.7 of 8.8, wrist 3.5 N·m |
| T4 | Cup to mouth, 1 kg | The whole cycle at 25°/s shoulder cap | No joint at its limit; hand within 20 mm of the plan | 18.1 s to the mouth; elbow 7.3 of 8.8 N·m |
| T5 | Care home jobs | 7 jobs (phone, remote, glasses, 1 L bottle, book behind, shelf, cup) | Same works/fails verdict as MuJoCo for every job | 6 of 8 work (floor skipped here) |
| T6 | Cup picks with finger contact | 40+ picks: cups of 6–8.5 cm, MuJoCo's exact move targets including its camera error | Isaac's success rate within 15 points of MuJoCo's | See the 4-hour run |
| T7 | Wrist camera realism | 60 ray-traced wrist-camera pictures of random tables (cups, box, light). OmDet runs on them afterwards, on a free CPU | Asked cup found in ≥ 90% and position error median ≤ 5 mm, compared with MuJoCo's pictures of the same shots | About 3 mm median |

T8 (marketing renders) is left out of the hour. It can be added if time is left over.

**Order and time** (on the card, after start-up): T1 about 2 min, T2 about 3, T3 and T4 about 3, T5 about 8, T6 about 20, T7 about 15 (16 path-traced samples per picture). That makes about 50 minutes, with 10 minutes spare. Each test saves its result the moment it ends, so a stopped job keeps everything it finished.

## Before the paid hour (free, done in our cloud)

- `python -m robotonic_sim isaac-export BUNDLE --picks 80 --shots 60` writes the bundle:
  - URDF and meshes
  - every move's targets
  - the scenes
  - MuJoCo's results
  - MuJoCo's own camera pictures
- `isaac/run_isaac_tests.py`: the Isaac script (Isaac Sim 6.3, headless; 5.1 crashed on the rented card's 620 driver).
- `isaac/detect_pictures.py`: the OmDet step for T7 afterwards.

## How it runs

1. **Smoke check** (about 15 min, about $0.45): download the Isaac Sim 6.3 container, import the arm, run 1 s of physics and take 1 picture. If an Isaac API name differs, it gets fixed here, cheaply, and not in the paid hour.
2. **Test hour** (time limit 75 min): T1–T7 in one job.
3. **Afterwards** (free): OmDet on the pictures, a comparison table, and a short report.

The results land in a private Hugging Face dataset (`ricardocipriano/robotonic-isaac-test`) and in project files `arm-sim/isaac-test/`.

## Provider and cost

**Recommended: Hugging Face Jobs, 1× L40S, [$1.80/h, billed per minute](https://huggingface.co/docs/hub/jobs-pricing).**

- Why:
  - Claude can start and stop the jobs from here, so you don't type anything on a server.
  - You pay from a prepaid credit balance, and a job only runs while the balance is positive, so the balance is a hard spending limit.
  - Each job also has a time limit, after which it stops and billing stops.
  - Storage is a private dataset on your account, free.
- Alternatives:
  - RunPod L40S at [$1.09/h](https://www.runpod.io/gpu-models/l40s) is cheaper, but you would have to type commands on the server.
  - AWS g6e.xlarge at [$1.97–2.33/h](https://aws-pricing.com/g6e.xlarge.html) needs a GPU quota request on a new account, which can take a day.

| Item | Time | Cost |
|---|---|---|
| Smoke check (includes downloading the container) | ~15 min | ~$0.45 |
| Test hour (time limit 75 min) | 60–75 min | $1.80–2.25 |
| One re-run if something breaks | ≤ 30 min | ≤ $0.90 |
| Storage (private HF dataset) | — | $0 |
| **Expected total** | | **~$2.50, at most ~$3.60** |

**Spending limit:** a $5 cap. Claude stops everything at $5 used, and the prepaid balance can't be overspent.

## What Ricardo does (iPhone, about 3 minutes)

1. Open huggingface.co/settings/billing (signed in as ricardocipriano).
2. Add a card and buy the smallest credit top-up offered ($10 is more than enough).
3. Reply "go" in the thread. That also means you accept NVIDIA's Isaac Sim licence for this test, since the container asks for it.

Claude's link to Hugging Face expires today at about 17:00. If the go comes later, reconnect the Hugging Face connector when the card asks.

## Start command (for Claude)

Hugging Face job, flavour `l40sx1`, image `nvcr.io/nvidia/isaac-sim:6.3.0`, volume `hf://datasets/ricardocipriano/robotonic-isaac-test:/work:rw`, timeout 20 min (smoke) or 75 min (full):

```
/bin/sh -c 'cd /tmp && /isaac-sim/kit/python/bin/python3 -c "import io,tarfile,urllib.request as u;tarfile.open(fileobj=io.BytesIO(u.urlopen(\"https://codeload.github.com/ricardoantoniocip-spec/cobot-teaching/tar.gz/refs/heads/claude/project-thread-wi34oe\").read())).extractall(\"/tmp/src\")" && sh /tmp/src/*/product/sim/isaac/job.sh smoke'
```

Afterwards: `python isaac/detect_pictures.py isaac/bundle RESULTS/full/pictures` and the same for MuJoCo's pictures (re-made with `isaac-export`), then compare.
