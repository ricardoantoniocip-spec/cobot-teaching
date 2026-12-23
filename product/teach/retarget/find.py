"""Look before pick: find an object by NAME in one camera picture and say where it is, in robot-base mm.

"Get me the red cup" -> the camera looks -> the detector finds "red cup" -> this file turns its box in the
picture into a point on the table in the robot's own frame (x forward, y left, z up, mm), the same frame
the task files and the IK use. Then the arm can pick it.

Two kinds of camera, one answer:

  Scene camera (fixed, looks at the table from the side or above). A printed ArUco marker lies flat on
  the table at a measured place (markers.json). The marker tells where the camera is; nothing else to
  calibrate.

  Wrist camera (on the gripper, moves with the arm). The arm's joint angles + forward kinematics say
  where the gripper is; a one-time "wrist calibration" says where the camera sits on the gripper. With
  the camera looking down, the first look is "within a few cm"; then the arm moves the camera right
  above the object and looks again, which takes out most of the error (see `look_above_pose`).
  With the wrist distance sensor (`--tof COM5`, retarget/tof.py) the object's height is measured, not guessed.

How a box becomes a position:
  - From above (camera looks within 35 degrees of straight down): the middle of the box is the top of the
    object. Its line of sight meets the plane at the object's height. If the height is not known it uses
    the table, which puts the point a little too far from the camera. Looking again from right above the
    object makes that error small.
  - From the side: the bottom of the box is the object's near edge on the table (retarget.table).

Safety: open-vocabulary detectors always return their best guess, even when the object is not there
("red cup" on a picture with only a carton gives the carton). So:
  - a colour word in the name (red, blue, ...) is checked in the box; a box that is not that colour is dropped;
  - boxes bigger than 30 % of the picture are dropped (that is the table or the arm, not an object);
  - below `confirm_below` the result is marked "ask the user to confirm".

Commands (from product/teach):
  python -m retarget.find look PICTURE --object "red cup" --markers retarget/markers.example.json --debug out.jpg
  python -m retarget.find look --webcam 0 --object "red cup" --markers markers.json --live
  python -m retarget.find look --webcam 1 --object "red cup" --wrist wrist_camera.json --port COM4
  python -m retarget.find look --webcam 1 --object "red cup" --wrist wrist_camera.json --port COM4 --tof COM5
  python -m retarget.find calibrate-camera --webcam 1 --out camera_wrist.json
  python -m retarget.find calibrate-wrist --webcam 1 --camera camera_wrist.json --markers markers.json --port COM4
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from .kinematics import make_transform
from .table import box_on_table, pixel_on_plane

LOOKS_DOWN_DEG = 35.0  # camera axis within this many degrees of straight down = "from above"
MAX_AREA = 0.3  # a box bigger than this part of the picture is not an object
MIN_SCORE = 0.25
CONFIRM_BELOW = 0.5
MIN_WRIST_VIEWS = 3  # calibrate-wrist: fewer views than this cannot show whether the result is any good

# Colour words and their hue ranges (OpenCV hue 0-180). White, black and grey go by brightness and saturation.
HUES = {
    "red": [(0, 10), (165, 180)],
    "orange": [(8, 22)],
    "yellow": [(20, 35)],
    "green": [(35, 88)],
    "blue": [(88, 130)],
    "purple": [(125, 160)],
    "pink": [(145, 175)],
}
GREYS = ("white", "black", "grey", "gray", "silver")
# Second look at the chosen box: does it look more like one of these than like the asked name?
RIVALS = ["cup", "mug", "glass", "bottle", "can", "carton", "box", "bowl", "plate", "spoon", "fork", "phone",
          "remote control", "book", "block", "toy"]  # fmt: skip
SAME_THING = [{"carton", "box", "pack"}, {"cup", "mug", "glass", "beaker"}, {"block", "cube", "box", "toy"}, {"bottle", "flask"}]


# ---------------------------------------------------------------- result


@dataclass
class Found:
    name: str
    score: float
    box_px: tuple[float, float, float, float]
    xyz_mm: list[float] | None = None  # object centre on the table top, robot base frame
    size_mm: list[float] | None = None  # rough width, depth, height
    method: str = ""  # "from above" / "from the side" / "" (no camera pose: pixels only)
    confirm: bool = False  # True = not sure enough: ask the user "is this the red cup?"
    notes: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        r = lambda v: None if v is None else [round(float(x), 1) for x in v]  # noqa: E731
        return {"name": self.name, "score": round(self.score, 2), "box_px": r(self.box_px), "xyz_mm": r(self.xyz_mm),
                "size_mm": r(self.size_mm), "method": self.method, "confirm": self.confirm, "notes": self.notes}  # fmt: skip


# ---------------------------------------------------------------- camera poses


def camera_pose_from_marker(cam_to_table: np.ndarray, base_to_table: np.ndarray) -> np.ndarray:
    """Scene camera: camera pose in the robot base frame from the table marker seen in the picture."""
    return base_to_table @ np.linalg.inv(cam_to_table)


def wrist_camera_pose(chain, q: np.ndarray, gripper_to_cam: np.ndarray) -> np.ndarray:
    """Wrist camera: camera pose in the robot base frame from the joint angles (radians)."""
    return chain.fk(np.asarray(q, float)) @ gripper_to_cam


def tilt_deg(base_to_cam: np.ndarray) -> float:
    """How far the camera's viewing direction is from straight down, degrees."""
    z = base_to_cam[:3, 2]  # OpenCV camera: z looks forward
    return float(np.degrees(np.arccos(np.clip(-z[2], -1.0, 1.0))))


