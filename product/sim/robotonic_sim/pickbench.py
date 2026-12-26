"""Cup-pick benchmark: wrist camera -> object detector -> position -> fast IK -> real finger contact -> lift.

Simulation of an unbuilt design (MuJoCo, CAD export). Each trial makes a new random table: the asked cup ("the red
cup") plus 0-3 other cups and a box, random sizes, places, light and table colour. Then the arm does what the real one
will do:

  1. scan: the hand looks down (camera straight down) from 3 places until the detector finds the asked cup
  2. look again from right above it, 3 times with small servo-sized jitter (repeatability of detection + position)
  3. plan the grip with the fast IK: fingers level, from the side, at 55 % of the cup height (cup height assumed 9.5 cm)
  4. move in, close the fingers (they really touch the cup: contact physics, friction), lift 8 cm, hold 1 s
  5. success = the asked cup is up >= 5 cm and tilted < 20 deg; the reason is logged for every failure

Detectors: "omdet" (OmDet-Turbo, as on the Jetson; needs torch + transformers, GPU if there is one) or "colour"
(simple HSV blob finder, no model; for quick tests). Results go to a JSON-lines file, one line per trial, and
`--summary` prints the rates. `--hours 4` runs until the time is up; it can be stopped and resumed (it appends).
"""

from __future__ import annotations

import json
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from . import model
from .speedtest import CTRL_HZ, _ik, use_cad

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "teach"))

W, H, FOVY = 640, 480, 50.0  # wrist camera when the CAD export gives none (replaced by model.CAMERA)
ARM_PAINT = (0.22, 0.23, 0.25, 1.0)  # neutral dark grey arm parts in the camera's view
CUP_H_ASSUMED = 0.095  # the program assumes every cup is 9.5 cm tall (real ones vary 8-11 cm)
LOOK_PITCH = -math.radians(60)  # camera is 30 deg below the fingers: hand pitch -60 = camera straight down
LOOK_Z = 0.33
SCAN_DEG = (-30.0, 15.0, 60.0)
SCAN_RADII = (0.30,)
SCAN_MODE = "default"
COLLIDE = ("thumb", "fingers", "hand", "wrist")  # 24 Dec: hand + wrist touch objects too (was fingers only)
RELOOK = False
V2_PLANNER = {"pitches": (0, -15, -30), "last_resort": (-45,), "backs": (0.045,)}
PLANNER: dict = {}  # e.g. {"pitches": (0, -15, -30), "last_resort": (-45,), "backs": (0.045,)}
CAM_OVERRIDE: dict = {}  # {"fovy_deg": .., "aspect": ..} to try another lens  # --scan startup: a wider sweep, done once when a conversation starts
STARTUP_SCAN = ((0.28, (-45.0, -10.0, 25.0, 60.0)), (0.42, (-45.0, -10.0, 25.0, 60.0)))
GRIP_POSE_DEG = 38.5  # the CAD meshes are drawn at this grip angle = our joint zero
GRIP_OPEN, GRIP_CLOSED = math.radians(55 - GRIP_POSE_DEG), math.radians(-6 - GRIP_POSE_DEG)  # full open / squeeze
COLOURS = {"red": (0.85, 0.12, 0.10), "blue": (0.12, 0.30, 0.85), "green": (0.15, 0.65, 0.20),
           "yellow": (0.95, 0.80, 0.10), "white": (0.93, 0.93, 0.93)}  # fmt: skip
HSV = {"red": [(0, 10), (165, 180)], "blue": [(100, 130)], "green": [(40, 85)], "yellow": [(20, 35)]}


@dataclass
class Cup:
    colour: str
    xy: tuple
    r: float
    h: float
    mass: float


