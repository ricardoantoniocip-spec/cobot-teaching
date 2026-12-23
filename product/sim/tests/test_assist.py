import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

mujoco = pytest.importorskip("mujoco")

from so101_sim import assist as A  # noqa: E402
from so101_sim import assist_scene as S  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def model_files():
    try:
        S.ensure_model()
    except OSError as e:  # no internet
        pytest.skip(f"SO-101 model not downloaded: {e}")


@pytest.mark.parametrize(
    "text,kind,what",
    [
        ("Get my red cup", "fetch", "red cup"),
        ("could you bring me the blue cup please", "fetch", "blue cup"),
        ("get my cup", "fetch", "cup"),
        ("the red one", "choose", "red"),
        ("STOP!", "stop", ""),
        ("no wait, stop, get the red cup", "stop", ""),  # the stop word wins
        ("pare", "stop", ""),
        ("continue", "resume", ""),
        ("thanks, put it back", "back", ""),
        ("what time is it", "unknown", ""),
    ],
)
def test_parse(text, kind, what):
    c = A.parse(text)
    assert (c.kind, c.what) == (kind, what)


def test_level_ik_keeps_the_cup_upright():
    ik = A.SO101IK(A.SerialChain.from_urdf())
    for p in (A.HOME, A.serve_point(), A.tool_for_cup(np.array([0.27, 0.15]), A.GRIP_HEIGHT_M)):
        _, err, pitch_err = A.solve_level(ik, p)
        assert err < 1e-3 and pitch_err < np.radians(0.5)


def test_tool_for_cup_round_trip():
    c = np.array([0.27, 0.15])
    assert np.linalg.norm(A.cup_from_tool(A.tool_for_cup(c, 0.06)) - c) < 1e-6


def test_safety_protective_stop_cannot_be_resumed_by_voice():
    s = A.Safety()
    s.update(0.0, np.zeros(3), 0.05, mouth_dist=A.KEEP_OUT_M - 0.01, head_dist=0.1)
    assert s.s.stopped and s.s.reason.startswith("protective")
    assert not s.resume(0.1)


def test_safety_slows_down_before_the_slow_zone():
    s = A.Safety()
    s.update(0.0, np.zeros(3), 0.0, mouth_dist=A.SLOW_ZONE_M + 0.01, head_dist=0.1)
    assert A.V_SLOW < s.s.speed_limit < A.V_FREE
    s.update(0.0, np.zeros(3), 0.0, mouth_dist=A.SLOW_ZONE_M - 0.01, head_dist=0.1)
    assert s.s.speed_limit == A.V_SLOW and s.s.zone == "slow"


def test_whole_demo_in_twin():
    """get my cup -> which one? -> the red one -> stop -> continue -> serve -> thanks -> put back."""
    r = A.run_demo(None, quiet=True)
    assert not r["protective_stops"], r["log"]
    assert r["red_cup_upright"] and r["red_cup_back_mm"] < 15
    assert r["nearest_to_mouth_cm"] >= A.KEEP_OUT_M * 100
    assert r["fastest_in_slow_zone_cm_s"] <= A.V_SLOW * 100 + 0.5
    assert any("Here is your drink" in ln for ln in r["log"])
    stop = next(ln for ln in r["log"] if "standing still" in ln)
    assert int(stop.split("still ")[1].split(" ms")[0]) < 300  # stop target: under 0.3 s (twin only)


def test_table_camera_finds_the_cups():
    arm = A.TwinArm()
    arm.place(A.solve_level(A.SO101IK(A.SerialChain.from_urdf()), A.HOME)[0], 1.0)
    try:
        view = A.TwinView(arm)
    except Exception as e:  # no OpenGL on this machine
        pytest.skip(f"cannot render: {e}")
    seen = {s.name: s.xy for s in view.look()}
    for t in S.THINGS:
        assert t.name in seen, seen
        assert np.linalg.norm(seen[t.name] - np.array(t.xy)) < 0.005  # within 5 mm


def test_robot_never_says_a_stop_word():
    """Its own voice in the microphone must never stop or start the arm."""
    from so101_sim.voice import has_stop_word

    r = A.run_demo(None, quiet=True)
    robot = [ln["text"] for ln in r["speech"] if ln["who"] == "robot"]
    assert len(robot) >= 8
    assert not [t for t in robot if has_stop_word(t, A.STOP_WORDS)], robot


def test_stop_cuts_the_robot_off_mid_sentence():
    from so101_sim.voice import Timeline

    clock = [0.0]
    tl = Timeline(lambda: clock[0])
    tl.say("Okay, getting your red cup from the table now.")
    clock[0] = 0.5
    tl.interrupt()
    assert tl.lines[0]["cut"] == 0.5 and not tl.speaking()


class _GuardedTwin(A.TwinArm):
    """The twin with the real arm's safety-layer hooks (PR #38's GuardedRobot), to test the wiring."""

    def __init__(self):
        super().__init__()
        self.tripped, self.clear_ok, self.calls = None, False, []

    def on_stop(self, reason):
        self.calls.append("stop")

    def on_resume(self):
        self.calls.append("resume")
        if self.clear_ok:
            self.tripped = None
        return self.clear_ok

    def guard_stop(self):
        return self.tripped

    def approach(self):
        from contextlib import nullcontext

        self.calls.append("approach")
        return nullcontext()


def test_real_arm_safety_layer_wiring():
    arm = _GuardedTwin()
    arm.place(A.solve_level(A.SO101IK(A.SerialChain.from_urdf()), A.HOME)[0], 1.0)
    a = A.Assistant(arm, A._blind_finder(arm), say=lambda s: None)
    a.hear("get my red cup")
    while a.state != "carrying":
        a.tick()
    assert "approach" in arm.calls
    arm.tripped = "wrist sensor: 3 cm"  # the arm's own layer stops it
    a.tick()
    assert a.safety.s.stopped
    a.hear("continue")  # still too close: stays stopped
    assert a.safety.s.stopped and arm.calls[-1] == "resume"
    arm.clear_ok = True
    a.hear("continue")
    assert not a.safety.s.stopped
    a.hear("stop")
    assert arm.calls[-1] == "stop"


def test_fetch_is_quick_and_the_slow_zone_is_not():
    """'get my red cup' -> drink at the mouth in under 13 s (was 16.8 s before 2026-12-23), safety unchanged."""
    cues = [A.Cue("idle", 0.5, "Get my red cup"), A.Cue("serving", 0.5, "Thanks, put it back")]
    r = A.run_demo(cues=cues, quiet=True)
    t = {k: next(float(ln.split(" s ")[0]) for ln in r["log"] if k in ln) for k in ('heard "Get', "Here is your drink")}
    assert t["Here is your drink"] - t['heard "Get'] < 13.0
    assert not r["protective_stops"], r["log"]
    assert r["fastest_in_slow_zone_cm_s"] <= A.V_SLOW * 100 + 0.5
    assert A.V_SLOW == 0.025 and A.SLOW_ZONE_M == 0.14  # the slow zone is a safety feature: not part of the speed-up
    assert r["red_cup_upright"] and r["most_cup_tilt_deg"] < 6
