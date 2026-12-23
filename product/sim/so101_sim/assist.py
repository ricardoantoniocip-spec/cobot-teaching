"""Assistive arm demo: "get my red cup" -> find it -> pick it up -> bring it to the mouth marker, safely.

    python -m so101_sim assist --demo --video assist_demo.mp4     # the scripted demo in the twin, with a video
    python -m so101_sim assist                                    # type your own requests (twin)
    python -m so101_sim assist --port COM4 --cup-mm 260,120       # the real SO-101 (see product/sim/ASSIST.md)

What it does, in one loop that runs 50 times a second:
  1. listen:  a request in plain words. Offline rules, no cloud: "get/bring/fetch ... red cup", "stop",
              "continue", "put it back", "go home". The stop word works at any moment.
  2. look:    find the named thing in the camera picture (twin: colour + size; real arm: PR #27 detector),
              turn it into robot millimetres. "get my cup" with two cups -> it asks which one.
  3. move:    side grasp so the cup stays upright, lift, carry, bring the straw 6 cm short of the mouth,
              wait, put it back where it was on request.
  4. safety:  a separate check every tick, before any command goes to the motors:
              - stop word -> hold where it is now (measured in the twin: standstill time and distance)
              - slow zone: within 14 cm of the mouth the hand moves at 2.5 cm/s (20 cm/s elsewhere)
              - keep-out: nothing of the arm closer than 5 cm to the mouth, nothing touching the head:
                protective stop
              - joint speed cap and "out of reach" check on every step (no jumps)
"""

from __future__ import annotations

import queue
import re
from contextlib import nullcontext
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import assist_scene as sc
from .replay import SerialChain  # also puts product/teach on the import path
from retarget.fastik import FastIK  # noqa: E402
from retarget.kinematics import SO101IK  # noqa: E402

HZ = 50.0
DT = 1.0 / HZ

# ------------------------------------------------------------------ numbers you may want to change

V_FREE = 0.20  # m/s, hand speed away from the face (Kinova JACO assistive arm: max 20 cm/s). Was 0.10 until 2026-12-23
V_SLOW = 0.025  # m/s, hand speed inside the slow zone
SLOW_ZONE_M = sc.SLOW_ZONE_M  # 0.14 m around the mouth
KEEP_OUT_M = 0.05  # nothing of the arm closer than this to the mouth (safety-plan thread: stop 5-8 cm short)
HEAD_CLEAR_M = 0.01  # nothing of the arm or the cup closer than this to the head
SERVE_GAP_M = 0.06  # straw tip this far from the mouth when serving
MAX_JOINT_SPEED = np.radians(90.0)  # rad/s, cap per joint (or an array, one per joint: see fastik.ROBOTONIC_V4_MAX_SPEED_DEG_S)
MAX_IK_ERR_M = 0.003  # a step the arm cannot reach to within 3 mm is refused (protective stop)
STOP_STILL_M_S = 0.005  # "standing still" = hand slower than 5 mm/s
V_HELD, ACCEL_HELD = 0.12, 0.3  # m/s, m/s^2 while holding a cup: at 20 cm/s the cup slid ~2 mm more in the jaws per trip (twin)
V_PLACE = 0.10  # m/s, going down onto the cup and setting it down: faster pushes the cup and it lands off its spot
ACCEL = 0.5  # m/s^2: speed up and slow down gently, so a full cup does not swing (was 0.3; check with water on the real arm)
RAMP_M = 0.075  # outside the slow zone the speed limit rises from V_SLOW to V_FREE over this distance

PITCH = 0.0  # fingers level: the cup stays upright
ROLL = np.pi / 2  # jaws close sideways
# Cup centre seen from the tool point (tip of the fixed finger), in the arm's plane, measured in the twin:
# 3 cm back towards the base and 3.6 cm to the side where the moving jaw is (right of the fingers): the cup then
# touches the fixed finger's inner face (2 mm gap) and stays clear of the open jaw (17 mm).
GRIP_BACK_M = 0.03
GRIP_SIDE_M = 0.036
GRIP_HEIGHT_M = 0.06  # tool point this high above the table when grasping (cup is 85 mm tall)
LIFT_M = 0.07
HOME = np.array([0.0, 0.27, 0.18])  # parked to the left, out of the table camera's view
GRIP_OPEN, GRIP_CLOSED = 1.0, 0.0  # 1 open .. 0 closed (retarget convention)
# The cup needs the jaw wide open (1.6 rad, more than the 1.2 used for blocks) or the jaw hits it on the way in.
JAW_OPEN_RAD, JAW_CLOSED_RAD = 1.6, -0.17
GRIP_CLOSE_S = 0.8  # closing the jaws on the cup (0.5 s tested: the cup sits ~1 mm closer to the mouth -> keep-out stop)


# ------------------------------------------------------------------ 1. listen: words -> command


@dataclass
class Command:
    kind: str  # fetch / stop / resume / back / home / choose / unknown
    what: str = ""  # "red cup", "cup", "red"
    text: str = ""


COLOURS = ("red", "blue", "green", "yellow", "white", "black")
KINDS = {"cup": "cup", "mug": "cup", "glass": "cup", "drink": "cup", "bottle": "bottle"}
STOP_WORDS = ("stop", "wait", "halt", "freeze", "pare", "para")  # PT: pare/para
RESUME = ("continue", "go on", "carry on", "resume", "ok go", "continua", "continue please")
BACK = ("put it back", "take it away", "done", "i'm done", "finished", "thanks", "thank you", "obrigado", "obrigada")
HOME_WORDS = ("go home", "rest", "park")


def parse(text: str) -> Command:
    """Plain words -> one command. Rules only (works offline, instantly). An LLM comes later, for free speech."""
    t = re.sub(r"[^a-z' ]", " ", text.lower()).strip()
    words = t.split()
    if any(w in STOP_WORDS for w in words):  # the stop word wins over everything else in the sentence
        return Command("stop", text=text)
    if any(p in t for p in RESUME):
        return Command("resume", text=text)
    if any(p in t for p in BACK):
        return Command("back", text=text)
    if any(p in t for p in HOME_WORDS):
        return Command("home", text=text)
    colour = next((w for w in words if w in COLOURS), "")
    kind = next((KINDS[w] for w in words if w in KINDS), "")
    if re.search(r"\b(get|bring|fetch|give|pass|hand|want|traz|need)\b", t) and (colour or kind):
        return Command("fetch", f"{colour} {kind}".strip(), text)
    if colour or kind:  # an answer to "which one?"
        return Command("choose", f"{colour} {kind}".strip(), text)
    return Command("unknown", text=text)


