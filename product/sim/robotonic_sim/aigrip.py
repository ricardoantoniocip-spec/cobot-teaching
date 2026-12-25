"""AI plans the grip for a thing it was not trained on; the fast solver does the joints.

Kimmy's trained grips are per object name (kitchen.GRIP: mug, apple, banana, bowl, plate). For a NEW thing there
is no entry. Here the object's name is hidden: the arm measures it (straight-down look + depth camera: width, length,
height, long-axis direction, open top or solid) and a local model chooses, in words,

    approach (side / above / near rim from above / side of rim with the hand turned), hand pitch, grip height,
    which way the fingers close (across or along the long axis), and up to 3 options in order,

plus one sentence Kimmy says before moving ("I'll lift it from above, OK?"). The fast closed-form IK turns each
option into joint angles and checks reach; the first reachable one runs. The AI never sends joint angles; speed,
torque and the slow zone stay with the safety layer.

    python -m robotonic_sim aigrip --planner trained|plain|ai --trials 100 --out aigrip-ai.jsonl [--url http://127.0.0.1:8080]

planner
  trained   today's per-name grips (kitchen.grip_options with the true kind; round 3 learned grips)
  plain     what code would do for an unknown thing without AI: the generic cup grip at the measured height
  ai        the local model's plan from the measurements (answers straight away)
  ai-skill  the local model only chooses which TRAINED grip fits the measurements (skills described by shape)
  ai-think  the same model, allowed to reason first (on the cloud CPU: ~9 min per answer, impractical)

Seeds 1000-1099 are the fair round 3 tables (kind = seed % 5). Speeds are on a cloud CPU, not the Jetson.
"""

from __future__ import annotations

import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np

from . import kitchen as kt

HAND = ("Your hand has three fingers (a thumb against two fingers). Between the fingertips it opens to about 100 mm. "
        "It grips gently (about 0.5 N m), so heavy or slippery things can slip. A wrist camera sits above the fingers.")

SYSTEM = f"""You are the motion planner of Kimmy, an assistive robot arm. You must lift an object you have never seen.
You do not know its name, only what the arm measured. {HAND}
You choose HOW to grip; a solver turns your choice into joint angles and checks that the arm can reach it.
Approaches:
  "side"      fingers close around the object from the arm's side, hand pitch 0 (level) to -45 (tilted down); "height" = grip height as a fraction of the object's height (0..1)
  "above"     hand comes straight down (pitch -90 to -60); "height" = how far below the top the fingertips close, in mm
  "rim"       pinch the near edge from above (for things too wide for the hand); "inset_mm" = how far in from the edge
  "side_rim"  hand turned 90 deg, thumb under the near edge and fingers on the inside wall (for wide open containers); pitch -30 to -75; "inset_mm"
"close": "across" = fingers close across the long axis, "along" = along it (ignored for round things).
Physics to use: a thing narrower than about 90 mm fits between the fingers; grip it around its middle or upper half from the side, or from above if it is low or long. Wider things only fit by an edge (rim, or side_rim for open containers, which holds them level). Long thin things: from above, fingers closing across. Very low things (under 30 mm) can't be gripped from the side. Give 3 different options so the solver has a fallback if one is out of reach.
Answer with ONE line of JSON and nothing else:
{{"options": [{{"approach": "...", "pitch": -30, "height": 0.5, "inset_mm": 15, "close": "across"}}, ...up to 3, best first], "say": "one short sentence to the person, asking if it is OK"}}"""


# the trained grips, described by shape only (the AI never hears the object names they were trained on)
SKILLS = {
    "tall_side": ("mug", "side grip around the upper middle, hand level: for things narrower than 90 mm and taller than 60 mm (open or closed)"),
    "round_side": ("apple", "side grip around the middle: for small round solid things up to 90 mm, about as tall as wide"),
    "long_above": ("banana", "from above, fingers closing across the long axis: for long thin low things"),
    "container_rim": ("bowl", "pinch the near rim from above: for open containers wider than the hand"),
    "flat_rim": ("plate", "pinch the near edge from above: for flat wide things lower than 35 mm"),
}
SKILL_SYSTEM = f"""You are the motion planner of Kimmy, an assistive robot arm. You must lift an object you have never seen.
You do not know its name, only what the arm measured. {HAND}
Kimmy has trained grip skills. Pick the skill whose description best fits the measurements:
""" + "\n".join(f'  "{k}": {v[1]}' for k, v in SKILLS.items()) + """
Answer with ONE line of JSON and nothing else: {"skill": "...", "say": "one short sentence to the person, asking if it is OK"}"""


