"""Learn where the wrist camera should take its second look (the weakest step in the cup-pick benchmark).

Today the second look puts the camera straight down above the first estimate. Beyond about 30 cm the wrist hits
its +100 degree limit, the camera tilts away and the cup is often lost. This learns, for each distance band, a
better look: hand height, hand pitch and how far short of the cup the hand stops. Method: cross-entropy policy
search (a simple black-box reinforcement learning method). Reward per try: 1 when the asked cup is found within
10 mm of the truth, less as the error grows, 0 when not found or the pose is out of reach. Same scenes, camera,
detector (OmDet-Turbo) and servo jitter as the benchmark.

    python -m robotonic_sim lookrl --iters 6 --pop 12 --scenes 8 --out look_policy.json
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from . import pickbench

BANDS = [(0.25, 0.32), (0.32, 0.38), (0.38, 0.43), (0.43, 0.50)]
# parameters: hand height (m), hand pitch (deg), stop-short distance (m, along the bearing)
LOW = np.array([0.22, -75.0, 0.00])
HIGH = np.array([0.45, -20.0, 0.22])
START = np.array([0.33, -60.0, 0.06])  # roughly today's look


def look_pose(sim, xy, params, jitter=True):
    """Hand at height z, pitch p, `back` m short of xy along the bearing from the base. None if out of reach."""
    z, pdeg, back = params
    r = float(np.hypot(*xy))
    bearing = np.asarray(xy) / max(r, 1e-6)
    hand = np.array([*(bearing * max(r - back, 0.12)), z])
    pitch = math.radians(pdeg)
    q = sim.ik.solve(*hand, pitch, 0.0, q_prev=list(sim.q))
    if np.linalg.norm(np.array(sim.ik.fk(q)) - hand) > 0.003:
        return None
    if jitter:
        q = np.array(q) + np.radians(sim.rng.normal(0, 0.5, 5))
    sim._teleport_keep_cups(q)
    return q


def reward(err_mm):
    if err_mm is None:
        return 0.0
    return float(max(0.0, 1.0 - max(err_mm - 10.0, 0.0) / 40.0))


def score(params, scenes, detector, band):
    from retarget.find import find_object

    total = 0.0
    for seed in scenes:
        rng = np.random.default_rng(seed)
        scene = pickbench.make_scene(rng)
        cups = scene[0]
        sim = pickbench.Sim(scene, seed)
        truth = np.array(cups[0].xy)
        first = truth + rng.normal(0, 0.008, 2)  # a first estimate like the scan gives (median a few mm, some cm)
        if params is None:  # today's look: camera straight above the estimate
            sim.look_from(first, jitter_mm=2.0, jitter_deg=0.5)
        elif look_pose(sim, first, params) is None:
            continue  # out of reach: reward 0
        f, _ = find_object(sim.picture(), f"{cups[0].colour} cup", detector, cam=sim.intrinsics(),
                           base_to_cam=sim.base_to_cam(), height_m=pickbench.CUP_H_ASSUMED, cross_check=False)
        err = None
        if f is not None and f.xyz_mm is not None:
            err = float(np.linalg.norm(np.array(f.xyz_mm[:2]) / 1000 - truth)) * 1000
        total += reward(err)
    return total / len(scenes)


def scenes_in_band(band, n, start):
    out, seed = [], start
    while len(out) < n:
        rng = np.random.default_rng(seed)
        cups = pickbench.make_scene(rng)[0]
        if band[0] <= math.hypot(*cups[0].xy) < band[1]:
            out.append(seed)
        seed += 1
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m robotonic_sim lookrl")
    ap.add_argument("--iters", type=int, default=6)
    ap.add_argument("--pop", type=int, default=12)
    ap.add_argument("--scenes", type=int, default=8, help="training tables per band per try")
    ap.add_argument("--test", type=int, default=20, help="held-out tables per band for the final check")
    ap.add_argument("--detector", default="omdet")
    ap.add_argument("--out", type=Path, default=Path("look_policy.json"))
    ap.add_argument("--band", help="learn only this band, e.g. 0.25-0.32")
    ap.add_argument("--cad", type=Path)
    a = ap.parse_args(argv)
    from .speedtest import use_cad

    print("model:", "CAD export" if use_cad(a.cad) else "box stand-in", flush=True)
    det = pickbench.make_detector(a.detector)
    rng = np.random.default_rng(1)
    policy = json.loads(a.out.read_text()) if a.out.exists() else {}
    for b in BANDS:
        key = f"{b[0]:.2f}-{b[1]:.2f}"
        if (key in policy and policy[key].get("done")) or (a.band and key != a.band):
            continue
        t0 = time.time()
        mean, std = START.copy(), (HIGH - LOW) / 4
        train = scenes_in_band(b, a.scenes * a.iters, 700000)
        history = []
        for it in range(a.iters):
            scenes = train[it * a.scenes:(it + 1) * a.scenes]
            pop = np.clip(rng.normal(mean, std, (a.pop, 3)), LOW, HIGH)
            pop[0] = mean  # keep the current best guess in the race
            scores = np.array([score(p, scenes, det, b) for p in pop])
            elite = pop[np.argsort(-scores)[: max(2, a.pop // 4)]]
            mean, std = elite.mean(0), np.maximum(elite.std(0), (HIGH - LOW) / 40)
            history.append({"iter": it, "best": round(float(scores.max()), 3), "mean_score": round(float(scores.mean()), 3),
                            "params": [round(float(v), 3) for v in mean]})
            print(key, history[-1], flush=True)
        test = scenes_in_band(b, a.test, 900000)
        policy[key] = {"height_m": round(float(mean[0]), 3), "pitch_deg": round(float(mean[1]), 1),
                       "stop_short_m": round(float(mean[2]), 3), "learned_score": round(score(mean, test, det, b), 3),
                       "old_score": round(score(None, test, det, b), 3), "history": history, "done": True,
                       "minutes": round((time.time() - t0) / 60, 1)}
        a.out.write_text(json.dumps(policy, indent=1))
        print(key, {k: v for k, v in policy[key].items() if k != "history"}, flush=True)
    return 0
