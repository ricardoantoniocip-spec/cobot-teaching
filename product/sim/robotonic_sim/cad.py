"""Load the CAD export (arm-full-cad/sim-export/: meshes/*.stl + arm-sim.json) into the model in place of the boxes.

The export gives every mesh, centre of mass and inertia in the arm's global frame at the model pose (arm joints 0,
grip 38.5 deg). Our link frames sit on their joints with no rotation, so each link only needs shifting by the
global position of its joint. Joint names are mapped to the ones the fast IK and the speed test use.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from . import model
from .model import FingerJoint, Joint, Link

# export name -> our name
LINK_NAMES = {"base": "base_link", "turret": "turret", "upper_arm": "upper_arm", "forearm": "forearm",
              "wrist_yoke": "wrist", "tool": "hand", "thumb": "thumb", "fingers": "fingers"}  # fmt: skip
JOINT_NAMES = {"yaw": "shoulder_pan", "shoulder": "shoulder_lift", "elbow": "elbow_flex", "wrist": "wrist_flex",
               "roll": "wrist_roll", "grip": "grip", "fingers_turn": "fingers_turn"}  # fmt: skip
ARM_JOINTS = ("yaw", "shoulder", "elbow", "wrist", "roll")
COLOURS = {"base_link": model.DARK, "turret": model.GREY, "upper_arm": model.GREY, "forearm": model.GREY,
           "wrist": model.ACCENT, "hand": model.DARK, "thumb": model.ACCENT, "fingers": model.ACCENT}  # fmt: skip
SPRING_NM = 6.5  # balance springs: 1 kg at full reach needs ~12 N m without, ~5.5 with (CAD 3D Builds sim)
ELBOW_DEFAULT_CAP = 60.0  # deg/s: the export sets none (servo no-load ~64 deg/s at the joint)


FINGER_SLICES = 10
HAND_SLICES = 8


def read_stl(path: Path):
    """Vertices (n x 3) of a binary STL."""
    import struct

    import numpy as np

    b = path.read_bytes()
    n = struct.unpack("<I", b[80:84])[0]
    a = np.frombuffer(b[84 : 84 + n * 50], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    return np.unique(a["v"].reshape(-1, 3).astype(float).round(5), axis=0)


def _slices(path: Path, axis: int, n: int):
    """Cut a mesh's vertices into n slabs along an axis (slabs overlap 1 mm): each slab's hull is one convex piece."""
    import numpy as np

    v = read_stl(path)
    lo, hi = v[:, axis].min(), v[:, axis].max()
    edges = np.linspace(lo, hi, n + 1)
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        s = v[(v[:, axis] >= a - 0.001) & (v[:, axis] <= b + 0.001)]
        if len(s) >= 4 and np.ptp(s, axis=0).min() > 1e-3 and _solid(s):
            out.append(s)
    return out


def _solid(pts) -> bool:
    """True when the points span a real volume (MuJoCo refuses flat, coplanar hulls)."""
    from scipy.spatial import ConvexHull, QhullError

    try:
        return ConvexHull(pts).volume > 1e-9
    except (QhullError, ValueError):
        return False


def _sub(a, b):
    return tuple(float(x) - float(y) for x, y in zip(a, b))


def load(export_dir: str | Path) -> None:
    """Swap the CAD links, masses, joints and finger joints into robotonic_sim.model (in place)."""
    d = Path(export_dir).resolve()
    spec = json.loads((d / "arm-sim.json").read_text())
    joints = {j["name"]: j for j in spec["joints"]}
    frame = {"base": (0.0, 0.0, 0.0)}  # global origin of every link frame = a point on its parent joint's axis
    for j in spec["joints"]:
        frame[j["child"]] = tuple(j["point_on_axis_m"])

    def link(name: str) -> Link:
        s = spec["links"][name]
        f = frame[name]
        ours = LINK_NAMES[name]
        lk = Link(ours, float(s["mass_kg"]), _sub(s["com_m"], f), [model.Geom("box", (0.01, 0.01, 0.01), rgba=COLOURS[ours])])
        lk.mesh = str(d / s["mesh"])
        lk.mesh_offset = tuple(-v for v in f)
        lk.inertia = tuple(tuple(float(v) for v in row) for row in s["inertia_kgm2_about_com"])
        return lk

    old = {j.name: j for j in model.JOINTS}
    new_joints = []
    for jn in ARM_JOINTS:
        j = joints[jn]
        ours = JOINT_NAMES[jn]
        cap = j["max_speed_deg_s"] or ELBOW_DEFAULT_CAP
        if jn == "shoulder":
            cap = old[ours].speed_deg_s  # keep the project's chosen cap (25 deg/s), the export still says 15
        new_joints.append(Joint(ours, LINK_NAMES[j["parent"]], LINK_NAMES[j["child"]],
                                _sub(frame[j["child"]], frame[j["parent"]]), tuple(j["axis"]),
                                tuple(j["limits_deg"]), old[ours].torque_nm, float(cap), old[ours].armature))  # fmt: skip
    pose = spec.get("model_pose", {}).get("grip_deg", 0.0)  # meshes are drawn at this grip angle = our zero
    fingers = []
    for jn in ("grip", "fingers_turn"):
        j = joints[jn]
        lo, hi = j["limits_deg"]
        fingers.append(FingerJoint(JOINT_NAMES[jn], LINK_NAMES[j["parent"]], LINK_NAMES[j["child"]],
                                   _sub(frame[j["child"]], frame[j["parent"]]), tuple(j["axis"]),
                                   (lo - pose, hi - pose), 0.5 * 1.667, float(j["max_speed_deg_s"]),
                                   mimic=JOINT_NAMES[j["mimic"]["joint"]] if j.get("mimic") else None))  # fmt: skip

    fingers_links = [link("thumb"), link("fingers")]
    for lk in fingers_links:  # convex pieces along the finger length, so contact follows the curved fingers
        lk.collision_parts = _slices(Path(lk.mesh), axis=0, n=FINGER_SLICES)
    model.LINKS[:] = [link(n) for n in ("base", "turret", "upper_arm", "forearm", "wrist_yoke", "tool")]
    for lk in model.LINKS[-2:]:  # hand (with camera pod) and wrist yoke: convex pieces, so they can touch objects
        lk.collision_parts = _slices(Path(lk.mesh), axis=0, n=HAND_SLICES)
    model.FINGER_LINKS[:] = fingers_links
    model.JOINTS[:] = new_joints
    model.FINGER_JOINTS[:] = fingers
    model.PAYLOAD_POS = _sub(spec["tcp"]["point_m"], frame["tool"])
    model.TOOL_X = model.PAYLOAD_POS[0]
    model.SHOULDER_SPRING_NM = SPRING_NM
    model.GRIP_OPENING = spec.get("grip_opening", {}).get("table_deg_mm")  # [[grip deg, opening mm], ...]
    cam = spec.get("camera")
    if cam:  # wrist camera in the hand frame (OpenCV-style: we give MuJoCo image-right and image-up axes)
        import numpy as np

        view = np.array(cam["view_dir"], float)
        up = np.array(cam.get("up_dir", [0.5, 0, 0.866]), float)
        right = np.cross(view, up)
        wpx, hpx = cam.get("resolution_px") or cam.get("resolution") or [640, 480]
        diag = math.radians(cam.get("fov_deg") or cam.get("colour", {}).get("fov_deg_diagonal") or 60)  # seller figure, taken as the diagonal of a rectilinear lens
        t_half = math.tan(diag / 2) * hpx / math.hypot(wpx, hpx)
        fovy, aspect = math.degrees(2 * math.atan(t_half)), wpx / hpx
        if cam.get("colour", {}).get("fov_deg_h_v"):  # v7.4+: colour view given as horizontal x vertical degrees
            fh, fv = cam["colour"]["fov_deg_h_v"]
            fovy, aspect = fv, math.tan(math.radians(fh) / 2) / math.tan(math.radians(fv) / 2)
        model.CAMERA = {"pos": _sub(cam["lens_m"], frame["tool"]), "right": tuple(right), "up": tuple(up),
                        "fovy_deg": fovy, "aspect": aspect, "has_depth": "depth" in cam}  # fmt: skip
    model.MODEL_NAME = "robotonic_arm_cad"


def default_export() -> Path | None:
    """The shared project folder's export, if this machine has it."""
    # v7.9 (26 Dec): OV9732 colour camera, no depth, is the default from here on
    here = Path(__file__).resolve().parents[1] / "cad" / "sim-export-v7.9"  # copy kept in the repo
    for p in (here, Path("/mnt/project-files/arm-full-cad/sim-export-v7.9"), Path("/mnt/project-files/arm-full-cad/sim-export")):
        if (p / "arm-sim.json").exists():
            return p
    return None
