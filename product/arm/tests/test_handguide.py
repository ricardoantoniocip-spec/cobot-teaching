"""Hand guiding (teach by pushing the arm) on the fake servos and in the MuJoCo model.

What these prove: the motors never go limp, the arm follows a push and holds the moment the push stops, the
safety stops work, and record/save/play round-trips. What they don't: how noisy and how linear the real
STS3250 Present_Load is behind the printed gears. That is `teach learn` on the bench.
"""

import math

import pytest

from robotonic_arm import events
from robotonic_arm import feetech as ft
from robotonic_arm.handguide import GravityFit, GuideSettings, HandGuide, JointFit, learn
from robotonic_arm.motion import MotionStopped
from robotonic_arm.teach import TeachPath, TeachSession, play

from test_arm import gravity, make


@pytest.fixture(autouse=True)
def tmp_events(tmp_path, monkeypatch):
    monkeypatch.setattr(events, "PATH", tmp_path / "events.jsonl")


def ready(names, tmp_path, start=None, loads=None, noise=0.0, signs=None):
    arm, world = make(names, tmp_path, start=start, loads=loads, signs=signs)
    world.box.arm()
    for n in names:
        arm.configure_eeprom(n)
        arm.configure_ram(n)
        arm.resolve(n, (start or {}).get(n))
    arm.torque_on(names)
    for fs in world.servos:
        fs.load_noise_pct = noise
    return arm, world


def servo(world, name):
    return next(s for s in world.servos if s.servo_id == {"yaw": 1, "shoulder": 2, "elbow": 3, "wrist": 4, "roll": 5, "grip": 6}[name])


def run_for(guide, seconds):
    ticks = []
    for _ in range(int(seconds * guide.s.hz)):
        ticks.append(guide.tick())
    return ticks


def test_push_moves_the_joint_and_letting_go_holds_it(tmp_path):
    arm, world = ready(["elbow"], tmp_path, start={"elbow": -60.0}, noise=1.0)
    g = HandGuide(arm, ["elbow"])
    g.start()
    run_for(g, 1.0)
    assert abs(arm.joint_deg("elbow") + 60.0) < 0.3  # hands off: nothing moves
    servo(world, "elbow").hand_pct = 10.0  # push the forearm toward +
    run_for(g, 2.0)
    pushed_to = arm.joint_deg("elbow")
    assert pushed_to > -60.0 + 10  # followed the push
    servo(world, "elbow").hand_pct = 0.0  # let go
    run_for(g, 0.3)
    at_release = arm.joint_deg("elbow")
    run_for(g, 3.0)
    assert abs(arm.joint_deg("elbow") - at_release) < 0.3  # holds where it was let go
    assert servo(world, "elbow").regs[ft.TORQUE_ENABLE.addr] == 1  # the motor never went limp


def test_push_the_other_way_and_with_a_reversed_servo(tmp_path):
    arm, world = ready(["wrist"], tmp_path, start={"wrist": 20.0}, signs={"wrist": -1.0})
    g = HandGuide(arm, ["wrist"])
    g.start()
    servo(world, "wrist").hand_pct = -8.0
    run_for(g, 1.0)
    assert arm.joint_deg("wrist") < 20.0 - 5


def test_motors_stay_on_and_gravity_never_pulls_it_down(tmp_path):
    """The shoulder carries the arm's weight the whole time; with a gravity model the hold stays put."""
    load = gravity(6.0)
    arm, world = ready(["shoulder"], tmp_path, start={"shoulder": 30.0}, loads={"shoulder": load}, noise=1.0)
    fs = servo(world, "shoulder")
    model = lambda pose: {"shoulder": fs.true_sign * load(pose["shoulder"])}  # noqa: E731
    g = HandGuide(arm, ["shoulder"], gravity=model)
    g.start()
    run_for(g, 5.0)
    assert abs(arm.joint_deg("shoulder") - 30.0) < 0.3
    fs.hand_pct = 6.0
    run_for(g, 1.5)
    fs.hand_pct = 0.0
    run_for(g, 0.3)
    here = arm.joint_deg("shoulder")
    assert here > 32
    run_for(g, 3.0)
    assert abs(arm.joint_deg("shoulder") - here) < 0.3
    assert all(s.regs[ft.TORQUE_ENABLE.addr] == 1 for s in world.servos)