def make_scene(rng: np.random.Generator):
    """Random table: the asked cup first, then other cups of other colours, and a box."""
    n = int(rng.integers(1, 5))
    colours = list(rng.permutation(list(COLOURS)))[:n]
    cups: list[Cup] = []
    tries = 0
    while len(cups) < n and tries < 500:
        tries += 1
        ang = math.radians(rng.uniform(-50, 70))
        rad = rng.uniform(0.28, 0.48)
        xy = (rad * math.cos(ang), rad * math.sin(ang))
        if all(math.dist(xy, c.xy) > 0.12 for c in cups):
            cups.append(Cup(colours[len(cups)], xy, rng.uniform(0.030, 0.042), rng.uniform(0.08, 0.11), rng.uniform(0.25, 0.40)))
    box = None
    for _ in range(100):
        ang, rad = math.radians(rng.uniform(-50, 70)), rng.uniform(0.25, 0.5)
        xy = (rad * math.cos(ang), rad * math.sin(ang))
        if all(math.dist(xy, c.xy) > 0.12 for c in cups):
            box = xy
            break
    light = (rng.uniform(0.5, 1.0), rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8))
    wood = tuple(np.clip(np.array([0.78, 0.66, 0.52]) * rng.uniform(0.8, 1.15), 0, 1))
    return cups, box, light, wood


def scene_xml(cups, box, light, wood) -> str:
    s = [f'<light pos="{light[1]:.2f} {light[2]:.2f} 1.5" dir="{-light[1]:.2f} {-light[2]:.2f} -1.5" '
         f'diffuse="{light[0]:.2f} {light[0]:.2f} {light[0]:.2f}" castshadow="true"/>',
         f'<geom type="box" pos="0.25 0 -0.02" size="0.6 0.6 0.02" rgba="{wood[0]:.2f} {wood[1]:.2f} {wood[2]:.2f} 1" '
         'friction="0.8 0.01 0.001"/>']
    for i, c in enumerate(cups):
        rgb = COLOURS[c.colour]
        s.append(f'<body name="cup{i}" pos="{c.xy[0]:.4f} {c.xy[1]:.4f} {c.h / 2 + 0.0005:.4f}"><freejoint/>'
                 f'<geom type="cylinder" size="{c.r:.4f} {c.h / 2:.4f}" mass="{c.mass:.3f}" rgba="{rgb[0]} {rgb[1]} {rgb[2]} 1" '
                 'condim="4" friction="1.0 0.02 0.002" solref="0.004 1"/></body>')
    if box is not None:
        s.append(f'<body name="box" pos="{box[0]:.3f} {box[1]:.3f} 0.04"><freejoint/>'
                 '<geom type="box" size="0.05 0.035 0.04" mass="0.2" rgba="0.55 0.40 0.25 1" condim="3"/></body>')
    return s


def camera_xml() -> str:
    """The CAD wrist camera (lens and view direction from the export), in the hand frame."""
    global W, H, FOVY
    c = model.CAMERA
    if c and CAM_OVERRIDE:
        c = {**c, **CAM_OVERRIDE}
    if c:
        W, H = 640, int(round(640 / c["aspect"]))  # same shape as the real 1280x720 picture, half size
        FOVY = c["fovy_deg"]
        return (f'<camera name="wrist" pos="{c["pos"][0]:.5f} {c["pos"][1]:.5f} {c["pos"][2]:.5f}" '
                f'xyaxes="{c["right"][0]:.4f} {c["right"][1]:.4f} {c["right"][2]:.4f} {c["up"][0]:.4f} {c["up"][1]:.4f} {c["up"][2]:.4f}" '
                f'fovy="{FOVY:.2f}"/>')
    lens = (0.06125, -0.006, 0.0991)  # CAD lens (0.31125, -0.006, 0.5141) minus the roll frame (0.25, 0, 0.415)
    # view direction (0.866, 0, -0.5) at zero pose: image right = -y, image up = (0.5, 0, 0.866)
    return (f'<camera name="wrist" pos="{lens[0]} {lens[1]} {lens[2]}" xyaxes="0 -1 0 0.5 0 0.866" fovy="{FOVY}"/>')


