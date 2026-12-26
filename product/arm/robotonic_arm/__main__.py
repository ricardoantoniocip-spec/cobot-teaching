"""Start-up and bench software for the Robotonic v6 arm. Run from product/arm:

    python -m robotonic_arm scan       --port COM6                     ids, models, volts on the bus
    python -m robotonic_arm set-id     --port COM6 --new 2             only ONE servo connected
    python -m robotonic_arm box-check  --box COM5                      stage 3: stop chain, relay, watchdog (no servos)
    python -m robotonic_arm calibrate  --port COM6 --joints shoulder   one time: directions and zero marks
    python -m robotonic_arm startup    --port COM6 --box COM5          the 7-step power-up check
    python -m robotonic_arm status     --port COM6 --box COM5          read every joint's angle (no torque)
    python -m robotonic_arm bench TEST --port COM6 --box COM5 --joints shoulder   (TEST: ratio backlash sweep hold sag
                                                                    torque-cap stop endurance grip-force)
    python -m robotonic_arm first-move --port COM6 --box COM5          stage 6: whole arm, one joint at a time
    python -m robotonic_arm limits     [--payload 1]                   torque caps vs what the MuJoCo model needs
    python -m robotonic_arm teach      --port COM6 --box COM5          hand-guide the arm (motors stay on), record, play
    python -m robotonic_arm teach learn --port COM6 --box COM5         one time: gravity correction + load noise
    python -m robotonic_arm teach play NAME --port COM6 --box COM5     play a saved path
    python -m robotonic_arm teach-sim                                  hand-guide test in the MuJoCo model (no hardware)
    python -m robotonic_arm rest-plan  [--holding]                     desk: the power-cut route to rest, time + energy
    python -m robotonic_arm power-cut  --port COM6 --box COM5          drill: pull the mains at the mouth marker

Common options: --joints shoulder,elbow (default all six)  --ratio 7 (one joint, e.g. RA-1 without the belt)
--port COM6:2,3,4 --port COM4:1,5,6 (two bus adapters)  --bench (one joint off the arm)  --rest (say the arm is at
its rest marks, no question)  --fake (no hardware: fake servos and box, to try the steps at the desk).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import feetech as ft
from .arm import Arm
from .config import LOG_DIR, Calibration, joints


def parse_ports(items: list[str], ids: list[int]) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for it in items or []:
        dev, _, rest = it.partition(":")
        # Windows "COM6" has no colon; a Linux "/dev/ttyUSB0:2,3" does
        out[dev] = [int(x) for x in rest.split(",") if x] if rest else list(ids)
    return out


def build(args, specs):
    """Real hardware, or the fake world with --fake. Returns (arm, cleanup)."""
    cal_path = Path(args.cal) if args.cal else (LOG_DIR / "fake" / "calibration.json" if args.fake else None)
    if cal_path:
        cal_path.parent.mkdir(parents=True, exist_ok=True)
    cal = Calibration.load(cal_path)
    if cal_path:
        save = cal.save
        cal.save = lambda path=None: save(path or cal_path)
    if args.fake:
        from .fake import fake_arm

        from . import events
        from .config import JointCal

        events.PATH = LOG_DIR / "fake" / "events.jsonl"
        world, port, box = fake_arm(specs, box=not args.no_box)
        for s, fs in zip(specs, world.servos):  # the fake arm comes calibrated (its true zero marks), unless the file says otherwise
            if s.name not in cal.joints:
                c = JointCal(sign=fs.true_sign, zero_ticks=int(round(fs.zero_pos)) % 4096, ratio_used=s.ratio)
                if s.encoder and box:
                    c.encoder_zero_deg, c.encoder_sign = box.encoders[s.encoder][1] % 360, box.encoders[s.encoder][2]
                cal.joints[s.name] = c
        bus = ft.ServoBus(port, "fake")
        arm = Arm({s.servo_id: bus for s in specs}, specs, cal, box, world.clock)
        arm.fake_world = world  # teach --fake: lets the pretend hand push the fake servos
        return arm, lambda: None
    ids = [s.servo_id for s in specs]
    ports = parse_ports(args.port, ids)
    if not ports:
        sys.exit("give --port (e.g. --port COM6), or --fake to try without hardware")
    buses = {}
    for dev, pid in ports.items():
        b = ft.ServoBus.open(dev)
        for i in pid:
            buses[i] = b
    box = None
    if args.box:
        from .box import SafetyBox

        box = SafetyBox.open(args.box)
        import time

        time.sleep(1.5)  # the ESP32 resets when the port opens
    arm = Arm(buses, specs, cal, box)

    def cleanup():
        for b in set(buses.values()):
            b.close()
        if box:
            box.close()

    return arm, cleanup


def cmd_scan(args) -> int:
    if args.fake:
        from .fake import fake_arm

        _, port, _ = fake_arm(joints(), box=False)
        buses = [ft.ServoBus(port, "fake")]
    else:
        buses = [ft.ServoBus.open(d) for d in parse_ports(args.port, [])]
    for b in buses:
        print(f"{b.name}:")
        found = 0
        for sid in range(1, 21):
            model = b.ping(sid)
            if model is None:
                continue
            found += 1
            v = b.read(sid, ft.PRESENT_VOLT) / 10
            pos = b.read(sid, ft.PRESENT_POS)
            mode = "multi-turn" if b.read(sid, ft.MIN_POS_LIMIT) == 0 and b.read(sid, ft.MAX_POS_LIMIT) == 0 else "single-turn"
            print(f"  id {sid:2d}  {ft.MODELS.get(model, model)}  {v:.1f} V  position {pos}  {mode}")
        if not found:
            print("  nothing answers on ids 1-20 at 1 Mbps (power on? cable? Waveshare board jumpers on B = USB?)")
    return 0


def cmd_set_id(args) -> int:
    dev = next(iter(parse_ports(args.port, [])), None) if not args.fake else None
    b = ft.ServoBus.open(dev) if dev else None
    if b is None:
        sys.exit("give --port")
    found = [sid for sid in range(1, 254) if b.ping(sid) is not None] if args.full_scan else [sid for sid in range(1, 21) if b.ping(sid) is not None]
    if len(found) != 1:
        sys.exit(f"connect exactly ONE servo (found ids {found})")
    old = found[0]
    if old == args.new:
        print(f"servo already has id {args.new}")
        return 0
    b.write_eeprom(old, ft.ID, args.new)
    ok = b.ping(args.new) is not None
    print(f"id {old} -> {args.new}: {'done' if ok else 'FAILED, the servo does not answer on the new id'}")
    return 0 if ok else 1


def cmd_teach(a, arm, names, assume) -> int:
    from .handguide import GravityFit, MujocoGravity, learn, suggest_deadband, zero_gravity, GuideSettings
    from .motion import MotionStopped
    from .startup import prepare
    from .teach import TeachPath, play, session

    problems = prepare(arm, names, input, print, assume)
    if problems:
        for pr in problems:
            print("  - " + pr)
        arm.torque_off(names)
        return 1
    gravity = zero_gravity
    if not a.fake:
        try:
            gravity = MujocoGravity({n: arm.specs[n] for n in names}, payload_kg=0.0)
        except ImportError:
            print("  note: mujoco not installed (pip install mujoco): no gravity model, auto re-zero only")
    try:
        if a.test == "learn":
            print("Learning the gravity correction: the arm moves slowly through 5 poses. Hands off, stop button ready.")
            fit = learn(arm, names, gravity)
            settings = GuideSettings()
            db = suggest_deadband(fit, settings)
            path = fit.save(Path(a.cal).with_name("handguide.json") if a.cal else (LOG_DIR / "fake" / "handguide.json" if a.fake else None))
            for n, f in fit.joints.items():
                print(f"  {n:9s} scale {f.scale:5.2f}  offset {f.offset:5.1f} %  noise {f.noise_pct} %  "
                      f"load sign {f.load_sign:+.0f}  -> deadband {db.get(n, '-')} %")
            print(f"saved {path}")
            return 0
        if a.test == "play":
            if not a.name:
                sys.exit("give the path name: teach play NAME")
            play(arm, TeachPath.load(a.name), a.speed)
            return 0
        fit = GravityFit.load(LOG_DIR / "fake" / "handguide.json" if a.fake else None)
        world = getattr(arm, "fake_world", None)
        return session(arm, names, gravity=gravity, fit=fit, fake_world=world)
    except MotionStopped as e:
        print(f"stopped and holding: {e}")
        return 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m robotonic_arm", description=__doc__.split("\n")[0])
    p.add_argument("command", choices=["scan", "set-id", "box-check", "calibrate", "startup", "status", "bench", "first-move", "limits",
                                        "teach", "teach-sim", "rest-plan", "power-cut"])
    p.add_argument("test", nargs="?", help="bench test name; teach: learn or play")
    p.add_argument("name", nargs="?", help="teach play: the path name")
    p.add_argument("--port", action="append", default=[], help="COM6, or COM6:2,3,4 for the servos on that adapter")
    p.add_argument("--box", help="ESP32 safety box port, e.g. COM5")
    p.add_argument("--no-box", action="store_true", help="with --fake: no box")
    p.add_argument("--joints", help="comma list, e.g. shoulder or shoulder,elbow (default: all)")
    p.add_argument("--ratio", type=float, help="override the gear ratio (one joint), e.g. 7 for RA-1 without the belt")
    p.add_argument("--bench", action="store_true", help="the joint is on the bench, not in the arm")
    p.add_argument("--rest", action="store_true", help="the arm is at its rest marks (no question)")
    p.add_argument("--zero", action="store_true", help="the joint(s) are on their zero marks (no question)")
    p.add_argument("--no-relay", action="store_true", help="the stop chain does not cut servo power yet")
    p.add_argument("--fake", action="store_true", help="no hardware: fake servos and box")
    p.add_argument("--cal", help="calibration file (default product/arm/robotonic_arm_calibration.json)")
    p.add_argument("--new", type=int, help="set-id: the new id")
    p.add_argument("--full-scan", action="store_true", help="set-id: look on ids 1-253, not 1-20")
    for k in ("from", "to", "deg", "speed", "minutes", "seconds", "max-deg"):
        p.add_argument(f"--{k}", type=float)
    p.add_argument("--cycles", type=int)
    p.add_argument("--payload", type=float, default=1.0, help="limits: kg in the hand")
    p.add_argument("--holding", action="store_true", help="rest-plan / power-cut: he holds something (no set-down spot)")
    a = p.parse_args(argv)

    if a.command == "limits":
        from .simcheck import main as limits

        return limits(a.payload)
    if a.command == "teach-sim":
        from .handguide_sim import main as teach_sim

        return teach_sim(payload_kg=a.payload if "--payload" in (argv or sys.argv) else 0.0)
    if a.command == "rest-plan":
        from .safe_rest import DRILL_WAY_IN, Breadcrumbs, print_plan

        crumbs = Breadcrumbs()
        for pose, near in DRILL_WAY_IN:
            crumbs.add(pose, near)
        start = {**DRILL_WAY_IN[-1][0], "grip": 10.0}
        print("Power cut at the mouth marker, " + ("holding a cup:" if a.holding else "hand empty:"))
        print_plan(start, {s.name: s for s in joints()}, crumbs, a.holding, None)
        return 0
    if a.command == "scan":
        return cmd_scan(a)
    if a.command == "set-id":
        if a.new is None:
            sys.exit("give --new ID")
        return cmd_set_id(a)
    if a.command == "box-check":
        if a.fake:
            from .fake import FakeBox, FakeWorld

            w = FakeWorld()
            box, clock = FakeBox(w), w.clock
        else:
            if not a.box:
                sys.exit("give --box COM5")
            import time

            from .arm import RealClock
            from .box import SafetyBox

            box, clock = SafetyBox.open(a.box), RealClock()
            time.sleep(1.5)
        from .bench import box_check

        try:
            return box_check(box, clock)
        finally:
            box.close()

    specs = joints(a.joints.split(",") if a.joints else None, a.ratio)
    names = [s.name for s in specs]
    assume = {n: 0.0 for n in names} if a.zero else ({s.name: s.rest_deg for s in specs} if a.rest else None)
    arm, cleanup = build(a, specs)
    log_folder = LOG_DIR / "fake" if a.fake else None
    try:
        if a.command == "calibrate":
            from .startup import calibrate

            return calibrate(arm, names, input, print)
        if a.command == "startup":
            from .startup import startup

            return startup(arm, names, input, print, bench=a.bench, assume=assume, relay_wired=not a.no_relay, log_folder=log_folder)
        if a.command == "status":
            from .startup import find_angles, power_up

            probs: list = []
            if power_up(arm, names, print, probs):
                find_angles(arm, names, input, print, probs, assume)
            return 1 if probs else 0
        if a.command == "first-move":
            from .startup import first_move

            return first_move(arm, names, input, print, assume, log_folder)
        if a.command == "teach":
            return cmd_teach(a, arm, names, assume)
        if a.command == "power-cut":
            from .safe_rest import drill

            return drill(arm, names, input, print, assume, a.holding)
        if a.command == "bench":
            from .bench import TESTS, run

            if a.test not in TESTS:
                sys.exit(f"bench test must be one of: {', '.join(TESTS)}")
            opts = {"from": a.__dict__["from"], "to": a.to, "deg": a.deg, "speed": a.speed, "minutes": a.minutes,
                    "seconds": a.seconds, "max_deg": a.max_deg, "cycles": a.cycles}  # fmt: skip
            return run(a.test, arm, names, opts, input, print, assume, log_folder)
    except KeyboardInterrupt:
        print("\nCtrl-C: holding where it is")
        arm.hold()
        return 130
    finally:
        cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