# ------------------------------------------------------------------------------------------------ measure


def object_pixels(img, box):
    """Pixels in the box that differ from the box edge (the table): the object's own outline."""
    x0, y0, x1, y1 = (round(v) for v in box)
    x0, y0 = max(x0, 0), max(y0, 0)
    crop = img[y0:y1, x0:x1].astype(np.int16)
    if crop.shape[0] < 6 or crop.shape[1] < 6:
        return None
    border = np.concatenate([crop[0], crop[-1], crop[:, 0], crop[:, -1]])
    ys, xs = np.nonzero(np.abs(crop - np.median(border, axis=0)).sum(axis=2) > 60)
    return (xs + x0, ys + y0) if len(xs) >= 30 else None


def connected_to(pts: np.ndarray, xy0, cell: float = 0.006) -> np.ndarray:
    """Points of the table-top blob (5 mm grid, touching cells) nearest to xy0."""
    from scipy import ndimage

    ij = np.floor((pts[:, :2] - pts[:, :2].min(0)) / cell).astype(int)
    grid = np.zeros(ij.max(0) + 1, bool)
    grid[ij[:, 0], ij[:, 1]] = True
    lab, n = ndimage.label(ndimage.binary_closing(grid, iterations=2) | grid)
    if n <= 1:
        return pts
    ids = lab[ij[:, 0], ij[:, 1]]
    near = int(np.argmin(np.hypot(*(pts[:, :2] - np.asarray(xy0)).T)))
    return pts[ids == ids[near]]


def measure(sim, est2, detector, name, rng) -> dict:
    """Look straight down at est2 and measure what is there from the colour + depth pictures. The name is used only
    to find the box; nothing about the kind of object is passed on."""
    sim.look_from(est2)
    img = sim.picture()
    cam, b2c = sim.intrinsics(), sim.base_to_cam()
    dets = sorted(detector.find(img, [name], min_score=0.15), key=lambda d: -d.score)
    out = {"seen": bool(dets)}
    px = object_pixels(img, dets[0].box) if dets else None
    if px is None:
        out["seen"] = False
        return out
    xs, ys = px
    z = sim.depth()
    zz = z[ys, xs].astype(np.float64) * (1 + kt.DEPTH_NOISE * rng.standard_normal(len(xs)))
    k = cam.matrix
    pts = np.stack([(xs + 0.5 - k[0, 2]) / k[0, 0] * zz, (ys + 0.5 - k[1, 2]) / k[1, 1] * zz, zz, np.ones_like(zz)], 1)
    pb_ = (np.asarray(b2c) @ pts.T).T[:, :3]
    pb_ = pb_[(pb_[:, 2] > 0.004) & (pb_[:, 2] < 0.2)]  # above the table, below anything silly
    if len(pb_) < 30:
        out["seen"] = False
        return out
    pb_ = connected_to(pb_, est2)  # the box can hold a neighbour too: keep only the blob under the estimate
    if len(pb_) < 30:
        out["seen"] = False
        return out
    h = float(np.percentile(pb_[:, 2], 95))
    xy = pb_[:, :2]
    c = xy.mean(0)
    _, v = np.linalg.eigh(np.cov((xy - c).T))
    along = (xy - c) @ v[:, -1]
    across = (xy - c) @ v[:, 0]
    length = float(np.percentile(along, 98) - np.percentile(along, 2))
    width = float(np.percentile(across, 98) - np.percentile(across, 2))
    # open top: points near the middle are much lower than the top (a container you can see into)
    middle = pb_[np.hypot(*(xy - c).T) < 0.25 * max(width, 0.02)]
    open_top = bool(h > 0.025 and len(middle) > 10 and float(np.median(middle[:, 2])) < 0.55 * h)
    out.update(width_mm=round(width * 1000), length_mm=round(length * 1000), height_mm=round(h * 1000),
               elongation=round(length / max(width, 1e-3), 1), open_top=open_top, centre=[float(c[0]), float(c[1])],
               axis=math.atan2(v[1, -1], v[0, -1]), dist_cm=round(float(np.hypot(*est2)) * 100))
    return out