class Sim:
    def __init__(self, scene, seed: int):
        import mujoco

        self.mj = mujoco
        cups, box, light, wood = scene
        self.cups = cups
        sites = scene_xml(cups, box, light, wood)
        xml = model.to_mjcf(payload_kg=0.0, sites=sites, floor_z=-0.04, collide=COLLIDE, hand_extra=camera_xml(),
                            assets=getattr(sites, "assets", None))
        self.m = mujoco.MjModel.from_xml_string(xml)
        self.d = mujoco.MjData(self.m)
        self.ik = _ik()
        self.cam = self.m.camera("wrist").id
        self.renderer = mujoco.Renderer(self.m, H, W)
        # what the camera sees must exist on the real arm: no debug markers (the red tool dot), and the arm's
        # blue accent parts drawn neutral dark grey so the detector isn't asked to tell a blue cup from a blue finger
        self.view = mujoco.MjvOption()
        self.view.sitegroup[:] = 0
        accent = np.array(model.ACCENT, dtype=np.float32)
        for g in range(self.m.ngeom):
            if np.allclose(self.m.geom_rgba[g], accent, atol=1e-3):
                self.m.geom_rgba[g] = ARM_PAINT
        self.sh = self.m.joint("shoulder_lift").dofadr[0]
        self.arm_q = [self.m.joint(j.name).qposadr[0] for j in model.JOINTS]
        self.grip_q = [self.m.joint("grip").qposadr[0], self.m.joint("fingers_turn").qposadr[0]]
        self.substeps = int(round(1.0 / CTRL_HZ / self.m.opt.timestep))
        self.rng = np.random.default_rng(seed + 7)
        self.q = np.zeros(5)
        self.grip = GRIP_OPEN
        self._teleport(self.q)
        self.settle(0.3)

    # ------------------------------------------------------------------ motion

    def _teleport(self, q):
        """Put the arm in pose q without moving through the scene (look poses are high above the table)."""
        for a, v in zip(self.arm_q, q):
            self.d.qpos[a] = v
        for a in self.grip_q:
            self.d.qpos[a] = self.grip
        self.d.qvel[:] = 0
        self.d.ctrl[:5] = q
        self.d.ctrl[5] = self.grip
        self.q = np.array(q, float)
        self.mj.mj_forward(self.m, self.d)

    def step(self, n: int = 1):
        for _ in range(n):
            self.d.qfrc_applied[self.sh] = -model.SHOULDER_SPRING_NM * math.sin(self.d.qpos[self.sh])
            self.mj.mj_step(self.m, self.d)

    def settle(self, s: float):
        self.d.ctrl[:5] = self.q
        self.d.ctrl[5] = self.grip
        self.step(int(s / self.m.opt.timestep))

    def move(self, q1, speed_scale: float = 1.0):
        """Joint-space move at the joints' speed caps, with physics (contacts on)."""
        q1 = np.asarray(q1, float)
        d = np.abs(q1 - self.q)
        vmax = np.radians([j.speed_deg_s for j in model.JOINTS]) * speed_scale
        T = max(float(np.max(1.875 * d / vmax)), 0.2)
        n = int(math.ceil(T * CTRL_HZ))
        q0 = self.q.copy()
        for k in range(1, n + 1):
            s = k / n
            s = 10 * s**3 - 15 * s**4 + 6 * s**5
            self.d.ctrl[:5] = q0 + s * (q1 - q0)
            self.d.ctrl[5] = self.grip
            self.step(self.substeps)
        self.q = q1

    def line(self, p0, p1, pitch, roll, v=0.05):
        n = max(int(math.ceil(np.linalg.norm(np.subtract(p1, p0)) / v * CTRL_HZ)), 1)
        for k in range(1, n + 1):
            p = np.asarray(p0) + (np.asarray(p1) - p0) * k / n
            self.q = np.array(self.ik.solve(*p, pitch, roll, q_prev=list(self.q)))
            self.d.ctrl[:5] = self.q
            self.d.ctrl[5] = self.grip
            self.step(self.substeps)

    def set_grip(self, g, s=1.0):
        self.grip = g
        self.d.ctrl[5] = g
        self.d.ctrl[:5] = self.q
        self.step(int(s / self.m.opt.timestep))

    # ------------------------------------------------------------------ camera

    def picture(self):
        self.renderer.update_scene(self.d, camera=self.cam, scene_option=self.view)
        rgb = self.renderer.render()
        return rgb[:, :, ::-1].copy()  # BGR like a webcam

    def depth(self) -> np.ndarray:
        """Depth picture (m along the camera axis), like the Gemini 305's depth stream aligned to colour."""
        self.renderer.enable_depth_rendering()
        self.renderer.update_scene(self.d, camera=self.cam, scene_option=self.view)
        z = self.renderer.render().copy()
        self.renderer.disable_depth_rendering()
        return z

    def base_to_cam(self) -> np.ndarray:
        """OpenCV camera pose (x right, y down, z forward) in the base frame."""
        t = np.eye(4)
        r = self.d.cam_xmat[self.cam].reshape(3, 3)
        t[:3, :3] = r @ np.diag([1.0, -1.0, -1.0])
        t[:3, 3] = self.d.cam_xpos[self.cam]
        return t

    def intrinsics(self):
        f = (H / 2) / math.tan(math.radians(FOVY) / 2)
        return SimpleNamespace(matrix=np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]]), dist=np.zeros(5))

    def look_from(self, xy, jitter_mm: float = 0.0, jitter_deg: float = 0.0):
        """Put the camera straight above xy at LOOK height (3 FK iterations), with optional servo-sized jitter."""
        hand = np.array([xy[0], xy[1], LOOK_Z])
        for _ in range(3):
            ang = math.atan2(hand[1], hand[0])
            q = self.ik.solve(*hand, LOOK_PITCH, 0.0, q_prev=list(self.q))
            self._teleport_keep_cups(q)
            cam = self.d.cam_xpos[self.cam]
            hand[:2] += np.asarray(xy) - cam[:2]
        if jitter_mm or jitter_deg:
            q = np.array(q) + np.radians(self.rng.normal(0, jitter_deg, 5))
            q[0] += self.rng.normal(0, jitter_mm / 1000) / max(np.hypot(*hand[:2]), 0.1)
            self._teleport_keep_cups(q)
        del ang
        return q

    def _teleport_keep_cups(self, q):
        for a, v in zip(self.arm_q, q):
            self.d.qpos[a] = v
        self.q = np.array(q, float)
        self.d.ctrl[:5] = self.q
        self.mj.mj_forward(self.m, self.d)

    def cup_pose(self, i: int):
        b = self.m.body(f"cup{i}").id
        z_axis = self.d.xmat[b].reshape(3, 3)[:, 2]
        return self.d.xpos[b].copy(), math.degrees(math.acos(max(-1.0, min(1.0, z_axis[2]))))


