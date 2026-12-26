"""The redesigned Robotonic arm as one table of numbers -> URDF (Isaac Sim, fast IK) and MJCF (MuJoCo).

STAND-IN MODEL, 23 Dec 2026. Joint positions, axes and limits come from the CAD (3D Builds, v4/v5, same numbers as
retarget.fastik.robotonic_v4_urdf) plus the three-finger gripper (grip point 128 mm past the roll frame, so 208 mm
from the wrist pitch axis). The shapes are simple boxes and cylinders, and the masses are ESTIMATES that add up to
the CAD's ~6.6 kg. Replace both with the per-link meshes and mass properties from the CAD export
(project files arm-full-cad/sim-export/, when it exists) before trusting torques to better than ~20 %.

Frames: +x forward, +z up, metres. Home pose (all joints 0): upper arm vertical, forearm horizontal, fingers along +x.
Every link frame sits on its joint with no rotation, so the URDF and the MJCF have the same zero.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# ---------------------------------------------------------------------- the numbers


@dataclass
class Geom:
    kind: str  # "box" (size = full x, y, z) or "cyl" (size = radius, length; axis along `axis`)
    size: tuple
    pos: tuple = (0.0, 0.0, 0.0)
    axis: str = "z"
    rgba: tuple = (0.85, 0.86, 0.88, 1.0)


@dataclass
class Link:
    name: str
    mass: float  # kg, ESTIMATE until the CAD export
    com: tuple  # in the link frame
    geoms: list = field(default_factory=list)
    mesh: str | None = None  # CAD mesh (STL, metres) drawn instead of the boxes
    mesh_offset: tuple = (0.0, 0.0, 0.0)  # where the mesh's origin sits in the link frame
    inertia: tuple | None = None  # full 3x3 about the COM from the CAD; None = rough box estimate
    collision_parts: list | None = None  # vertex arrays (mesh coords): convex pieces for contact (fingers)


@dataclass
class Joint:
    name: str
    parent: str
    child: str
    origin: tuple  # child frame in the parent frame (no rotation)
    axis: tuple
    limit_deg: tuple
    torque_nm: float  # what the drive can hold continuously at the joint (servo x gear x efficiency)
    speed_deg_s: float  # cap used for planning (CAD note / bench check)
    armature: float  # reflected rotor inertia, kg m^2 (rotor x ratio^2, rough)


GREY, DARK, ACCENT = (0.86, 0.87, 0.89, 1), (0.18, 0.19, 0.21, 1), (0.10, 0.55, 0.85, 1)

LINKS = [
    Link("base_link", 2.6, (0.0, 0.0, 0.035), [
        Geom("box", (0.25, 0.23, 0.020), (0.0, 0.0, 0.010), rgba=DARK),          # plate + electronics shell (slim)
        Geom("cyl", (0.065, 0.090), (0.0, 0.0, 0.065), rgba=GREY),               # yaw drive housing
    ]),
    Link("turret", 1.4, (-0.030, 0.0, 0.060), [
        Geom("cyl", (0.068, 0.105), (0.0, 0.0, 0.0525), rgba=GREY),              # turret with 1:6 ring gear
        Geom("box", (0.076, 0.090, 0.150), (-0.085, 0.0, 0.080), rgba=GREY),     # shoulder RA-1 pod + belt
        Geom("cyl", (0.050, 0.140), (0.0, 0.0, 0.105), axis="y", rgba=ACCENT),   # shoulder bearing housing
    ]),
    Link("upper_arm", 0.9, (0.0, 0.0, 0.090), [
        Geom("box", (0.060, 0.070, 0.200), (0.0, 0.0, 0.100), rgba=GREY),
        Geom("cyl", (0.040, 0.090), (0.0, 0.0, 0.200), axis="y", rgba=ACCENT),   # elbow drive
    ]),
    Link("forearm", 0.7, (0.060, 0.0, 0.0), [
        Geom("box", (0.170, 0.055, 0.050), (0.085, 0.0, 0.0), rgba=GREY),
        Geom("box", (0.060, 0.050, 0.045), (0.050, 0.0, 0.040), rgba=DARK),      # wrist servo moved back + belt
    ]),
    Link("wrist", 0.35, (0.040, 0.0, 0.0), [
        Geom("cyl", (0.030, 0.080), (0.040, 0.0, 0.0), axis="x", rgba=GREY),     # yoke + roll servo
    ]),
    Link("hand", 0.31, (0.060, 0.0, 0.010), [                                   # 3-finger gripper 255 g + camera
        Geom("box", (0.036, 0.072, 0.076), (0.046, 0.0, -0.004), rgba=DARK),     # palm x 28..64, z -42..34
        Geom("box", (0.074, 0.012, 0.014), (0.109, 0.026, 0.0), rgba=GREY),      # fingers (fixed, half open)
        Geom("box", (0.074, 0.012, 0.014), (0.109, -0.026, 0.0), rgba=GREY),
        Geom("box", (0.074, 0.014, 0.012), (0.109, 0.0, 0.030), rgba=GREY),
        Geom("box", (0.030, 0.040, 0.025), (0.020, 0.0, 0.070), rgba=ACCENT),    # wrist camera pod (raised)
    ]),
]

# Shoulder cap 25 deg/s (23 Dec 2026): CAD thread's estimate for the STS3250 through 1:14 with margin
# (no-load ~32 deg/s). Must be proven on the bench before a real arm uses it. Was 15 deg/s.
JOINTS = [  # torques: shoulder/elbow/wrist from the CAD load check; pan and roll are rough
    Joint("shoulder_pan", "base_link", "turret", (0, 0, 0.110), (0, 0, 1), (-170, 170), 5.0, 45.0, 0.02),
    Joint("shoulder_lift", "turret", "upper_arm", (0, 0, 0.105), (0, 1, 0), (-35, 100), 16.7, 25.0, 0.10),
    Joint("elbow_flex", "upper_arm", "forearm", (0, 0, 0.200), (0, 1, 0), (-140, 38), 8.8, 60.0, 0.03),
    Joint("wrist_flex", "forearm", "wrist", (0.170, 0, 0), (0, 1, 0), (-100, 100), 4.5, 60.0, 0.01),
    Joint("wrist_roll", "wrist", "hand", (0.080, 0, 0), (1, 0, 0), (-170, 170), 1.9, 180.0, 0.002),
]

@dataclass
class FingerJoint:
    name: str
    parent: str
    child: str
    origin: tuple
    axis: tuple
    limit_deg: tuple
    torque_nm: float
    speed_deg_s: float
    mimic: str | None = None
    armature: float = 0.0005


FINGER_LINKS: list[Link] = []  # moving fingers: only with the CAD export (stand-in has fixed box fingers)
FINGER_JOINTS: list[FingerJoint] = []
MODEL_NAME = "robotonic_arm_standin"
CAMERA: dict | None = None  # wrist camera from the CAD export (set by the loader)
GRIP_OPENING: list | None = None  # CAD table: grip angle (deg, absolute) -> finger opening (mm)
SHOULDER_SPRING_NM = 0.0  # balance springs as a shoulder torque assist: -K sin(shoulder); set by the CAD loader

TOOL_X = 0.128  # grip point past the roll frame (three-finger gripper; two-finger was 0.110)
PAYLOAD_POS = (TOOL_X, 0.0, 0.0)  # where a held object's mass sits, in the hand frame

# ---------------------------------------------------------------------- helpers


def _full_inertia(link: Link) -> tuple:
    """(ixx, iyy, izz, ixy, ixz, iyz) about the COM, axes parallel to the link frame."""
    if link.inertia is not None:
        i = link.inertia
        return i[0][0], i[1][1], i[2][2], i[0][1], i[0][2], i[1][2]
    return (*_inertia(link), 0.0, 0.0, 0.0)


def _inertia(link: Link) -> tuple[float, float, float]:
    """Diagonal inertia about the COM: the link's mass spread over the bounding box of its shapes (rough)."""
    if not link.geoms:
        return (1e-5, 1e-5, 1e-5)
    lo, hi = [1e9] * 3, [-1e9] * 3
    for g in link.geoms:
        if g.kind == "box":
            half = [s / 2 for s in g.size]
        else:
            r, h = g.size
            half = [r, r, r]
            half["xyz".index(g.axis)] = h / 2
        for i in range(3):
            lo[i] = min(lo[i], g.pos[i] - half[i])
            hi[i] = max(hi[i], g.pos[i] + half[i])
    dx, dy, dz = (hi[i] - lo[i] for i in range(3))
    m = link.mass / 12.0
    return m * (dy * dy + dz * dz), m * (dx * dx + dz * dz), m * (dx * dx + dy * dy)


