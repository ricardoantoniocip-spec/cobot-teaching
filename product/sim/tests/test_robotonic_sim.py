"""Redesigned arm stand-in: MuJoCo, URDF and fast IK agree; the speed test runs and stays inside the drive torques."""

import xml.etree.ElementTree as ET

import pytest

pytest.importorskip("mujoco")

from robotonic_sim import model, speedtest  # noqa: E402
from robotonic_sim.check import check  # noqa: E402


def test_urdf_and_mjcf_parse():
    urdf = ET.fromstring(model.to_urdf(payload_kg=1.0))
    assert len(urdf.findall("joint")) == 7  # 5 joints + payload + tool
    import mujoco

    m = mujoco.MjModel.from_xml_string(model.to_mjcf(payload_kg=1.0))
    assert m.nu == 5 and m.njnt == 5


def test_mujoco_matches_fast_ik():
    assert check(n=100) < 1e-4  # metres


def test_speed_run_inside_torque_limits():
    r = speedtest.run(payload_kg=1.0)
    assert r["total_s"] > 0
    for name, peak in r["peak_torque_nm"].items():
        assert peak < r["rated_torque_nm"][name], name
    assert r["moves"][0]["limited_by"] == "shoulder_lift speed"  # the 15 deg/s shoulder sets the pace today