# ---------------------------------------------------------------------- detectors


class ColourDetector:
    """No-model stand-in: biggest blob of the asked colour. Only for quick tests of the rest of the chain."""

    def find(self, image_bgr, names, min_score=0.25):
        import cv2

        from retarget.objects import Detection

        name = names[0]
        colour = name.split()[0]
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        if colour == "white":
            mask = cv2.inRange(hsv, (0, 0, 200), (180, 40, 255))
        else:
            mask = sum(cv2.inRange(hsv, (lo, 120, 60), (hi, 255, 255)) for lo, hi in HSV[colour])
        n, lab, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
        if n <= 1:
            return []
        i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        x, y, w, h, a = stats[i]
        if a < 150:
            return []
        return [Detection(name, 0.9, (float(x), float(y), float(x + w), float(y + h)))]


def make_detector(kind: str):
    if kind == "colour":
        return ColourDetector()
    from retarget.objects import FAST_MODEL, Detector

    return Detector(FAST_MODEL)


# ---------------------------------------------------------------------- one trial


LOOK_POLICY: dict | None = None  # learned second look per distance band (python -m robotonic_sim lookrl)


def _learned_look(sim, xy, jitter: bool) -> bool:
    """Second look from the learned pose for this distance; False (use the old look) without a policy or if out of reach."""
    if not LOOK_POLICY:
        return False
    from .lookrl import look_pose

    r = float(np.hypot(*xy))
    for key, v in LOOK_POLICY.items():
        lo, hi = (float(x) for x in key.split("-"))
        if lo <= r < hi or (r < 0.25 and lo == 0.25) or (r >= 0.50 and hi == 0.50):
            if v.get("learned_score", 0) <= v.get("old_score", 0):
                return False  # learning didn't beat the old look here
            return look_pose(sim, xy, (v["height_m"], v["pitch_deg"], v["stop_short_m"]), jitter=jitter) is not None
    return False


