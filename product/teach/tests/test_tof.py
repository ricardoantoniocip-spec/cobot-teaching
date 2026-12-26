"""Wrist distance sensor (retarget.tof): serial lines, geometry, height from above, safety. No hardware needed."""

import numpy as np

from retarget import find as f
from retarget import tof
from retarget.kinematics import make_transform
from retarget.video import CameraModel

CAM = CameraModel(np.array([[600.0, 0, 320], [0, 600.0, 240], [0, 0, 1]]), np.zeros(5))


def down_camera(height_m=0.30, x=0.22):
    """Camera straight above (x, 0) looking down; picture x = base -y, picture y = base -x."""
    r = np.column_stack([[0, -1.0, 0], [-1.0, 0, 0], [0, 0, -1.0]])
    return make_transform(r, np.array([x, 0.0, height_m]))


def frame_for_scene(mount, base_to_cam, table_z, block_centre, block_half, block_h):
    """What the sensor would read: a flat table with one square block on it (perpendicular depth)."""
    mm = np.full((tof.N, tof.N), np.nan)
    for r in range(tof.N):
        for c in range(tof.N):
            ray = tof.zone_ray(r, c)  # sensor frame = camera axes, origin at mount.xyz_m
            o = base_to_cam @ np.append(mount.xyz_m, 1.0)
            d = base_to_cam[:3, :3] @ ray
            for z in (table_z + block_h, table_z):
                t = (z - o[2]) / d[2]
                p = o[:3] + t * d
                on_block = np.all(np.abs(p[:2] - block_centre[:2]) <= block_half)
                if z == table_z or on_block:
                    mm[r, c] = t * 1000  # ray z = 1 in the sensor frame -> t = perpendicular depth
                    break
    return tof.Frame(0, mm)


def project(base_to_cam, p):
    pc = (np.linalg.inv(base_to_cam) @ np.append(p, 1.0))[:3]
    return (CAM.matrix @ (pc / pc[2]))[:2]


def block_box(base_to_cam, centre, half, h):
    pts = [centre + np.array([dx, dy, dz]) for dx in (-half, half) for dy in (-half, half) for dz in (0, h)]
    uv = np.array([project(base_to_cam, p) for p in pts])
    return (*uv.min(axis=0), *uv.max(axis=0))


def test_parse_alive():
    assert tof.parse_line("ALIVE 1234") == ("alive", 1234)
    assert tof.parse_line("ALIVE x") is None


def test_parse_lines():
    vals = ["-1"] + ["200"] * 63
    kind, fr = tof.parse_line("TOF 1234 " + " ".join(vals))
    assert kind == "tof" and fr.t_ms == 1234 and np.isnan(fr.mm[0, 0]) and fr.mm[7, 7] == 200
    assert fr.nearest_mm() == 200 and fr.centre_mm() == 200
    assert tof.parse_line("STOP\r\n") == ("stop", None)
    assert tof.parse_line("NEAR 42") == ("near", 42.0)
    assert tof.parse_line("hello") is None
    assert tof.parse_line("TOF 1 2 3") is None  # wrong length


def test_mount_orient():
    a = np.arange(64, dtype=float).reshape(8, 8)
    m = tof.Mount(flip_rows=True, flip_cols=True)
    assert m.orient(a)[0, 0] == 63
    assert tof.Mount(transpose=True).orient(a)[0, 1] == 8


def test_height_of_block_from_above():
    cam_pose = down_camera()
    mount = tof.Mount()
    centre = np.array([0.22, 0.0, 0.0])
    fr = frame_for_scene(mount, cam_pose, 0.0, centre, 0.03, 0.09)
    box = block_box(cam_pose, centre, 0.03, 0.09)
    bd = tof.depth_in_box(fr, mount, CAM, box)
    assert bd is not None and bd.zones >= 4
    h = tof.height_from_depth(bd.depth_m, box, CAM, cam_pose)
    assert abs(h - 0.09) < 0.005


def test_refine_fixes_position_off_centre():
    """Block off to the side: without height the point is pushed away from the camera; with the sensor it is right."""
    cam_pose = down_camera()
    mount = tof.Mount()
    centre = np.array([0.25, 0.02, 0.0])
    fr = frame_for_scene(mount, cam_pose, 0.0, centre, 0.03, 0.10)
    box = block_box(cam_pose, centre, 0.03, 0.10)
    c0, size, method, notes = f.locate(box, CAM, cam_pose)
    found = f.Found("block", 0.9, box, [float(v) * 1000 for v in c0], size, method, notes=list(notes))
    err_before = np.linalg.norm(np.array(found.xyz_mm[:2]) - centre[:2] * 1000)
    assert f.refine_with_tof(found, fr, mount, CAM, cam_pose)
    err_after = np.linalg.norm(np.array(found.xyz_mm[:2]) - centre[:2] * 1000)
    assert err_before > 10 and err_after < 3
    assert abs(found.size_mm[2] - 100) < 6
    assert not any(n.startswith("height not known") for n in found.notes)


def test_guard():
    mm = np.full((8, 8), 300.0)
    assert tof.guard(tof.Frame(0, mm)) == "ok"
    mm[3, 3] = 100
    assert tof.guard(tof.Frame(0, mm)) == "slow"
    mm[3, 3] = 40
    assert tof.guard(tof.Frame(0, mm)) == "stop"
    mm[3, 3] = 140  # approaching an object expected at 150 mm: fine
    assert tof.guard(tof.Frame(0, mm), expect_mm=150) == "ok"
    mm[0, 0] = 60  # something much nearer than the object: a hand or a face
    assert tof.guard(tof.Frame(0, mm), expect_mm=150) == "stop"
    blind = np.full((8, 8), np.nan)  # nothing valid: maybe something right against the sensor
    assert tof.guard(tof.Frame(0, blind)) == "slow"


def test_reader_state_fails_safe():
    """A motion loop must get "stop" when the ESP32 goes quiet, not the last good frame."""
    import time

    rd = tof.ToFReader.__new__(tof.ToFReader)  # no serial port: set the fields the thread would set
    rd.latest, rd.latest_at, rd.stopped = None, None, False
    assert rd.state() == "stop"  # nothing received yet
    rd.latest, rd.latest_at = tof.Frame(0, np.full((8, 8), 300.0)), time.monotonic()
    assert rd.state() == "ok"
    rd.latest_at -= 1.0  # last frame 1 s old: ESP32 stuck or unplugged
    assert rd.state() == "stop"
    assert rd.wait_frame(0.05, max_age_s=0.5) is None
    rd.latest_at = time.monotonic()
    rd.stopped = True  # STOP button or NEAR line
    assert rd.state() == "stop"


def test_final_gap():
    mm = np.full((8, 8), 80.0)
    assert tof.final_gap_mm(tof.Frame(0, mm), tof.Mount(), 35) == 45