def _f(v) -> str:
    return " ".join(f"{x:.6g}" for x in v)


_AXIS_RPY = {"x": (0, math.pi / 2, 0), "y": (math.pi / 2, 0, 0), "z": (0, 0, 0)}  # URDF cylinders lie along z
_AXIS_QUAT = {"x": (0.7071068, 0, 0.7071068, 0), "y": (0.7071068, 0.7071068, 0, 0), "z": (1, 0, 0, 0)}

# ---------------------------------------------------------------------- URDF


COLLISION_DIR: str | None = None  # set by isaac_export: write convex parts as STL files here (URDF collision)


def _write_hull_stl(v, path) -> None:
    import struct

    import numpy as np
    from scipy.spatial import ConvexHull

    h = ConvexHull(v)
    with open(path, "wb") as f:
        f.write(b"convex part".ljust(80, b" ") + struct.pack("<I", len(h.simplices)))
        c = v.mean(0)
        for tri in h.simplices:
            a, b, d = v[tri]
            n = np.cross(b - a, d - a)
            if np.dot(n, a - c) < 0:  # outward normal, counter-clockwise
                b, d = d, b
                n = -n
            n = n / (np.linalg.norm(n) or 1)
            f.write(struct.pack("<12fH", *n, *a, *b, *d, 0))


