"""Simulator backend: the Kimmy arm (stand-in model from robotonic_sim) in MuJoCo, with a table, a few objects,
the mouth marker and two cameras (wrist and room).

What is simulated and what is not:
- Joints follow the planned path exactly (a kinematic twin, like a well-tuned servo). No torques, no sag.
- Grasp: closing the hand next to an object "attaches" it if the hand point is within 25 mm of the grip point.
  Real finger contact is in robotonic_sim's pickbench, not here.
- Object finder: the simulator's true positions plus 3 mm noise (stand-in for the OmDet-Turbo detector).
One thread owns MuJoCo (rendering needs one GL context); everything else talks to it through a queue.
"""

from __future__ import annotations

import io
import math
import os
import queue
import random
import sys
import threading
import time

if sys.platform.startswith("linux") and "MUJOCO_GL" not in os.environ and not os.environ.get("DISPLAY"):
    os.environ["MUJOCO_GL"] = "egl"  # headless Linux (cloud tests); Windows/macOS use their normal OpenGL

import mujoco
import numpy as np

from .arm import DT, Arm, Obj

CAM_W, CAM_H = 640, 480
GRASP_TOL_MM = 25.0

# name, colour word, rgba, kind, radius/half sizes (m), height (m), place (x, y) m
OBJECTS = [
    ("red cup", "red", (0.85, 0.12, 0.12, 1), "cyl", 0.038, 0.100, (0.43, 0.20)),
    ("blue mug", "blue", (0.15, 0.35, 0.85, 1), "cyl", 0.042, 0.095, (0.47, -0.06)),
    ("green bottle", "green", (0.15, 0.65, 0.30, 1), "cyl", 0.033, 0.200, (0.30, 0.38)),
    ("yellow box", "yellow", (0.95, 0.80, 0.15, 1), "box", 0.030, 0.060, (0.45, 0.07)),
]


def build_xml(model_mod, objects=OBJECTS) -> str:
    xml = model_mod.to_mjcf(scene=True)
    # wrist camera: on the hand, looking forward and 30 deg down (like the planned wrist cam)
    cam = '<camera name="wrist" pos="0.040 0 0.072" xyaxes="0 -1 0 0.5 0 0.866" fovy="70"/>'
    i = xml.index('<body name="hand"')
    j = xml.index(">", i) + 1
    xml = xml[:j] + "\n        " + cam + xml[j:]
    world = [
        '<body name="look_at" pos="0.30 0.0 0.12"/>',
        '<camera name="room" mode="targetbody" target="look_at" pos="0.95 -0.75 0.75" fovy="55"/>',
        # the person's head: a soft shape behind the mouth marker so the cameras show where the face is
        '<geom name="head" type="ellipsoid" size="0.075 0.09 0.11" pos="0.25 -0.49 0.45" rgba="0.95 0.80 0.70 0.55"'
        ' contype="0" conaffinity="0"/>',
        '<geom name="mouth_dot" type="sphere" size="0.012" pos="0.25 -0.40 0.42" rgba="0.2 0.8 0.3 1"'
        ' contype="0" conaffinity="0"/>',
        '<geom name="table" type="box" size="0.40 0.55 0.004" pos="0.30 0 -0.003" rgba="0.78 0.66 0.52 1"'
        ' contype="0" conaffinity="0"/>',
    ]
    for name, _c, rgba, kind, r, h, (x, y) in objects:
        tag = name.replace(" ", "_")
        rg = " ".join(f"{v:g}" for v in rgba)
        if kind == "cyl":
            geom = f'<geom type="cylinder" size="{r} {h / 2}" pos="0 0 {h / 2}" rgba="{rg}" contype="0" conaffinity="0"/>'
        else:
            geom = f'<geom type="box" size="{r} {r} {h / 2}" pos="0 0 {h / 2}" rgba="{rg}" contype="0" conaffinity="0"/>'
        world.append(f'<body name="obj_{tag}" mocap="true" pos="{x} {y} 0">{geom}</body>')
    k = xml.rindex("</worldbody>")
    return xml[:k] + "\n    ".join([""] + world) + "\n  " + xml[k:]


