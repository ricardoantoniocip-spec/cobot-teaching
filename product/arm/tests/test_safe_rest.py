"""Power cut -> slow move to rest on the backup bank, against the fake arm and box. Proves the logic, not the hardware."""

import math

import pytest

from robotonic_arm import events
from robotonic_arm.config import BACKUP, REST_HOLDING_POSE, joints
from robotonic_arm.safe_rest import (REACTIONS, Breadcrumbs, Event, bank_energy_j, cost, hand_pitch, plan_safe_rest,
                                     run_safe_rest, watch_mains)  # fmt: skip
from robotonic_arm.startup import startup

from test_arm import answers, make

NEAR_FACE = {"yaw": 20.0, "shoulder": 45.0, "elbow": -20.0, "wrist": -10.0, "roll": 0.0, "grip": 10.0}
WAY_IN = [  # ready -> above the tray -> in front of the face
    ({"yaw": 0.0, "shoulder": 10.0, "elbow": -60.0, "wrist": 40.0, "roll": 0.0}, False),
    ({"yaw": 15.0, "shoulder": 30.0, "elbow": -40.0, "wrist": 10.0, "roll": 0.0}, False),
    ({"yaw": 18.0, "shoulder": 40.0, "elbow": -28.0, "wrist": -5.0, "roll": 0.0}, True),
    ({"yaw": 20.0, "shoulder": 45.0, "elbow": -20.0, "wrist": -10.0, "roll": 0.0}, True),
]


@pytest.fixture(autouse=True)
def tmp_events(tmp_path, monkeypatch):
    monkeypatch.setattr(events, "PATH", tmp_path / "events.jsonl")


def crumbs():
    c = Breadcrumbs()
    for p, f in WAY_IN:
        c.add(p, f)
    return c


def specs():
    return {s.name: s for s in joints()}


def test_every_event_has_a_reaction_and_estop_never_moves_on_its_own():
    assert set(REACTIONS) == set(Event)
    assert "never moves" in REACTIONS[Event.ESTOP].then
    assert "no automatic move" in REACTIONS[Event.SERVO_FAULT].then


def test_bank_energy():
    # 0.5 x 30 F x (23.5^2 - 14^2) = 5344 J
    assert bank_energy_j(23.5) == pytest.approx(5343.75, abs=1)
    assert bank_energy_j(13.0) == 0.0


def test_plan_backs_out_of_the_face_first_then_folds_the_elbow_first():
    steps = plan_safe_rest(NEAR_FACE, specs(), crumbs())
    names = [s.name for s in steps]
    assert names[:2] == ["clear face 1", "clear face 2"]  # newest crumb is where it is now (skipped), then 2 back out
    assert all(s.priority == "face" for s in steps[:2])
    assert steps[1].targets["shoulder"] == 30.0  # the first crumb outside the face zone
    rest = [s for s in steps if s.name.startswith("rest")]
    assert rest[0].name == "rest: elbow"
    final = {}
    for s in steps:
        final.update(s.targets)
    for n, s in specs().items():
        assert final.get(n, NEAR_FACE[n]) == pytest.approx(s.rest_deg)


def test_plan_not_near_face_goes_straight_to_rest():
    c = Breadcrumbs()
    c.add(WAY_IN[1][0], False)
    names = [s.name for s in plan_safe_rest(NEAR_FACE, specs(), c)]
    assert not any(n.startswith("clear face") for n in names)


def test_plan_holding_keeps_the_hand_level_and_waits_in_the_holding_pose():
    start = dict(NEAR_FACE)
    steps = plan_safe_rest(start, specs(), crumbs(), holding=True)
    pose = dict(start)
    after_face = None
    for s in steps:
        pose.update(s.targets)
        if s.priority == "face":
            after_face = dict(pose)
        elif after_face is not None:
            assert hand_pitch(pose) == pytest.approx(hand_pitch(after_face), abs=0.01), s.name
    assert pose["elbow"] == REST_HOLDING_POSE["elbow"]
    assert "grip" not in {k for s in steps for k in s.targets}  # never lets go


def test_plan_holding_with_a_set_down_spot_puts_it_down_and_opens():
    spot = {"yaw": -30.0, "shoulder": 35.0, "elbow": -50.0, "wrist": 15.0, "roll": 0.0}
    names = [s.name for s in plan_safe_rest(NEAR_FACE, specs(), crumbs(), holding=True, set_down=spot)]
    assert names.index("set down") < names.index("open") < names.index("rest: elbow")