def test_without_the_enable_button_a_push_does_nothing(tmp_path):
    arm, world = ready(["elbow"], tmp_path, start={"elbow": -60.0})
    g = HandGuide(arm, ["elbow"], enable=lambda: False)
    g.start()
    servo(world, "elbow").hand_pct = 10.0
    run_for(g, 2.0)
    assert abs(arm.joint_deg("elbow") + 60.0) < 0.3


def test_a_steady_model_error_is_learned_while_hands_off(tmp_path):
    """Gravity model off by 2.5 % (more than the deadband): the re-zero while not guiding absorbs it."""
    arm, world = ready(["elbow"], tmp_path, start={"elbow": -60.0}, loads={"elbow": lambda d: 2.5}, noise=0.5)
    on = {"v": False}
    g = HandGuide(arm, ["elbow"], enable=lambda: on["v"])
    g.start()
    run_for(g, 6.0)
    on["v"] = True
    run_for(g, 3.0)
    assert abs(arm.joint_deg("elbow") + 60.0) < 0.5


def test_stop_button_while_guiding_holds_and_raises(tmp_path):
    arm, world = ready(["elbow"], tmp_path, start={"elbow": -60.0})
    g = HandGuide(arm, ["elbow"])
    g.start()
    servo(world, "elbow").hand_pct = 10.0
    run_for(g, 0.5)
    world.box.press_stop()
    with pytest.raises(MotionStopped, match="stop button"):
        run_for(g, 1.0)
    assert any(e["kind"] == "estop" and e.get("mode") == "hand_guide" for e in events.read_events())


def test_a_bump_is_not_a_guide(tmp_path):
    arm, world = ready(["elbow"], tmp_path, start={"elbow": -60.0})
    g = HandGuide(arm, ["elbow"], settings=GuideSettings(bump_n=20.0))
    g.start()
    servo(world, "elbow").hand_pct = 25.0  # 25 % of 27.4 N m = 6.9 N m at 0.28 m = 24 N
    with pytest.raises(MotionStopped, match="far more than a hand guide"):
        run_for(g, 1.0)


def test_slows_down_and_stops_before_the_joint_limit(tmp_path):
    arm, world = ready(["elbow"], tmp_path, start={"elbow": 20.0})
    g = HandGuide(arm, ["elbow"])
    g.start()
    servo(world, "elbow").hand_pct = 15.0
    run_for(g, 6.0)
    upper = arm.specs["elbow"].upper_deg
    assert upper - g.s.limit_margin_deg - 1.0 < arm.joint_deg("elbow") <= upper - g.s.limit_margin_deg + 0.3


def test_learn_finds_the_scale_and_the_noise(tmp_path):
    load = gravity(6.0)
    arm, world = ready(["shoulder"], tmp_path, start={"shoulder": 30.0}, loads={"shoulder": load}, noise=0.8)
    fs = servo(world, "shoulder")
    model = lambda pose: {"shoulder": 0.8 * fs.true_sign * load(pose["shoulder"])}  # noqa: E731  model 20 % light
    fit = learn(arm, ["shoulder"], model, say=lambda *_: None)
    f = fit.joints["shoulder"]
    assert f.scale == pytest.approx(1.25, rel=0.1)
    assert abs(f.offset) < 1.0
    assert 0.4 < f.noise_pct < 1.5
    assert abs(arm.joint_deg("shoulder") - 30.0) < 0.6  # back where it started
    p = fit.save(tmp_path / "hg.json")
    assert GravityFit.load(p).joints["shoulder"].scale == f.scale


