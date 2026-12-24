"""Start-up and bench software against the fake servos and box (robotonic_arm.fake) and the MuJoCo model.

These prove the logic. They do not prove the hardware: real servo firmware, bus timing, the ESP32 sketch, the relays
and the gears are untested until the bench.
"""

import math
import random

import pytest

from robotonic_arm import events
from robotonic_arm import feetech as ft
from robotonic_arm.arm import Arm, ArmError
from robotonic_arm.bench import box_check, run
from robotonic_arm.config import Calibration, JointCal, joints
from robotonic_arm.fake import FakeBox, FakeWorld, fake_arm
from robotonic_arm.motion import MotionStopped, move
from robotonic_arm.startup import calibrate, first_move, startup


@pytest.fixture(autouse=True)
def tmp_events(tmp_path, monkeypatch):
    monkeypatch.setattr(events, "PATH", tmp_path / "events.jsonl")


def make(names, tmp_path, start=None, signs=None, loads=None, box=True, calibrated=True, seed=1):
    specs = joints(names) if isinstance(names[0], str) else names
    world, port, fbox = fake_arm(specs, start_deg=start, signs=signs, loads=loads, box=box, seed=seed)
    cal = Calibration()
    path = tmp_path / "cal.json"
    save = cal.save
    cal.save = lambda p=None: save(path)
    if calibrated:  # what `calibrate` would have stored: the true servo phase at the zero mark, AS5600 at zero
        for s, fs in zip(specs, world.servos):
            c = JointCal(sign=fs.true_sign, zero_ticks=int(round(fs.zero_pos)) % 4096, ratio_used=s.ratio)
            if s.encoder and fbox:
                off, sign = fbox.encoders[s.encoder][1:]
                c.encoder_zero_deg, c.encoder_sign = off % 360, sign
            cal.joints[s.name] = c
    bus = ft.ServoBus(port, "fake")
    return Arm({s.servo_id: bus for s in specs}, specs, cal, fbox, world.clock), world


def answers(arm=None, world=None, extra=None):
    def ask(q):
        for k, v in (extra or {}).items():
            if k in q:
                return v
        if "from start>" in q:  # calibration jog: walk the real joint to its zero mark
            fs = world.servos[0]
            j = fs.joint_deg()
            return "done" if abs(j) < 0.05 else f"{max(-20, min(20, -j)):.3f}"
        if "Did it move the way" in q:
            fs = world.servos[0]
            return "y" if fs.true_sign > 0 else "n"
        if "Where is the" in q:
            return ""  # at the rest mark
        if "Right way" in q:
            return "y"
        if "Torque off" in q:
            return ""
        return "yes"

    return ask


# ---------------------------------------------------------------- protocol


def test_sign_magnitude_and_packets():
    for v in (0, 1, -1, 2047, -2047, 32767, -32767):
        assert ft.decode(ft.encode(v, ft.GOAL_POSITION), ft.GOAL_POSITION) == v
    assert ft.encode(-5, ft.GOAL_POSITION) == [5, 0x80]
    assert ft.decode([0x10, 0x04], ft.PRESENT_LOAD) == -16  # bit 10 is the load's sign
    with pytest.raises(ValueError):
        ft.encode(40000, ft.GOAL_POSITION)
    p = ft.packet(1, ft.READ, [56, 2])
    assert p == bytes([0xFF, 0xFF, 1, 4, 2, 56, 2, (~(1 + 4 + 2 + 56 + 2)) & 0xFF])


def test_ping_read_write_and_duplicate_ids(tmp_path):
    arm, world = make(["shoulder", "elbow"], tmp_path, box=False)
    bus = arm.buses[2]
    assert bus.ping(2) == 2825 and bus.ping(9) is None
    bus.write(2, ft.TORQUE_LIMIT, 320)
    assert bus.read(2, ft.TORQUE_LIMIT) == 320
    world.servos[1].servo_id = 2  # a new servo still on the same id
    with pytest.raises(ft.BusError):
        bus.read(2, ft.PRESENT_POS)


# ---------------------------------------------------------------- finding the angle at power up