def describe(m: dict) -> str:
    if not m.get("seen"):
        return "The camera could not see it clearly from above."
    shape = "long and thin" if m["elongation"] > 2.2 else "about as wide as it is long" if m["elongation"] < 1.4 else "oval"
    top = "open top (the middle is lower than the edge, like a container)" if m["open_top"] else "solid or closed top"
    fits = "yes" if m["width_mm"] <= 90 else "no, only by an edge"
    return (f"Measured from above: about {m['width_mm']} mm wide, {m['length_mm']} mm long, {m['height_mm']} mm tall; "
            f"{shape}; {top}; fits between the fingers: {fits}; {m['dist_cm']} cm from the arm's base.")


# ------------------------------------------------------------------------------------------------ plans -> options


def to_options(plan: list[dict], est2: np.ndarray, m: dict) -> list:
    """AI words -> (pitch_deg, roll, pre, grasp, how) tuples, the same form kitchen.grip_options returns."""
    radial = est2 / np.linalg.norm(est2)
    h = max(m.get("height_mm", 50), 10) / 1000
    half = max(m.get("length_mm", 60), m.get("width_mm", 60)) / 2000
    bearing = math.atan2(est2[1], est2[0])
    rel = 0.0 if m.get("axis") is None else m["axis"] - bearing
    across = math.atan2(math.sin(rel), math.cos(rel)) + kt.ROLL_ACROSS
    opts = []
    for o in plan[:3]:
        ap = str(o.get("approach", "side"))
        try:
            pdeg = float(o.get("pitch", -30))
        except (TypeError, ValueError):
            pdeg = -30.0
        close = across if o.get("close") == "across" and m.get("elongation", 1) > 1.4 else across + math.pi / 2 if o.get("close") == "along" else 0.0
        close = math.atan2(math.sin(2 * close), math.cos(2 * close)) / 2
        if ap == "side":
            pdeg = float(np.clip(pdeg, -45, 0))
            frac = float(np.clip(_num(o.get("height"), 0.5), 0.1, 0.95))
            g = np.array([*est2, frac * h])
            p = math.radians(pdeg)
            along = np.array([*(radial * math.cos(p)), math.sin(p)])
            opts.append((pdeg, 0.0, g - along * 0.045, g, "side"))
        elif ap == "above":
            pdeg = float(np.clip(pdeg, -90, -60))
            below = float(np.clip(_num(o.get("height"), 20), 0, 80)) / 1000
            g = np.array([*est2, max(h - below, 0.012)])
            opts.append((pdeg, close, g + [0, 0, 0.10], g, "above"))
        elif ap in ("rim", "side_rim"):
            inset = float(np.clip(_num(o.get("inset_mm"), 15), 0, 60)) / 1000
            rim = est2 - radial * (half - inset)
            g = np.array([*rim, max(h if ap == "side_rim" else h - 0.01, 0.006)])
            if ap == "rim":
                pdeg = float(np.clip(pdeg, -90, -60))
                opts.append((pdeg, kt.ROLL_ACROSS + math.pi / 2, g + [0, 0, 0.08], g, "rim"))
            else:
                pdeg = float(np.clip(pdeg, -75, -30))
                p = math.radians(pdeg)
                along = np.array([*(radial * math.cos(p)), math.sin(p)])
                opts.append((pdeg, math.pi / 2, g - along * 0.05, g, "side rim"))
    return opts


def _num(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def ask_llm(url: str, text: str, think: bool = False, system: str = SYSTEM) -> tuple[dict, str]:
    import urllib.request

    body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
            "temperature": 0, "max_tokens": 2500 if think else 200, "chat_template_kwargs": {"enable_thinking": think}}
    rq = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(rq, timeout=600) as r:
        msg = json.loads(r.read())["choices"][0]["message"]["content"] or ""
    m = re.search(r"\{.*\}", msg, re.DOTALL)
    try:
        return json.loads(m.group(0)) if m else {}, msg
    except json.JSONDecodeError:
        return {}, msg