def to_urdf(payload_kg: float = 0.0, name: str | None = None) -> str:
    """URDF with shapes, masses and limits. Isaac Sim's URDF importer and retarget.fastik both read it."""
    out = [f'<?xml version="1.0"?>\n<robot name="{name or MODEL_NAME}">']
    for link in LINKS + FINGER_LINKS:
        ixx, iyy, izz, ixy, ixz, iyz = _full_inertia(link)
        out.append(f'  <link name="{link.name}">')
        out.append(f'    <inertial><origin xyz="{_f(link.com)}" rpy="0 0 0"/><mass value="{link.mass}"/>'
                   f'<inertia ixx="{ixx:.6g}" ixy="{ixy:.6g}" ixz="{ixz:.6g}" iyy="{iyy:.6g}" iyz="{iyz:.6g}" '
                   f'izz="{izz:.6g}"/></inertial>')
        if link.mesh:
            o = f'<origin xyz="{_f(link.mesh_offset)}" rpy="0 0 0"/>'
            shape = f'<mesh filename="{link.mesh}"/>'
            out.append(f'    <visual>{o}<geometry>{shape}</geometry></visual>')
            if link.collision_parts and COLLISION_DIR:  # the same convex pieces MuJoCo uses, not one hull
                from pathlib import Path as _P

                for i, v in enumerate(link.collision_parts):
                    fn = f"{_P(COLLISION_DIR).name}/{link.name}_c{i}.stl"
                    _write_hull_stl(v, _P(COLLISION_DIR) / f"{link.name}_c{i}.stl")
                    out.append(f'    <collision>{o}<geometry><mesh filename="{fn}"/></geometry></collision>')
            else:
                out.append(f'    <collision>{o}<geometry>{shape}</geometry></collision>')
        for g in ([] if link.mesh else link.geoms):
            rpy = _AXIS_RPY[g.axis] if g.kind == "cyl" else (0, 0, 0)
            shape = (f'<box size="{_f(g.size)}"/>' if g.kind == "box"
                     else f'<cylinder radius="{g.size[0]:.6g}" length="{g.size[1]:.6g}"/>')
            o = f'<origin xyz="{_f(g.pos)}" rpy="{_f(rpy)}"/>'
            out.append(f'    <visual>{o}<geometry>{shape}</geometry></visual>')
            out.append(f'    <collision>{o}<geometry>{shape}</geometry></collision>')
        out.append("  </link>")
    for j in JOINTS:
        lo, hi = (math.radians(v) for v in j.limit_deg)
        out.append(f'  <joint name="{j.name}" type="revolute"><parent link="{j.parent}"/><child link="{j.child}"/>'
                   f'<origin xyz="{_f(j.origin)}" rpy="0 0 0"/><axis xyz="{_f(j.axis)}"/>'
                   f'<limit lower="{lo:.6f}" upper="{hi:.6f}" effort="{j.torque_nm}" '
                   f'velocity="{math.radians(j.speed_deg_s):.4f}"/><dynamics damping="0.5" friction="0.05"/></joint>')
    for j in FINGER_JOINTS:
        lo, hi = (math.radians(v) for v in j.limit_deg)
        mim = f'<mimic joint="{j.mimic}" multiplier="1" offset="0"/>' if j.mimic else ""
        out.append(f'  <joint name="{j.name}" type="revolute"><parent link="{j.parent}"/><child link="{j.child}"/>'
                   f'<origin xyz="{_f(j.origin)}" rpy="0 0 0"/><axis xyz="{_f(j.axis)}"/>'
                   f'<limit lower="{lo:.6f}" upper="{hi:.6f}" effort="{j.torque_nm}" '
                   f'velocity="{math.radians(j.speed_deg_s):.4f}"/>{mim}</joint>')
    if payload_kg > 0:  # a held object, as a point-ish mass at the grip point
        out.append(f'  <link name="payload"><inertial><origin xyz="0 0 0"/><mass value="{payload_kg}"/>'
                   '<inertia ixx="1e-4" ixy="0" ixz="0" iyy="1e-4" iyz="0" izz="1e-4"/></inertial></link>')
        out.append('  <joint name="payload_fix" type="fixed"><parent link="hand"/><child link="payload"/>'
                   f'<origin xyz="{_f(PAYLOAD_POS)}" rpy="0 0 0"/></joint>')
    # tool frame: z along the fingers, as in the SO-101 URDF (fastik expects this)
    out.append('  <link name="gripper_frame_link"/>')
    out.append('  <joint name="tool" type="fixed"><parent link="hand"/><child link="gripper_frame_link"/>'
               f'<origin xyz="{_f(PAYLOAD_POS)}" rpy="0 1.5707963267948966 0"/></joint>')
    out.append("</robot>")
    return "\n".join(out)


