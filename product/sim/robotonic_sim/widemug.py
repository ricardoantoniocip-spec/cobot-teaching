"""Wide mugs (74-86 mm) on the v7.2 grip (opens to 55 deg) vs the v7.3 grip (opens to 75 deg), same tables.

    python -m robotonic_sim widemug --cad-new DIR_v7.3 --open-new 72.5 --trials 60 --out widemug.jsonl
Reports the slip rate by diameter for picks that reached the cup (right cup found, IK ok).
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from . import pickbench, speedtest


def apply_levers(cap_servo_nm=None, cup_friction=None):
    """Grip levers for the CAD thread: servo torque cap (joint cap = servo x 1.667) and cup friction."""
    if cap_servo_nm is not None:
        orig_init = pickbench.Sim.__init__

        def init(self, *a, **k):
            orig_init(self, *a, **k)
            import mujoco
            i = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_ACTUATOR, "grip")
            cap = cap_servo_nm * 20 / 12  # 12T pinion on 20T thumb gear
            self.m.actuator_forcerange[i] = (-cap, cap)

        pickbench.Sim.__init__ = init
    if cup_friction is not None:
        orig_xml = pickbench.scene_xml

        def xml(*a, **k):
            return [x.replace('friction="1.0 0.02 0.002"', f'friction="{cup_friction} 0.02 0.002"') for x in orig_xml(*a, **k)]

        pickbench.scene_xml = xml


def run(cad: Path | None, open_deg: float, seeds, det, label, fh, grasp_frac: float = 0.55):
    speedtest.use_cad(cad)
    pickbench.GRIP_OPEN = math.radians(open_deg - pickbench.GRIP_POSE_DEG)
    orig = pickbench.make_scene

    def wide_scene(rng):
        cups, box, light, wood = orig(rng)
        c = cups[0]
        c.r = float(rng.uniform(0.037, 0.043))  # 74-86 mm across
        return cups, box, light, wood

    pickbench.make_scene = wide_scene
    try:
        for s in seeds:
            try:
                r = pickbench.trial(s, det, grasp_frac=grasp_frac)
            except Exception as e:
                r = {"seed": s, "result": "error", "reason": str(e)}
            r["grip"] = label
            r["open_deg"] = open_deg
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            print(label, s, r.get("cup_r_mm"), r["result"], r.get("reason"), flush=True)
    finally:
        pickbench.make_scene = orig


def summary(rows):
    out = {}
    for label in sorted({r["grip"] for r in rows}):
        reached = [r for r in rows if r["grip"] == label and r.get("ik_ok") and r.get("picked_object") == "right"]
        by = {}
        for r in reached:
            d = 2 * r["cup_r_mm"]
            band = f"{(d // 4) * 4}-{(d // 4) * 4 + 3} mm"
            b = by.setdefault(band, [0, 0])
            b[0] += 1
            b[1] += r["result"] == "success"
        out[label] = {"reached_cup": len(reached), "lifted": sum(r["result"] == "success" for r in reached),
                      "slipped": sum(r.get("reason") == "cup slipped out of the fingers" for r in reached),
                      "by_diameter": {k: f"{v[1]}/{v[0]} lifted" for k, v in sorted(by.items())}}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m robotonic_sim widemug")
    ap.add_argument("--cad-old", type=Path)
    ap.add_argument("--cad-new", type=Path, required=True)
    ap.add_argument("--open-old", type=float, default=55.0)
    ap.add_argument("--open-new", type=float, default=72.5)
    ap.add_argument("--trials", type=int, default=60)
    ap.add_argument("--start-seed", type=int, default=800000)
    ap.add_argument("--out", type=Path, default=Path("widemug.jsonl"))
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--only", choices=("old", "new"), help="run one grip per process: the CAD loads only once")
    ap.add_argument("--cap-servo", type=float, help="grip servo torque cap N m (now 0.5)")
    ap.add_argument("--cup-friction", type=float, help="contact friction (MuJoCo takes the larger of cup and finger)")
    ap.add_argument("--grasp-frac", type=float, default=0.55, help="grip height as a share of 9.5 cm (0.55 = 52 mm)")
    ap.add_argument("--label", default="")
    ap.add_argument("--pitches", help="planner variant: side grip pitches in order, e.g. 0,-15,-30")
    ap.add_argument("--last-resort", default="", help="pitches tried only after the grips from above, e.g. -45")
    ap.add_argument("--back", type=float, help="straight-in distance along the hand axis, m (now 0.08 then 0.05)")
    ap.add_argument("--look", type=Path, help="learned look policy (lookrl) so more picks reach the cup")
    a = ap.parse_args(argv)
    apply_levers(a.cap_servo, a.cup_friction)
    if a.pitches:
        pickbench.PLANNER.update(pitches=tuple(float(x) for x in a.pitches.split(",")),
                                 last_resort=tuple(float(x) for x in a.last_resort.split(",") if x))
        if a.back:
            pickbench.PLANNER["backs"] = (a.back,)
    if a.look:
        pickbench.LOOK_POLICY = json.loads(a.look.read_text())
    if not a.summary:
        det = pickbench.make_detector("omdet")
        seeds = range(a.start_seed, a.start_seed + a.trials)
        if a.only is None:
            raise SystemExit("pass --only old or --only new (one CAD per process)")
        with a.out.open("a") as fh:
            if a.only != "new":
                run(a.cad_old, a.open_old, seeds, det, f"v7.2 (55 deg){a.label}", fh, a.grasp_frac)
            if a.only != "old":
                run(a.cad_new, a.open_new, seeds, det, f"v7.3 ({a.open_new:g} deg){a.label}", fh, a.grasp_frac)
    rows = [json.loads(x) for x in a.out.read_text().splitlines() if x.strip()]
    print(json.dumps(summary(rows), indent=1))
    return 0
