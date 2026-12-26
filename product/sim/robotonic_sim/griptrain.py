"""Learn where and how Kimmy grips each kitchen object (round 3's biggest remaining failures are at the grip).

For each kind (mug, apple, banana, bowl) this tunes the grip settings in kitchen.GRIP with cross-entropy search,
a simple black-box reinforcement learning method: try a population of settings, keep the best quarter, move
towards them, repeat. Reward = share of tables where the object is lifted 5 cm (and a mug or bowl stays upright), with partial credit
for near misses. The before/after check counts clean lifts only.

Training tables are fast: the position estimate is the truth plus camera-sized noise (spread taken from round 3:
mug/banana ~7-8 mm, apple/bowl ~4 mm), the banana's direction comes from the real picture method, and the
detector is skipped. The fair test is separate: the full pick (detector and all) on round 3's tables
(`kitchen --grip FILE --start-seed 1000`), which training never sees (training uses seeds from 50,000).

Grip force stays at 0.5 N m at the servo (the safe limit from the CAD thread). The sim's rubber is only a guess,
so learned numbers are a starting point for the bench, not a promise.

    python -m robotonic_sim griptrain --kind banana --hours 6 --out griptrain/banana.json
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

from . import kitchen as kt
from . import pickbench as pb

# parameter name: (low, high) per kind
SPACE = {
    "mug": {"h_frac": (0.25, 0.85), "push": (-0.02, 0.025)},
    "apple": {"h_frac": (0.25, 0.8), "push": (-0.02, 0.025)},
    "banana": {"z": (0.004, 0.035), "roll_off": (-0.7, 0.7), "push": (-0.025, 0.025)},
    "bowl": {"inset": (0.0, 0.035), "z_off": (-0.035, 0.0), "roll_off": (-0.7, 0.7)},
}
NOISE_MM = {"mug": 7.0, "apple": 3.5, "banana": 8.0, "bowl": 4.0}


def banana_box(sim, o, cam) -> tuple[float, float, float, float] | None:
    """Tight picture box around the object's real mesh at its settled pose (stands in for the detector's box).
    A loose square box made the picture method read the banana's direction about 90 degrees off."""
    import mujoco

    b = mujoco.mj_name2id(sim.m, mujoco.mjtObj.mjOBJ_BODY, "cup0")
    v = kt.mesh(o.kind)["v"][::7]
    world = v @ sim.d.xmat[b].reshape(3, 3).T + sim.d.xpos[b]
    c2b = np.linalg.inv(sim.base_to_cam())
    q = (c2b @ np.c_[world, np.ones(len(world))].T).T
    if np.any(q[:, 2] <= 0.01):
        return None
    us = cam.matrix[0, 0] * q[:, 0] / q[:, 2] + cam.matrix[0, 2]
    vs = cam.matrix[1, 1] * q[:, 1] / q[:, 2] + cam.matrix[1, 2]
    return float(us.min()), float(vs.min()), float(us.max()), float(vs.max())


def fast_trial(seed: int, kind: str, params: dict | None) -> dict:
    rng = np.random.default_rng(seed)
    sc = kt.make_scene(rng, kind, "normal")
    target = sc[0][0]
    sim = pb.Sim(sc, seed)
    truth = np.array(target.xy)
    noise = np.random.default_rng(seed + 991).normal(0, NOISE_MM[kind] / 1000, 2)
    est2 = truth + noise
    old = dict(kt.GRIP[kind])
    if params:
        kt.GRIP[kind].update(params)
    try:
        axis = None
        if kind == "banana":
            sim.look_from(est2)
            box = banana_box(sim, target, sim.intrinsics())
            if box is not None:
                axis = kt.long_axis(sim.picture(), box, sim.base_to_cam())
        res = {"seed": seed, "kind": kind}
        return kt.grasp_and_lift(sim, target, est2, axis, 0, res, seed)
    finally:
        kt.GRIP[kind] = old


def reward(r: dict) -> float:
    """1 for a clean lift; partial credit so the search can climb when nothing succeeds yet (bowls: held clear of the
    table but tilted earns more the more level it hangs)."""
    if r["result"] == "success":
        return 1.0
    if r.get("bowl_clear"):
        return 0.5 * (1 - min(r.get("tilt_deg", 90), 90) / 90)
    return 0.25 * min(max(r.get("lift_mm") or 0, 0) / 50, 1)