def hand_eye(views: list[tuple[np.ndarray, np.ndarray]], base_to_table: np.ndarray) -> tuple[np.ndarray, float]:
    """Where the wrist camera sits on the gripper, from views of the table marker.

    views: (gripper pose in the base frame from FK, marker pose in the camera frame) per view.
    Each view alone gives the answer; the views are averaged. Returns (gripper_to_cam 4x4, spread in mm),
    where the spread says how well the views agree (a few mm is good; tens of mm = something is off).
    """
    if not views:
        raise ValueError("no views")
    each = [np.linalg.inv(bg) @ base_to_table @ np.linalg.inv(cm) for bg, cm in views]
    t = np.mean([e[:3, 3] for e in each], axis=0)
    u, _, vt = np.linalg.svd(np.sum([e[:3, :3] for e in each], axis=0))
    r = u @ np.diag([1.0, 1.0, np.linalg.det(u @ vt)]) @ vt
    spread = float(np.max([np.linalg.norm(e[:3, 3] - t) for e in each]) * 1000)
    return make_transform(r, t), spread


def save_wrist(path: Path, gripper_to_cam: np.ndarray, spread_mm: float | None = None, camera_file: str | None = None) -> None:
    d = {"gripper_to_camera": {"xyz_m": [round(float(v), 5) for v in gripper_to_cam[:3, 3]],
                               "rotation": [[round(float(v), 6) for v in row] for row in gripper_to_cam[:3, :3]]},
         "spread_mm": None if spread_mm is None else round(spread_mm, 1), "camera": camera_file}  # fmt: skip
    Path(path).write_text(json.dumps(d, indent=2))


def load_wrist(path: Path) -> tuple[np.ndarray, str | None]:
    d = json.loads(Path(path).read_text())
    g = d["gripper_to_camera"]
    return make_transform(np.array(g["rotation"], float), np.array(g["xyz_m"], float)), d.get("camera")


# ---------------------------------------------------------------- box -> position


