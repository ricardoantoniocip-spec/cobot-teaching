"""retarget.safety without hardware or the twin: a stand-in robot that records what it is sent."""

import numpy as np
import pytest

from retarget import safety


class Bus:
    def __init__(self):
        self.regs = {}
        self.load = {m: 0 for m in safety.ARM_MOTORS}

    def write(self, name, motor, value, *, normalize=True, num_retry=0):
        self.regs[(name, motor)] = value

    def read(self, name, motor, *, normalize=True, num_retry=0):
        return self.regs[(name, motor)]

    def sync_read(self, name, motors=None, *, normalize=True, num_retry=0):
        return {m: self.load[m] for m in motors}


class Stub:
    def __init__(self):
        self.pos = {f"{j}.pos": 0.0 for j in safety.ARM_MOTORS} | {"gripper.pos": 30.0}
        self.sent = []
        self.bus = Bus()

    def get_observation(self):
        return dict(self.pos)

    def send_action(self, a):
        self.sent.append(dict(a))
        return a


class Src:
    def __init__(self, st="ok"):
        self.st = st

    def state(self):
        return self.st


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def goal(deg, grip=30.0):
    return {f"{j}.pos": deg for j in safety.ARM_MOTORS} | {"gripper.pos": grip}


def make(*sources, **cfg):
    r, clk = Stub(), Clock()
    g = safety.GuardedRobot(r, safety.Guard(sources), safety.SafetyConfig(**cfg), clock=clk, say=lambda s: None)
    return r, g, clk


def test_ok_passes_but_caps_speed():
    r, g, clk = make(Src("ok"))
    clk.t = 0.0
    g.send_action(goal(1.0))
    clk.t = 1 / 30
    g.send_action(goal(50.0))  # a jump: capped at 90 deg/s -> 3 deg per tick
    assert r.sent[-1]["shoulder_lift.pos"] == pytest.approx(4.0)


def test_slow_caps_joint_speed():
    s = Src("slow")
    r, g, clk = make(s, slow_deg_s=15.0)
    for k in range(31):
        clk.t = k / 30
        g.send_action(goal(30.0))
    assert r.sent[-1]["elbow_flex.pos"] == pytest.approx(15.5, abs=0.6)  # ~15 deg in 1 s


def test_stop_holds_measured_pose_keeps_gripper_goal_and_latches():
    s = Src("ok")
    r, g, clk = make(s)
    clk.t = 0.0
    g.send_action(goal(2.0, grip=5.0))  # squeezing a cup: goal 5 %, measured 30 %
    r.pos["elbow_flex.pos"] = 1.5
    s.st = "stop"
    clk.t = 0.1
    out = g.send_action(goal(10.0, grip=5.0))
    assert g.halted and out["elbow_flex.pos"] == 1.5 and out["gripper.pos"] == 5.0
    s.st = "ok"  # the hand went away
    clk.t = 0.2
    assert g.send_action(goal(10.0))["elbow_flex.pos"] == 1.5  # still holding: latched
    assert g.reset() and not g.halted


def test_reset_refused_while_a_source_says_stop():
    r, g, clk = make(Src("stop"))
    g.send_action(goal(1.0))
    assert g.halted and not g.reset()


def test_broken_or_unknown_source_is_a_stop():
    class Broken:
        def state(self):
            raise OSError("serial port gone")

    r, g, clk = make(Broken())
    g.send_action(goal(5.0))
    assert g.halted and "check failed" in g.guard.tripped
    r, g, clk = make(Src("maybe"))
    g.send_action(goal(5.0))
    assert g.halted


def test_contact_needs_high_load_and_no_motion_for_a_while():
    r, g, clk = make(load_stop_pct=60.0, contact_s=0.2)
    r.bus.load["elbow_flex"] = -800  # 80 %
    for k in range(5):  # moving: no stop
        clk.t = k / 30
        r.pos["elbow_flex.pos"] = k * 1.0
        g.send_action(goal(10.0))
    assert not g.halted
    for k in range(5, 20):  # stuck against something
        clk.t = k / 30
        g.send_action(goal(10.0))
    assert g.halted and "contact: elbow_flex" in g.guard.tripped


