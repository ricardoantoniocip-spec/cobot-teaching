"""Assistive-arm scene for the twin: a table with cups and a bottle, and a person's head with a mouth marker.

The head is a stand-in (a marker on a stand on the real bench, never a real face during tests).
It does not collide: the safety code measures the distance to it and keeps the arm away.
Sizes are scaled to the SO-101: the "cup" is a 36 mm plastic cup with a straw.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import mujoco
import numpy as np

from . import scene
from .fetch import MODEL_DIR, ensure_model


@dataclass(frozen=True)
class Thing:
    name: str  # what the user calls it, e.g. "red cup"
    colour: str
    kind: str  # cup / bottle
    xy: tuple[float, float]  # base frame, m
    radius: float
    height: float
    rgba: str


THINGS = (
    Thing("red cup", "red", "cup", (0.27, 0.15), 0.018, 0.085, "0.85 0.12 0.10 1"),
    Thing("blue cup", "blue", "cup", (0.31, -0.03), 0.018, 0.085, "0.12 0.30 0.85 1"),
    Thing("yellow bottle", "yellow", "bottle", (0.22, 0.27), 0.012, 0.11, "0.95 0.80 0.10 1"),
)

# The person: head centre and mouth marker in the base frame (m). Sitting at the table, to the robot's right.
HEAD_POS = np.array([0.16, -0.36, 0.185])
HEAD_RADIUS = 0.075
MOUTH_POS = np.array([0.155, -0.29, 0.17])  # front of the face, facing the robot
SLOW_ZONE_M = 0.14  # inside this distance from the mouth the arm slows right down (drawn as a pink bubble)


def _thing_xml(t: Thing) -> str:
    body = f'<body name="{t.name}" pos="{t.xy[0]} {t.xy[1]} {t.height / 2 + 0.0005}">\n  <freejoint name="{t.name}"/>\n'
    body += f'  <geom name="{t.name}" type="cylinder" size="{t.radius} {t.height / 2}" rgba="{t.rgba}" mass="0.08" friction="1.5 0.01 0.001" condim="6"/>\n'
    if t.kind == "cup":  # a straw, for show only (no collision)
        body += f'  <geom type="capsule" fromto="0.006 0 {t.height / 2 - 0.02} 0.012 0 {t.height / 2 + 0.035}" size="0.0025" rgba="1 1 1 1" contype="0" conaffinity="0" mass="0.0001"/>\n'
    return body + "</body>"


SCENE_XML = """<mujoco model="so101_assist">
  <include file="so101_new_calib.xml"/>
  <option timestep="0.002" cone="elliptic" impratio="10" noslip_iterations="5"><flag multiccd="enable"/></option>
  <visual>
    <headlight diffuse="0.6 0.6 0.6" ambient="0.35 0.35 0.35" specular="0 0 0"/>
    <global azimuth="150" elevation="-25" offwidth="1280" offheight="720"/>
    <quality shadowsize="2048"/>
  </visual>
  <asset>
    <texture type="2d" name="grid" builtin="checker" mark="edge" rgb1="0.45 0.42 0.38" rgb2="0.42 0.39 0.35" markrgb="0.3 0.3 0.3" width="300" height="300"/>
    <material name="table" texture="grid" texuniform="true" texrepeat="10 10"/>
    <texture type="skybox" builtin="gradient" rgb1="0.85 0.88 0.92" rgb2="0.55 0.6 0.68" width="64" height="64"/>
  </asset>
  <worldbody>
    <light pos="0.2 0.3 1.2" dir="-0.1 -0.2 -1" directional="true" castshadow="true"/>
    <geom name="table" type="plane" size="0.7 0.7 0.01" material="table" friction="0.4 0.005 0.0001"/>
    {things}
    <body name="person" pos="{hx} {hy} 0">
      <geom type="capsule" fromto="0 0 0 0 0 {neck}" size="0.03" rgba="0.55 0.55 0.6 0.6" contype="0" conaffinity="0"/>
      <geom name="head" type="sphere" pos="0 0 {hz}" size="{hr}" rgba="0.93 0.78 0.66 0.55" contype="0" conaffinity="0"/>
    </body>
    <site name="mouth" type="sphere" pos="{mx} {my} {mz}" size="0.01" rgba="1 0.45 0 1"/>
    <site name="slow_zone" type="sphere" pos="{mx} {my} {mz}" size="{slow}" rgba="1 0.3 0.5 0.12"/>
    <camera name="room" pos="{cam_pos}" xyaxes="{cam_xy}" fovy="50"/>
    <camera name="top" pos="0.22 0 0.75" xyaxes="0 -1 0 1 0 0"/>
    <camera name="wrist" pos="0 0 1" fovy="60.6"/>  <!-- moved to the v4 wrist camera pose by so101_sim.vision -->
  </worldbody>
</mujoco>
"""


ROOM_CAM_POS = np.array([0.80, 0.16, 0.52])
ROOM_CAM_LOOK_AT = np.array([0.17, -0.10, 0.06])


def _look_at(pos: np.ndarray, target: np.ndarray) -> str:
    f = (target - pos) / np.linalg.norm(target - pos)
    x = np.cross(f, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(x, f)
    return " ".join(f"{v:.4f}" for v in (*x, *y))


def scene_path(things=THINGS) -> Path:
    ensure_model()
    xml = SCENE_XML.format(things="\n    ".join(_thing_xml(t) for t in things), hx=HEAD_POS[0], hy=HEAD_POS[1], hz=HEAD_POS[2],
                           neck=HEAD_POS[2] - HEAD_RADIUS, hr=HEAD_RADIUS, mx=MOUTH_POS[0], my=MOUTH_POS[1], mz=MOUTH_POS[2],
                           slow=SLOW_ZONE_M, cam_pos=" ".join(f"{v:.3f}" for v in ROOM_CAM_POS),
                           cam_xy=_look_at(ROOM_CAM_POS, ROOM_CAM_LOOK_AT))  # fmt: skip
    path = MODEL_DIR / "scene_assist.xml"
    path.write_text(xml)
    return path


def load(things=THINGS) -> tuple[mujoco.MjModel, mujoco.MjData]:
    model = mujoco.MjModel.from_xml_path(str(scene_path(things)))
    jaws = (model.body("gripper").id, model.body("moving_jaw_so101_v1").id)
    for i in range(model.ngeom):
        if model.geom_bodyid[i] in jaws and model.geom_group[i] == 3:
            model.geom_friction[i] = (1.5, 0.01, 0.001)
    return model, mujoco.MjData(model)


def arm_geoms(model) -> list[int]:
    """Collision geoms of the moving arm (everything that could touch the person), plus held objects are added by the caller."""
    arm_bodies = {model.body(n).id for n in ("upper_arm", "lower_arm", "wrist", "gripper", "moving_jaw_so101_v1")
                  if mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, n) >= 0}  # fmt: skip
    return [i for i in range(model.ngeom) if model.geom_bodyid[i] in arm_bodies and model.geom_group[i] == 3]


set_pose = scene.set_pose