@pytest.mark.parametrize("name", ["yaw", "shoulder", "elbow", "wrist", "roll", "grip"])
def test_resolve_finds_the_right_servo_turn(tmp_path, name):
    rnd = random.Random(3)
    spec = joints([name])[0]
    for trial in range(25):
        truth = rnd.uniform(spec.lower_deg, spec.upper_deg)
        arm, world = make([name], tmp_path, start={name: truth}, signs={name: rnd.choice([1.0, -1.0])}, box=False, seed=trial)
        for fs in world.servos:  # power cycle: the turn count restarts
            fs.power_off()
            fs.power_on()
        arm.configure_eeprom(name)
        err = rnd.uniform(-0.45, 0.45) * spec.turn_window_deg  # a guess that is off by up to 45 % of half a turn
        r = arm.resolve(name, truth + err)
        assert abs(r.joint_deg - truth) < 1.5 / spec.ticks_per_deg, (trial, truth, r)  # within a servo tick or so
        assert r.sure


def test_resolve_with_as5600_needs_no_guess(tmp_path):
    arm, world = make(["shoulder"], tmp_path, start={"shoulder": 63.0})
    world.box.arm()
    arm.configure_eeprom("shoulder")
    r = arm.resolve("shoulder", guess_deg=-30.0)  # a wrong guess is ignored: the AS5600 wins
    assert r.source == "AS5600" and abs(r.joint_deg - 63.0) < 0.1


def test_uncalibrated_or_ratio_changed_refuses(tmp_path):
    arm, _ = make(["shoulder"], tmp_path, box=False, calibrated=False)
    with pytest.raises(ArmError, match="not calibrated"):
        arm.resolve("shoulder", 0.0)
    arm, _ = make(joints(["shoulder"], ratio=7), tmp_path, box=False)
    arm.cal.joints["shoulder"].ratio_used = 14.0
    with pytest.raises(ArmError, match="calibrate again"):
        arm.resolve("shoulder", 0.0)


# ---------------------------------------------------------------- the 7-step start-up


def test_startup_single_shoulder_uncalibrated_with_box(tmp_path):
    """First bench day: one shoulder joint, never calibrated, servo turning the 'wrong' way."""
    arm, world = make(["shoulder"], tmp_path, start={"shoulder": 0.0}, signs={"shoulder": -1.0}, calibrated=False)
    out = []
    rc = startup(arm, ["shoulder"], answers(arm, world), out.append, bench=True, log_folder=tmp_path)
    text = "\n".join(out)
    assert rc == 0, text
    assert "ALL 7 STEPS PASSED" in text and "watchdog: relay dropped" in text
    c = arm.cal.joints["shoulder"]
    assert c.sign == -1.0 and c.encoder_sign == 1.0
    assert abs(world.servos[0].joint_deg()) < 0.3  # back where it started
    kinds = [e["kind"] for e in events.read_events()]
    assert "selftest_pass" in kinds and "watchdog_test_pass" in kinds and "startup_pass" in kinds


def test_startup_whole_arm_from_rest(tmp_path):
    names = ["yaw", "shoulder", "elbow", "wrist", "roll", "grip"]
    arm, world = make(names, tmp_path)
    out = []
    rc = startup(arm, names, answers(arm, world), out.append, log_folder=tmp_path)
    assert rc == 0, "\n".join(out)
    rest = {s.name: s.rest_deg for s in arm.specs.values()}
    for fs in world.servos:
        assert abs(fs.joint_deg() - rest[fs.name]) < 0.5


def test_startup_one_joint_without_box(tmp_path):
    arm, world = make(["shoulder"], tmp_path, box=False, start={"shoulder": -20.0})
    out = []
    rc = startup(arm, ["shoulder"], answers(arm, world), out.append, bench=True, log_folder=tmp_path)
    text = "\n".join(out)
    assert rc == 0, text
    assert "skipped (no safety box)" in text


def test_stops_when_stop_button_never_seen(tmp_path):
    arm, world = make(["shoulder"], tmp_path)
    world.box.auto_press = False
    out = []
    assert startup(arm, ["shoulder"], answers(arm, world), out.append, log_folder=tmp_path) == 1
    assert "STOPPED at STEP 4" in "\n".join(out)


def test_welded_relay_or_open_clamp_refuses_power(tmp_path):
    arm, world = make(["shoulder"], tmp_path)
    world.box.welded = True
    out = []
    assert startup(arm, ["shoulder"], answers(arm, world), out.append, log_folder=tmp_path) == 1
    assert "self-test FAILED" in "\n".join(out) and not world.servos[0].powered
    arm, world = make(["shoulder"], tmp_path)
    world.box.clamped = False
    out = []
    assert startup(arm, ["shoulder"], answers(arm, world), out.append, log_folder=tmp_path) == 1
    assert "NOT clamped" in "\n".join(out)
    assert any(e["kind"] == "selftest_fail" for e in events.read_events())


