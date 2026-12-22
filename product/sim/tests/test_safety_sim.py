"""The real arm's safety path (retarget.safety.GuardedRobot + robot.move_to) on the twin."""

import pytest

pytest.importorskip("mujoco")

from so101_sim import safety_sim as s  # noqa: E402


@pytest.fixture(scope="module")
def limits():
    lim, need = s.torque_limits(0.25)
    return lim


def test_sensor_lost_stops_and_holds():
    r = s.scenario_stale()
    assert r["halted"] and "no new frame" in r["reason"]
    assert r["detect_ms"] <= 600  # 0.5 s without a frame, plus one tick
    assert r["coast_mm"] < 10 and r["drift_last_s_mm"] < 2


def test_hand_near_slows_then_finishes_the_move():
    r = s.scenario_slow()
    assert r["slow_ticks"] > 10 and not r["halted"]
    assert r["max_goal_deg_s_slow"] <= r["cap_slow"] + 0.01
    assert r["max_joint_deg_s_all"] < r["cap_free"]  # no jump to catch up afterwards
    assert r["reached_target_mm"] < 5  # move_to waits until the held-back goal arrives


def test_stop_is_latched_until_reset():
    r = s.scenario_latch()
    assert r["halted_after_hand_left"] and r["reset_ok"] and not r["halted_after_reset"]


def test_stop_word_button():
    r = s.scenario_button()
    assert r["halted"] and r["coast_mm"] < 10


def test_limits_still_reach_and_no_false_contact_stop(limits):
    r = s.scenario_free_move(limits, load_stop_pct=60.0)
    assert not r["halted"], r["reason"]
    assert max(r["end_error_mm"]) < 3


def test_limits_and_contact_stop_cut_the_push(limits):
    full = s.scenario_push()
    lim = s.scenario_push(limits)
    stop = s.scenario_push(limits, load_stop_pct=60.0)
    assert lim["table_force_N_max"] <= full["table_force_N_max"]
    assert stop["halted"] and "contact" in stop["reason"]
    assert stop["table_force_N_max"] < 0.6 * full["table_force_N_max"]