def trial(seed: int, detector, save_pictures: Path | None = None, grasp_frac: float = 0.55,
          approach_back: float = 0.08, record: list | None = None) -> dict:  # fmt: skip
    from retarget.find import find_object

    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    scene = make_scene(rng)
    cups = scene[0]
    target = cups[0]
    name = f"{target.colour} cup"
    sim = Sim(scene, seed)
    truth = np.array(target.xy)
    res = {"seed": seed, "ask": name, "n_cups": len(cups), "truth_mm": [round(v * 1000, 1) for v in truth],
           "cup_h_mm": round(target.h * 1000), "cup_r_mm": round(target.r * 1000), "dist_mm": round(float(np.hypot(*truth)) * 1000)}
    cam = sim.intrinsics()

    def detect():
        img = sim.picture()
        f, _ = find_object(img, name, detector, cam=cam, base_to_cam=sim.base_to_cam(), height_m=CUP_H_ASSUMED,
                           cross_check=False)
        if record is not None:
            record.append(img)
        return f, img

    def which(xy):  # which cup is nearest to an estimate
        dists = [math.dist(xy, c.xy) for c in cups]
        return int(np.argmin(dists)), min(dists)

    # 1. scan
    est = None
    poses = [(r, a) for r, angs in STARTUP_SCAN for a in angs] if SCAN_MODE == "startup" else \
        [(r, a) for r in SCAN_RADII for a in SCAN_DEG]
    for k, (rad, a) in enumerate(poses):
        look = rad * np.array([math.cos(math.radians(a)), math.sin(math.radians(a))])
        sim.look_from(look)
        f, img = detect()
        if f is not None and f.xyz_mm is not None:
            est = np.array(f.xyz_mm[:2]) / 1000
            res["scan_look"] = k
            res["score1"] = round(f.score, 3)
            break
    if est is None:
        res.update(result="fail", reason="not found in scan", seconds=round(time.perf_counter() - t0, 2))
        return res
    res["err1_mm"] = round(float(np.linalg.norm(est - truth)) * 1000, 1)
    # 2. look again from above, 3 times with jitter (servo repeatability ~0.5 deg, 2 mm)
    ests = []
    for j in range(3):
        if not _learned_look(sim, est, jitter=bool(j)):
            sim.look_from(est, jitter_mm=2.0 if j else 0.0, jitter_deg=0.5 if j else 0.0)
        f, img = detect()
        if f is not None and f.xyz_mm is not None:
            ests.append(np.array(f.xyz_mm[:2]) / 1000)
        if save_pictures and j == 0:
            import cv2

            cv2.imwrite(str(save_pictures / f"seed{seed}.jpg"), img)
    if not ests and RELOOK:  # look again from other angles before giving up (24 Dec lesson)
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
    e2 = np.array(ests)
    est2 = e2.mean(0)
    res["looks_found"] = len(ests)
    res["err2_mm"] = round(float(np.linalg.norm(est2 - truth)) * 1000, 1)
    res["repeat_spread_mm"] = round(float(np.max(np.linalg.norm(e2 - est2, axis=1))) * 1000, 1) if len(ests) > 1 else None
    idx, _ = which(est2)
    res["picked_object"] = "right" if idx == 0 else f"wrong ({cups[idx].colour} cup)"
    # 3. plan the grip: side approach along the fingers, level if it reaches, else tilted down (near cups)
    radial = est2 / np.linalg.norm(est2)
    gz = grasp_frac * CUP_H_ASSUMED
    grasp = np.array([*est2, gz])
    plan = None
    # side grips (along the fingers), then from above (straight down onto the cup's upper part) for near cups
    if PLANNER.get("pitches") is not None:  # planner variant: side pitches, then above, then last-resort pitches
        backs = PLANNER.get("backs", (approach_back, 0.05))
        options = [(pdeg, back, "side") for back in backs for pdeg in PLANNER["pitches"]]
        options += [(-90, 0.10, "above"), (-70, 0.10, "above")]
        options += [(pdeg, back, "side") for back in backs for pdeg in PLANNER.get("last_resort", ())]
    else:
        options = [(pdeg, back, "side") for back in (approach_back, 0.05) for pdeg in (0, -15, -30, -45)]
        options += [(-90, 0.10, "above"), (-70, 0.10, "above")]
    for pdeg, back, how in options:
        pitch = math.radians(pdeg)
        if how == "side":
            g = grasp
            along = np.array([*(radial * math.cos(pitch)), math.sin(pitch)])  # finger direction
            pre = g - along * back
        else:
            g = np.array([*est2, CUP_H_ASSUMED - 0.03])  # fingertips ~5 cm down the cup's side
            pre = g + [0, 0, back]
        if all(np.linalg.norm(np.array(sim.ik.fk(sim.ik.solve(*p, pitch, 0.0))) - p) <= 0.003
               for p in (pre + [0, 0, 0.10], pre, g, g + [0, 0, 0.08])):
            plan = (pitch, pre, g, how)
            break
    res["ik_ok"] = plan is not None
    if plan is None:
        res.update(result="fail", reason="IK: no grip pose in reach", seconds=round(time.perf_counter() - t0, 2))
        return res
    pitch, pre, grasp, how = plan
    res["grip_pitch_deg"] = round(math.degrees(pitch))
    res["grip_from"] = how
    # 4. move in with physics, close, lift, hold
    sim.set_grip(GRIP_OPEN, 0.2)
    above_pre = pre + [0, 0, 0.10]
    sim.move(sim.ik.solve(*above_pre, pitch, 0.0, q_prev=list(sim.q)))
    sim.line(above_pre, pre, pitch, 0.0, v=0.10)
    sim.line(pre, grasp, pitch, 0.0, v=0.05)
    sim.set_grip(GRIP_CLOSED, 1.0)
    sim.line(grasp, grasp + [0, 0, 0.08], pitch, 0.0, v=0.05)
    sim.settle(1.0)
    pos, tilt = sim.cup_pose(0)
    lifted = pos[2] - target.h / 2
    res["lift_mm"] = round(lifted * 1000, 1)
    res["tilt_deg"] = round(tilt, 1)
    moved = [round(math.dist(sim.cup_pose(i)[0][:2], c.xy) * 1000) for i, c in enumerate(cups[1:], 1)]
    res["others_moved_mm"] = max(moved) if moved else 0
    if lifted >= 0.05 and tilt < 20:
        res["result"] = "success"
    else:
        res["result"] = "fail"
        if idx != 0:
            res["reason"] = "detector picked the wrong cup"
        elif lifted < 0.01 and res["err2_mm"] > target.r * 1000:
            res["reason"] = "position error: fingers missed the cup"
        elif lifted < 0.01 and tilt >= 60:
            res["reason"] = "cup knocked over by the fingers"  # fell on its side while the hand came in or closed
        elif lifted < 0.05:
            res["reason"] = "cup slipped out of the fingers"
        else:
            res["reason"] = "cup tipped in the fingers"
    res["seconds"] = round(time.perf_counter() - t0, 2)
    return res


