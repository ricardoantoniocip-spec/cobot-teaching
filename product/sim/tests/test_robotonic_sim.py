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


def test_cad_export_if_present():
    from robotonic_sim import cad

    path = cad.default_export()
    if path is None:
        pytest.skip("CAD export not on this machine")
    import importlib

    importlib.reload(model)
    cad.load(path)
    try:
        assert model.MODEL_NAME == "robotonic_arm_cad"
        assert check(n=50) < 1e-4
        r = speedtest.run(payload_kg=1.0)
        for name, peak in r["peak_torque_nm"].items():
            assert peak < r["rated_torque_nm"][name], name
    finally:
        importlib.reload(model)


def test_care_jobs_reach_verdicts():
    from robotonic_sim import jobs

    ik = speedtest._ik()
    by = {j.key: j for j in jobs.JOBS}
    _, cup = jobs.plan_job(ik, by["cup"])
    _, floor = jobs.plan_job(ik, by["floor"])
    assert cup == []  # bringing a cup is reachable
    assert floor  # the floor is far out of reach from a table (and a wheelchair) mount
