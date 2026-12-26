"""Kitchen bench: pick real everyday objects (YCB mug, bowl, plate, banana, apple) with the wrist camera.

Same chain as pickbench (scan, look again, detector, IK, grip, lift) but with scanned objects instead of plain
cylinders, a grip per kind of object, and harder scenes (dim or side light, clutter). The same object shapes go
to Isaac Sim (isaac/sprint2.py), so both simulators can be compared on the same seeds.

    python -m robotonic_sim.ycb_prep            # once: assets/ycb/*.npz
    python -m robotonic_sim kitchen --trials 50 --out kitchen.jsonl [--scene clutter|dim|side|normal] [--kind mug]
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import pickbench as pb

KINDS = ("mug", "bowl", "plate", "banana", "apple")
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "ycb"
# what the program assumes about each kind (typical sizes, not the scanned object's exact size)
ASSUMED_H = {"mug": 0.09, "bowl": 0.06, "plate": 0.025, "banana": 0.035, "apple": 0.075, "cup": pb.CUP_H_ASSUMED}
ASSUMED_R = {"bowl": 0.08, "plate": 0.13}
BANANA_Z = 0.02  # grip point (between the fingertips) above the table
ROLL_ACROSS = 0.0  # wrist roll at which the fingers close across a long thing seen from above (set by test)
SCENES = ("normal", "dim", "side", "clutter")
SNAP_DIR: Path | None = None
SMART_PICK = False
GRIP_PLANNER = None  # aigrip: f(sim, kind, est2, axis, name) -> grip options, replacing grip_options (AI-planned grips)
LIFT_V = 0.05
DEPTH3D = False  # 26 Dec: use the depth camera's 3D points for position, size and banana direction
MORE_POSES = False  # 26 Dec: extra grip poses for mugs/apples when none of the usual ones is reachable
SIZE_VAR = 0.0  # 26 Dec: real mugs/bowls differ in size: scale each scanned object by 1 ± this (uniform)
DEPTH_SIZE = False  # 26 Dec: grip at the depth-measured height and rim instead of the assumed size
DEPTH_CLOSE = "height"  # close-up: "height" = picture position with depth height, "points" = 3D points centre
DEPTH_DROPOUT = 0.03  # share of depth pixels with no reading (assumption)
USE_DEPTH = False  # round 3: measure the object's height with the depth camera instead of assuming it
DEPTH_NOISE = 0.01  # 1% of range per pixel, an assumption (not a Gemini 305 datasheet value)  # round 3: ask the detector with every object name at once, skip boxes that look like another thing
ASK_NAMES = ["mug", "cup", "bowl", "plate", "banana", "apple"]  # debug: overview pictures at each stage of a MuJoCo pick
_MESH: dict = {}
_CUP_SCENE_XML = pb.scene_xml


@dataclass
class Obj(pb.Cup):
    kind: str = "cup"
    yaw: float = 0.0


def mesh(kind: str) -> dict:
    if kind not in _MESH:
        d = np.load(ASSETS / f"{kind}.npz")
        hulls = np.split(d["hull_v"], np.cumsum(d["hull_n"])[:-1])
        _MESH[kind] = {"v": d["v"], "f": d["f"], "uv": d["uv"], "hulls": hulls, "mass": float(d["mass"]),
                       "r": float(np.max(np.hypot(d["v"][:, 0], d["v"][:, 1]))), "h": float(d["v"][:, 2].max())}
    return _MESH[kind]


def make_scene(rng: np.random.Generator, ask: str, scene: str = "normal"):
    """The asked object first, then others (other kinds and coloured cups), no box."""
    pool = [k for k in KINDS if k != ask] + ["cup"] * 2
    n_other = int(rng.integers(4, 6)) if scene == "clutter" else int(rng.integers(1, 4))
    kinds = [ask] + list(rng.permutation(pool))[:n_other]
    colours = list(rng.permutation([c for c in pb.COLOURS if c != "white"]))
    objs: list[Obj] = []
    for k in kinds:
        col = colours.pop() if k == "cup" else ""
        for _ in range(300):
            ang = math.radians(rng.uniform(-50, 70))
            rad = rng.uniform(0.28, 0.46) if not objs else rng.uniform(0.22, 0.50)
            xy = (rad * math.cos(ang), rad * math.sin(ang))
            if k == "cup":
                r, h, mass = rng.uniform(0.030, 0.042), rng.uniform(0.08, 0.11), rng.uniform(0.25, 0.40)
            else:
                m = mesh(k)
                sc = float(rng.uniform(1 - SIZE_VAR, 1 + SIZE_VAR)) if SIZE_VAR else 1.0
                r, h, mass = m["r"] * sc, m["h"] * sc, m["mass"] * sc**3
            if all(math.dist(xy, o.xy) > r + o.r + 0.02 for o in objs):
                objs.append(Obj(col, xy, r, h, mass, kind=k, yaw=float(rng.uniform(-math.pi, math.pi))))
                break
    if scene == "dim":
        light = (rng.uniform(0.15, 0.25), rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8))
    elif scene == "side":
        a = rng.uniform(0, 2 * math.pi)
        light = (1.0, 2.5 * math.cos(a), 2.5 * math.sin(a))  # low sun through a window: long shadows, glare
    else:
        light = (rng.uniform(0.5, 1.0), rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8))
    wood = tuple(np.clip(np.array([0.78, 0.66, 0.52]) * rng.uniform(0.8, 1.15), 0, 1))
    return objs, None, light, wood


class SceneList(list):
    assets: list


def scene_xml(objs, box, light, wood):
    """MuJoCo bodies cup0..: cups as cylinders, scanned objects as textured mesh + convex pieces for contact."""
    out = SceneList(_CUP_SCENE_XML([], box, light, wood))  # light + table
    out.assets = []
    done = set()
    for i, o in enumerate(objs):
        q = f"{math.cos(o.yaw / 2):.5f} 0 0 {math.sin(o.yaw / 2):.5f}"
        if o.kind == "cup":
            rgb = pb.COLOURS[o.colour]
            out.append(f'<body name="cup{i}" pos="{o.xy[0]:.4f} {o.xy[1]:.4f} {o.h / 2 + 0.0005:.4f}"><freejoint/>'
                       f'<geom type="cylinder" size="{o.r:.4f} {o.h / 2:.4f}" mass="{o.mass:.3f}" rgba="{rgb[0]} {rgb[1]} {rgb[2]} 1" '
                       'condim="4" friction="1.0 0.02 0.002" solref="0.004 1"/></body>')
            continue
        m = mesh(o.kind)
        if o.kind not in done:
            done.add(o.kind)
            out.assets.append(f'<texture name="t_{o.kind}" type="2d" file="{ASSETS / (o.kind + ".png")}"/>')
            out.assets.append(f'<material name="m_{o.kind}" texture="t_{o.kind}" specular="0.2" shininess="0.3"/>')
            out.assets.append(f'<mesh name="{o.kind}_vis" vertex="{" ".join(f"{x:.5f}" for x in m["v"].ravel())}" '
                              f'texcoord="{" ".join(f"{x:.4f}" for x in (m["uv"] * [1, -1] + [0, 1]).ravel())}" '
                              f'face="{" ".join(str(x) for x in m["f"].ravel())}"/>')
            for j, h in enumerate(m["hulls"]):
                out.assets.append(f'<mesh name="{o.kind}_c{j}" vertex="{" ".join(f"{x:.5f}" for x in h.ravel())}"/>')
        from scipy.spatial import ConvexHull

        sc = o.h / m["h"]
        mn = o.kind
        if abs(sc - 1) > 1e-4:  # own scaled copy of the meshes for this object
            mn = f"{o.kind}_s{i}"
            out.assets.append(f'<mesh name="{mn}_vis" scale="{sc:.4f} {sc:.4f} {sc:.4f}" '
                              f'vertex="{" ".join(f"{x:.5f}" for x in m["v"].ravel())}" '
                              f'texcoord="{" ".join(f"{x:.4f}" for x in (m["uv"] * [1, -1] + [0, 1]).ravel())}" '
                              f'face="{" ".join(str(x) for x in m["f"].ravel())}"/>')
            for j, h in enumerate(m["hulls"]):
                out.assets.append(f'<mesh name="{mn}_c{j}" scale="{sc:.4f} {sc:.4f} {sc:.4f}" '
                                  f'vertex="{" ".join(f"{x:.5f}" for x in h.ravel())}"/>')
        vols = np.array([ConvexHull(h).volume for h in m["hulls"]])
        geoms = [f'<geom type="mesh" mesh="{mn}_vis" material="m_{o.kind}" contype="0" conaffinity="0" group="1" mass="0"/>']
        geoms += [f'<geom type="mesh" mesh="{mn}_c{j}" mass="{o.mass * v / vols.sum():.5f}" rgba="0 0 0 0" group="3" '
                  'condim="4" friction="1.0 0.02 0.002" solref="0.004 1"/>' for j, v in enumerate(vols)]
        out.append(f'<body name="cup{i}" pos="{o.xy[0]:.4f} {o.xy[1]:.4f} 0.001" quat="{q}"><freejoint/>{"".join(geoms)}</body>')
    return out


# widest size seen on the table (mm) that each name can have; a mug's handle counts. Banana: any size.
SIZE_MM = {"cup": (45, 115), "mug": (55, 135), "apple": (50, 105), "bowl": (120, 220), "plate": (190, 330)}
SIZE_CHECK = True


def fits(label: str, width_mm: float) -> bool:
    lo, hi = SIZE_MM.get(label, (0, 1e9))
    return lo <= width_mm <= hi


def find_kind(img, name, detector, cam, base_to_cam, height_m, depth_fn=None):
    """Smart pick: one detector run with all object names. Take the asked name's best box that no other name
    claims more strongly. Returns (Found or None, unsure: bool)."""
    from retarget.find import Found, locate
    from retarget.objects import iou

    names = [name] + [n for n in ASK_NAMES if n not in name]
    dets = detector.find(img, names, min_score=0.2)
    mine = sorted([d for d in dets if d.label == name.lower()], key=lambda d: -d.score)
    unsure = False
    for d in mine:
        c, size, method, _ = locate(d.box, cam, base_to_cam, 0.0, height_m)
        width = max(size[0], size[1])
        dl = depth_fn(d.box) if depth_fn else None
        if dl is not None:  # depth finds the object's middle (its width was tried for the size check: no gain)
            c = np.array([*dl[0], 0.0])
        # the detector often calls a bowl a cup. When the measured width fits the asked object, a rival name counts
        # only if the width fits it too. Widths from slanted views can be far off: if the width fits nothing asked,
        # every rival counts (round 3 rule)
        sized = SIZE_CHECK and fits(d.label, width)
        rival = max((o.score for o in dets if o.label != d.label and not ({o.label, d.label} <= {"mug", "cup"})
                     and iou(o.box, d.box) > 0.5 and (not sized or fits(o.label, width))), default=0.0)
        if os.environ.get("SMART_DEBUG"):
            print("  dbg", name, round(d.score, 2), "w", width, [(o.label, round(o.score, 2), round(iou(o.box, d.box), 2)) for o in dets
                                                    if o is not d and iou(o.box, d.box) > 0.3], flush=True)
        if rival > d.score + 0.02:
            continue  # this box is more likely something else
        if rival > d.score - 0.05 or d.score < 0.25:
            unsure = True  # too close to call: the real Kimmy asks "is this the one?"
            continue
        f = Found(name=name, score=d.score, box_px=d.box)
        f.xyz_mm = [float(v) * 1000 for v in c]
        return f, False
    return None, unsure


def in_view(sim, cam, o) -> float:
    """Share of the object's outline points (8 round its middle at half height, plus the top centre) inside the
    picture: 1 = all of it in view, 0 = out of view. For finding why close-up looks lose the object."""
    b2c = sim.base_to_cam()
    c2b = np.linalg.inv(b2c)
    h_img, w_img = sim.picture().shape[:2] if not hasattr(sim, "_hw") else sim._hw
    pts = [(o.xy[0] + o.r * math.cos(a), o.xy[1] + o.r * math.sin(a), o.h / 2) for a in np.linspace(0, 2 * math.pi, 8, endpoint=False)]
    pts.append((o.xy[0], o.xy[1], o.h))
    ok = 0
    for p in pts:
        q = c2b @ np.array([*p, 1.0])
        if q[2] <= 0.01:
            continue
        u = cam.matrix[0, 0] * q[0] / q[2] + cam.matrix[0, 2]
        v = cam.matrix[1, 1] * q[1] / q[2] + cam.matrix[1, 2]
        ok += 0 <= u < w_img and 0 <= v < h_img
    return round(ok / len(pts), 2)


def depth_cloud(sim, box, cam, b2c, rng, z=None) -> np.ndarray | None:
    """3D points (base frame, m) of the object in a detector box from the depth picture: whole box, table and far
    background dropped (keep the depth cluster nearest the camera around the box's median). None if too few."""
    z = sim.depth() if z is None else z
    h_img, w_img = z.shape
    x0, y0, x1, y1 = box
    u0, u1 = int(max(0, x0)), int(min(w_img, x1))
    v0, v1 = int(max(0, y0)), int(min(h_img, y1))
    if u1 - u0 < 3 or v1 - v0 < 3:
        return None
    zz = z[v0:v1, u0:u1].astype(np.float64)
    zz = zz * (1 + DEPTH_NOISE * rng.standard_normal(zz.shape))
    zz[rng.random(zz.shape) < DEPTH_DROPOUT] = 0.0
    uu, vv = np.meshgrid(np.arange(u0, u1) + 0.5, np.arange(v0, v1) + 0.5)
    k = cam.matrix
    pts = np.stack([(uu - k[0, 2]) / k[0, 0] * zz, (vv - k[1, 2]) / k[1, 1] * zz, zz, np.ones_like(zz)], -1).reshape(-1, 4)
    ok = (zz.reshape(-1) > 0.09) & (zz.reshape(-1) < 1.5)  # nearer than 9 cm is the arm's own hand
    pts, d = pts[ok], zz.reshape(-1)[ok]
    w = (b2c @ pts.T).T[:, :3]
    keep = w[:, 2] > 0.006
    w, d = w[keep], d[keep]
    if len(w) < 30:
        return None
    w = w[np.abs(d - np.percentile(d, 30)) < 0.12]  # one object: drop far background caught in the box
    return w if len(w) >= 30 else None


def depth_locate(pts: np.ndarray, b2c: np.ndarray, flat: bool = False):
    """Object centre (x, y), width and height from its visible 3D points. Looking down, the top shows the middle;
    from the side only the near face shows, so the centre is half a width behind it."""
    cam_xy = b2c[:2, 3]
    xy = pts[:, :2]
    med = np.median(xy, axis=0)
    d = med - cam_xy
    d = d / (np.linalg.norm(d) + 1e-9)
    n = np.array([-d[1], d[0]])
    height = float(np.percentile(pts[:, 2], 95))
    top = pts[:, 2] > 0.6 * height  # measure the width on the top part only (rim, not table edges or neighbours)
    if top.sum() >= 20:
        xy = xy[top]
    s_, a_ = xy @ n, xy @ d
    lo, hi = np.percentile(s_, [3, 97])
    width = float(hi - lo)
    view_down = -b2c[2, 2]  # camera z axis pointing down: 1 straight down
    if view_down > 0.85 or flat:  # long or flat things: their top shows, so the middle of the points is the middle
        along = float(np.median(a_))
    else:
        along = float(np.percentile(a_, 5)) + width / 2
    centre = n * float((lo + hi) / 2) + d * along
    return centre, width, height


def depth_axis(pts: np.ndarray) -> float | None:
    """Long-axis bearing (rad) of the object from its 3D points seen from above (banana direction)."""
    xy = pts[:, :2] - pts[:, :2].mean(0)
    if len(xy) < 30:
        return None
    w, v = np.linalg.eigh(np.cov(xy.T))
    if w[-1] < 1.5 * w[0]:
        return None  # round: no clear direction
    a = v[:, -1]
    return math.atan2(a[1], a[0])


def measured_height(sim, box, cam, b2c, rng) -> float | None:
    """Height of the object from the depth picture: back-project the inner part of the box, keep points above the
    table, take the 90th percentile of their height. None when too few points (too close, or nothing there)."""
    z = sim.depth()
    h_img, w_img = z.shape
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hw, hh = (x1 - x0) * 0.35, (y1 - y0) * 0.35
    u0, u1 = int(max(0, cx - hw)), int(min(w_img, cx + hw))
    v0, v1 = int(max(0, cy - hh)), int(min(h_img, cy + hh))
    if u1 - u0 < 3 or v1 - v0 < 3:
        return None
    zz = z[v0:v1, u0:u1].astype(np.float64)
    zz = zz * (1 + DEPTH_NOISE * rng.standard_normal(zz.shape))
    uu, vv = np.meshgrid(np.arange(u0, u1) + 0.5, np.arange(v0, v1) + 0.5)
    k = cam.matrix
    pts = np.stack([(uu - k[0, 2]) / k[0, 0] * zz, (vv - k[1, 2]) / k[1, 1] * zz, zz, np.ones_like(zz)], -1).reshape(-1, 4)
    pts = pts[(zz.reshape(-1) > 0.03) & (zz.reshape(-1) < 1.5)]
    pb_ = (b2c @ pts.T).T
    up = pb_[:, 2][pb_[:, 2] > 0.006]
    if len(up) < 15:
        return None
    h = float(np.percentile(up, 90))
    return h if h < 0.15 else None  # taller than any object here: the box holds something else (arm, background)


def ask_name(o: Obj) -> str:
    return f"{o.colour} cup" if o.kind == "cup" else o.kind


def long_axis(img, box, base_to_cam) -> float | None:
    """Bearing (rad, base frame) of the long axis of the object in the box, from the pixels that differ from the
    box border (the table). Only meaningful when the camera looks down."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    crop = img[max(y0, 0):y1, max(x0, 0):x1].astype(np.int16)
    if crop.shape[0] < 6 or crop.shape[1] < 6:
        return None
    border = np.concatenate([crop[0], crop[-1], crop[:, 0], crop[:, -1]])
    ref = np.median(border, axis=0)
    mask = np.abs(crop - ref).sum(axis=2) > 60
    ys, xs = np.nonzero(mask)
    if len(xs) < 30:
        return None
    c = np.cov(np.vstack([xs - xs.mean(), ys - ys.mean()]))
    w, v = np.linalg.eigh(c)
    d_img = v[:, int(np.argmax(w))]  # (dx, dy) in pixels; camera x right, y down
    r = np.asarray(base_to_cam)[:3, :3]
    d = r[:, 0] * d_img[0] + r[:, 1] * d_img[1]
    return math.atan2(d[1], d[0])


# grip settings per kind; the defaults are round 3's hand-picked values. `griptrain` learns better ones.
GRIP = {
    "mug": {"h_frac": 0.55, "push": 0.0},
    "cup": {"h_frac": 0.55, "push": 0.0},
    "apple": {"h_frac": 0.5, "push": 0.0},
    "banana": {"z": BANANA_Z, "roll_off": 0.0, "push": 0.0},
    "bowl": {"inset": 0.012, "z_off": -0.015, "roll_off": 0.0},
    "plate": {"inset": 0.012, "z_off": 0.0, "roll_off": 0.0},
}


def use_grip(path) -> None:
    """Load learned grip settings (griptrain output: {kind: {"params": {...}}})."""
    import json

    for kind, v in json.loads(Path(path).read_text()).items():
        if kind in GRIP and isinstance(v, dict) and "params" in v:
            GRIP[kind].update(v["params"])


def grip_options(kind: str, est2: np.ndarray, img_axis: float | None, size: tuple | None = None):
    """(pitch_deg, roll_rad, pre, grasp, how) candidates in order of preference for this kind of object.
    size: (height, radius) measured with depth, used instead of the assumed size when given."""
    radial = est2 / np.linalg.norm(est2)
    h = ASSUMED_H[kind] if size is None else size[0]
    rr = ASSUMED_R.get(kind) if size is None else size[1]
    gp = GRIP[kind]
    opts = []
    if kind in ("mug", "apple", "cup"):
        g = np.array([*(est2 + radial * gp["push"]), gp["h_frac"] * h])
        for pdeg in (0, -15, -30):
            p = math.radians(pdeg)
            along = np.array([*(radial * math.cos(p)), math.sin(p)])
            opts.append((pdeg, 0.0, g - along * 0.045, g, "side"))
        for pdeg in (-90, -70):
            gg = np.array([*est2, max(h - 0.03, 0.02)])
            opts.append((pdeg, 0.0, gg + [0, 0, 0.10], gg, "above"))
        p = math.radians(-45)
        along = np.array([*(radial * math.cos(p)), math.sin(p)])
        opts.append((-45, 0.0, g - along * 0.045, g, "side"))
        if MORE_POSES:  # 26 Dec: 1 in 5 mugs had no reachable grip; a round object can be taken from a slant too
            for pdeg in (-55, -65, 10):
                p = math.radians(pdeg)
                along = np.array([*(radial * math.cos(p)), math.sin(p)])
                opts.append((pdeg, 0.0, g - along * 0.045, g, "side"))
            for hf in (0.8, 1.2):  # a little lower or higher on the body
                gz = np.array([*g[:2], g[2] * hf])
                for pdeg in (0, -30, -45):
                    p = math.radians(pdeg)
                    along = np.array([*(radial * math.cos(p)), math.sin(p)])
                    opts.append((pdeg, 0.0, gz - along * 0.045, gz, "side"))
    elif kind == "banana":
        bearing = math.atan2(est2[1], est2[0])
        rel = 0.0 if img_axis is None else img_axis - bearing  # banana axis relative to the arm's bearing
        roll = math.atan2(math.sin(rel), math.cos(rel)) + ROLL_ACROSS + gp["roll_off"]
        roll = math.atan2(math.sin(2 * roll), math.cos(2 * roll)) / 2  # a line has no direction: keep within ±90
        if gp.get("flip"):  # the hand isn't symmetric (hooked thumb): try the thumb on the other side
            roll += math.pi if roll < 0 else -math.pi
        g = np.array([*(est2 + radial * gp["push"]), gp["z"]])
        for pdeg in (-90, -75, -60, -45):
            opts.append((pdeg, roll, g + [0, 0, 0.10], g, "above"))
    elif gp.get("side"):  # bowl, two-contact trial: hand rolled so the thumb hooks under the near rim from the side
        rim = est2 - radial * (rr - gp["inset"])
        g = np.array([*rim, max(h + gp["z_off"], 0.004)])
        for pdeg in (0, -15, -30, -45, -60, -75):  # near rims are close to the base: steeper pitches reach them
            p = math.radians(pdeg)
            along = np.array([*(radial * math.cos(p)), math.sin(p)])
            opts.append((pdeg, gp["side_roll"] + gp.get("roll_off", 0.0), g - along * 0.05, g, "side rim"))
    else:  # bowl / plate: pinch the near rim from above
        rim = est2 - radial * (rr - gp["inset"])
        g = np.array([*rim, max(h + gp["z_off"], 0.004) if kind == "bowl" else max(0.010 + gp["z_off"], 0.004)])
        for pdeg in (-90, -75):
            opts.append((pdeg, ROLL_ACROSS + math.pi / 2 + gp["roll_off"], g + [0, 0, 0.08], g, "rim"))
    return opts


def _snap(sim, tag, target):
    if SNAP_DIR is None or not hasattr(sim, "m"):
        return
    import cv2
    import mujoco

    r = getattr(sim, "_ov", None) or mujoco.Renderer(sim.m, 480, 640)
    sim._ov = r
    c = mujoco.MjvCamera()
    c.lookat[:] = [target.xy[0], target.xy[1], 0.04]
    c.distance, c.elevation, c.azimuth = 0.45, -20, math.degrees(math.atan2(target.xy[1], target.xy[0])) + 90
    r.update_scene(sim.d, c)
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(SNAP_DIR / f"{tag}.jpg"), r.render()[:, :, ::-1])


def _com_z(sim) -> float | None:
    """Height of the asked object's centre of mass (MuJoCo only)."""
    if not hasattr(sim, "m"):
        return None
    import mujoco

    b = mujoco.mj_name2id(sim.m, mujoco.mjtObj.mjOBJ_BODY, "cup0")
    return None if b < 0 else float(sim.d.xipos[b][2])


def _on_table(sim) -> bool:
    """True when the asked object touches a fixed (world) surface."""
    import mujoco

    b = mujoco.mj_name2id(sim.m, mujoco.mjtObj.mjOBJ_BODY, "cup0")
    for i in range(sim.d.ncon):
        c = sim.d.contact[i]
        pair = {int(sim.m.geom_bodyid[c.geom1]), int(sim.m.geom_bodyid[c.geom2])}
        if b in pair and 0 in pair:
            return True
    return False


def grasp_and_lift(sim, target, est2, axis, idx: int, res: dict, seed: int = 0, t0: float | None = None,
                   size: tuple | None = None) -> dict:
    """Plan a grip from the position estimate (and banana axis), grip, lift 8 cm, judge. idx: which object the
    estimate is nearest to (0 = the asked one)."""
    t0 = time.perf_counter() if t0 is None else t0
    plan = None
    opts = (GRIP_PLANNER(sim, target.kind, est2, axis, ask_name(target)) if GRIP_PLANNER
            else grip_options(target.kind, est2, axis, size))
    for pdeg, roll, pre, g, how in opts:
        pitch = math.radians(pdeg)
        if all(np.linalg.norm(np.array(sim.ik.fk(sim.ik.solve(*p, pitch, roll))) - p) <= 0.003
               for p in (pre + [0, 0, 0.10], pre, g, g + [0, 0, 0.08])):
            plan = (pitch, roll, pre, g, how)
            break
    res["ik_ok"] = plan is not None
    if plan is None:
        res.update(result="fail", reason="IK: no grip pose in reach", seconds=round(time.perf_counter() - t0, 2))
        return res
    pitch, roll, pre, g, how = plan
    res["grip"] = f"{how} {round(math.degrees(pitch))}"
    com0 = _com_z(sim)
    sim.set_grip(pb.GRIP_OPEN, 0.2)
    above = pre + [0, 0, 0.10]
    sim.move(sim.ik.solve(*above, pitch, roll, q_prev=list(sim.q)))
    sim.line(above, pre, pitch, roll, v=0.10)
    sim.line(pre, g, pitch, roll, v=0.05)
    _snap(sim, f"{seed}_a_at_grip", target)
    sim.set_grip(pb.GRIP_CLOSED, 1.0)
    _snap(sim, f"{seed}_b_closed", target)
    tilt_max = 0.0
    for k in range(8):  # lift in steps, watching the tilt (a full mug spills past ~15 deg)
        sim.line(g + [0, 0, 0.01 * k], g + [0, 0, 0.01 * (k + 1)], pitch, roll, v=LIFT_V)
        tilt_max = max(tilt_max, sim.cup_pose(0)[1])
    sim.settle(1.0)
    _snap(sim, f"{seed}_c_lifted", target)
    pos, tilt = sim.cup_pose(0)
    lifted = pos[2] - (target.h / 2 if target.kind == "cup" else 0.0)
    com1 = _com_z(sim)
    if target.kind in ("bowl", "plate") and com0 is not None and com1 is not None:
        # held by the rim, a bowl hangs tilted, so its base rises less than the hand: it counts as lifted when its
        # middle rose 2 cm and nothing of it touches the table any more
        clear = not _on_table(sim)
        res["bowl_clear"] = clear
        lifted = 0.05 if clear and com1 - com0 >= 0.02 else min(lifted, com1 - com0)
    res.update(lift_mm=round(lifted * 1000, 1), tilt_deg=round(tilt, 1), tilt_max_lift_deg=round(max(tilt_max, tilt), 1))
    upright = target.kind in ("banana", "apple") or tilt < 25
    if lifted >= 0.05 and upright:
        res["result"] = "success"
    else:
        res["result"] = "fail"
        if idx != 0:
            res["reason"] = "detector picked the wrong object"
        elif lifted < 0.01 and tilt >= 60 and target.kind in ("mug", "cup"):
            res["reason"] = "knocked over"
        elif lifted < 0.01:
            res["reason"] = "fingers missed or slipped"
        elif lifted < 0.05:
            res["reason"] = "slipped while lifting"
        else:
            res["reason"] = "tipped in the fingers"
    res["seconds"] = round(time.perf_counter() - t0, 2)
    return res


def trial(seed: int, detector, ask: str | None = None, scene: str = "normal", sim_cls=None, start_xy=None) -> dict:
    """One pick. sim_cls: pickbench.Sim (MuJoCo) or the Isaac adapter; both have the same methods.
    start_xy: skip the start-up scan and go straight to the close-up looks there (a decision brain chose it)."""
    from retarget.find import find_object

    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    ask = ask or KINDS[seed % len(KINDS)]
    sc = make_scene(rng, ask, scene)
    objs = sc[0]
    target = objs[0]
    name = ask_name(target)
    sim = (sim_cls or pb.Sim)(sc, seed)
    truth = np.array(target.xy)
    res = {"seed": seed, "ask": name, "kind": target.kind, "scene": scene, "n_objects": len(objs),
           "truth_mm": [round(v * 1000, 1) for v in truth], "dist_mm": round(float(np.hypot(*truth)) * 1000)}
    cam = sim.intrinsics()
    last = {}
    depth_rng = np.random.default_rng(seed + 77)

    def detect():
        img = sim.picture()
        dfn = None
        if DEPTH3D:
            zimg, b2c0 = sim.depth(), sim.base_to_cam()

            def dfn(box):
                pts = depth_cloud(sim, box, cam, b2c0, depth_rng, z=zimg)
                if pts is None:
                    return None
                c, w, h = depth_locate(pts, b2c0, flat=target.kind in ("banana", "plate"))
                if last.get("stage") == "close" and DEPTH_CLOSE == "height":
                    # close up the picture is already good: keep it, only correct its height guess with depth
                    from retarget.find import locate

                    c = np.asarray(locate(box, cam, b2c0, 0.0, min(h, 0.15))[0])[:2]
                return c, w, h
        if SMART_PICK:
            f, unsure = find_kind(img, name, detector, cam, sim.base_to_cam(), ASSUMED_H[target.kind], depth_fn=dfn)
            if unsure:
                last["unsure"] = last.get("unsure", 0) + 1
        else:
            f, _ = find_object(img, name, detector, cam=cam, base_to_cam=sim.base_to_cam(), height_m=ASSUMED_H[target.kind],
                               cross_check=False)
        if DEPTH3D and f is not None and last.get("stage") == "close":  # size of the chosen object only
            dl = dfn(f.box_px)
            if dl is not None:
                last.setdefault("sizes", []).append((dl[2], dl[1]))
        if DEPTH3D and f is not None and not SMART_PICK:
            dl = dfn(f.box_px)
            if dl is not None:
                f.xyz_mm = [dl[0][0] * 1000, dl[0][1] * 1000, 0.0]
        if USE_DEPTH and f is not None:
            from retarget.find import locate

            b2c = sim.base_to_cam()
            h = measured_height(sim, f.box_px, cam, b2c, depth_rng)
            if h is not None:
                c, *_ = locate(f.box_px, cam, b2c, 0.0, h)
                f.xyz_mm = [float(v) * 1000 for v in c]
                last.setdefault("heights", []).append(round(h * 1000, 1))
        last.update(img=img, f=f, b2c=sim.base_to_cam())
        return f, img

    def which(xy):
        return int(np.argmin([math.dist(xy, o.xy) for o in objs]))

    est = None
    poses = [(r, a) for r, angs in pb.STARTUP_SCAN for a in angs]
    if start_xy is not None:
        est, poses = np.asarray(start_xy, float), []
        res["scan_look"] = -1
    for k, (rad, a) in enumerate(poses):
        sim.look_from(rad * np.array([math.cos(math.radians(a)), math.sin(math.radians(a))]))
        f, _ = detect()
        if f is not None and f.xyz_mm is not None:
            est = np.array(f.xyz_mm[:2]) / 1000
            res["scan_look"] = k
            break
    if est is None:
        why = "asked the person (unsure which one)" if last.get("unsure") else "not found in scan"
        res.update(result="fail", reason=why, seconds=round(time.perf_counter() - t0, 2))
        return res
    res["err1_mm"] = round(float(np.linalg.norm(est - truth)) * 1000, 1)
    last["stage"] = "close"
    ests, axis = [], None
    for j in range(3):
        if not pb._learned_look(sim, est, jitter=bool(j)):
            sim.look_from(est, jitter_mm=2.0 if j else 0.0, jitter_deg=0.5 if j else 0.0)
        f, img = detect()
        res.setdefault("closeup", []).append([in_view(sim, cam, target), int(f is not None and f.xyz_mm is not None)])
        if f is not None and f.xyz_mm is not None:
            ests.append(np.array(f.xyz_mm[:2]) / 1000)
    if not ests:
        from .lookrl import look_pose

        for k, how in enumerate(("straight above", (0.32, -55.0, 0.08), (0.36, -65.0, 0.0))):
            if how == "straight above":
                sim.look_from(est)
            elif look_pose(sim, est, how, jitter=False) is None:
                continue
            f, img = detect()
            if f is not None and f.xyz_mm is not None:
                ests.append(np.array(f.xyz_mm[:2]) / 1000)
                res["relook"] = k + 1
                break
    if not ests:
        res.update(result="fail", reason="lost on second look", seconds=round(time.perf_counter() - t0, 2))
        return res
    est2 = np.array(ests).mean(0)
    res["err2_mm"] = round(float(np.linalg.norm(est2 - truth)) * 1000, 1)
    if last.get("heights"):
        res["depth_h_mm"] = last["heights"][-1]
    idx = which(est2)
    res["picked_object"] = "right" if idx == 0 else f"wrong ({ask_name(objs[idx])})"
    if target.kind == "banana":  # lengthwise direction from a straight-down picture
        sim.look_from(est2)
        f, img = detect()
        if f is not None:
            axis = long_axis(img, f.box_px, sim.base_to_cam())
            if DEPTH3D:
                pts = depth_cloud(sim, f.box_px, cam, sim.base_to_cam(), depth_rng)
                ax3 = None if pts is None else depth_axis(pts)
                axis = ax3 if ax3 is not None else axis
            res["banana_axis_err_deg"] = None if axis is None else round(
                abs(math.degrees(math.atan2(math.sin(2 * (axis - target.yaw - math.pi / 2)), math.cos(2 * (axis - target.yaw - math.pi / 2))) / 2)), 1)
    size = None
    if DEPTH3D and DEPTH_SIZE and last.get("sizes") and target.kind in ("mug", "apple", "bowl", "plate"):
        hs, ws = np.array(last["sizes"]).T
        hm, wm = float(np.median(hs)), float(np.median(ws))
        # a bowl seen close up shows only part of its rim: never trust a width below the near-rim view
        # hour 3: measured widths hurt (bowls 9 -> 5 of 24), so only the measured height is used; sane range only
        rr = ASSUMED_R.get(target.kind)
        size = (hm, rr) if 0.6 * ASSUMED_H[target.kind] < hm < 1.5 * ASSUMED_H[target.kind] else None
        res["depth_size_mm"] = [round(hm * 1000, 1), round(wm * 1000, 1)]
        res["true_size_mm"] = [round(target.h * 1000, 1), round(target.r * 2000, 1)]
    return grasp_and_lift(sim, target, est2, axis, idx, res, seed, t0, size)


def summary(lines: list[dict]) -> dict:
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    out = {"trials": len(lines), "lifted_pct": pct(sum(r["result"] == "success" for r in lines), len(lines)),
           "found_pct": pct(sum("err1_mm" in r for r in lines), len(lines))}
    for key in ("kind", "scene"):
        out[f"by_{key}"] = {}
        for v in sorted({r[key] for r in lines}):
            sub = [r for r in lines if r[key] == v]
            out[f"by_{key}"][v] = {"n": len(sub), "found": pct(sum("err1_mm" in r for r in sub), len(sub)),
                                   "lifted": pct(sum(r["result"] == "success" for r in sub), len(sub))}
    near = [r for r in lines if r["dist_mm"] < 350]
    out["near_lt_35cm_lifted_pct"] = pct(sum(r["result"] == "success" for r in near), len(near))
    mugs = [r for r in lines if r["kind"] == "mug" and r["result"] == "success"]
    out["mug_tilt_max_deg_median"] = float(np.median([r["tilt_max_lift_deg"] for r in mugs])) if mugs else None
    reasons: dict = {}
    for r in lines:
        if r["result"] != "success":
            reasons[r.get("reason", "?")] = reasons.get(r.get("reason", "?"), 0) + 1
    out["failures"] = dict(sorted(reasons.items(), key=lambda kv: -kv[1]))
    return out


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m robotonic_sim kitchen", description=__doc__)
    ap.add_argument("--trials", type=int, default=10)
    ap.add_argument("--start-seed", type=int, default=0)
    ap.add_argument("--scene", choices=SCENES + ("mix", "hard"), default="normal",
                    help="mix = all four by seed; hard = dim / side light / clutter by seed (as Isaac S7)")
    ap.add_argument("--fovy", type=float, help="try another lens: vertical view angle, degrees")
    ap.add_argument("--aspect", type=float, help="picture width / height for --fovy")
    ap.add_argument("--kind", choices=KINDS)
    ap.add_argument("--out", type=Path, default=Path("kitchen.jsonl"))
    ap.add_argument("--cad", type=Path)
    ap.add_argument("--look", type=Path)
    ap.add_argument("--roll-across", type=float, help="degrees (test which wrist roll closes across a banana)")
    ap.add_argument("--look-pitch", type=float, help="hand pitch (deg) that points the camera straight down (v7.4: -45)")
    ap.add_argument("--smart-pick", action="store_true", help="round 3: all names at once, skip contested boxes, ask when unsure")
    ap.add_argument("--grip-servo-nm", type=float, help="grip servo torque cap (default 0.5 N m)")
    ap.add_argument("--lift-v", type=float, default=0.05, help="lift speed m/s")
    ap.add_argument("--more-poses", action="store_true", help="extra mug/apple grip poses (steeper, lower, higher)")
    ap.add_argument("--size-var", type=float, default=0.0, help="scale each object by 1 ± this (real sizes differ)")
    ap.add_argument("--depth-size", action="store_true", help="grip at the depth-measured height and rim")
    ap.add_argument("--depth3d", action="store_true", help="26 Dec: depth points for position, size and banana direction")
    ap.add_argument("--depth", action="store_true", help="round 3: measure object height with the depth camera")
    ap.add_argument("--cam-tilt", type=float, help="camera tilt below the fingers, degrees (v7.4: 45); the look pitch follows")
    ap.add_argument("--grip", type=Path, help="learned grip settings from griptrain (json)")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--snap", type=Path, help="debug: save overview pictures of each grip here")
    a = ap.parse_args(argv)
    global SNAP_DIR, SMART_PICK, LIFT_V, USE_DEPTH, DEPTH3D, SIZE_VAR, DEPTH_SIZE
    SIZE_VAR, DEPTH_SIZE = a.size_var, a.depth_size
    global MORE_POSES
    MORE_POSES = a.more_poses
    USE_DEPTH = a.depth
    DEPTH3D = a.depth3d
    SNAP_DIR = a.snap
    SMART_PICK = a.smart_pick
    LIFT_V = a.lift_v
    if a.grip_servo_nm:
        from .widemug import apply_levers

        apply_levers(cap_servo_nm=a.grip_servo_nm)
    if a.summary:
        print(json.dumps(summary([json.loads(x) for x in a.out.read_text().splitlines() if x.strip()]), indent=1))
        return 0
    global ROLL_ACROSS
    if a.roll_across is not None:
        ROLL_ACROSS = math.radians(a.roll_across)
    pb.use_cad(a.cad)
    from . import model as _model

    if (USE_DEPTH or DEPTH3D) and _model.CAMERA and not _model.CAMERA.get("has_depth", True):
        ap.error("this arm's camera has no depth (v7.9+ uses the OV9732): drop --depth / --depth3d, or pick --cad v7.8")
    if a.grip:
        use_grip(a.grip)
    if a.look:
        pb.LOOK_POLICY = json.loads(a.look.read_text())
    pb.scene_xml = scene_xml
    if a.look_pitch is not None:
        pb.LOOK_PITCH = math.radians(a.look_pitch)
    if a.cam_tilt is not None:
        t = math.radians(a.cam_tilt)
        pb.CAM_OVERRIDE.update(up=(math.sin(t), 0.0, math.cos(t)))
        pb.LOOK_PITCH = -(math.pi / 2 - t)  # hand pitch that points the camera straight down
    if a.fovy:
        pb.CAM_OVERRIDE.update({"fovy_deg": a.fovy, **({"aspect": a.aspect} if a.aspect else {})})
    det = pb.make_detector("omdet")
    with a.out.open("a") as fh:
        for s in range(a.start_seed, a.start_seed + a.trials):
            sc = SCENES[s % 4] if a.scene == "mix" else ("dim", "side", "clutter")[s % 3] if a.scene == "hard" else a.scene
            r = trial(s, det, ask=a.kind, scene=sc)
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            print(s, r["ask"], sc, r["result"], r.get("reason", ""), flush=True)
    print(json.dumps(summary([json.loads(x) for x in a.out.read_text().splitlines() if x.strip()]), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