def test_worst_case_fits_the_bank_with_reserve():
    s = specs()
    worst = {"yaw": 170.0, "shoulder": 100.0, "elbow": 38.0, "wrist": -100.0, "roll": 170.0, "grip": 61.0}
    spot = {"yaw": -170.0, "shoulder": 60.0, "elbow": -20.0, "wrist": 0.0, "roll": 0.0}
    seconds, joules = cost(plan_safe_rest(worst, s, None, holding=True, set_down=spot), worst, s)
    assert joules + BACKUP["reserve_j"] < bank_energy_j(BACKUP["v_full"]), (seconds, joules)
    jetson = seconds * 15.0  # the Jetson on the same rail later
    assert joules + jetson + BACKUP["reserve_j"] < bank_energy_j(BACKUP["v_full"])


def test_typical_cut_near_the_face_is_under_half_a_minute():
    seconds, joules = cost(plan_safe_rest(NEAR_FACE, specs(), crumbs()), NEAR_FACE, specs())
    assert seconds < 30


def powered(tmp_path, start):
    arm, world = make(["yaw", "shoulder", "elbow", "wrist", "roll", "grip"], tmp_path, start=start)
    arm.box.arm()
    world.advance(0.05)
    for n in arm.specs:
        arm.configure_eeprom(n)
        arm.configure_ram(n)
        arm.resolve(n, start[n], "test")
    arm.torque_on(list(arm.specs))
    return arm, world


def test_power_cut_near_face_reaches_rest_on_the_bank(tmp_path):
    arm, world = powered(tmp_path, NEAR_FACE)
    arm.box.cut_mains()
    said = []
    rep = watch_mains(arm, crumbs(), say=said.append)
    assert rep is not None and rep.at_rest, rep.stopped
    assert rep.done[0] == "clear face 1"
    for s, fs in zip(joints(), world.servos):
        assert fs.joint_deg() == pytest.approx(s.rest_deg, abs=1.0), s.name
    assert rep.bank_v_end > BACKUP["v_min"]
    assert arm.box.relay() is False and arm.box.brake_closed  # power off at rest: brakes closed
    assert "power is off" in said[0]
    kinds = [e["kind"] for e in events.read_events()]
    assert "safe_rest_start" in kinds and "safe_rest_end" in kinds


def test_no_power_cut_no_move(tmp_path):
    arm, world = powered(tmp_path, NEAR_FACE)
    assert watch_mains(arm, crumbs(), say=lambda *_: None) is None


def test_small_bank_clears_the_face_then_stops(tmp_path):
    arm, world = powered(tmp_path, NEAR_FACE)
    arm.box.bank_v = 14.7  # nearly flat: ~470 J
    arm.box.cut_mains()
    rep = run_safe_rest(arm, crumbs(), say=lambda *_: None)
    assert rep.done[:2] == ["clear face 1", "clear face 2"]  # the face step uses the reserve
    assert not rep.at_rest and "backup low" in rep.stopped
    assert arm.box.relay() is False


def test_estop_during_the_move_wins(tmp_path):
    arm, world = powered(tmp_path, NEAR_FACE)
    arm.box.cut_mains()
    world.box.scheduled.append((world.clock.t + 1.0, "press-stop"))
    rep = run_safe_rest(arm, crumbs(), say=lambda *_: None)
    assert not rep.at_rest and "stop button" in rep.stopped


def test_mains_back_mid_move_finishes_and_says_so(tmp_path):
    arm, world = powered(tmp_path, NEAR_FACE)
    arm.box.cut_mains()
    world.box.scheduled.append((world.clock.t + 2.0, "restore-mains"))
    orig = world.box.advance

    def adv(t):
        for when, ev in list(world.box.scheduled):
            if ev == "restore-mains" and t >= when:
                world.box.scheduled.remove((when, ev))
                world.box.restore_mains()
        orig(t)

    world.box.advance = adv
    said = []
    rep = run_safe_rest(arm, crumbs(), say=said.append)
    assert rep.at_rest
    assert any("power is back" in s for s in said)
    assert arm.box.relay() is True  # mains back: stays powered at rest, waits for the person


def test_without_brakes_an_unpowered_arm_sags(tmp_path):
    """Why the passive hold matters: the fake shoulder sinks when power goes and nothing holds it."""
    load = {"shoulder": lambda deg: 20.0 * math.sin(math.radians(deg))}
    arm, world = make(["shoulder"], tmp_path, start={"shoulder": 45.0}, loads=load)
    world.servos[0].sag_deg_s = 5.0
    world.advance(2.0)  # box not armed: no power
    assert world.servos[0].joint_deg() < 40.0