# ------------------------------------------------------------------ 2. look: name -> robot position


@dataclass
class Seen:
    colour: str
    kind: str
    xy: np.ndarray  # centre on the table, base frame, m
    px: tuple[int, int]  # centre in the picture
    diameter_m: float

    @property
    def name(self) -> str:
        return f"{self.colour} {self.kind}"


HSV = {  # OpenCV hue 0..180
    "red": [((0, 120, 70), (8, 255, 255)), ((170, 120, 70), (180, 255, 255))],
    "yellow": [((20, 120, 90), (35, 255, 255))],
    "green": [((40, 90, 60), (85, 255, 255))],
    "blue": [((95, 120, 60), (130, 255, 255))],
}
TOP_HEIGHT_M = {"cup": 0.085, "bottle": 0.11}  # the camera sees the top; heights of the things we know


def kind_from_diameter(d: float) -> str:
    return "cup" if d > 0.029 else "bottle"


def find_things(image_rgb: np.ndarray, cam_pos: np.ndarray, cam_mat: np.ndarray, fovy_deg: float) -> list[Seen]:
    """Every coloured thing on the table, with its kind and centre. A stand-in for the PR #27 detector in the twin.

    The camera looks down. Each blob is the top of a cup or bottle; its centre pixel is turned into a ray and
    cut with the plane at that thing's height (a cup's top is 85 mm up), which gives the centre on the table.
    """
    import cv2

    h, w = image_rgb.shape[:2]
    f = (h / 2) / np.tan(np.radians(fovy_deg) / 2)
    hsv = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2HSV)
    out = []
    for colour, ranges in HSV.items():
        mask = sum(cv2.inRange(hsv, np.array(lo), np.array(hi)) for lo, hi in ranges).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        for i in range(1, n):
            area = stats[i, cv2.CC_STAT_AREA]
            if area < 40 or area > 4000:  # specks, or something big (the yellow arm itself)
                continue
            blob = labels == i
            # The camera sees the lit top and some of the darker side wall. Keep the top: the brightest part.
            val = hsv[..., 2]
            top = blob & (val >= 0.9 * val[blob].max())
            ys, xs = np.nonzero(top)
            if len(xs) < 15:
                continue
            u, v = xs.mean(), ys.mean()
            diam_px = 2 * np.sqrt(len(xs) / np.pi)  # from the area of the round top
            if len(xs) / (np.ptp(xs) + 1) / (np.ptp(ys) + 1) < 0.55:  # not round: not a cup or bottle top
                continue
            ray = cam_mat @ np.array([(u - w / 2) / f, -(v - h / 2) / f, -1.0])  # camera looks along its -z
            for kind in ("cup", "bottle"):  # the size says which; check it at that thing's height
                z = TOP_HEIGHT_M[kind]
                s = (z - cam_pos[2]) / ray[2]
                diam = diam_px * (cam_pos[2] - z) / f
                if kind_from_diameter(diam) == kind:
                    p = cam_pos + s * ray
                    out.append(Seen(colour, kind, p[:2], (int(u), int(v)), float(diam)))
                    break
    return out


def match(seen: list[Seen], what: str) -> list[Seen]:
    words = what.split()
    return [s for s in seen if all(wd in (s.colour, s.kind) for wd in words)]


# ------------------------------------------------------------------ 3. move: grasp geometry


PAN_AXIS_XY = np.array([0.0388, 0.0])  # shoulder_pan turns about this vertical line (base frame), not the base origin


def tool_for_cup(c: np.ndarray, z_tool: float) -> np.ndarray:
    """Tool point that holds a cup centred at c (x, y): the cup sits GRIP_BACK_M behind and GRIP_SIDE_M right of the finger tip."""
    c = np.asarray(c, float)[:2]
    p = c.copy()
    for _ in range(8):  # the fingers point along the arm's direction, which depends on p itself
        u = (p - PAN_AXIS_XY) / np.linalg.norm(p - PAN_AXIS_XY)
        left = np.array([-u[1], u[0]])
        p = c + u * GRIP_BACK_M + left * GRIP_SIDE_M
    return np.array([p[0], p[1], z_tool])


def cup_from_tool(p: np.ndarray) -> np.ndarray:
    u = (p[:2] - PAN_AXIS_XY) / np.linalg.norm(p[:2] - PAN_AXIS_XY)
    left = np.array([-u[1], u[0]])
    return p[:2] - u * GRIP_BACK_M - left * GRIP_SIDE_M


def serve_point() -> np.ndarray:
    """Tool point that puts the straw tip SERVE_GAP_M in front of the mouth, cup upright."""
    straw_top_above_grip = 0.085 / 2 + 0.035 - (GRIP_HEIGHT_M - 0.085 / 2)  # straw top over the tool point
    mouth = sc.MOUTH_POS
    to_robot = -mouth[:2] / np.linalg.norm(mouth[:2])
    # straw leans out ~6 mm past the cup centre; put the straw tip SERVE_GAP_M from the mouth, a little below it
    cup_xy = mouth[:2] + to_robot * (SERVE_GAP_M + 0.006)
    z_tool = mouth[2] - 0.01 - straw_top_above_grip
    return tool_for_cup(cup_xy, z_tool)


def solve_level(ik: SO101IK, p: np.ndarray, q_prev: np.ndarray | None = None):
    """IK with the fingers exactly level (pitch 0) and the jaws closing sideways (roll 90 deg).

    Closed form in one pass (retarget.fastik.FastIK, ~7 us): the tool point's offset from the roll axis is taken
    at the asked roll, so no Jacobian polishing is needed and the fingers stay exactly level (a tipped hand spills
    the cup). Returns (q, position error m, pitch error rad); the error says when a point is out of reach.
    """
    fast = getattr(ik, "_fast", None)
    if fast is None:
        fast = ik._fast = FastIK(ik.chain)
    p = np.asarray(p, float)
    q = fast.solve(p[0], p[1], p[2], PITCH, ROLL, q_prev)
    t = fast.fk(q)
    err = float(np.sqrt((p[0] - t[0]) ** 2 + (p[1] - t[1]) ** 2 + (p[2] - t[2]) ** 2))
    return np.array(q), err, float(abs(fast.pitch_of(q) - PITCH))


