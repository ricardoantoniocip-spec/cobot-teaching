"""Look before pick (retarget.find): geometry, wrist calibration, colour check, task file. No model needed."""

import json

import numpy as np
import pytest

from retarget import find as f
from retarget.kinematics import SO101IK, SerialChain, make_transform, rpy_to_matrix
from retarget.objects import Detection
from retarget.video import CameraModel

CAM = CameraModel(np.array([[600.0, 0, 320], [0, 600.0, 240], [0, 0, 1]]), np.zeros(5))


def project(base_to_cam, p):
    pc = (np.linalg.inv(base_to_cam) @ np.append(p, 1.0))[:3]
    uv = CAM.matrix @ (pc / pc[2])
    return uv[:2]


def look_at(eye, target):
    """OpenCV camera pose at `eye` looking at `target` (image x roughly along base -y)."""
    z = np.asarray(target, float) - eye
    z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1.0]) if abs(z[2]) < 0.99 else np.array([0, -1.0, 0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return make_transform(np.column_stack([x, y, z]), np.asarray(eye, float))


def box_around(base_to_cam, centre, half, height):
    """Picture box of an upright square block (centre on the table, half width, height)."""
    pts = [centre + np.array([dx, dy, dz]) for dx in (-half, half) for dy in (-half, half) for dz in (0, height)]
    uv = np.array([project(base_to_cam, p) for p in pts])
    return (*uv.min(axis=0), *uv.max(axis=0))


def test_from_above_with_known_height_is_exact():
    cam = look_at(np.array([0.22, 0.0, 0.5]), np.array([0.22, 0.0, 0.0]))
    centre = np.array([0.25, 0.06, 0.0])
    # only the top face is seen from above: box of the top face
    pts = [centre + np.array([dx, dy, 0.04]) for dx in (-0.015, 0.015) for dy in (-0.015, 0.015)]
    uv = np.array([project(cam, p) for p in pts])
    box = (*uv.min(axis=0), *uv.max(axis=0))
    c, size, method, notes = f.locate(box, CAM, cam, height_m=0.04)
    assert method == "from above" and not notes
    assert np.linalg.norm(c[:2] - centre[:2]) < 1e-3
    assert abs(size[0] - 30) <= 1 and abs(size[1] - 30) <= 1


def test_from_above_without_height_errs_away_from_camera_and_says_so():
    cam = look_at(np.array([0.15, 0.0, 0.4]), np.array([0.15, 0.0, 0.0]))
    centre = np.array([0.25, 0.0, 0.0])
    pts = [centre + np.array([dx, dy, 0.04]) for dx in (-0.015, 0.015) for dy in (-0.015, 0.015)]
    uv = np.array([project(cam, p) for p in pts])
    c, _, _, notes = f.locate((*uv.min(axis=0), *uv.max(axis=0)), CAM, cam)
    assert c[0] > centre[0]  # too far from the camera
    assert notes and "height not known" in notes[0]


def test_from_the_side_uses_table_method():
    cam = look_at(np.array([0.7, 0.0, 0.35]), np.array([0.25, 0.0, 0.0]))
    assert f.tilt_deg(cam) > f.LOOKS_DOWN_DEG
    centre = np.array([0.24, -0.05, 0.0])
    box = box_around(cam, centre, 0.01, 0.04)
    c, size, method, _ = f.locate(box, CAM, cam)
    assert method == "from the side"
    assert np.linalg.norm(c[:2] - centre[:2]) < 0.006
    assert abs(size[2] - 40) < 8


def test_table_height_offset():
    cam = look_at(np.array([0.22, 0.0, 0.55]), np.array([0.22, 0.0, 0.05]))
    centre = np.array([0.2, -0.04, 0.05])  # table 50 mm above the robot base
    pts = [centre + np.array([dx, dy, 0.03]) for dx in (-0.01, 0.01) for dy in (-0.01, 0.01)]
    uv = np.array([project(cam, p) for p in pts])
    c, *_ = f.locate((*uv.min(axis=0), *uv.max(axis=0)), CAM, cam, table_z_m=0.05, height_m=0.03)
    assert np.linalg.norm(c - centre) < 1e-3


def test_hand_eye_round_trip():
    rng = np.random.default_rng(1)
    chain = SerialChain.from_urdf()
    truth = f.example_wrist_mount()
    base_to_table = make_transform(rpy_to_matrix(0, 0, 0.3), np.array([0.25, 0.02, 0.0]))
    views = []
    for _ in range(6):
        q = rng.uniform([-0.5, -0.8, -0.5, 0.6, -1.0], [0.5, -0.2, 0.3, 1.6, 1.0])
        bg = chain.fk(q)
        cam_to_table = np.linalg.inv(bg @ truth) @ base_to_table
        cam_to_table[:3, 3] += rng.normal(0, 0.001, 3)  # 1 mm marker noise
        views.append((bg, cam_to_table))
    g2c, spread = f.hand_eye(views, base_to_table)
    assert np.linalg.norm(g2c[:3, 3] - truth[:3, 3]) < 0.003
    assert np.allclose(g2c[:3, :3], truth[:3, :3], atol=0.01)
    assert spread < 10


def test_wrist_file_round_trip(tmp_path):
    g = f.example_wrist_mount()
    f.save_wrist(tmp_path / "w.json", g, 3.2, "camera.json")
    g2, cam = f.load_wrist(tmp_path / "w.json")
    assert np.allclose(g, g2, atol=1e-5) and cam == "camera.json"


def test_look_above_pose_puts_camera_over_target():
    chain = SerialChain.from_urdf()
    ik = SO101IK(chain)
    mount = f.example_wrist_mount()
    for target in ([0.24, 0.10, 0.0], [0.20, -0.08, 0.0], [0.27, 0.0, 0.0]):
        res = f.look_above_pose(ik, mount, np.array(target))
        assert res is not None, target
        bc = chain.fk(res.q) @ mount
        assert f.tilt_deg(bc) <= f.LOOKS_DOWN_DEG
        o, z = bc[:3, 3], bc[:3, 2]
        hit = o + z * (target[2] - o[2]) / z[2]
        assert np.linalg.norm(hit[:2] - np.array(target[:2])) < 0.005


def test_colour_check():
    img = np.full((200, 300, 3), 128, np.uint8)
    img[50:150, 50:120] = (0, 0, 220)  # red patch (BGR)
    img[50:150, 180:250] = (220, 80, 0)  # blue patch
    assert f.colour_words("Red cup") == ["red"]
    assert f.colour_fraction(img, (50, 50, 120, 150), "red") > 0.9
    assert f.check_box(img, (50, 50, 120, 150), "red cup")[0]
    keep, why = f.check_box(img, (180, 50, 250, 150), "red cup")
    assert not keep and "not red" in why
    assert f.check_box(img, (180, 50, 250, 150), "blue block")[0]
    keep, why = f.check_box(img, (0, 0, 300, 200), "cup")
    assert not keep and "too big" in why


class FakeDetector:
    """Answers like an open-vocabulary detector: always its best guess for the asked names."""

    def __init__(self, boxes):
        self.boxes = boxes  # {label: [(score, box), ...]}

    def find(self, image, names, min_score=0.0):
        out = []
        for n in names:
            for s, b in self.boxes.get(n.lower(), self.boxes.get("*", [])):
                if s >= min_score:
                    out.append(Detection(n.lower(), s, b))
        return out


def test_find_object_drops_wrong_colour_and_flags_rival():
    img = np.full((240, 320, 3), 128, np.uint8)
    img[100:160, 50:90] = (220, 80, 0)  # a blue thing
    img[100:160, 200:240] = (0, 0, 220)  # a red thing
    det = FakeDetector({"red cup": [(0.8, (50, 100, 90, 160)), (0.6, (200, 100, 240, 160))], "box": [(0.7, (200, 100, 240, 160))]})
    found, notes = f.find_object(img, "red cup", det)
    assert found is not None and found.box_px == (200, 100, 240, 160)
    assert any("not red" in n for n in notes)
    assert found.confirm and any("looks more like a box" in n for n in found.notes)


def test_find_object_none():
    img = np.full((240, 320, 3), 128, np.uint8)
    found, notes = f.find_object(img, "cup", FakeDetector({}))
    assert found is None and "no cup found" in notes[-1]


def test_find_object_with_pose_and_task_file(tmp_path):
    from taskprog.check import check, passed
    from taskprog.task import load_cell, load_task

    cam = look_at(np.array([0.22, 0.0, 0.5]), np.array([0.22, 0.0, 0.0]))
    centre = np.array([0.22, 0.09, 0.0])
    pts = [centre + np.array([dx, dy, 0.04]) for dx in (-0.01, 0.01) for dy in (-0.01, 0.01)]
    uv = np.array([project(cam, p) for p in pts])
    box = (*uv.min(axis=0), *uv.max(axis=0))
    img = np.full((480, 640, 3), 128, np.uint8)
    found, _ = f.find_object(img, "block", FakeDetector({"block": [(0.9, box)]}), CAM, cam, height_m=0.04)
    assert found.method == "from above" and not found.confirm
    assert np.linalg.norm(np.array(found.xyz_mm[:2]) - centre[:2] * 1000) < 1.5
    f.write_task(found, [220, -90], tmp_path / "t.json")
    cell = load_cell(f.Path(__file__).resolve().parents[1] / "taskprog" / "cells" / "so101_twin.json")
    task = load_task(tmp_path / "t.json", cell)
    assert passed(check(task, cell)), json.loads((tmp_path / "t.json").read_text())