def locate(box, cam, base_to_cam: np.ndarray, table_z_m: float = 0.0, height_m: float | None = None) -> tuple[np.ndarray, list[float], str, list[str]]:
    """Object box in the picture -> (centre on the table top in the base frame (m), size mm, method, notes)."""
    base_to_plane = make_transform(np.eye(3), np.array([0.0, 0.0, table_z_m]))
    cam_to_plane = np.linalg.inv(np.linalg.inv(base_to_plane) @ base_to_cam)
    x0, y0, x1, y1 = box
    xc, yc = (x0 + x1) / 2, (y0 + y1) / 2
    notes: list[str] = []
    if tilt_deg(base_to_cam) <= LOOKS_DOWN_DEG:
        h = height_m or 0.0
        top = pixel_on_plane((xc, yc), cam, cam_to_plane, h)
        w = float(np.linalg.norm(pixel_on_plane((x1, yc), cam, cam_to_plane, h) - pixel_on_plane((x0, yc), cam, cam_to_plane, h)))
        d = float(np.linalg.norm(pixel_on_plane((xc, y1), cam, cam_to_plane, h) - pixel_on_plane((xc, y0), cam, cam_to_plane, h)))
        centre = (base_to_plane @ np.array([top[0], top[1], 0.0, 1.0]))[:3]
        if height_m is None:
            cam_xy = base_to_cam[:2, 3]
            off = float(np.linalg.norm(centre[:2] - cam_xy))
            notes.append(f"height not known: the point may be too far from the camera by about (object height x {off / max(base_to_cam[2, 3] - table_z_m, 1e-3):.2f}); look again from right above it")  # noqa: E501
        return centre, [round(w * 1000), round(d * 1000), round(h * 1000)], "from above", notes
    on = box_on_table(box, cam, cam_to_plane, base_to_plane)
    return on.centre_base_m, [round(on.width_m * 1000), round(on.width_m * 1000), round(on.height_m * 1000)], "from the side", notes


# ---------------------------------------------------------------- checks on the detector's boxes


def colour_words(name: str) -> list[str]:
    words = name.lower().replace("-", " ").split()
    return [w for w in words if w in HUES or w in GREYS]