def test_wrong_voltage_stops_before_torque(tmp_path):
    arm, world = make(["yaw"], tmp_path)
    world.servos[0].volts = 12.0  # an STS3215 plugged into the 12 V chain
    out = []
    assert startup(arm, ["yaw"], answers(arm, world), out.append, log_folder=tmp_path) == 1
    text = "\n".join(out)
    assert "STOPPED at STEP 1" in text and "overvolted" in text
    assert world.servos[0].regs[ft.TORQUE_ENABLE.addr] == 0


def test_flipped_direction_is_saved_and_asks_for_a_rerun(tmp_path):
    arm, world = make(["wrist"], tmp_path)  # no AS5600: the person sees it go the wrong way
    arm.cal.joints["wrist"].sign = -1.0  # wrong in the file
    out = []
    rc = startup(arm, ["wrist"], answers(arm, world, {"Right way": "n", "Where is the": "-90"}), out.append, log_folder=tmp_path)
    assert rc == 1 and arm.cal.joints["wrist"].sign == 1.0


def test_as5600_catches_a_flipped_direction(tmp_path):
    arm, world = make(["elbow"], tmp_path, start={"elbow": -60.0})
    arm.cal.joints["elbow"].sign = -1.0
    arm.cal.joints["elbow"].encoder_sign = -1.0  # both wrong together, as a bad calibration would leave them
    out = []
    rc = startup(arm, ["elbow"], answers(arm, world), out.append, log_folder=tmp_path)
    text = "\n".join(out)
    assert rc == 1 and ("OTHER way" in text or "outside its range" in text), text


# ---------------------------------------------------------------- watched moves


def gravity(nm_at_level, model="sts3250", ratio=14.0):
    full = {"sts3250": 4.9, "sts3215": 1.9}[model] * ratio * 0.8
    return lambda deg: 100 * nm_at_level * math.sin(math.radians(deg)) / full  # + = pulls the joint further +


def test_low_torque_cap_stops_the_move_instead_of_forcing(tmp_path):
    arm, world = make(["shoulder"], tmp_path, start={"shoulder": 30.0}, loads={"shoulder": gravity(14.0)})
    world.box.arm()
    arm.configure_eeprom("shoulder")
    arm.configure_ram("shoulder", 10.0)  # 10 % = 5.5 N m at the joint, gravity needs ~7 at 30 deg
    arm.resolve("shoulder")
    arm.torque_on(["shoulder"])
    with pytest.raises(MotionStopped, match="behind its goal|torque cap"):
        move(arm, {"shoulder": 0.0})  # lifting back up against gravity
    assert any(e["kind"] in ("lag", "cap_trip") for e in events.read_events())


def test_stop_button_during_a_move_holds_the_arm(tmp_path):
    arm, world = make(["elbow"], tmp_path, start={"elbow": -60.0})
    world.box.arm()
    arm.configure_eeprom("elbow")
    arm.configure_ram("elbow")
    arm.resolve("elbow")
    arm.torque_on(["elbow"])
    world.box.scheduled.append((world.clock.t + 1.0, "press-stop"))
    with pytest.raises(MotionStopped, match="stop button"):
        move(arm, {"elbow": 0.0})
    assert world.servos[0].joint_deg() < -40  # stopped early, not at the goal


def test_as5600_disagreement_stops(tmp_path):
    arm, world = make(["shoulder"], tmp_path, start={"shoulder": 10.0})
    world.box.arm()
    arm.configure_eeprom("shoulder")
    arm.configure_ram("shoulder")
    arm.resolve("shoulder")
    arm.torque_on(["shoulder"])
    servo, off, sign = world.box.encoders["shoulder"]
    world.box.encoders["shoulder"] = (servo, off - 5.0, sign)  # belt skipped a tooth: 5 deg
    with pytest.raises(MotionStopped, match="AS5600"):
        move(arm, {"shoulder": 15.0})


# ---------------------------------------------------------------- bench tests (build book stages)