# ---------------------------------------------------------------------- summary


def summary(lines: list[dict]) -> dict:
    n = len(lines)
    if not n:
        return {"trials": 0}
    ok = [r for r in lines if r["result"] == "success"]
    found = [r for r in lines if "err1_mm" in r]
    e2 = np.array([r["err2_mm"] for r in lines if "err2_mm" in r])
    sp = np.array([r["repeat_spread_mm"] for r in lines if r.get("repeat_spread_mm") is not None])
    right = [r for r in lines if r.get("picked_object") == "right"]
    ik = [r for r in lines if r.get("ik_ok")]
    reasons: dict = {}
    for r in lines:
        if r["result"] != "success":
            reasons[r.get("reason", "?")] = reasons.get(r.get("reason", "?"), 0) + 1
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    by_cups = {}
    for k in sorted({r["n_cups"] for r in lines}):
        sub = [r for r in lines if r["n_cups"] == k]
        by_cups[f"{k} cups on the table"] = pct(sum(r["result"] == "success" for r in sub), len(sub))
    by_colour = {}
    for c in COLOURS:
        sub = [r for r in lines if r["ask"].startswith(c)]
        if sub:
            by_colour[c] = pct(sum(r["result"] == "success" for r in sub), len(sub))
    return {
        "trials": n,
        "pick_success_pct": pct(len(ok), n),
        "found_in_scan_pct": pct(len(found), n),
        "right_cup_pct_of_found": pct(len(right), len([r for r in lines if "picked_object" in r])),
        "position_error_mm": {"median": round(float(np.median(e2)), 1), "p95": round(float(np.percentile(e2, 95)), 1)} if len(e2) else None,
        "repeatability_spread_mm": {"median": round(float(np.median(sp)), 1), "p95": round(float(np.percentile(sp, 95)), 1)} if len(sp) else None,
        "ik_ok_pct_of_located": pct(len(ik), len([r for r in lines if "ik_ok" in r])),
        "pick_success_pct_when_right_cup_and_ik_ok": pct(len(ok), len([r for r in lines if r.get("ik_ok") and r.get("picked_object") == "right"])),
        "failures": dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
        "success_by_number_of_cups": by_cups,
        "success_by_colour": by_colour,
        "mean_seconds_per_trial": round(float(np.mean([r["seconds"] for r in lines])), 2),
    }


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m robotonic_sim pickbench", description=__doc__)
    ap.add_argument("--detector", choices=("omdet", "colour"), default="omdet")
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--hours", type=float, help="run until this much time has passed (overrides --trials)")
    ap.add_argument("--out", type=Path, default=Path("pickbench.jsonl"))
    ap.add_argument("--summary", action="store_true", help="only print the summary of --out")
    ap.add_argument("--start-seed", type=int, help="default: continue after the last seed in --out")
    ap.add_argument("--pictures", type=Path, help="save the second-look picture of each trial here")
    ap.add_argument("--cad", type=Path)
    ap.add_argument("--look", type=Path, help="learned look policy JSON from lookrl (default: camera straight above)")
    ap.add_argument("--scan", choices=("default", "startup"), default="default",
                    help="startup = 8-look sweep at two distances, as done once when a conversation starts")
    ap.add_argument("--near", action="store_true", help="only scenes where the asked cup is closer than 35 cm")
    ap.add_argument("--wrist-limit", type=float, help="wrist pitch range ± this many degrees (joint limit only)")
    ap.add_argument("--look-pitch", type=float, help="hand pitch (deg) that points the camera straight down (v7.4: -45)")
    ap.add_argument("--v2", action="store_true", help="Kimmy v2 behaviour: start-up scan, look again, flatter grips")
    ap.add_argument("--fingers-only", action="store_true", help="old contact model: only the fingers touch objects")
    ap.add_argument("--fovy", type=float, help="try another lens: vertical view angle, degrees")
    ap.add_argument("--aspect", type=float, help="picture width / height for --fovy (default 16:9)")
    a = ap.parse_args(argv)
    global LOOK_POLICY, SCAN_MODE
    SCAN_MODE = a.scan
    global RELOOK
    if a.v2:  # all 24 Dec lessons: start-up scan, look again, flatter grips first
        SCAN_MODE, RELOOK = "startup", True
        PLANNER.update(V2_PLANNER)
    if a.fingers_only:
        global COLLIDE
        COLLIDE = ("thumb", "fingers")
    if a.fovy:
        CAM_OVERRIDE.update(fovy_deg=a.fovy, aspect=a.aspect or 16 / 9)
    if a.look:
        LOOK_POLICY = json.loads(a.look.read_text())
    lines = [json.loads(x) for x in a.out.read_text().splitlines() if x.strip()] if a.out.exists() else []
    if a.summary:
        print(json.dumps(summary(lines), indent=2))
        return 0
    print("model:", "CAD export" if use_cad(a.cad) else "box stand-in", flush=True)
    if a.wrist_limit:
        for j in model.JOINTS:
            if j.name == "wrist_flex":
                j.limit_deg = (-a.wrist_limit, a.wrist_limit)
    if a.look_pitch is not None:
        global LOOK_PITCH
        LOOK_PITCH = math.radians(a.look_pitch)
    det = make_detector(a.detector)
    seed = a.start_seed if a.start_seed is not None else (max((r["seed"] for r in lines), default=-1) + 1)
    if a.pictures:
        a.pictures.mkdir(parents=True, exist_ok=True)
    t_end = time.time() + a.hours * 3600 if a.hours else None
    done = 0
    with a.out.open("a") as fh:
        while (t_end and time.time() < t_end) or (not t_end and done < a.trials):
            if a.near and math.hypot(*make_scene(np.random.default_rng(seed))[0][0].xy) >= 0.35:
                seed += 1
                continue
            try:
                r = trial(seed, det, a.pictures)
            except Exception as e:  # one broken scene must not stop a 4 h run
                r = {"seed": seed, "result": "error", "reason": f"{type(e).__name__}: {e}", "n_cups": 0, "ask": "", "seconds": 0}
            r["detector"] = a.detector
            r["look"] = "learned" if LOOK_POLICY else "above"
            r["model"] = model.MODEL_NAME
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            lines.append(r)
            done += 1
            seed += 1
            if done % 25 == 0 or not t_end:
                s = summary(lines)
                print(f"{len(lines)} trials: pick {s['pick_success_pct']} %, found {s['found_in_scan_pct']} %, "
                      f"position error {s['position_error_mm']}", flush=True)
    print(json.dumps(summary(lines), indent=2))
    return 0