def colour_fraction(image_bgr: np.ndarray, box, colour: str) -> float:
    """Part of the middle of the box that has this colour (0..1)."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    xa, xb = int(max(x0 + 0.2 * w, 0)), int(min(x1 - 0.2 * w, image_bgr.shape[1]))
    ya, yb = int(max(y0 + 0.2 * h, 0)), int(min(y1 - 0.2 * h, image_bgr.shape[0]))
    if xb <= xa or yb <= ya:
        return 0.0
    hsv = cv2.cvtColor(image_bgr[ya:yb, xa:xb], cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    hue, sat, val = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    if colour in HUES:
        hit = np.zeros(len(hue), bool)
        for a, b in HUES[colour]:
            hit |= (hue >= a) & (hue <= b)
        hit &= (sat > 70) & (val > 50)
    elif colour == "white":
        hit = (sat < 50) & (val > 170)
    elif colour == "black":
        hit = val < 60
    else:  # grey, silver
        hit = (sat < 50) & (val >= 60) & (val <= 200)
    return float(hit.mean())


def check_box(image_bgr: np.ndarray, box, name: str, min_colour: float = 0.15) -> tuple[bool, str | None]:
    """(keep?, reason when dropped)."""
    ih, iw = image_bgr.shape[:2]
    x0, y0, x1, y1 = box
    if (x1 - x0) * (y1 - y0) > MAX_AREA * iw * ih:
        return False, "box too big (table or arm, not an object)"
    for c in colour_words(name):
        f = colour_fraction(image_bgr, box, c)
        if f < min_colour:
            return False, f"not {c} enough ({f:.0%} of the box)"
    return True, None


def rival_check(image_bgr: np.ndarray, box, name: str, detector, margin: float = 0.05) -> str | None:
    """Ask the detector again with many object names at once. None = fine; else the name it looks more like.

    With only the asked name, a detector gives its best guess ("red cup" on a red carton). With many names it has
    to choose, and the carton comes back as "carton" or "box", not "red cup". Costs one more detector run.
    """
    from .objects import iou

    words = set(name.lower().split())
    near = set().union(*[g for g in SAME_THING if g & words]) | words
    rivals = [r for r in RIVALS if r not in name.lower()]
    same_box = [d for d in detector.find(image_bgr, [name] + rivals, min_score=0.12) if iou(d.box, box) > 0.6]
    mine = max((d.score for d in same_box if d.label == name.lower()), default=0.0)
    other = max((d for d in same_box if d.label != name.lower() and d.label not in near), key=lambda d: d.score, default=None)
    if other is not None and other.score > mine + margin:
        return other.label
    return None


# ---------------------------------------------------------------- the whole look


def find_object(image_bgr: np.ndarray, name: str, detector, cam=None, base_to_cam: np.ndarray | None = None, table_z_m: float = 0.0,
                height_m: float | None = None, min_score: float = MIN_SCORE, confirm_below: float = CONFIRM_BELOW,
                cross_check: bool = True) -> tuple[Found | None, list[str]]:  # fmt: skip
    """Best match for `name` in the picture, with its position when the camera pose is known. Returns (found or None, notes)."""
    notes: list[str] = []
    dets = sorted(detector.find(image_bgr, [name], min_score=min_score), key=lambda d: -d.score)
    for d in dets:
        ok, why = check_box(image_bgr, d.box, name)
        if not ok:
            notes.append(f"dropped a box at {[round(v) for v in d.box]} (score {d.score:.2f}): {why}")
            continue
        f = Found(name=name, score=d.score, box_px=d.box, confirm=d.score < confirm_below)
        if f.confirm:
            f.notes.append(f"score {d.score:.2f} is low: ask the user to confirm this is the {name}")
        rival = rival_check(image_bgr, d.box, name, detector) if cross_check else None
        if rival:
            f.confirm = True
            f.notes.append(f"looks more like a {rival}: ask the user to confirm this is the {name}")
        if cam is not None and base_to_cam is not None:
            try:
                c, size, method, n = locate(d.box, cam, base_to_cam, table_z_m, height_m)
                f.xyz_mm, f.size_mm, f.method = [float(v) * 1000 for v in c], size, method
                f.notes += n
            except ValueError as e:
                f.notes.append(f"no position: {e}")
        f.notes = notes + f.notes
        return f, notes
    notes.append(f"no {name} found")
    return None, notes


def refine_with_tof(found: Found, frame, mount, cam, base_to_cam: np.ndarray, table_z_m: float = 0.0) -> bool:
    """Wrist distance sensor (retarget.tof): measure the object's height instead of guessing it, then place it again.

    Only from above: the sensor's zones inside the box give the depth of the object's top. Returns True if used.
    """
    from . import tof

    if found.xyz_mm is None or found.method != "from above":
        return False
    bd = tof.depth_in_box(frame, mount, cam, found.box_px)
    if bd is None:
        found.notes.append("distance sensor: no zone on the object (too far to the side of the picture?)")
        return False
    h = tof.height_from_depth(bd.depth_m, found.box_px, cam, base_to_cam, table_z_m)
    if h < -0.01:
        found.notes.append(f"distance sensor says {h * 1000:.0f} mm below the table: check tof.json and the wrist calibration")
        return False
    c, size, method, _ = locate(found.box_px, cam, base_to_cam, table_z_m, max(h, 0.0))
    found.xyz_mm, found.size_mm = [float(v) * 1000 for v in c], size
    found.notes = [n for n in found.notes if not n.startswith("height not known")]
    found.notes.append(f"height {h * 1000:.0f} mm from the distance sensor ({bd.zones} zones on the object)")
    return True


# Example wrist mount (used by the twin until the real one is calibrated): under the wrist, 3 cm off the finger
# axis and 7 cm back from the finger tips, looking 35 degrees further down than the fingers. The SO-101 cannot
# point its fingers straight down from high up, so a camera that looks along the fingers sees the far end of
# the table; tilted down it sees the work area from above.
EXAMPLE_MOUNT_DEG = 35.0


def example_wrist_mount() -> np.ndarray:
    a = np.radians(EXAMPLE_MOUNT_DEG)
    r = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])  # turn about the tool y axis
    return make_transform(r, np.array([0.03, 0.0, -0.07]))


def look_above_pose(ik, gripper_to_cam: np.ndarray, target_m: np.ndarray, q_prev=None, iterations: int = 5):
    """Joint angles that put the wrist camera above target_m looking (nearly) straight down, for the second look.

    Tries finger angles and heights until the camera's centre line hits the target and the camera looks within
    LOOKS_DOWN_DEG of straight down. The camera sits off the gripper's axis, so the gripper goes a little to the
    side; a few rounds fix that. Returns the IK result (its .q), or None when no such pose is in reach.
    """
    target_m = np.asarray(target_m, float)
    for cam_h in (0.20, 0.17, 0.14, 0.11):
        for pitch_deg in range(-90, -20, 5):
            tool = np.array([target_m[0], target_m[1], target_m[2] + cam_h])
            res = None
            for _ in range(iterations):
                res = ik.solve(tool, pitch=np.radians(pitch_deg), q_prev=q_prev)
                if res.position_error_m > 0.003:
                    res = None
                    break
                bc = ik.chain.fk(res.q) @ gripper_to_cam
                o, z = bc[:3, 3], bc[:3, 2]
                if z[2] > -1e-6:
                    res = None
                    break
                hit = o + z * (target_m[2] - o[2]) / z[2]
                tool[:2] += target_m[:2] - hit[:2]
            if res is None:
                continue
            bc = ik.chain.fk(res.q) @ gripper_to_cam
            o, z = bc[:3, 3], bc[:3, 2]
            hit = o + z * (target_m[2] - o[2]) / z[2]
            if tilt_deg(bc) <= LOOKS_DOWN_DEG and np.linalg.norm(hit[:2] - target_m[:2]) < 0.005:
                return res
    return None


def write_task(found: Found, place_xyz_mm, path: Path, name: str = "fetch") -> dict:
    """A cobot-task/0.2 file: pick the found object, place it at place_xyz_mm (taskprog check/twin/so101)."""
    w, d, h = (found.size_mm or [30, 30, 40])
    h = h or 40
    task = {
        "format": "cobot-task/0.2",
        "name": name,
        "units": {"length": "mm", "angle": "deg", "time": "s"},
        "objects": {"thing": {"size_mm": [int(min(w, 60)), int(min(d, 60)), int(h)], "grasp_height_mm": int(max(10, min(30, 0.6 * h))),
                              "description": found.name}},  # fmt: skip
        "locations": {"found_at": {"xyz_mm": [round(found.xyz_mm[0]), round(found.xyz_mm[1]), 0], "yaw_deg": 0},
                      "deliver_to": {"xyz_mm": [round(v) for v in place_xyz_mm[:2]] + [0], "yaw_deg": 0}},  # fmt: skip
        "defaults": {"approach_mm": 50, "travel_height_mm": 100, "grip_time_s": 0.5, "speed": "slow"},
        "steps": [{"do": "home"}, {"do": "pick", "object": "thing", "at": "found_at"},
                  {"do": "place", "object": "thing", "at": "deliver_to"}, {"do": "home"}],  # fmt: skip
    }
    Path(path).write_text(json.dumps(task, indent=2))
    return task


def draw(image_bgr: np.ndarray, found: Found | None, notes: list[str]) -> np.ndarray:
    out = image_bgr.copy()
    if found is not None:
        x0, y0, x1, y1 = (int(v) for v in found.box_px)
        colour = (0, 200, 255) if found.confirm else (0, 220, 0)
        cv2.rectangle(out, (x0, y0), (x1, y1), colour, 2)
        txt = f"{found.name} {found.score:.2f}"
        if found.xyz_mm:
            txt += "  x {:.0f} y {:.0f} mm".format(*found.xyz_mm[:2])
        cv2.putText(out, txt, (x0, max(y0 - 8, 16)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, colour, 2)
    for i, n in enumerate(notes[-3:]):
        cv2.putText(out, n[:90], (10, out.shape[0] - 12 - 20 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 1)
    return out


# ---------------------------------------------------------------- camera calibration (chessboard)


def calibrate_camera(images: list[np.ndarray], board=(9, 6), square_m: float = 0.025):
    """Lens calibration from pictures of a printed chessboard (inner corners `board`). Returns (CameraModel, error px, used)."""
    from .video import CameraModel

    obj = np.zeros((board[0] * board[1], 3), np.float32)
    obj[:, :2] = np.mgrid[0 : board[0], 0 : board[1]].T.reshape(-1, 2) * square_m
    objs, imgs, size = [], [], None
    for im in images:
        grey = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        size = grey.shape[::-1]
        ok, corners = cv2.findChessboardCorners(grey, board)
        if not ok:
            continue
        corners = cv2.cornerSubPix(grey, corners, (11, 11), (-1, -1), (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001))
        objs.append(obj)
        imgs.append(corners)
    if len(objs) < 5:
        raise ValueError(f"the chessboard was found in only {len(objs)} pictures; need at least 5 (10-15 is better)")
    rms, m, dist, _, _ = cv2.calibrateCamera(objs, imgs, size, None, None)
    return CameraModel(m, dist.ravel()), float(rms), len(objs)


def save_camera(path: Path, cam) -> None:
    m = cam.matrix
    Path(path).write_text(json.dumps({"fx": float(m[0, 0]), "fy": float(m[1, 1]), "cx": float(m[0, 2]), "cy": float(m[1, 2]),
                                      "dist": [float(v) for v in cam.dist]}, indent=2))  # fmt: skip


# ---------------------------------------------------------------- command line


def _open(args):
    if args.picture:
        img = cv2.imread(str(args.picture))
        if img is None:
            cap = cv2.VideoCapture(str(args.picture))  # a video: take the frame at --at seconds
            cap.set(cv2.CAP_PROP_POS_MSEC, args.at * 1000)
            ok, img = cap.read()
            if not ok:
                sys.exit(f"cannot read {args.picture}")
        return None, img
    cap = cv2.VideoCapture(args.webcam, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(args.webcam)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    for _ in range(5):  # let the exposure settle
        ok, img = cap.read()
    if not ok:
        sys.exit(f"no picture from webcam {args.webcam} (try --webcam 1 or 2)")
    return cap, img


def _joints(args, chain):
    if args.joints_deg:
        return np.radians([float(v) for v in args.joints_deg.split(",")])
    if args.port:
        from .robot import JointMapping, connect, current_joints

        if not hasattr(args, "_robot"):
            args._robot = connect(args.port)
            args._mapping = JointMapping.load()
        return current_joints(args._robot, args._mapping)
    sys.exit("a wrist camera needs the arm's joint angles: --port COM4 (reads them) or --joints-deg a,b,c,d,e")


def cmd_look(args) -> int:
    from .objects import Detector
    from .video import CameraModel, MarkerSetup, detect_poses, make_detector

    cap, img = _open(args)
    cam = CameraModel.from_json(args.camera) if args.camera else CameraModel.guess(img.shape[1], img.shape[0], args.hfov)
    markers = MarkerSetup.from_json(args.markers) if args.markers else None
    aruco = make_detector(markers.dictionary) if markers else None
    wrist = load_wrist(args.wrist)[0] if args.wrist else None
    chain = None
    if wrist is not None:
        from .kinematics import SerialChain

        chain = SerialChain.from_urdf()
    t0 = time.time()
    det = Detector(args.model, device=args.device)
    print(f"detector {det.model_id} on {det.device}, loaded in {time.time() - t0:.1f} s", file=sys.stderr)
    reader, mount = None, None
    if args.tof:
        from . import tof

        reader, mount = tof.ToFReader(args.tof), tof.Mount.load(args.tof_mount)
    base_to_cam = None
    while True:
        if wrist is not None:
            base_to_cam = wrist_camera_pose(chain, _joints(args, chain), wrist)
        elif markers is not None:
            seen = detect_poses(img, markers, cam, aruco)
            if markers.table_id in seen:
                base_to_cam = camera_pose_from_marker(seen[markers.table_id], markers.base_to_table)  # keep the last one seen
        t0 = time.time()
        found, notes = find_object(img, args.object, det, cam, base_to_cam, args.table_z_mm / 1000,
                                   None if args.height_mm is None else args.height_mm / 1000, args.min_score,
                                   cross_check=not args.no_cross_check)  # fmt: skip
        if reader is not None and found is not None and base_to_cam is not None:
            frame = reader.wait_frame(2.0, max_age_s=0.5)
            if frame is None:
                found.notes.append("distance sensor: no new frame from the ESP32")
            else:
                refine_with_tof(found, frame, mount, cam, base_to_cam, args.table_z_mm / 1000)
        dt = time.time() - t0
        if base_to_cam is None and found is not None:
            found.notes.append("no camera pose (no table marker seen, no wrist calibration): pixels only")
        result = {"found": found.to_json() if found else None, "notes": notes, "seconds": round(dt, 2)}
        if not args.live:
            print(json.dumps(result, indent=2))
            if args.debug:
                cv2.imwrite(str(args.debug), draw(img, found, (found.notes if found else notes)))
            if args.json:
                Path(args.json).write_text(json.dumps(result, indent=2))
            if args.task and found and found.xyz_mm:
                write_task(found, [float(v) for v in args.place_mm.split(",")], args.task)
                print(f"task file: {args.task}  (next: python -m taskprog check {args.task})", file=sys.stderr)
            return 0 if found else 1
        cv2.imshow("look (q = quit, space = print)", draw(img, found, found.notes if found else notes))
        k = cv2.waitKey(1) & 0xFF
        if k == ord("q"):
            return 0
        if k == ord(" "):
            print(json.dumps(result))
        ok, img = cap.read()
        if not ok:
            return 1


def cmd_calibrate_camera(args) -> int:
    cap = cv2.VideoCapture(args.webcam, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(args.webcam)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    board = tuple(int(v) for v in args.board.split("x"))
    shots: list[np.ndarray] = []
    print("Hold the printed chessboard in view. SPACE = take picture (take 15, tilt and move it around), ENTER = done.")
    while True:
        ok, img = cap.read()
        if not ok:
            sys.exit("no picture from the webcam")
        show = img.copy()
        found, corners = cv2.findChessboardCorners(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), board, flags=cv2.CALIB_CB_FAST_CHECK)
        if found:
            cv2.drawChessboardCorners(show, board, corners, found)
        cv2.putText(show, f"{len(shots)} pictures", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        cv2.imshow("calibrate camera", show)
        k = cv2.waitKey(1) & 0xFF
        if k == ord(" ") and found:
            shots.append(img)
        elif k in (13, 10):
            break
    cam, rms, n = calibrate_camera(shots, board, args.square_mm / 1000)
    save_camera(args.out, cam)
    print(f"saved {args.out}: {n} pictures, error {rms:.2f} px (under 1 px is good)")
    return 0


def cmd_calibrate_wrist(args) -> int:
    from .kinematics import SerialChain
    from .robot import JointMapping, connect, current_joints
    from .video import CameraModel, MarkerSetup, detect_poses, make_detector

    markers = MarkerSetup.from_json(args.markers)
    cam = CameraModel.from_json(args.camera)
    chain = SerialChain.from_urdf()
    robot = connect(args.port)
    mapping = JointMapping.load()
    # Switching the motors off makes the arm fall under its own weight: hold it first.
    input("The motors will switch OFF so you can move the arm by hand. HOLD THE ARM, then press ENTER ...")
    try:
        robot.bus.disable_torque()  # so you can move the arm by hand
    except Exception as e:  # noqa: BLE001
        print(f"could not switch the motors off ({e}); move the arm with the teach pendant instead", file=sys.stderr)
    cap = cv2.VideoCapture(args.webcam, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(args.webcam)
    aruco = make_detector(markers.dictionary)
    views = []
    print("Move the arm by hand so the wrist camera sees the table marker, from different angles.")
    print("SPACE = keep this view (keep 6-10), ENTER = done.")
    while True:
        ok, img = cap.read()
        if not ok:
            sys.exit("no picture from the webcam")
        seen = detect_poses(img, markers, cam, aruco)
        show = img.copy()
        cv2.putText(show, f"{len(views)} views  marker {'SEEN' if markers.table_id in seen else 'not seen'}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0) if markers.table_id in seen else (0, 0, 255), 2)  # fmt: skip
        cv2.imshow("calibrate wrist camera", show)
        k = cv2.waitKey(1) & 0xFF
        if k == ord(" ") and markers.table_id in seen:
            views.append((chain.fk(current_joints(robot, mapping)), seen[markers.table_id]))
        elif k in (13, 10):
            break
    cap.release()
    cv2.destroyAllWindows()
    print("Motors are still OFF: put the arm down in its rest pose.")
    if len(views) < MIN_WRIST_VIEWS:
        sys.exit(f"only {len(views)} views kept; need at least {MIN_WRIST_VIEWS} (6-10 is better). Nothing saved.")
    g2c, spread = hand_eye(views, markers.base_to_table)
    save_wrist(args.out, g2c, spread, str(args.camera))
    print(f"saved {args.out}: {len(views)} views agree within {spread:.0f} mm (under 10 mm is good)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m retarget.find", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("look", help="find an object by name and print its position")
    s.add_argument("picture", nargs="?", type=Path, help="a picture or video file (or use --webcam)")
    s.add_argument("--object", required=True, help='what to look for, e.g. "red cup"')
    s.add_argument("--webcam", type=int, default=0)
    s.add_argument("--at", type=float, default=0.0, help="for a video file: the time to look at, s")
    s.add_argument("--width", type=int, default=1280)
    s.add_argument("--height", type=int, default=720)
    s.add_argument("--camera", type=Path, help="camera.json from calibrate-camera (without: a guess from --hfov)")
    s.add_argument("--hfov", type=float, default=60.0, help="camera field of view across, degrees (only without --camera)")
    s.add_argument("--markers", type=Path, help="markers.json: scene camera, table marker gives the camera pose")
    s.add_argument("--wrist", type=Path, help="wrist_camera.json from calibrate-wrist: wrist camera")
    s.add_argument("--port", help="the arm (reads joint angles for the wrist camera), e.g. COM4")
    s.add_argument("--joints-deg", help="joint angles instead of --port: pan,lift,elbow,wrist_flex,wrist_roll")
    s.add_argument("--table-z-mm", type=float, default=0.0, help="table top height in the robot base frame")
    s.add_argument("--height-mm", type=float, help="object height if known (better position from above)")
    s.add_argument("--tof", help="wrist distance sensor on the ESP32, e.g. COM5: measures the object's height (from above)")
    s.add_argument("--tof-mount", type=Path, help="tof.json: where the distance sensor sits next to the camera")
    s.add_argument("--model", default="fast", help="fast (OmDet-Turbo) / accurate (LLMDet tiny) / a Hugging Face model id")
    s.add_argument("--device", help="cuda or cpu (default: the graphics card when torch can use it)")
    s.add_argument("--min-score", type=float, default=MIN_SCORE)
    s.add_argument("--no-cross-check", action="store_true", help="skip the second detector run that asks 'is it really that?' (faster)")
    s.add_argument("--live", action="store_true", help="keep looking and show a window (webcam)")
    s.add_argument("--debug", type=Path, help="save the picture with the box drawn")
    s.add_argument("--json", type=Path, help="save the result")
    s.add_argument("--task", type=Path, help="write a task file that picks the object ...")
    s.add_argument("--place-mm", default="200,-100", help="... and places it here: x,y mm")
    s = sub.add_parser("calibrate-camera", help="lens calibration with a printed chessboard")
    s.add_argument("--webcam", type=int, default=0)
    s.add_argument("--width", type=int, default=1280)
    s.add_argument("--height", type=int, default=720)
    s.add_argument("--board", default="9x6", help="inner corners across x down")
    s.add_argument("--square-mm", type=float, default=25.0, help="measured square size on the print")
    s.add_argument("--out", type=Path, default=Path("camera.json"))
    s = sub.add_parser("calibrate-wrist", help="where the wrist camera sits on the gripper (table marker + arm)")
    s.add_argument("--webcam", type=int, default=1)
    s.add_argument("--camera", type=Path, required=True)
    s.add_argument("--markers", type=Path, required=True)
    s.add_argument("--port", required=True)
    s.add_argument("--out", type=Path, default=Path("wrist_camera.json"))
    args = p.parse_args(argv)
    return {"look": cmd_look, "calibrate-camera": cmd_calibrate_camera, "calibrate-wrist": cmd_calibrate_wrist}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