def test_torque_limits_written_in_tenths():
    r = Stub()
    got = safety.apply_torque_limits(r, {"shoulder_lift": 70, "wrist_roll": 1}, say=lambda s: None)
    assert r.bus.regs[("Torque_Limit", "shoulder_lift")] == 700
    assert got == {"shoulder_lift": 70.0, "wrist_roll": 5.0}  # never below 5 %


def test_stop_latch_and_tof_approach():
    latch = safety.StopLatch()
    assert latch.state() == "ok"
    latch.trip("stop word")
    assert latch.state() == "stop" and str(latch) == "stop word"

    from retarget import tof

    class Reader:
        stopped = False
        latest = tof.Frame(0, np.full((8, 8), 40.0))

        def age_s(self):
            return 0.01

        def state(self, max_age_s, **kw):
            return tof.ToFReader.state(self, max_age_s, **kw)

    src = safety.ToFSource(Reader(), safety.SafetyConfig())
    Reader.latest_at = 0.0
    assert src.state() == "stop"
    src.approach = True
    assert src.state() == "slow"  # going to the object on purpose
    Reader.stopped = True
    assert src.state() == "stop"  # the STOP button still stops


def test_config_roundtrip(tmp_path):
    c = safety.SafetyConfig(torque_limit_pct={"elbow_flex": 40}, tof_port="COM5")
    p = c.save(tmp_path / "s.json")
    assert safety.SafetyConfig.load(p) == c
    assert safety.SafetyConfig.load(tmp_path / "none.json") == safety.SafetyConfig()


def test_button_only_box_and_stop_button_reset():
    """ESP32 with only the stop button: its heartbeat is enough when button_only is set; the button stops the arm,
    reset is refused while the button is held and works once it is released; no heartbeat is a stop."""
    import time

    from retarget import tof

    rd = tof.ToFReader.__new__(tof.ToFReader)  # no serial port: set the fields the thread would set
    rd.latest, rd.latest_at, rd.stopped, rd.stop_at = None, None, False, None
    rd.alive_at = time.monotonic()
    assert safety.ToFSource(rd, safety.SafetyConfig()).state() == "stop"  # heartbeat alone is not enough by default
    cfg = safety.SafetyConfig(button_only=True)
    src = safety.ToFSource(rd, cfg)
    assert src.state() == "ok"
    g = safety.Guard([src])
    rd.stopped, rd.stop_at = True, time.monotonic()  # button pressed (and still held)
    assert g.check()[0] == "stop"
    assert not g.reset()  # still held: refused
    rd.stop_at -= 1.0  # released a second ago
    rd.alive_at = time.monotonic()
    assert g.reset() and g.check()[0] == "ok"
    rd.alive_at -= 1.0  # box unplugged
    assert g.check()[0] == "stop" and "heartbeat" in str(src)


def test_reset_does_not_clear_the_stop_word():
    latch = safety.StopLatch()
    g = safety.Guard([latch])
    latch.trip("stop word")
    assert g.check()[0] == "stop"
    assert not g.reset()  # only the owner of the latch ("continue") clears it


def test_after_a_stop_disconnect_holds_until_a_person_answers():
    s = Src("ok")
    r, g, clk = make(s)
    r.disconnected = False
    r.disconnect = lambda: setattr(r, "disconnected", True)
    g.send_action(goal(2.0, grip=5.0))
    s.st, clk.t = "stop", 0.1
    g.send_action(goal(10.0, grip=5.0))
    answers = iter(["o", ""])  # open the gripper, then go limp
    asked = []

    def ask(prompt):
        asked.append(prompt)
        assert not r.disconnected  # still holding while asking
        return next(answers)

    g.disconnect(ask=ask, sleep=lambda t: None)
    assert len(asked) == 2 and r.disconnected
    assert r.sent[-1]["gripper.pos"] == 100.0 and r.sent[-1]["elbow_flex.pos"] == 0.0  # only the gripper moved


def test_normal_end_disconnects_without_asking():
    r, g, clk = make(Src("ok"))
    r.disconnected = False
    r.disconnect = lambda: setattr(r, "disconnected", True)
    g.send_action(goal(2.0))
    g.disconnect(ask=lambda p: (_ for _ in ()).throw(AssertionError("asked")))
    assert r.disconnected
