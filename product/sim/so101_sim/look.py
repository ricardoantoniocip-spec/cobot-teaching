"""Test "look before pick" in the twin: find the part by name in a rendered camera picture and compare the
position it gives (robot-base mm) with where the part really is.

Cameras: "top" (fixed, straight down), "front" (fixed, from the side) and "wrist" (on the gripper, the example
mount in retarget.find). For the wrist camera the arm first goes to a look pose, looks, then moves the camera
right above what it found and looks again (the second look is the one the pick uses).

  python -m so101_sim look --object "blue block" --view wrist --save look.jpg
  python -m so101_sim look --object "blue block" --view all --trials 10
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import mujoco
import numpy as np

from . import scene
from .replay import SerialChain  # noqa: F401  (sets up the import path to product/teach)
from retarget.find import example_wrist_mount, find_object, look_above_pose, wrist_camera_pose  # noqa: E402
from retarget.kinematics import SO101IK  # noqa: E402
from retarget.video import CameraModel  # noqa: E402

W, H = 640, 480
LOOK_TOOL = np.array([0.20, 0.0, 0.20])  # first look: gripper here ...
LOOK_PITCH = np.radians(-45)  # ... fingers 45 degrees down
CV_FROM_MJ = np.diag([1.0, -1.0, -1.0])  # MuJoCo cameras look along -z with y up; OpenCV along +z with y down


def intrinsics(model, cam: str) -> CameraModel:
    fovy = np.radians(model.cam_fovy[model.camera(cam).id])
    f = (H / 2) / np.tan(fovy / 2)
    return CameraModel(np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]]), np.zeros(5))


def cam_pose(data, cam: str) -> np.ndarray:
    t = np.eye(4)
    t[:3, :3] = data.cam(cam).xmat.reshape(3, 3) @ CV_FROM_MJ
    t[:3, 3] = data.cam(cam).xpos
    return t


def place_camera(model, data, cam: str, base_to_cam: np.ndarray) -> None:
    """Move a world camera to an OpenCV-style pose (base frame = MuJoCo world)."""
    i = model.camera(cam).id
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, (base_to_cam[:3, :3] @ CV_FROM_MJ).ravel())
    model.cam_pos[i] = base_to_cam[:3, 3]
    model.cam_quat[i] = q
    mujoco.mj_forward(model, data)


def render(renderer, data, cam: str) -> np.ndarray:
    renderer.update_scene(data, camera=cam)
    return cv2.cvtColor(renderer.render(), cv2.COLOR_RGB2BGR)


def one_look(model, data, renderer, detector, name: str, view: str, chain, ik, mount) -> dict:
    part = data.body("part").xpos.copy()
    out = {"view": view, "true_mm": [round(v * 1000, 1) for v in part[:2]], "looks": []}
    if view in ("top", "front"):
        scene.set_pose(model, data, np.array([0.0, -1.7, 1.6, 1.0, 0.0]))  # arm folded back, out of the way
        img = render(renderer, data, view)
        f, notes = find_object(img, name, detector, intrinsics(model, view), cam_pose(data, view))
        out["looks"].append(_score(f, notes, part, img))
        return out
    # wrist: first look from the look pose, then from right above what was found
    q = ik.solve(LOOK_TOOL, pitch=LOOK_PITCH).q
    for k in range(2):
        scene.set_pose(model, data, q)
        bc = wrist_camera_pose(chain, q, mount)  # what the real system knows: joint angles + FK + mount
        place_camera(model, data, "wrist", bc)
        img = render(renderer, data, "wrist")
        f, notes = find_object(img, name, detector, intrinsics(model, "wrist"), bc)
        out["looks"].append(_score(f, notes, part, img))
        if k == 0:
            if f is None or f.xyz_mm is None:
                break
            res = look_above_pose(ik, mount, np.array(f.xyz_mm) / 1000, q_prev=q)
            if res is None:
                out["looks"][-1]["notes"].append("no pose found to look from above")
                break
            q = res.q
    return out


def _score(f, notes, part, img) -> dict:
    d = {"found": f is not None, "notes": list(notes) if f is None else f.notes, "image": img}
    if f is not None:
        d.update(score=round(f.score, 2), method=f.method, xyz_mm=None if f.xyz_mm is None else [round(v, 1) for v in f.xyz_mm[:2]])
        if f.xyz_mm is not None:
            d["error_mm"] = round(float(np.linalg.norm(np.array(f.xyz_mm[:2]) / 1000 - part[:2])) * 1000, 1)
        d["box"] = f.box_px
    return d


def run(name: str = "blue block", view: str = "wrist", trials: int = 1, seed: int = 0, part=None, save: Path | None = None,
        model_id: str = "fast", device: str | None = None) -> list[dict]:  # fmt: skip
    from retarget.objects import Detector

    detector = Detector(model_id, device=device)
    chain = SerialChain.from_urdf()
    ik = SO101IK(chain)
    mount = example_wrist_mount()
    rng = np.random.default_rng(seed)
    views = ["top", "front", "wrist"] if view == "all" else [view]
    results = []
    for t in range(trials):
        if part is not None and t == 0:
            xy = np.asarray(part, float)
        else:
            r, a = rng.uniform(0.17, 0.28), rng.uniform(-0.6, 0.6)
            xy = np.array([r * np.cos(a), r * np.sin(a)])
        model, data = scene.load(part_pos=xy, place_pos=np.array([0.24, -0.10]) if xy[1] > 0 else np.array([0.24, 0.10]))
        mujoco.mj_forward(model, data)  # part positions are filled in only after this
        renderer = mujoco.Renderer(model, H, W)
        for v in views:
            res = one_look(model, data, renderer, detector, name, v, chain, ik, mount)
            res["trial"] = t
            results.append(res)
            if save is not None:
                imgs = []
                for lk in res["looks"]:
                    im = lk["image"].copy()
                    if lk.get("box"):
                        x0, y0, x1, y1 = (int(c) for c in lk["box"])
                        cv2.rectangle(im, (x0, y0), (x1, y1), (0, 220, 0), 2)
                        cv2.putText(im, f"{lk.get('error_mm', '?')} mm off", (x0, max(y0 - 6, 14)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 220, 0), 1)
                    imgs.append(im)
                Path(save).parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(Path(save).with_name(f"{Path(save).stem}_{v}_{t}{Path(save).suffix}")), np.hstack(imgs))
        renderer.close()
    for r in results:
        for lk in r["looks"]:
            lk.pop("image", None)
            lk.pop("box", None)
    return results


def summary(results: list[dict]) -> str:
    lines = []
    for v in dict.fromkeys(r["view"] for r in results):
        rs = [r for r in results if r["view"] == v]
        for k, label in ((0, "first look"), (1, "second look")):
            errs = [r["looks"][k]["error_mm"] for r in rs if len(r["looks"]) > k and "error_mm" in r["looks"][k]]
            if not errs and k == 1:
                continue
            found = sum(1 for r in rs if len(r["looks"]) > k and r["looks"][k]["found"])
            med = f"median {np.median(errs):.0f} mm, worst {max(errs):.0f} mm" if errs else "no positions"
            lines.append(f"{v:6s} {label:11s}: found {found}/{len(rs)}, {med}")
    return "\n".join(lines)


def print_results(results: list[dict], as_json: bool = False) -> None:
    if as_json:
        print(json.dumps(results, indent=2))
    print(summary(results))