class SimArm(Arm):
    backend = "simulator"

    def __init__(self, seed: int | None = None, realtime: float = 1.0, render_hz: float = 8.0):
        from retarget.fastik import FastIK, chain_from_urdf_text
        from robotonic_sim import model

        ik = FastIK(chain_from_urdf_text(model.to_urdf()))
        caps = [j.speed_deg_s for j in model.JOINTS]
        self.m = mujoco.MjModel.from_xml_string(build_xml(model))
        self.d = mujoco.MjData(self.m)
        mouth = tuple(float(v) * 1000 for v in self.m.site("mouth").pos)
        super().__init__(ik, caps, mouth)
        self.realtime = realtime  # 1.0 = real time, 0 = as fast as possible (tests)
        self.render_hz = render_hz
        self._rng = random.Random(seed)
        self._objs: dict[str, Obj] = {}
        self._held_offset = None
        self._cmd: queue.Queue = queue.Queue()
        self._jpegs: dict[str, bytes] = {}
        self._q = [0.0] * 5
        self._ready = threading.Event()
        self._render_ok = True
        q_rest = self.ik.solve(*(v / 1000 for v in self.REST_HAND_MM), 0.0, 0.0)
        self._set_q(q_rest)
        self._place_objects(shuffle=seed is not None)
        self._thread = threading.Thread(target=self._loop, name="mujoco", daemon=True)
        self._thread.start()
        self._ready.wait(10)

    # ------------------------------------------------------------------ scene
    def _place_objects(self, shuffle: bool) -> None:
        for name, colour, _rgba, kind, r, h, (x, y) in OBJECTS:
            if shuffle:
                x += self._rng.uniform(-0.03, 0.03)
                y += self._rng.uniform(-0.03, 0.03)
            self._objs[name] = Obj(name, (x * 1000, y * 1000, 0.0), h * 1000, 2 * r * 1000, colour)
            self._mocap(name, (x, y, 0.0))

    def _mocap(self, name, p_m) -> None:
        bid = self.m.body("obj_" + name.replace(" ", "_")).mocapid[0]
        self.d.mocap_pos[bid] = p_m

    def _set_q(self, q) -> None:
        self._q = list(q)
        self.d.qpos[:5] = q
        mujoco.mj_forward(self.m, self.d)
        if self.holding and self._held_offset is not None:
            hand = np.array(self.hand_mm(q))
            p = hand - self._held_offset
            o = self._objs[self.holding]
            o.pos_mm = tuple(float(v) for v in p)
            self._mocap(self.holding, p / 1000.0)

    # ------------------------------------------------------------------ backend hooks
    def q(self):
        return list(self._q)

    def _run(self, traj) -> bool:
        done = threading.Event()
        box = {"ok": True}
        self._cmd.put(("traj", traj, done, box))
        done.wait()
        return box["ok"]

    def _grip(self, close: bool):
        if not close:
            if self.holding:
                o = self._objs[self.holding]
                o.pos_mm = (o.pos_mm[0], o.pos_mm[1], 0.0)  # it drops to the table under the hand
                self._mocap(o.name, np.array(o.pos_mm) / 1000.0)
            self._held_offset = None
            time.sleep(0.3 * self.realtime)
            return None
        time.sleep(0.5 * self.realtime)
        hand = np.array(self.hand_mm())
        for o in self._objs.values():
            grip = np.array([o.pos_mm[0], o.pos_mm[1], min(o.height_mm * 0.5, 70.0)])
            if np.linalg.norm(hand - grip) <= GRASP_TOL_MM:
                self._held_offset = hand - np.array(o.pos_mm)
                return o.name
        return None

    def objects(self):
        """Simulated object finder: true positions + 3 mm noise (the object in the hand: exact)."""
        out = {}
        for n, o in self._objs.items():
            p = o.pos_mm if n == self.holding else (o.pos_mm[0] + self._rng.gauss(0, 3), o.pos_mm[1] + self._rng.gauss(0, 3), o.pos_mm[2])
            out[n] = Obj(n, p, o.height_mm, o.width_mm, o.colour)
        return out

    def cameras(self):
        return ["wrist", "room"] if self._render_ok else []

    def jpeg(self, camera: str):
        return self._jpegs.get(camera)

    def reset_scene(self, seed: int | None = None) -> None:
        if self.busy:
            from .safety import Refused

            raise Refused(f"busy with '{self.busy}'")
        self._rng = random.Random(seed)
        self.holding, self.hand_closed, self._held_offset = None, False, None
        self.home_spots.clear()
        self._place_objects(shuffle=seed is not None)
        self._cmd.put(("set", self.ik.solve(*(v / 1000 for v in self.REST_HAND_MM), 0.0, 0.0)))
        self.log("screen", "Simulator scene reset.")

    # ------------------------------------------------------------------ the MuJoCo thread
    def _loop(self) -> None:
        renderer = None
        try:
            renderer = mujoco.Renderer(self.m, CAM_H, CAM_W)
        except Exception as e:  # no OpenGL: the app still works, without pictures
            self._render_ok = False
            self.log("system", f"No camera pictures (OpenGL not available: {e})")
        last_render = 0.0
        self._render(renderer)
        self._ready.set()
        while True:
            try:
                cmd = self._cmd.get(timeout=1.0 / self.render_hz)
            except queue.Empty:
                cmd = None
            if cmd and cmd[0] == "set":
                self._set_q(cmd[1])
            elif cmd and cmd[0] == "traj":
                _, traj, done, box = cmd
                t0 = time.perf_counter()
                for i, q in enumerate(traj):
                    if self.latch.pressed:
                        box["ok"] = False
                        break
                    self._set_q(q)
                    if self.realtime:
                        wait = t0 + (i + 1) * DT / self.realtime - time.perf_counter()
                        if wait > 0:
                            time.sleep(wait)
                    if time.perf_counter() - last_render > 1.0 / self.render_hz:
                        self._render(renderer)
                        last_render = time.perf_counter()
                done.set()
            if time.perf_counter() - last_render > 1.0 / self.render_hz:
                self._render(renderer)
                last_render = time.perf_counter()

    def _render(self, renderer) -> None:
        if renderer is None:
            return
        from PIL import Image

        for cam in ("wrist", "room"):
            renderer.update_scene(self.d, camera=cam)
            img = renderer.render()
            buf = io.BytesIO()
            Image.fromarray(img).save(buf, format="JPEG", quality=80)
            self._jpegs[cam] = buf.getvalue()
