"""Find things by name for Kimmy and the assist loop, with the object detector and the arm's own camera.

This replaces the colour-blob stand-in (assist.find_things) with the real pipeline from product/teach:
detector (OmDet-Turbo, Apache-2.0) -> box -> retarget.find.locate -> position on the table in the base frame.
It returns assist.Seen objects, so it plugs straight into Assistant(arm, finder=...) and Kimmy.

Two pieces you swap between twin and real arm:
  grab()         -> the camera picture (BGR)
  camera_pose()  -> where the camera is (4x4, base frame, OpenCV axes), from the joint angles + FK

For the v4 arm the camera sits on the roll flange (hardware/arm-v4/robotonic_v4_kinematics.urdf).
`v4_camera_chain()` gives its FK and `camera_above()` finds joint angles that put the camera right above
a point, looking straight down (the second look, which takes out most of the height error).

  python -m so101_sim vision-test            # v4 camera in the twin: finds the cups and the bottle, error in mm
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from .assist import TOP_HEIGHT_M, Seen
from .replay import SerialChain  # noqa: F401  (sets up the import path to product/teach)
from retarget.find import GREYS, HUES, check_box, colour_fraction, locate, tilt_deg  # noqa: E402
from retarget.objects import iou  # noqa: E402

V4_URDF = Path(__file__).resolve().parents[3] / "hardware" / "arm-v4" / "robotonic_v4_kinematics.urdf"
KINDS = ("cup", "bottle", "glass")  # what Kimmy can be asked for; the detector is asked for these names
OV9732_FOVY_DEG = 60.6  # Seeed OV9732: 100 deg diagonal at 1280x720 -> 92 deg across, 61 deg up-down (no distortion)
V4_LOOK_DEG = np.array([0.0, 0.0, 0.0, 60.0, 0.0])  # yaw, shoulder, elbow, wrist pitch, roll: camera straight down, 34 cm up


def v4_camera_chain() -> SerialChain:
    return SerialChain.from_urdf(V4_URDF, tip="camera_optical")


def colour_of(image_bgr: np.ndarray, box) -> str:
    """The colour word that covers most of the middle of the box."""
    best, best_f = "white", -1.0
    for c in [*HUES, *GREYS[:3]]:
        f = colour_fraction(image_bgr, box, c)
        if f > best_f:
            best, best_f = c, f
    return best


@dataclass
class Look:
    """What one look found, for the screen and the log (Seen is what the arm uses)."""

    seen: list[Seen]
    scores: list[float]
    boxes: list[tuple]
    seconds: float
    notes: list[str] = field(default_factory=list)


class DetectorFinder:
    """finder() -> list[Seen], the interface assist.Assistant and Kimmy use."""

    def __init__(self, grab: Callable[[], np.ndarray], camera_pose: Callable[[], np.ndarray], cam, detector=None,
                 kinds=KINDS, heights=None, min_score: float = 0.2, table_z_m: float = 0.0):  # fmt: skip
        if detector is None:
            from retarget.objects import Detector

            detector = Detector("fast")
        self.grab, self.camera_pose, self.cam, self.detector = grab, camera_pose, cam, detector
        self.kinds = tuple(kinds)
        self.heights = {**TOP_HEIGHT_M, "glass": 0.10, **(heights or {})}
        self.min_score, self.table_z_m = min_score, table_z_m
        self.last: Look | None = None
        self.last_image = None

    def __call__(self) -> list[Seen]:
        return self.look().seen

    def look(self, min_score: float | None = None, image=None) -> Look:
        """One look. min_score overrides the usual one; image reuses a picture instead of taking a new one."""
        img = self.grab() if image is None else image
        pose = self.camera_pose()
        t0 = time.time()
        ms = self.min_score if min_score is None else min_score
        dets = sorted(self.detector.find(img, list(self.kinds), min_score=ms), key=lambda d: -d.score)
        kept, notes = [], []
        for d in dets:
            ok, why = check_box(img, d.box, d.label)
            if not ok:
                notes.append(f"dropped {d.label} at {[round(v) for v in d.box]}: {why}")
                continue
            if any(iou(d.box, k.box) > 0.5 for k in kept):  # the same thing under two names: keep the surer one
                continue
            kept.append(d)
        seen, scores, boxes = [], [], []
        for d in kept:
            kind = next((k for k in self.kinds if k in d.label), d.label)
            try:
                c, size, _method, _notes = locate(d.box, self.cam, pose, self.table_z_m, self.heights.get(kind))
            except ValueError as e:
                notes.append(f"{kind}: no position ({e})")
                continue
            x0, y0, x1, y1 = d.box
            seen.append(Seen(colour_of(img, d.box), kind, np.asarray(c[:2], float), (int((x0 + x1) / 2), int((y0 + y1) / 2)), size[0] / 1000))
            scores.append(d.score)
            boxes.append(d.box)
        self.last = Look(seen, scores, boxes, time.time() - t0, notes)
        self.last_image = img
        return self.last


def camera_above(chain: SerialChain, target_xy, height_m: float = 0.22, q0=None, table_z_m: float = 0.0, iters: int = 150,
                 max_tilt_deg: float = 25.0):  # fmt: skip
    """Joint angles that put the camera above target_xy, looking (nearly) straight down. None if out of reach.

    Damped least squares on 5 numbers (camera position 3 + viewing direction 2), so it works for any 5-joint arm
    from its URDF. Roll is kept where it is (it only turns the picture). Close to the base the camera cannot look
    straight down, so it also tries other heights and accepts a tilt up to max_tilt_deg (still "from above").
    """
    q_start = np.radians(V4_LOOK_DEG) if q0 is None else np.asarray(q0, float)
    free = [0, 1, 2, 3]
    best = None
    for h in (height_m, height_m - 0.04, height_m + 0.06):
        for w in (0.3, 0.05):  # how much looking straight down counts against being at the right spot
            goal = np.array([target_xy[0], target_xy[1], table_z_m + h])
            q = q_start.copy()

            def err(qq, goal=goal, w=w):
                t = chain.fk(qq)
                return np.concatenate([goal - t[:3, 3], (np.array([0, 0, -1.0]) - t[:3, 2])[:2] * w])

            for _ in range(iters):
                e = err(q)
                if np.linalg.norm(e[:3]) < 5e-4 and np.linalg.norm(e[3:]) < 1e-3:
                    break
                jac = np.zeros((5, len(free)))
                for k, j in enumerate(free):
                    dq = np.zeros_like(q)
                    dq[j] = 1e-5
                    jac[:, k] = (err(q) - err(q + dq)) / 1e-5
                step = jac.T @ np.linalg.solve(jac @ jac.T + 1e-4 * np.eye(5), e)
                q[free] = chain.clip(np.concatenate([q[free] + np.clip(step, -0.2, 0.2), q[4:]]))[free]
            t = chain.fk(q)
            tilt = tilt_deg(t)
            if np.linalg.norm(goal - t[:3, 3]) <= 0.005 and tilt <= max_tilt_deg and (best is None or tilt < best[0]):
                best = (tilt, q.copy())
            if best is not None and best[0] < 3:
                return best[1]
    return None if best is None else best[1]


def look_closer(finder: DetectorFinder, move_to: Callable[[np.ndarray], None], chain: SerialChain, first: Seen, q_now,
                height_m: float = 0.22, max_looks: int = 3, settle_m: float = 0.005, low_score: float = 0.05,
                ) -> tuple[Seen | None, list[Look], np.ndarray]:  # fmt: skip
    """Move the camera above `first` and look again, until the position stops moving (under settle_m) or max_looks.

    From above, a tall thing off to the side of the picture shows its side wall too, so its box centre is off.
    Right above it the picture shows only its top, so each look lands closer. move_to(q) must move the arm (or the
    twin camera) and return when it is there. Returns (best Seen or None, the looks, the last joint angles).
    """
    looks, cur, q = [], first, np.asarray(q_now, float)
    for _ in range(max_looks):
        q_new = camera_above(chain, cur.xy, height_m, q0=q, table_z_m=finder.table_z_m)
        if q_new is None:
            break
        q = q_new
        move_to(q)
        lk = finder.look()
        looks.append(lk)
        nxt = _same_thing(lk, first, cur)
        if nxt is None:
            # Straight from above a cup or bottle is only a round top, and the detector is less sure. We know where
            # it should be (the middle of the picture), so accept a weaker box there, same colour, within 4 cm.
            lk = finder.look(min_score=low_score, image=finder.last_image)
            looks[-1] = lk
            nxt = _same_thing(lk, first, cur, within_m=0.04)
        if nxt is None:
            return None, looks, q
        moved = float(np.linalg.norm(nxt.xy - cur.xy))
        cur = nxt
        if moved < settle_m:
            break
    return cur, looks, q


def _same_thing(lk: Look, first: Seen, cur: Seen, within_m: float | None = None) -> Seen | None:
    """The thing in this look that is the one we followed: same colour (the kind can flip between looks), closest."""
    same = [s for s in lk.seen if s.colour == first.colour]
    if within_m is not None:
        same = [s for s in same if np.linalg.norm(s.xy - cur.xy) <= within_m]
    return min(same, key=lambda s: np.linalg.norm(s.xy - cur.xy), default=None)


# ---------------------------------------------------------------- the twin: v4 camera in the assist scene


class TwinV4Camera:
    """Renders the assist scene from the v4 wrist camera at given joint angles (the v4 arm itself is not drawn)."""

    def __init__(self, model, data, size=(360, 640)):
        import mujoco

        self.mj, self.model, self.data = mujoco, model, data
        self.H, self.W = size
        self.renderer = mujoco.Renderer(model, self.H, self.W)
        self.opt = mujoco.MjvOption()
        self.opt.sitegroup[:] = 0  # no drawn zones
        self.opt.geomgroup[2] = 0  # hide the SO-101's visual meshes: the v4 arm is the one carrying this camera
        self.chain = v4_camera_chain()
        self.q = np.radians(V4_LOOK_DEG)
        model.cam_fovy[model.camera("wrist").id] = OV9732_FOVY_DEG

    @property
    def cam(self):
        from retarget.video import CameraModel

        f = (self.H / 2) / np.tan(np.radians(OV9732_FOVY_DEG) / 2)
        return CameraModel(np.array([[f, 0, self.W / 2], [0, f, self.H / 2], [0, 0, 1.0]]), np.zeros(5))

    def pose(self) -> np.ndarray:
        return self.chain.fk(self.q)

    def grab(self) -> np.ndarray:
        import cv2

        t = self.pose()
        i = self.model.camera("wrist").id
        quat = np.zeros(4)
        self.mj.mju_mat2Quat(quat, (t[:3, :3] @ np.diag([1.0, -1.0, -1.0])).ravel())  # OpenCV -> MuJoCo camera axes
        self.model.cam_pos[i], self.model.cam_quat[i] = t[:3, 3], quat
        self.mj.mj_forward(self.model, self.data)
        self.renderer.update_scene(self.data, camera="wrist", scene_option=self.opt)
        return cv2.cvtColor(self.renderer.render(), cv2.COLOR_RGB2BGR)


def vision_test(detector=None, save: Path | None = None, layouts: int = 1, seed: int = 0) -> list[dict]:
    """Look from the v4 look pose, then from right above each thing; compare with where the twin put it."""
    import cv2

    from . import assist_scene

    rng = np.random.default_rng(seed)
    rows = []
    for k in range(layouts):
        things = assist_scene.THINGS
        if k > 0:  # move the things around (keep them apart and in front of the arm)
            things, used = [], []
            for t in assist_scene.THINGS:
                for _ in range(100):
                    r, a = rng.uniform(0.24, 0.40), rng.uniform(-0.7, 0.7)
                    xy = (r * np.cos(a), r * np.sin(a))
                    if all(np.hypot(xy[0] - u[0], xy[1] - u[1]) > 0.08 for u in used):
                        break
                used.append(xy)
                things.append(assist_scene.Thing(t.name, t.colour, t.kind, xy, t.radius, t.height, t.rgba))
        model, data = assist_scene.load(tuple(things))
        assist_scene.set_pose(model, data, np.array([0.0, -1.7, 1.6, 1.0, 0.0]))  # SO-101 folded away
        cam = TwinV4Camera(model, data)
        finder = DetectorFinder(cam.grab, cam.pose, cam.cam, detector, kinds=("cup", "bottle"))
        first = finder.look()
        pics = [_draw(finder.last_image, first)]
        for t in things:
            truth = np.array(t.xy)
            got1 = _closest(first.seen, t, truth)
            row = {"layout": k, "thing": t.name, "true_mm": [round(v * 1000) for v in truth],
                   "first_look": _err(got1, truth)}  # fmt: skip
            if got1 is not None:
                best, looks, _ = look_closer(finder, lambda q, cam=cam: setattr(cam, "q", q), cam.chain, got1, cam.q)
                if looks:
                    row["second_look"] = _err(best, truth)
                    row["looks"] = 1 + len(looks)
                    row["seconds_per_look"] = round(float(np.mean([first.seconds] + [lk.seconds for lk in looks])), 2)
                    pics.append(_draw(finder.last_image, looks[-1]))
                cam.q = np.radians(V4_LOOK_DEG)
            rows.append(row)
        if save is not None:
            Path(save).parent.mkdir(parents=True, exist_ok=True)
            small = [cv2.resize(p, (320, 180)) for p in pics]
            cv2.imwrite(str(Path(save).with_name(f"{Path(save).stem}_{k}{Path(save).suffix}")), np.hstack(small))
        cam.renderer.close()
    return rows


def _closest(seen: list[Seen], thing, truth) -> Seen | None:
    """Matched by colour: the twin's cups and bottle are plain cylinders, so the detector's cup/bottle call is a coin toss."""
    same = [s for s in seen if s.colour == thing.colour]
    return min(same, key=lambda s: np.linalg.norm(s.xy - truth), default=None)


def _err(s: Seen | None, truth) -> dict:
    if s is None:
        return {"found": False}
    return {"found": True, "name": s.name, "error_mm": round(float(np.linalg.norm(s.xy - truth)) * 1000, 1)}


def _draw(img, look: Look):
    import cv2

    out = img.copy()
    for s, sc, b in zip(look.seen, look.scores, look.boxes):
        x0, y0, x1, y1 = (int(v) for v in b)
        cv2.rectangle(out, (x0, y0), (x1, y1), (0, 220, 0), 2)
        cv2.putText(out, f"{s.name} {sc:.2f}", (x0, max(y0 - 5, 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 220, 0), 1)
    return out


def summary(rows: list[dict]) -> str:
    lines = []
    for key in ("first_look", "second_look"):  # second look = after looking closer until it settles
        r = [x[key] for x in rows if key in x]
        errs = [x["error_mm"] for x in r if x.get("found")]
        if not r:
            continue
        med = f"median {np.median(errs):.0f} mm, worst {max(errs):.0f} mm" if errs else "no positions"
        lines.append(f"{key.replace('_', ' '):11s}: found {len(errs)}/{len(r)}, {med}")
    return "\n".join(lines)


# ---------------------------------------------------------------- ready-made finders


def twin_finder(arm, camera: str = "top", detector=None) -> DetectorFinder:
    """The detector on a fixed twin camera ("top"), for assist/Kimmy in the twin instead of the colour stand-in."""
    import cv2
    import mujoco

    from retarget.video import CameraModel

    m, d = arm.model, arm.data
    r = mujoco.Renderer(m, 720, 960)
    opt = mujoco.MjvOption()
    opt.sitegroup[:] = 0
    cid = m.camera(camera).id
    f = 360 / np.tan(np.radians(m.cam_fovy[cid]) / 2)
    cam = CameraModel(np.array([[f, 0, 480], [0, f, 360], [0, 0, 1.0]]), np.zeros(5))

    def grab():
        mujoco.mj_forward(m, d)
        r.update_scene(d, camera=camera, scene_option=opt)
        return cv2.cvtColor(r.render(), cv2.COLOR_RGB2BGR)

    def pose():
        mujoco.mj_forward(m, d)
        t = np.eye(4)
        t[:3, :3] = d.cam_xmat[cid].reshape(3, 3) @ np.diag([1.0, -1.0, -1.0])
        t[:3, 3] = d.cam_xpos[cid]
        return t

    return DetectorFinder(grab, pose, cam, detector)


def real_finder(arm, webcam: int, camera_json: Path, wrist_json: Path | None = None, chain: SerialChain | None = None,
                detector=None, width: int = 1280, height: int = 720) -> DetectorFinder:  # fmt: skip
    """The detector on the real wrist camera. arm.joints() gives the joint angles; FK + the wrist calibration give the camera.

    SO-101 today: chain = the SO-101 gripper chain (default) and wrist_json from `retarget.find calibrate-wrist`.
    v4 later: chain = v4_camera_chain() and no wrist_json (the camera is in the URDF), until it is calibrated.
    """
    import sys

    import cv2

    from retarget.find import load_wrist
    from retarget.video import CameraModel

    cap = cv2.VideoCapture(webcam, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(webcam)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cam = CameraModel.from_json(camera_json)
    chain = chain or SerialChain.from_urdf()
    mount = load_wrist(wrist_json)[0] if wrist_json else np.eye(4)

    def grab():
        for _ in range(3):  # drop old frames waiting in the buffer
            cap.grab()
        ok, img = cap.read()
        if not ok:
            raise RuntimeError(f"no picture from camera {webcam}")
        return img

    def pose():
        q, _ = arm.joints()
        return chain.fk(q) @ mount

    return DetectorFinder(grab, pose, cam, detector)