def score(kind: str, params: dict | None, seeds, success_only: bool = False) -> float:
    rs = [fast_trial(s, kind, params) for s in seeds]
    return float(np.mean([(r["result"] == "success") if success_only else reward(r) for r in rs]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m robotonic_sim griptrain")
    ap.add_argument("--kind", choices=list(SPACE), required=True)
    ap.add_argument("--hours", type=float, default=6.0, help="stop starting new rounds after this")
    ap.add_argument("--pop", type=int, default=14)
    ap.add_argument("--scenes", type=int, default=14, help="training tables per candidate per round")
    ap.add_argument("--test", type=int, default=60, help="held-out fast tables for the before/after check")
    ap.add_argument("--cad", type=Path)
    ap.add_argument("--look-pitch", type=float)
    ap.add_argument("--lift-v", type=float, default=0.03)
    ap.add_argument("--out", type=Path, required=True, help="json, rewritten after every round (resumes from it)")
    ap.add_argument("--grip", type=Path, help="start from these grip settings (kitchen --grip file)")
    ap.add_argument("--size-var", type=float, default=0.0, help="objects 1 ± this in size (kitchen --size-var)")
    a = ap.parse_args(argv)
    if a.grip:
        kt.use_grip(a.grip)
    kt.SIZE_VAR = a.size_var
    pb.use_cad(a.cad)
    pb.scene_xml = kt.scene_xml
    if a.look_pitch is not None:
        pb.LOOK_PITCH = math.radians(a.look_pitch)
    kt.LIFT_V = a.lift_v
    names = list(SPACE[a.kind])
    low = np.array([SPACE[a.kind][n][0] for n in names])
    high = np.array([SPACE[a.kind][n][1] for n in names])
    start = np.clip([kt.GRIP[a.kind][n] for n in names], low, high)
    start = np.where((start == low) | (start == high), (low + high) / 2, start)  # default outside the range: middle
    state = json.loads(a.out.read_text()) if a.out.exists() else {}
    st = state.get(a.kind, {})
    mean = np.array(st.get("mean", start), dtype=float)
    std = np.array(st.get("std", (high - low) / 4), dtype=float)
    hist = st.get("history", [])
    rng = np.random.default_rng(len(hist) + 7)
    t_end = time.time() + a.hours * 3600 - sum(h.get("minutes", 0) for h in hist) * 60
    it = len(hist)
    a.out.parent.mkdir(parents=True, exist_ok=True)

    def save(extra=None):
        st = {"names": names, "mean": [round(float(v), 4) for v in mean], "std": [round(float(v), 4) for v in std],
              "params": {n: round(float(v), 4) for n, v in zip(names, mean)}, "history": hist, **(extra or {})}
        state[a.kind] = {**state.get(a.kind, {}), **st}
        a.out.write_text(json.dumps(state, indent=1))

    while time.time() < t_end and not state.get(a.kind, {}).get("done"):
        t0 = time.time()
        seeds = range(50000 + it * a.scenes, 50000 + (it + 1) * a.scenes)
        pop = np.clip(rng.normal(mean, std, (a.pop, len(names))), low, high)
        pop[0] = mean
        scores = np.array([score(a.kind, dict(zip(names, p)), seeds) for p in pop])
        elite = pop[np.argsort(-scores)[: max(3, a.pop // 4)]]
        mean, std = elite.mean(0), np.maximum(elite.std(0), (high - low) / 40)
        hist.append({"round": it, "best": round(float(scores.max()), 3), "mean_score": round(float(scores.mean()), 3),
                     "current": round(float(scores[0]), 3), "params": [round(float(v), 4) for v in mean],
                     "minutes": round((time.time() - t0) / 60, 1)})
        print(a.kind, hist[-1], flush=True)
        save()
        it += 1
        if it >= 6 and np.all(std <= (high - low) / 39):
            break  # settled
    test = range(90000, 90000 + a.test)
    before, after = score(a.kind, None, test, True), score(a.kind, dict(zip(names, mean)), test, True)
    save({"done": True, "test_before": round(before, 3), "test_after": round(after, 3), "test_tables": a.test,
          "default": {n: kt.GRIP[a.kind][n] for n in names}})
    print(a.kind, "held-out fast tables: before", before, "after", after, flush=True)
    return 0
