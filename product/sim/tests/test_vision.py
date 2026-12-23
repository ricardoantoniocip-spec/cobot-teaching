"""The v4 wrist camera finder without a model: kinematics, camera-above poses and box -> table position."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

cv2 = pytest.importorskip("cv2")

from so101_sim import vision as V  # noqa: E402
from retarget.objects import Detection  # noqa: E402
from retarget.video import CameraModel  # noqa: E402

W, H = 640, 360
F = (H / 2) / np.tan(np.radians(V.OV9732_FOVY_DEG) / 2)
CAM_K = np.array([[F, 0, W / 2], [0, F, H / 2], [0, 0, 1.0]])
CAM = CameraModel(CAM_K, np.zeros(5))
BGR = {"red": (30, 30, 210), "blue": (210, 70, 30), "yellow": (30, 200, 230)}


def test_v4_camera_matches_cad():
    chain = V.v4_camera_chain()
    home = chain.fk(np.zeros(5))
    assert np.allclose(home[:3, 3], [0.31125, -0.006, 0.5141], atol=1e-3)  # lens centre from the CAD
    assert np.allclose(home[:3, 2], [0.866, 0, -0.5], atol=1e-3)  # 30 deg below the forearm
    look = chain.fk(np.radians(V.V4_LOOK_DEG))
    assert np.allclose(look[:3, 2], [0, 0, -1], atol=1e-3)  # the look pose points straight down


@pytest.mark.parametrize("xy", [(0.30, 0.0), (0.27, 0.15), (0.22, 0.27), (0.40, 0.20), (0.21, -0.12)])
def test_camera_above_reaches(xy):
    chain = V.v4_camera_chain()
    q = V.camera_above(chain, xy)
    assert q is not None
    t = chain.fk(q)
    assert np.hypot(t[0, 3] - xy[0], t[1, 3] - xy[1]) < 0.006
    assert V.tilt_deg(t) < 5


def _scene(things, pose):
    """Paint each thing's top disc where the camera sees it, and return the image and the true boxes."""
    img = np.full((H, W, 3), 120, np.uint8)
    inv = np.linalg.inv(pose)
    boxes = []
    for colour, kind, xy, r, h in things:
        ring = [np.array([xy[0] + r * np.cos(a), xy[1] + r * np.sin(a), h, 1.0]) for a in np.linspace(0, 2 * np.pi, 24)]
        px = np.array([(CAM_K @ (p := (inv @ q)[:3]) / p[2])[:2] for q in ring])
        x0, y0 = px.min(0)
        x1, y1 = px.max(0)
        cv2.fillPoly(img, [px.astype(np.int32)], BGR[colour])
        boxes.append((kind, (float(x0), float(y0), float(x1), float(y1))))
    return img, boxes


class FakeDetector:
    def __init__(self, boxes):
        self.boxes = boxes

    def find(self, img, names, min_score=0.2):
        return [Detection(k, 0.9, b) for k, b in self.boxes if k in names]


def test_finder_gives_table_positions():
    chain = V.v4_camera_chain()
    things = [("red", "cup", (0.27, 0.15), 0.018, 0.085), ("blue", "cup", (0.31, -0.03), 0.018, 0.085),
              ("yellow", "bottle", (0.30, 0.10), 0.012, 0.11)]  # fmt: skip
    pose = chain.fk(np.radians(V.V4_LOOK_DEG))
    img, boxes = _scene(things, pose)
    finder = V.DetectorFinder(lambda: img, lambda: pose, CAM, FakeDetector(boxes), kinds=("cup", "bottle"))
    seen = finder()
    assert len(seen) == 3
    for colour, kind, xy, _, _ in things:
        s = next(s for s in seen if s.colour == colour)
        assert s.kind == kind
        assert np.hypot(*(s.xy - xy)) < 0.004, (colour, s.xy, xy)


def test_look_closer_settles():
    chain = V.v4_camera_chain()
    thing = ("red", "cup", (0.22, 0.20), 0.018, 0.085)
    state = {"q": np.radians(V.V4_LOOK_DEG)}

    def grab():
        img, boxes = _scene([thing], chain.fk(state["q"]))
        finder.detector.boxes = boxes
        return img

    finder = V.DetectorFinder(grab, lambda: chain.fk(state["q"]), CAM, FakeDetector([]), kinds=("cup",))
    first = finder()[0]
    best, looks, _ = V.look_closer(finder, lambda q: state.update(q=q), chain, first, state["q"])
    assert best is not None and 1 <= len(looks) <= 3
    assert np.hypot(*(best.xy - thing[2])) < 0.003


@pytest.mark.parametrize("colour", ["red", "blue", "yellow"])
def test_colour_of(colour):
    img = np.full((100, 100, 3), 120, np.uint8)
    img[30:70, 30:70] = BGR[colour]
    assert V.colour_of(img, (30, 30, 70, 70)) == colour
