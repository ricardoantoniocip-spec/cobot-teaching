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


def run(cad: Path | None, open_deg: float, seeds, det, label, fh):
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
                r = pickbench.trial(s, det)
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
    ap.add_argument("--look", type=Path, help="learned look policy (lookrl) so more picks reach the cup")
    a = ap.parse_args(argv)
    if a.look:
        pickbench.LOOK_POLICY = json.loads(a.look.read_text())
    if not a.summary:
        det = pickbench.make_detector("omdet")
        seeds = range(a.start_seed, a.start_seed + a.trials)
        if a.only is None:
            raise SystemExit("pass --only old or --only new (one CAD per process)")
        with a.out.open("a") as fh:
            if a.only != "new":
                run(a.cad_old, a.open_old, seeds, det, "v7.2 (55 deg)", fh)
            if a.only != "old":
                run(a.cad_new, a.open_new, seeds, det, f"v7.3 ({a.open_new:g} deg)", fh)
    rows = [json.loads(x) for x in a.out.read_text().splitlines() if x.strip()]
    print(json.dumps(summary(rows), indent=1))
    return 0