@pytest.mark.parametrize("test,opts", [
    ("ratio", {}), ("backlash", {}), ("sweep", {"cycles": 2}), ("hold", {"deg": 45, "minutes": 5}),
    ("sag", {"deg": 45, "seconds": 60}), ("stop", {"speed": 15}), ("endurance", {"cycles": 60, "from": -30, "to": 90, "speed": 15}),
])  # fmt: skip
def test_bench_tests_pass_on_a_good_shoulder(tmp_path, test, opts):
    arm, world = make(joints(["shoulder"], ratio=7), tmp_path, start={"shoulder": 0.0}, loads={"shoulder": gravity(2.0, ratio=7)})
    out = []
    rc = run(test, arm, ["shoulder"], opts, answers(arm, world, {"Release": ""}), out.append, assume={"shoulder": 0.0}, log_folder=tmp_path)
    assert rc == 0, "\n".join(out)
    assert list(tmp_path.glob(f"*-{test}-shoulder.csv")) and list(tmp_path.glob(f"*-{test}-shoulder-summary.json"))


def test_bench_ratio_measures_the_gear(tmp_path):
    arm, world = make(joints(["shoulder"], ratio=7), tmp_path, start={"shoulder": 0.0})
    world.servos[0].ratio = 7.2  # the real gear is a bit different from the plan
    world.servos[0].pos = world.servos[0].zero_pos  # keep it at its zero mark
    out = []
    rc = run("ratio", arm, ["shoulder"], {}, answers(arm, world), out.append, assume={"shoulder": 0.0}, log_folder=tmp_path)
    assert rc == 1  # 2.9 % off: fail, and the measured ratio is stored
    assert abs(arm.cal.joints["shoulder"].ratio_measured - 7.2) < 0.1


def test_bench_backlash_too_big_fails(tmp_path):
    arm, world = make(["elbow"], tmp_path, start={"elbow": -60.0})
    world.servos[0].backlash_deg = 2.0
    out = []
    assert run("backlash", arm, ["elbow"], {}, answers(arm, world), out.append, assume={"elbow": -60.0}, log_folder=tmp_path) == 1


def test_bench_torque_cap_and_grip_force(tmp_path):
    arm, world = make(["shoulder"], tmp_path, start={"shoulder": 0.0})
    world.servos[0].block_deg = (-90, 4.0)
    out = []
    assert run("torque-cap", arm, ["shoulder"], {}, answers(arm, world), out.append, assume={"shoulder": 0.0}, log_folder=tmp_path) == 0, "\n".join(out)
    arm, world = make(["grip"], tmp_path, start={"grip": 30.0})
    world.servos[0].block_deg = (12.0, 61.0)  # a part 12 deg open
    out = []
    rc = run("grip-force", arm, ["grip"], {}, answers(arm, world, {"grams": ""}), out.append, assume={"grip": 30.0}, log_folder=tmp_path)
    assert rc == 0, "\n".join(out)
    assert "N m at the thumb" in "\n".join(out)


def test_box_check_and_watchdog(tmp_path):
    w = FakeWorld()
    box = FakeBox(w)
    out = []
    assert box_check(box, w.clock, answers(), out.append, log_folder=tmp_path) == 0, "\n".join(out)
    box = FakeBox(w)
    box.welded = True
    assert box_check(box, w.clock, answers(), out.append, log_folder=tmp_path) == 1


def test_first_move_whole_arm(tmp_path):
    names = ["yaw", "shoulder", "elbow", "wrist", "roll", "grip"]
    arm, world = make(names, tmp_path)
    out = []
    rc = first_move(arm, names, answers(arm, world), out.append, assume={s.name: s.rest_deg for s in arm.specs.values()}, log_folder=tmp_path)
    assert rc == 0, "\n".join(out)


def test_calibrate_alone_saves_zero(tmp_path):
    arm, world = make(["wrist"], tmp_path, start={"wrist": 37.0}, signs={"wrist": -1.0}, calibrated=False)
    assert calibrate(arm, ["wrist"], answers(arm, world), lambda s: None) == 0
    c = arm.cal.joints["wrist"]
    true_zero = round(world.servos[0].zero_pos) % 4096
    assert c.sign == -1.0
    assert min(abs(c.zero_ticks - true_zero), 4096 - abs(c.zero_ticks - true_zero)) <= 2  # within 2 ticks of the real mark


# ---------------------------------------------------------------- the MuJoCo model: are the caps right?


def test_torque_caps_hold_the_arm_with_1kg():
    pytest.importorskip("mujoco")
    from robotonic_arm.simcheck import cap_table

    rows = {r["joint"]: r for r in cap_table(1.0)}
    for j in ("shoulder", "elbow", "wrist"):
        assert rows[j]["margin"] >= 1.3, rows[j]  # holds 1 kg anywhere with 30 % to spare
        assert rows[j]["cap_nm"] <= rows[j]["rated_nm"] * 1.01  # and never more than the servo's rated torque (PETG gears)