# ------------------------------------------------------------------------------------------------ run


def make_planner(kind: str, detector, url: str, log: dict):
    """Returns f(sim, target_kind, est2, axis) -> options, recording what it measured/decided into log."""

    def plan(sim, target_kind, est2, axis, name):
        if kind == "trained":
            return kt.grip_options(target_kind, est2, axis)
        m = measure(sim, est2, detector, name, np.random.default_rng(int(abs(est2[0]) * 1e6) % 2**31))
        log["measured"] = {k: v for k, v in m.items() if k not in ("centre", "axis")}
        if kind == "plain":  # the generic cup grip (side 0/-15/-30, then above) at the measured height
            keep = kt.ASSUMED_H["cup"]
            kt.ASSUMED_H["cup"] = m.get("height_mm", 90) / 1000 if m.get("seen") else keep
            try:
                return kt.grip_options("cup", est2, None)
            finally:
                kt.ASSUMED_H["cup"] = keep
        if not m.get("seen"):
            return []
        t0 = time.perf_counter()
        if kind == "ai-skill":  # the AI only chooses which trained grip fits; the trained settings do the rest
            d, raw = ask_llm(url, describe(m), system=SKILL_SYSTEM)
            skill = SKILLS.get(str(d.get("skill")), SKILLS["tall_side"])[0]
            log.update(ai_seconds=round(time.perf_counter() - t0, 2), ai_raw=raw.strip()[:300], say=str(d.get("say", ""))[:160],
                       skill=skill)
            keep = kt.ASSUMED_H.get(skill)
            kt.ASSUMED_H[skill] = m["height_mm"] / 1000  # use the measured height, not the trained object's
            try:
                return kt.grip_options(skill, est2, m.get("axis"))
            finally:
                kt.ASSUMED_H[skill] = keep
        d, raw = ask_llm(url, describe(m), think=kind == "ai-think")
        log.update(ai_seconds=round(time.perf_counter() - t0, 2), ai_raw=raw.strip()[:300], say=str(d.get("say", ""))[:160])
        return to_options(d.get("options") or [], est2, m)

    return plan


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m robotonic_sim aigrip", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--planner", choices=("trained", "plain", "ai", "ai-think", "ai-skill"), default="ai")
    ap.add_argument("--trials", type=int, default=100)
    ap.add_argument("--start-seed", type=int, default=1000)
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--cad", type=Path, default=Path("cad/sim-export-v7.5"))
    ap.add_argument("--out", type=Path, default=Path("aigrip.jsonl"))
    a = ap.parse_args(argv)
    from .decide import setup_sim

    det = setup_sim(a.cad)
    done = {json.loads(x)["seed"] for x in a.out.read_text().splitlines() if x.strip()} if a.out.exists() else set()
    with a.out.open("a") as fh:
        for s in range(a.start_seed, a.start_seed + a.trials):
            if s in done:
                continue
            log: dict = {}
            kt.GRIP_PLANNER = make_planner(a.planner, det, a.url, log)
            r = kt.trial(s, det)
            r.update(planner=a.planner, **log)
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.flush()
            print(s, r["kind"], r["result"], r.get("reason", ""), r.get("grip", ""), flush=True)
    rows = [json.loads(x) for x in a.out.read_text().splitlines() if x.strip()]
    print(json.dumps(summary(rows), indent=1))
    return 0


def summary(rows: list[dict]) -> dict:
    out = {"n": len(rows), "lifted": sum(r["result"] == "success" for r in rows)}
    for k in kt.KINDS:
        sub = [r for r in rows if r["kind"] == k]
        out[k] = f'{sum(r["result"] == "success" for r in sub)}/{len(sub)}'
    reached = [r for r in rows if "ik_ok" in r]
    out["reached_grip_stage"] = len(reached)
    out["lifted_of_reached"] = sum(r["result"] == "success" for r in reached)
    fails: dict = {}
    for r in rows:
        if r["result"] != "success":
            fails[r.get("reason", "?")] = fails.get(r.get("reason", "?"), 0) + 1
    out["failures"] = fails
    return out


if __name__ == "__main__":
    sys.exit(main())