def test_learn_detects_a_reversed_load_reading(tmp_path):
    load = gravity(6.0)
    arm, world = ready(["shoulder"], tmp_path, start={"shoulder": 30.0}, loads={"shoulder": load})
    fs = servo(world, "shoulder")
    model = lambda pose: {"shoulder": -fs.true_sign * load(pose["shoulder"])}  # noqa: E731
    fit = learn(arm, ["shoulder"], model, say=lambda *_: None)
    assert fit.joints["shoulder"].load_sign == -1.0
    g = HandGuide(arm, ["shoulder"], gravity=model, fit=fit)
    g.start()
    run_for(g, 2.0)
    assert abs(arm.joint_deg("shoulder") - 30.0) < 0.5  # with the sign fixed, hands off stays put


def test_teach_session_records_saves_and_plays(tmp_path, monkeypatch):
    monkeypatch.setattr("robotonic_arm.teach.PATH_DIR", tmp_path / "paths")
    names = ["shoulder", "elbow", "grip"]
    arm, world = ready(names, tmp_path, start={"shoulder": 0.0, "elbow": -60.0, "grip": 20.0})
    guide = HandGuide(arm, names)
    out = []
    ts = TeachSession(arm, names, guide, say=out.append, fake_world=world)
    for c in [("w", None), ("g", None), ("push", ["elbow", "10"])]:
        ts.cmds.put(c)
    ts.run_loop(max_ticks=100)
    ts.done.clear()
    for c in [("push", ["off"]), ("w", None), ("c", None), ("u", None), ("o", None), ("s", "demo")]:
        ts.cmds.put(c)
    ts.run_loop(max_ticks=20)
    assert ts.error is None
    steps = ts.path.steps
    assert [s["type"] for s in steps] == ["move", "move", "grip"]
    assert steps[1]["joints"]["elbow"] > steps[0]["joints"]["elbow"] + 5
    assert (tmp_path / "paths" / "demo.kimmy-path.json").exists()
    loaded = TeachPath.load("demo")
    assert loaded.steps == steps
    play(arm, TeachPath([steps[0]]), say=lambda *_: None)
    assert abs(arm.joint_deg("elbow") - steps[0]["joints"]["elbow"]) < 0.6


def test_path_file_rejects_other_formats(tmp_path):
    p = tmp_path / "x.kimmy-path.json"
    p.write_text('{"format": "so101-path/0.1", "steps": []}')
    with pytest.raises(ValueError):
        TeachPath.load(str(p))


def test_jointfit_defaults_do_nothing():
    f = JointFit()
    assert (f.scale, f.offset, f.load_sign) == (1.0, 0.0, 1.0)


@pytest.mark.parametrize("payload", [0.0, 0.5])
def test_mujoco_hand_guiding_follows_and_holds(payload):
    pytest.importorskip("mujoco")
    from robotonic_arm.handguide_sim import run

    rep = run(payload_kg=payload)
    assert rep.stopped is None
    for p in rep.pushes:
        assert p.direction_cos > 0.8, p
        assert p.moved_mm > 0.6 * p.led_mm, p
        assert p.drift_after_release_mm < 2.0, p  # let go: it stays
        assert p.peak_speed_mm_s <= 250, p
    assert rep.passed()


def test_mujoco_full_payload_stops_safely_instead_of_forcing():
    """1 kg in the hand: the wrist is near its torque cap just holding it, so a push down trips the cap and the
    arm stops and holds. Guide with the hand empty, or raise the wrist cap (CDR action A10)."""
    pytest.importorskip("mujoco")
    from robotonic_arm.handguide_sim import run

    rep = run(payload_kg=1.0)
    assert rep.stopped is not None and "torque cap" in rep.stopped
    assert not math.isnan(rep.pushes[0].moved_mm) if rep.pushes else True


def test_power_cut_while_guiding_stops_and_hands_over(tmp_path, monkeypatch):
    arm, world = ready(["elbow"], tmp_path, start={"elbow": -60.0})
    mains = {"on": True}
    world.box.mains = lambda: mains["on"]
    g = HandGuide(arm, ["elbow"])
    g.start()
    servo(world, "elbow").hand_pct = 10.0
    run_for(g, 0.5)
    mains["on"] = False
    with pytest.raises(MotionStopped, match="mains power lost"):
        run_for(g, 0.5)
    assert any(e["kind"] == "hand_guide_mains_lost" for e in events.read_events())