def via(a: np.ndarray, b: np.ndarray, r: float = 0.30, z: float = 0.15) -> np.ndarray:
    """A point between a and b, seen from the base, at a radius and height the level hand can reach."""
    ang = (np.arctan2(a[1], a[0]) + np.arctan2(b[1], b[0])) / 2
    return np.array([r * np.cos(ang), r * np.sin(ang), z])


class JointCurve:
    """A joint-space path through key poses (2 or 3), sampled once and looked up by hand-path length.

    Two keys: a straight line in joint space. Three: a quadratic curve that passes through the middle key, so the
    hand sweeps round the via point instead of stopping at it (the stop-and-go at the via cost ~2 s per move).
    """

    def __init__(self, keys: list[np.ndarray], fast: FastIK, lower: np.ndarray, upper: np.ndarray, n: int = 200):
        q0, qg = keys[0], keys[-1]
        u = np.linspace(0.0, 1.0, n)[:, None]
        if len(keys) == 3:
            ctrl = 2 * keys[1] - 0.5 * (q0 + qg)  # the curve then passes through keys[1] at u = 0.5
            self.qs = (1 - u) ** 2 * q0 + 2 * u * (1 - u) * ctrl + u**2 * qg
            if (self.qs < lower - 1e-9).any() or (self.qs > upper + 1e-9).any():  # curve leaves the limits:
                self.qs = np.vstack([np.linspace(q0, keys[1], n // 2), np.linspace(keys[1], qg, n - n // 2)])  # corner
        else:
            self.qs = (1 - u) * q0 + u * qg
        pts = np.array([fast.fk(q) for q in self.qs])
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        # a pure wrist/pan turn moves the hand little: count joint motion too, so the curve is never "length 0"
        seg = np.maximum(seg, 0.05 * np.abs(np.diff(self.qs, axis=0)).max(axis=1))
        self.s = np.concatenate([[0.0], np.cumsum(seg)])
        self.length = float(self.s[-1])

    def at(self, s: float) -> np.ndarray:
        s = min(max(s, 0.0), self.length)
        i = int(np.searchsorted(self.s, s, side="right")) - 1
        i = min(max(i, 0), len(self.s) - 2)
        f = (s - self.s[i]) / max(self.s[i + 1] - self.s[i], 1e-12)
        return self.qs[i] + f * (self.qs[i + 1] - self.qs[i])


# ------------------------------------------------------------------ 4. safety: checked every tick


@dataclass
class SafetyState:
    stopped: bool = False  # stop word or protective stop: hold still
    reason: str = ""
    stop_t: float | None = None
    still_t: float | None = None  # when the hand stood still after the stop
    stop_pos: np.ndarray | None = None
    stop_dist_m: float = 0.0
    zone: str = "free"
    speed_limit: float = V_FREE
    mouth_dist_m: float = 1.0
    head_dist_m: float = 1.0
    log: list[str] = field(default_factory=list)


class Safety:
    """Independent of the task: it only sees positions and words, and it can only slow down or stop the arm."""

    def __init__(self):
        self.s = SafetyState()

    def stop(self, t: float, reason: str, tool_pos: np.ndarray, speed: float = 0.0) -> None:
        if not self.s.stopped:
            self.s.stopped, self.s.reason, self.s.stop_t, self.s.still_t = True, reason, t, None
            self.s.stop_pos = tool_pos.copy()
            self.s.log.append(f"{t:6.2f} s  STOP: {reason} (hand was moving at {speed * 100:.1f} cm/s)")

    def resume(self, t: float) -> bool:
        if self.s.stopped and not self.s.reason.startswith("protective"):
            self.s.stopped = False
            self.s.log.append(f"{t:6.2f} s  resume")
            return True
        return False

    def update(self, t: float, tool_pos: np.ndarray, tool_speed: float, mouth_dist: float, head_dist: float) -> None:
        s = self.s
        s.mouth_dist_m, s.head_dist_m = mouth_dist, head_dist
        s.zone = "slow" if mouth_dist < SLOW_ZONE_M else "free"
        # slow inside the zone, and already slowing on the way in, so the hand enters it at V_SLOW
        s.speed_limit = float(np.clip(V_SLOW + (mouth_dist - SLOW_ZONE_M) / RAMP_M * (V_FREE - V_SLOW), V_SLOW, V_FREE))
        if mouth_dist < KEEP_OUT_M:
            self.stop(t, f"protective: arm {mouth_dist * 100:.1f} cm from the mouth", tool_pos, tool_speed)
        if head_dist < HEAD_CLEAR_M:
            self.stop(t, f"protective: arm {head_dist * 100:.1f} cm from the head", tool_pos, tool_speed)
        if s.stopped and s.still_t is None and tool_speed < STOP_STILL_M_S:
            s.still_t = t
            s.stop_dist_m = float(np.linalg.norm(tool_pos - s.stop_pos))
            s.log.append(f"{t:6.2f} s  standing still {1000 * (t - s.stop_t):.0f} ms after the stop, moved {s.stop_dist_m * 1000:.1f} mm")


# ------------------------------------------------------------------ the arm: twin or real


class TwinArm:
    def __init__(self, things=sc.THINGS):
        import mujoco

        self.mj = mujoco
        self.model, self.data = sc.load(things)
        self.substeps = round(DT / self.model.opt.timestep)
        self.arm_geoms = sc.arm_geoms(self.model)
        self.head = self.model.geom("head").id
        self.thing_geoms = {t.name: self.model.geom(t.name).id for t in things}
        self.t = 0.0

    def joints(self) -> tuple[np.ndarray, float]:
        q = np.array([self.data.joint(j).qpos[0] for j in sc.scene.ARM_JOINTS])
        g = (self.data.joint("gripper").qpos[0] - JAW_CLOSED_RAD) / (JAW_OPEN_RAD - JAW_CLOSED_RAD)
        return q, float(g)

    def place(self, q: np.ndarray, g: float) -> None:
        sc.set_pose(self.model, self.data, q, g)
        self.data.joint("gripper").qpos[0] = self.data.actuator("gripper").ctrl[0] = JAW_CLOSED_RAD + g * (JAW_OPEN_RAD - JAW_CLOSED_RAD)
        for _ in range(int(0.3 / self.model.opt.timestep)):  # let things settle
            self.mj.mj_step(self.model, self.data)

    def send(self, q: np.ndarray, g: float) -> None:
        for name, v in zip(sc.scene.ARM_JOINTS, q):
            self.data.actuator(name).ctrl[0] = v
        self.data.actuator("gripper").ctrl[0] = JAW_CLOSED_RAD + g * (JAW_OPEN_RAD - JAW_CLOSED_RAD)
        for _ in range(self.substeps):
            self.mj.mj_step(self.model, self.data)
        self.t += DT

    def tool(self) -> np.ndarray:
        return self.data.site(sc.scene.TCP_SITE).xpos.copy()

    def distances(self, held: str | None) -> tuple[float, float]:
        """(nearest arm/cup point to the mouth, nearest arm/cup surface to the head), m."""
        m, d = self.model, self.data
        geoms = list(self.arm_geoms) + ([self.thing_geoms[held]] if held else [])
        mouth = d.site("mouth").xpos
        head_c = d.geom_xpos[self.head]
        mouth_d, head_d = 1.0, 1.0
        for g in geoms:  # distance from a point = distance to a tiny sphere at it: use the geom's bounding box
            aabb = m.geom_aabb[g]
            R = d.geom_xmat[g].reshape(3, 3)
            local = R.T @ (mouth - d.geom_xpos[g]) - aabb[:3]
            mouth_d = min(mouth_d, float(np.linalg.norm(np.maximum(np.abs(local) - aabb[3:], 0))))
            local = R.T @ (head_c - d.geom_xpos[g]) - aabb[:3]
            head_d = min(head_d, float(np.linalg.norm(np.maximum(np.abs(local) - aabb[3:], 0))) - m.geom_size[self.head][0])
        return mouth_d, head_d

    def held_ok(self, name: str) -> bool:
        """Is the cup still upright and in the hand?"""
        b = self.data.body(name)
        up = b.xmat.reshape(3, 3)[2, 2] > 0.95
        near = np.linalg.norm(b.xpos[:2] - cup_from_tool(self.tool())) < 0.035  # it slides up to ~2 cm deeper as the jaw closes
        return bool(up and near)


# ------------------------------------------------------------------ the task, one tick at a time


class Assistant:
    def __init__(self, arm, finder=None, say=print, speaker=None):
        from .voice import Speaker

        self.arm = arm
        self.speaker = speaker or Speaker()
        self._said_slow = False
        self._was_protective = False
        self.chain = SerialChain.from_urdf()
        self.ik = SO101IK(self.chain)
        self.safety = Safety()
        self.say = say
        self.finder = finder
        q, g = arm.joints()
        self.q_cmd, self.g_cmd = q.copy(), g
        self.p_cmd = self.chain.fk(q)[:3, 3]
        self.task = None  # generator
        self.state = "idle"
        self.held: str | None = None
        self.held_from: np.ndarray | None = None
        self.pending: list[Seen] = []
        self.last_tool = arm.tool()
        self.speed = 0.0
        self.v_cmd = 0.0  # planned hand speed, m/s
        self.heard = ""
        self.answer = ""
        self.trace: list[dict] = []

    # -- words in
    def hear(self, text: str) -> None:
        self.do(parse(text), text)

    def do(self, c: Command, text: str = "") -> None:
        """Act on one command. Kimmy (kimmy.py) calls this with a command from its own parser or the LLM."""
        t = self.arm.t
        self.heard = text or c.text
        self.trace_event(f'heard "{self.heard}" -> {c.kind} {c.what}'.strip())
        if c.kind == "stop":
            self.safety.stop(t, f'stop word ("{text}")', self.arm.tool(), self.speed)
            if hasattr(self.arm, "on_stop"):  # real arm: trip its own safety layer too
                self.arm.on_stop("stop word")
            self.speaker.interrupt()  # barge-in: stop talking too
            self.reply("Stopped.", spoken="Holding still.")
        elif c.kind == "resume":
            if hasattr(self.arm, "on_resume") and self.safety.s.stopped and not self.safety.s.reason.startswith("protective"):
                if not self.arm.on_resume():  # e.g. the wrist sensor still sees something too close
                    self.reply("I can't carry on yet: a safety check still says stop.", spoken="Not yet, something is still too close.")
                    return
            if self.safety.resume(t):
                self.reply("Carrying on.")
                self.q_cmd = self.arm.joints()[0]
                self.p_cmd = self.chain.fk(self.q_cmd)[:3, 3]
                self.v_cmd = 0.0
        elif c.kind == "fetch" or (c.kind == "choose" and self.pending):
            self.start_fetch(c.what)
        elif c.kind == "back":
            if self.held:
                self.task, self.state = self.put_back(), "returning"
                self.reply("Putting it back.")
        elif c.kind == "home":
            self.task, self.state = self.go_home(), "homing"
        else:
            self.reply("Sorry, I did not get that. Say for example: get my red cup.")  # (no stop word in any spoken line)

    def reply(self, text: str, spoken: str | None = None) -> None:
        """Show `text`, say `spoken` (default: the same). Spoken lines never contain a stop word."""
        self.answer = text
        self.trace_event(f"robot: {text}")
        self.say(f"robot: {text}")
        if spoken != "":
            self.speaker.say(spoken or text)

    def trace_event(self, text: str) -> None:
        self.safety.s.log.append(f"{self.arm.t:6.2f} s  {text}")

    # -- look
    def start_fetch(self, what: str) -> None:
        if self.held:
            self.reply(f"I am holding the {self.held}. Say: put it back.")
            return
        seen = self.pending or (self.finder() if self.finder else [])
        hits = match(seen, what)
        if not hits:
            self.pending = []
            self.reply(f"I cannot see a {what}.")
            return
        if len(hits) > 1:
            self.pending = hits
            self.reply("I see " + " and ".join(f"a {h.name}" for h in hits) + ". Which one?")
            return
        self.pending = []
        target = hits[0]
        grasp = tool_for_cup(target.xy, GRIP_HEIGHT_M)
        if max(solve_level(self.ik, p)[1] for p in (grasp, grasp + [0, 0, LIFT_M])) > MAX_IK_ERR_M:
            # the SO-101 can only hold a cup level from about 28 cm out (wrist_flex stops at 95 deg)
            self.reply(f"I cannot reach the {target.name} with a level hand. Please slide it a little further away from me.")
            self.trace_event(f"{target.name} at x {target.xy[0] * 1000:.0f} mm, y {target.xy[1] * 1000:.0f} mm is out of reach")
            return
        self.reply(f"Getting your {target.name}. Say stop at any time.", spoken=f"Okay, getting your {target.name}.")
        self._said_slow = False
        self.trace_event(f"found {target.name} at x {target.xy[0] * 1000:.0f} mm, y {target.xy[1] * 1000:.0f} mm")
        self.task, self.state = self.fetch(target), "to the cup"

    # -- motion primitives (generators: one yield per tick)
    def line(self, goal: np.ndarray, state: str | None = None, v_max: float | None = None):
        if state:
            self.state = state
        goal = np.asarray(goal, float)
        while True:
            d = goal - self.p_cmd
            n = float(np.linalg.norm(d))
            if n < 5e-4:
                self.v_cmd = 0.0
                return
            step = min(n, self._speed(n, v_max) * DT)
            p = self.p_cmd + d / n * step
            q_ik, err, _ = solve_level(self.ik, p, self.q_cmd)
            if err > MAX_IK_ERR_M:
                self.safety.stop(self.arm.t, f"protective: out of reach at {np.round(p * 1000)} mm", self.arm.tool())
                yield
                continue
            full = q_ik - self.q_cmd
            dq = np.clip(full, -MAX_JOINT_SPEED * DT, MAX_JOINT_SPEED * DT)
            self.q_cmd = self.q_cmd + dq
            # a joint at its speed cap: the hand is where the joints are, not where it was asked to be
            self.p_cmd = p if np.allclose(dq, full) else self.chain.fk(self.q_cmd)[:3, 3]
            yield

    def move(self, goal: np.ndarray, state: str | None = None, through: np.ndarray | None = None,
             grip: float | None = None, grip_s: float = 0.4):  # fmt: skip
        """Long moves, planned once: a smooth curve in joint space, optionally passing through `through` without
        stopping there. Every pose on it has the fingers level (pitch is linear in the joints and every key pose is
        level), so the cup stays upright. Each tick the hand advances along the curve at the speed _speed() allows
        (safety speed limit, ACCEL up and down), and no joint faster than MAX_JOINT_SPEED.
        Straight lines in space would leave the reach of a 5-joint arm with level fingers."""
        if state:
            self.state = state
        keys = [self.q_cmd.copy()]
        for p in ([through] if through is not None else []) + [goal]:
            q_k, err, _ = solve_level(self.ik, p, keys[-1])
            if err > MAX_IK_ERR_M:
                self.safety.stop(self.arm.t, f"protective: out of reach at {np.round(np.asarray(p) * 1000)} mm", self.arm.tool())
                while True:
                    yield
            keys.append(q_k)
        curve = JointCurve(keys, self.ik._fast, self.chain.lower, self.chain.upper)
        s_at = 0.0  # arc length done along the hand path, m
        g0, k = self.g_cmd, 0
        while True:
            if grip is not None:  # move the jaws at the same time, not before or after
                k += 1
                self.g_cmd = g0 + (grip - g0) * min(1.0, k / (grip_s * HZ))
            remaining = curve.length - s_at
            if remaining < 5e-4:
                self.q_cmd = keys[-1].copy()
                self.p_cmd = np.array(self.ik._fast.fk(self.q_cmd))
                self.v_cmd = 0.0
                if grip is not None:
                    self.g_cmd = grip
                return
            step = min(remaining, self._speed(remaining) * DT)
            q = curve.at(s_at + step)
            over = float((np.abs(q - self.q_cmd) / (MAX_JOINT_SPEED * DT)).max())  # cap may be one number or one per joint
            if over > 1.0:  # a joint would go faster than its cap: take a shorter step this tick
                step /= over
                self.v_cmd = step / DT
                q = curve.at(s_at + step)
            s_at += step
            self.q_cmd = q
            self.p_cmd = np.array(self.ik._fast.fk(q))
            yield

    def _speed(self, remaining_m: float, v_max: float | None = None) -> float:
        """Hand speed for this tick: under the safety limit (and v_max), speeding up and slowing down at ACCEL."""
        lim = self.safety.s.speed_limit
        acc = ACCEL
        if self.held:  # a full cup in the hand: slower, or it slides in the jaws and is put back off its spot
            lim, acc = min(lim, V_HELD), ACCEL_HELD
        if v_max is not None:
            lim = min(lim, v_max)
        v = min(lim, self.v_cmd + acc * DT, np.sqrt(2 * acc * max(remaining_m, 0.0)) + acc * DT)
        self.v_cmd = v
        return v

    def grip(self, g: float, seconds: float = 0.8):
        g0 = self.g_cmd
        n = int(seconds * HZ)
        for k in range(1, n + 1):
            self.g_cmd = g0 + (g - g0) * k / n
            yield

    def wait(self, seconds: float):
        for _ in range(int(seconds * HZ)):
            yield

    def fetch(self, target: Seen):
        c = target.xy
        grasp = tool_for_cup(c, GRIP_HEIGHT_M)
        yield from self.move(grasp + [0, 0, LIFT_M], "to the cup", grip=GRIP_OPEN)  # opens the jaws on the way  # above it, then straight down: the cup enters the open jaws
        approach = self.arm.approach() if hasattr(self.arm, "approach") else nullcontext()
        with approach:  # real arm: the wrist distance sensor slows rather than stops near the cup
            yield from self.line(grasp, "grasping", V_PLACE)
        yield from self.grip(GRIP_CLOSED, GRIP_CLOSE_S)
        self.held, self.held_from = target.name, c.copy()
        self.speaker.say("Got it.")
        yield from self.line(grasp + [0, 0, LIFT_M], "lifting")
        serve = serve_point()
        yield from self.move(serve, "carrying", through=via(grasp, serve))
        self.state = "serving"
        self.reply("Here is your drink. Say thanks when you are done.")
        while True:  # hold until "thanks" / "put it back"
            yield

    def put_back(self):
        c = self.held_from
        grasp = tool_for_cup(c, GRIP_HEIGHT_M + 0.002)
        yield from self.move(grasp + [0, 0, LIFT_M], "returning", through=via(self.p_cmd, grasp))
        yield from self.line(grasp, "putting down", V_PLACE)
        yield from self.grip(GRIP_OPEN)
        self.held = None
        yield from self.line(grasp + [0, 0, LIFT_M], "letting go")
        yield from self.go_home()

    def go_home(self):
        yield from self.move(HOME, "homing")
        self.state = "idle"
        self.reply("Ready.")

    # -- one tick
    def tick(self) -> None:
        if self.task is not None and not self.safety.s.stopped:
            try:
                next(self.task)
            except StopIteration:
                self.task = None
        s = self.safety.s
        if s.zone == "slow" and self.held and self.state == "carrying" and not self._said_slow:
            self._said_slow = True
            self.speaker.say("Coming to you slowly now.")
        protective = s.stopped and s.reason.startswith("protective")
        if protective and not self._was_protective:
            self.speaker.interrupt()
            self.reply("Safety stop: " + s.reason.removeprefix("protective: "), spoken="I have paused for safety. Please ask your carer to check me.")
        self._was_protective = protective
        guard = self.arm.guard_stop() if hasattr(self.arm, "guard_stop") else None
        if guard and not s.stopped:  # the real arm's own layer stopped it: follow, so the plan does not run on
            self.safety.stop(self.arm.t, f"arm safety: {guard}", self.arm.tool(), self.speed)
            self.speaker.interrupt()
            self.reply(f"Paused: {guard}. Say continue when it is clear.", spoken="I have paused. Say continue when it is clear.")
        q_send = self.q_cmd
        if self.safety.s.stopped:  # hold: command the pose measured at the stop, never anything new
            if not hasattr(self, "_hold") or self._hold is None:
                self._hold = self.arm.joints()[0]
            q_send = self._hold
        else:
            self._hold = None
        self.arm.send(q_send, self.g_cmd)
        tool = self.arm.tool()
        self.speed = float(np.linalg.norm(tool - self.last_tool) / DT)
        self.last_tool = tool
        mouth_d, head_d = self.arm.distances(self.held)
        self.safety.update(self.arm.t, tool, self.speed, mouth_d, head_d)
        tilt = None
        if self.held and hasattr(self.arm, "data"):  # twin only: how far the held cup leans, deg
            tilt = float(np.degrees(np.arccos(np.clip(self.arm.data.body(self.held).xmat[8], -1, 1))))
        self.trace.append({"t": self.arm.t, "state": self.state, "speed": self.speed, "mouth": mouth_d, "head": head_d,
                           "limit": self.safety.s.speed_limit, "stopped": self.safety.s.stopped, "tilt": tilt})  # fmt: skip


# ------------------------------------------------------------------ twin camera + video


class TwinView:
    """Renders the room view and the table camera, finds things, and draws the demo video frames."""

    def __init__(self, arm: TwinArm, size=(720, 1280), panel_w: int = 360):
        import mujoco

        self.arm = arm
        self.mj = mujoco
        self.H, self.W, self.PW = size[0], size[1], panel_w
        self.big = mujoco.Renderer(arm.model, self.H, self.W - panel_w)
        self.small = mujoco.Renderer(arm.model, 360, 480)
        self.opt = mujoco.MjvOption()
        self.cam_opt = mujoco.MjvOption()
        self.cam_opt.sitegroup[:] = 0  # the table camera does not see the drawn zones
        self.last_seen: list[Seen] = []
        self.last_look_img = None

    def look(self) -> list[Seen]:
        m, d = self.arm.model, self.arm.data
        self.small.update_scene(d, camera="top", scene_option=self.cam_opt)
        img = self.small.render().copy()
        cid = m.camera("top").id
        seen = find_things(img, d.cam_xpos[cid].copy(), d.cam_xmat[cid].reshape(3, 3).copy(), float(m.cam_fovy[cid]))
        self.last_seen, self.last_look_img = seen, img
        return seen

    def title(self, lines: list[str]) -> np.ndarray:
        import cv2

        img = np.full((self.H, self.W, 3), (60, 40, 25), np.uint8)
        for i, (txt, sc_) in enumerate(lines):
            cv2.putText(img, txt, (80, 200 + 70 * i), cv2.FONT_HERSHEY_SIMPLEX, sc_, (255, 255, 255), 2 if sc_ < 1.2 else 3, cv2.LINE_AA)
        return img

    def frame(self, a: Assistant) -> np.ndarray:
        import cv2

        self.big.update_scene(self.arm.data, camera="room", scene_option=self.opt)
        scene_img = cv2.cvtColor(self.big.render(), cv2.COLOR_RGB2BGR)
        H, PW = self.H, self.PW
        panel = np.full((H, PW, 3), 245, np.uint8)
        s = a.safety.s
        aa = cv2.LINE_AA

        def put(txt, y, col=(30, 30, 30), sc_=0.55, th=1, x=16):
            cv2.putText(panel, txt, (x, y), cv2.FONT_HERSHEY_SIMPLEX, sc_, col, th, aa)

        def wrap(txt, y, col, sc_=0.6, th=2, width=27):
            words, line = txt.split(), ""
            for w in words:
                if len(line) + len(w) + 1 > width:
                    put(line, y, col, sc_, th)
                    y, line = y + 26, ""
                line = (line + " " + w).strip()
            put(line, y, col, sc_, th)
            return y + 34

        y = 34
        put("YOU SAY", y, (120, 120, 120), 0.45)
        y = wrap(f'"{a.heard}"' if a.heard else "-", y + 28, (20, 20, 20), 0.7)
        put(getattr(a, "label", "ROBOT"), y, (120, 120, 120), 0.45)
        y = wrap(a.answer or "-", y + 28, (150, 80, 0))
        put("DOING", y, (120, 120, 120), 0.45)
        put(a.state + (f"  ({a.held})" if a.held else ""), y + 28, (20, 20, 20), 0.6, 2)
        y += 70
        put("SAFETY", y, (120, 120, 120), 0.45)
        zone_col = (40, 40, 200) if s.zone == "slow" else (40, 140, 40)
        put("SLOW ZONE near the face" if s.zone == "slow" else "free zone", y + 28, zone_col, 0.6, 2)
        put(f"hand {a.speed * 100:4.1f} cm/s (limit {s.speed_limit * 100:.1f})", y + 56, (20, 20, 20), 0.55, 1)
        put(f"nearest arm point to mouth {s.mouth_dist_m * 100:4.1f} cm", y + 82, (20, 20, 20), 0.55, 1)
        put(f"keeps at least {KEEP_OUT_M * 100:.0f} cm away", y + 106, (110, 110, 110), 0.5, 1)
        if self.last_look_img is not None:
            cam = cv2.cvtColor(self.last_look_img, cv2.COLOR_RGB2BGR).copy()
            for t in self.last_seen:
                cv2.circle(cam, t.px, 20, (255, 255, 255), 2, aa)
                cv2.putText(cam, t.name, (t.px[0] - 40, t.px[1] - 26), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, aa)
            cw = PW - 32
            cam = cv2.resize(cam, (cw, cw * 3 // 4))
            y0 = H - cam.shape[0] - 40
            panel[y0:y0 + cam.shape[0], 16:16 + cw] = cam
            put("table camera: what it found", H - 16, (90, 90, 90), 0.5)
        if s.stopped:
            cv2.rectangle(scene_img, (0, 0), (scene_img.shape[1] - 1, H - 1), (0, 0, 230), 14)
            msg = "STOPPED" + (f" - still after {1000 * (s.still_t - s.stop_t):.0f} ms" if s.still_t else "")
            cv2.putText(scene_img, msg, (30, H - 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 230), 3, aa)
        cv2.putText(scene_img, "Robotonic assistive arm - SO-101 digital twin (simulation)", (20, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (50, 50, 50), 1, aa)
        return np.hstack([scene_img, panel])


# ------------------------------------------------------------------ scripted demo


@dataclass
class Cue:
    """Say `text` once the robot has been in `state` (or idle, etc.) for `after` seconds."""

    state: str
    after: float
    text: str


DEMO = [
    Cue("idle", 1.5, "Get my cup"),
    Cue("asking", 2.5, "The red one"),
    Cue("carrying", 1.6, "Stop!"),
    Cue("stopped", 2.5, "Continue"),
    Cue("serving", 4.0, "Thanks, put it back"),
]


TITLE_S = 4.0
GAP_S = 0.5  # the scripted user waits this long after the robot finishes talking


def run_demo(video: Path | None = None, cues=DEMO, max_s: float = 120.0, fps: int = 25, quiet: bool = False,
             robot_voice: str | None = None, user_voice: str | None = None, things=None, listener=None,
             title=None) -> dict:  # fmt: skip
    """The scripted demo. With robot_voice/user_voice (Piper .onnx files) the video gets a soundtrack.

    things: the objects on the table (default assist_scene.THINGS). listener(assistant, timeline) -> object with
    .hear(text) and .tick(); default: the assistant hears directly (Kimmy plugs in here). title: title card lines.
    """
    from . import voice as vc

    things = things or sc.THINGS
    arm = TwinArm(things)
    q0 = solve_level(SO101IK(SerialChain.from_urdf()), HOME)[0]
    arm.place(q0, GRIP_OPEN)
    view = TwinView(arm) if video else None
    finder = view.look if view else _blind_finder(arm, things)
    rv = vc.load_piper(robot_voice) if isinstance(robot_voice, (str, Path)) else robot_voice  # path, voice or text -> voice
    uv = vc.load_piper(user_voice) if isinstance(user_voice, (str, Path)) else user_voice
    timeline = vc.Timeline(lambda: arm.t, rv, uv)
    a = Assistant(arm, finder, say=(lambda s: None) if quiet else print, speaker=timeline)
    ear = listener(a, timeline) if listener else a
    writer = None
    if video:
        import cv2

        video.parent.mkdir(parents=True, exist_ok=True)
        writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1280, 720))
        card = view.title(title or [("Robotonic - assistive arm demo", 1.4), ("Simulation of the SO-101 (digital twin)", 0.8), ("", 0.8),
                           ("Ask for a drink by voice. The arm finds the cup,", 0.8), ("brings it to the mouth marker and puts it back.", 0.8),
                           ("Safety: stop word, slow zone near the face,", 0.8), (f"never closer than {KEEP_OUT_M * 100:.0f} cm to the mouth.", 0.8)])  # fmt: skip
        for _ in range(int(TITLE_S * fps)):
            writer.write(card)
        view.look()
    every = int(HZ / fps) if video else 0
    cue_i, since, last_state = 0, 0.0, None
    k = 0
    while arm.t < max_s:
        st = "stopped" if a.safety.s.stopped else ("asking" if a.pending else a.state)
        since = since + DT if st == last_state else 0.0
        last_state = st
        if cue_i < len(cues) and st == cues[cue_i].state and since >= cues[cue_i].after:
            cue = cues[cue_i]
            barge_in = parse(cue.text).kind == "stop"  # "stop" may cut the robot off; anything else waits its turn
            waiting = getattr(ear, "busy", lambda: False)()  # Kimmy still thinking about the last sentence
            d_user = timeline._dur(cue.text, uv)
            if barge_in or (not waiting and arm.t >= timeline.busy_until + GAP_S + d_user):
                if not quiet:
                    print(f"{arm.t:6.2f} s  you: {cue.text}")
                timeline.user(cue.text)
                ear.hear(cue.text)
                cue_i += 1
        if ear is not a:
            ear.tick()
        a.tick()
        if writer is not None and k % every == 0:
            writer.write(view.frame(a))
        k += 1
        if cue_i == len(cues) and a.state == "idle" and a.task is None and not getattr(ear, "busy", lambda: False)():
            for _ in range(int(1.5 * HZ)):  # a short pause at the end
                a.tick()
                if writer is not None and (k := k + 1) % every == 0:
                    writer.write(view.frame(a))
            break
    if writer is not None:
        writer.release()
    res = summary(a, arm)
    res["speech"] = [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in ln.items()} for ln in timeline.lines]
    if video and rv is not None and uv is not None:
        add_soundtrack(video, timeline.lines, k / HZ + TITLE_S + 1, rv, uv)
    return res


def add_soundtrack(video: Path, lines: list[dict], length_s: float, robot_voice, user_voice) -> None:
    """Mix the spoken lines and put them on the video (needs ffmpeg). Writes VIDEO with H.264 + AAC, for phones."""
    import shutil
    import subprocess
    import wave

    from . import voice as vc

    rate = 22050
    track = vc.soundtrack(lines, length_s, TITLE_S, robot_voice, user_voice, rate)
    wav = video.with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(track.tobytes())
    if not shutil.which("ffmpeg"):
        print(f"no ffmpeg: soundtrack saved as {wav}")
        return
    tmp = video.with_name(video.stem + "_sound.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", "23", "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", str(tmp)], check=True)  # fmt: skip
    tmp.replace(video)
    wav.unlink()


def _blind_finder(arm: TwinArm, things=None):
    """No camera (tests): read the things' true positions."""

    def f():
        return [Seen(t.colour, t.kind, arm.data.body(t.name).xpos[:2].copy(), (0, 0), 2 * t.radius) for t in (things or sc.THINGS)]

    return f


def summary(a: Assistant, arm: TwinArm) -> dict:
    tr = a.trace
    slow = [r for r in tr if r["mouth"] < SLOW_ZONE_M]
    s = a.safety.s
    stops = [ln for ln in s.log if "standing still" in ln]
    res = {
        "seconds": round(arm.t, 1),
        "nearest_to_mouth_cm": round(min(r["mouth"] for r in tr) * 100, 1),
        "nearest_to_head_cm": round(float(min(r["head"] for r in tr)) * 100, 1),
        "fastest_in_slow_zone_cm_s": round(max((r["speed"] for r in slow), default=0) * 100, 1),
        "most_cup_tilt_deg": round(max((r["tilt"] for r in tr if r["tilt"] is not None), default=0.0), 1),
        "stop_reports": stops,
        "protective_stops": [ln for ln in s.log if "protective" in ln],
        "log": s.log,
    }
    red = arm.data.body("red cup")
    start = np.array(next(t.xy for t in sc.THINGS if t.name == "red cup"))
    res["red_cup_back_mm"] = round(float(np.linalg.norm(red.xpos[:2] - start)) * 1000, 1)
    res["red_cup_upright"] = bool(red.xmat.reshape(3, 3)[2, 2] > 0.95)
    return res


# ------------------------------------------------------------------ typed / spoken requests (twin or real arm)


def listen_keyboard(q: queue.Queue) -> None:
    """Every line you type is a request. An empty line (just ENTER) = stop."""
    for line in sys.stdin:
        q.put(line.strip() or "stop")


def listen_voice(q: queue.Queue, model_dir: str, speaker=None) -> None:
    """Offline speech with Vosk: the full sentence for requests, and "stop" as soon as it is heard (partial result).

    Needs: pip install vosk sounddevice, and a small English model (vosk-model-small-en-us-0.15, 40 MB) in model_dir.
    """
    import json

    import sounddevice as sd
    import vosk

    rec = vosk.KaldiRecognizer(vosk.Model(model_dir), 16000)
    audio: queue.Queue = queue.Queue()
    with sd.RawInputStream(samplerate=16000, blocksize=1600, dtype="int16", channels=1, callback=lambda d, *_: audio.put(bytes(d))):
        said_stop = False
        while True:
            if rec.AcceptWaveform(audio.get()):
                text = json.loads(rec.Result()).get("text", "")
                echo = speaker is not None and speaker.speaking() and parse(text).kind != "stop"  # it heard itself
                if text and not echo and not (said_stop and parse(text).kind == "stop"):
                    q.put(text)
                said_stop = False
            else:  # 0.1 s blocks: "stop" goes out before the sentence ends
                part = json.loads(rec.PartialResult()).get("partial", "")
                if not said_stop and parse(part).kind == "stop":
                    q.put("stop")
                    said_stop = True


def run_interactive(port: str | None, cup_mm: list[str], voice: str | None, robot_id: str = "follower", open_pct: float | None = None,
                    speak: str = "none", tts_voice: str | None = None, detector: bool = False, webcam: int | None = None,
                    camera_json=None, wrist_json=None) -> int:  # fmt: skip
    from .voice import make_speaker

    speaker = make_speaker(speak, tts_voice)
    words: queue.Queue = queue.Queue()
    threading.Thread(target=listen_voice if voice else listen_keyboard, args=(words, voice, speaker) if voice else (words,), daemon=True).start()
    if port:
        from .assist_real import RealArm, fixed_finder

        arm = RealArm(port, robot_id, open_pct)
        if webcam is not None:  # the wrist camera and the object detector find the cup
            from .vision import real_finder

            finder = real_finder(arm, webcam, camera_json, wrist_json)
        else:
            finder = fixed_finder(cup_mm)
    else:
        arm = TwinArm()
        arm.place(solve_level(SO101IK(SerialChain.from_urdf()), HOME)[0], GRIP_OPEN)
        if detector:  # the real object detector on the twin's table camera, instead of the colour stand-in
            from .vision import twin_finder

            finder = twin_finder(arm)
        else:
            finder = TwinView(arm).look
    a = Assistant(arm, finder, speaker=speaker)
    speaker.say("Hello, I'm the Robotonic arm, a robot helper. What can I get you?")  # AI Act Art. 50: say it's a machine
    print('Ready. Type a request, e.g. "get my red cup". ENTER on an empty line = STOP. "continue" goes on. Ctrl+C quits.')
    if port:
        a.task, a.state = a.go_home(), "homing"
    try:
        while True:
            t0 = time.monotonic()
            while not words.empty():
                a.hear(words.get())
            a.tick()
            time.sleep(max(0.0, DT - (time.monotonic() - t0)))
    except KeyboardInterrupt:
        pass
    finally:
        if hasattr(arm, "close"):
            arm.close()
    return 0