# ---------------------------------------------------------------------- MJCF


def to_mjcf(payload_kg: float = 0.0, scene: bool = True, kp_scale: float = 1.0, sites: list | None = None,
            payload_geom: str = 'type="cylinder" size="0.035 0.045"', floor_z: float = 0.0,
            collide: tuple = (), hand_extra: str = "", assets: list | None = None) -> str:
    """MuJoCo model: same bodies, position servos with the drive torque as force limit, optional table scene.

    The base is welded to the world (the real base must be clamped, see the CAD note)."""
    kids: dict[str, list[Joint]] = {}
    for j in JOINTS:
        kids.setdefault(j.parent, []).append(j)
    links = {lk.name: lk for lk in LINKS + FINGER_LINKS}

    def body(link: Link, joint: Joint | None, pos, indent: str) -> list[str]:
        ixx, iyy, izz, ixy, ixz, iyz = _full_inertia(link)
        lines = [f'{indent}<body name="{link.name}" pos="{_f(pos)}">',
                 f'{indent}  <inertial pos="{_f(link.com)}" mass="{link.mass}" '
                 f'fullinertia="{ixx:.6g} {iyy:.6g} {izz:.6g} {ixy:.6g} {ixz:.6g} {iyz:.6g}"/>']
        if link.mesh:
            touch = 'contype="1" conaffinity="1" condim="4" friction="1.5 0.02 0.002" solref="0.004 1"'
            whole = link.name in collide and not link.collision_parts
            con = touch if whole else 'contype="0" conaffinity="0"'
            lines.append(f'{indent}  <geom type="mesh" mesh="{link.name}" pos="{_f(link.mesh_offset)}" '
                         f'rgba="{_f(link.geoms[0].rgba if link.geoms else GREY)}" {con}/>')
            if link.name in collide and link.collision_parts:
                for i in range(len(link.collision_parts)):
                    lines.append(f'{indent}  <geom type="mesh" mesh="{link.name}_c{i}" pos="{_f(link.mesh_offset)}" '
                                 f'group="3" rgba="1 0 0 0.3" {touch}/>')
        if joint:
            lo, hi = joint.limit_deg
            lines.append(f'{indent}  <joint name="{joint.name}" axis="{_f(joint.axis)}" range="{lo} {hi}" '
                         f'armature="{joint.armature}" damping="0.5" frictionloss="0.05"/>')
        for g in ([] if link.mesh else link.geoms):
            if g.kind == "box":
                shape = f'type="box" size="{_f([s / 2 for s in g.size])}"'
            else:
                shape = f'type="cylinder" size="{g.size[0]:.6g} {g.size[1] / 2:.6g}" quat="{_f(_AXIS_QUAT[g.axis])}"'
            lines.append(f'{indent}  <geom {shape} pos="{_f(g.pos)}" rgba="{_f(g.rgba)}" contype="0" conaffinity="0"/>')
        if link.name == "hand":
            if hand_extra:
                lines.append(f"{indent}  {hand_extra}")
            lines.append(f'{indent}  <site name="tool" pos="{_f(PAYLOAD_POS)}" size="0.008" rgba="1 0.3 0.2 1"/>')
            if payload_kg > 0:
                lines.append(f'{indent}  <body name="payload" pos="{_f(PAYLOAD_POS)}">'
                             f'<inertial pos="0 0 0" mass="{payload_kg}" diaginertia="1e-4 1e-4 1e-4"/>'
                             f'<geom {payload_geom} quat="{_f(_AXIS_QUAT["y"])}" rgba="0.85 0.15 0.15 1" contype="0" conaffinity="0"/></body>')
        for j in kids.get(link.name, []) + [f for f in FINGER_JOINTS if f.parent == link.name]:
            lines += body(links[j.child], j, j.origin, indent + "  ")
        lines.append(f"{indent}</body>")
        return lines

    world = []
    if scene:
        world += [f'    <geom name="floor" type="plane" pos="0 0 {floor_z}" size="3 3 0.05" rgba="0.93 0.93 0.95 1"/>',
                  '    <light pos="0.3 -0.6 1.6" dir="-0.2 0.4 -1" diffuse="0.8 0.8 0.8"/>']
        if sites is None:  # the default "get my cup" scene
            world += ['    <site name="mouth" pos="0.25 -0.40 0.42" size="0.02" rgba="0.2 0.8 0.3 0.8"/>',
                      '    <site name="cup_spot" pos="0.40 0.20 0.06" size="0.02" rgba="0.9 0.6 0.1 0.8"/>']
        world += [f'    {s}' for s in (sites or [])]
    world += body(links["base_link"], None, (0, 0, 0), "    ")
    acts = []
    for j in JOINTS:
        kp = kp_scale * j.torque_nm / math.radians(1.0)  # full torque at 1 degree of error (stiff, like a servo's PID)
        kv = 2.0 * math.sqrt(kp * max(j.armature, 0.01)) * 2
        acts.append(f'    <position name="{j.name}" joint="{j.name}" kp="{kp:.4g}" kv="{kv:.4g}" '
                    f'forcerange="{-j.torque_nm} {j.torque_nm}" forcelimited="true"/>')
    for j in FINGER_JOINTS:
        if j.mimic:
            continue
        acts.append(f'    <position name="{j.name}" joint="{j.name}" kp="{j.torque_nm / math.radians(5.0):.4g}" '
                    f'forcerange="{-j.torque_nm} {j.torque_nm}" forcelimited="true"/>')
    excl = ['    <exclude body1="thumb" body2="fingers"/>'] if collide else []
    excl += [f'    <exclude body1="{a}" body2="{b}"/>' for a in ("wrist", "wrist_yoke") for b in ("thumb", "fingers")
             if a in collide and b in collide]
    eq = [f'    <joint joint1="{j.name}" joint2="{j.mimic}" polycoef="0 1 0 0 0"/>' for j in FINGER_JOINTS if j.mimic]
    meshes = [f'    <mesh name="{lk.name}" file="{lk.mesh}"/>' for lk in LINKS + FINGER_LINKS if lk.mesh]
    for lk in LINKS + FINGER_LINKS:
        if lk.name in collide and lk.collision_parts:
            for i, v in enumerate(lk.collision_parts):
                meshes.append(f'    <mesh name="{lk.name}_c{i}" vertex="{" ".join(f"{x:.5f}" for x in v.ravel())}"/>')
    return "\n".join([
        f'<mujoco model="{MODEL_NAME}">',
        '  <compiler angle="degree" autolimits="true"/>',
        '  <option timestep="0.002" integrator="implicitfast"/>',
        '  <visual><global offwidth="1280" offheight="720"/><headlight ambient="0.4 0.4 0.4"/></visual>',
        '  <asset><texture type="skybox" builtin="gradient" rgb1="0.97 0.98 1" rgb2="0.80 0.84 0.90" width="64" height="64"/>',
        *meshes, *[f"    {a}" for a in (assets or [])], "  </asset>",
        "  <worldbody>", *world, "  </worldbody>",
        "  <actuator>", *acts, "  </actuator>",
        *(["  <equality>", *eq, "  </equality>"] if eq else []),
        *(["  <contact>", *excl, "  </contact>"] if excl else []),
        "</mujoco>",
    ])


def total_mass() -> float:
    return sum(lk.mass for lk in LINKS)
