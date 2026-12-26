"""Power-up check of the v6 arm (or one joint on the bench), one thing at a time, and the one-time calibration.

    python -m robotonic_arm startup --port COM6 --box COM5                  whole arm
    python -m robotonic_arm startup --port COM6 --joints shoulder --bench   one joint on the bench, no box

STEP 1 power        clamp closed, relay self-test with read-back, servo power on, every servo answers at the right voltage (12 V STS3250, 7.4 V STS3215)
STEP 2 servos       one at a time: model, temperature, faults; multi-turn mode; torque cap written; torque stays OFF
STEP 3 sensors      AS5600 joint encoders steady, wrist distance sensor sending
STEP 4 stop button  press it: the box sees it and servo power drops; release: power back; heartbeat watchdog test
STEP 5 angles       find each joint's angle (AS5600, or the rest pose you confirm) BEFORE torque goes on
STEP 6 directions   torque on (goal = where it is), each joint 5 deg and back, you confirm the way it went
STEP 7 first move   whole arm: slowly to the ready pose and back; one joint: a slow +-15 deg sweep

UNTESTED ON HARDWARE (written 23-24 Dec 2026 before the arm exists; tested against fake servos and the MuJoCo model).
Keep a hand on the stop button. Every move is slow (5-30 deg/s at the joint) and torque capped.
"""

from __future__ import annotations

from dataclasses import replace

from . import feetech as ft
from .arm import Arm, ArmError
from .config import READY_POSE, VOLTS, JointSpec
from .events import log_event
from .motion import Log, MotionStopped, Watch, move

FEETECH_MODEL = {"sts3215": 777, "sts3250": 2825}


def wait_until(clock, cond, timeout_s: float, dt: float = 0.05) -> bool:
    end = clock.now() + timeout_s
    while clock.now() < end:
        if cond():
            return True
        clock.sleep(dt)
    return bool(cond())


def note(box, event: str) -> None:
    if box is not None and hasattr(box, "note"):
        box.note(event)  # the fake box presses its own stop button; the real box ignores this


def yes(ans: str) -> bool:
    return ans.strip().lower() in ("y", "yes")


# ---------------------------------------------------------------- steps 1, 2 (also used by the bench tests)


def power_up(arm: Arm, names, say, problems: list) -> bool:
    box = arm.box
    if box is not None:
        if box.estop():
            say("  The stop chain is OPEN (e-stop pressed or hand stop unplugged). Release it first.")
            problems.append("stop chain open at start")
            return False
        if hasattr(box, "clamp") and box.clamp() is False:
            say("  The clamp switch says the base is NOT clamped. Clamp it (table clamp or wheelchair plate) first.")
            problems.append("base not clamped")
            log_event("refused", reason="clamp open")
            return False
        box.arm()
        if hasattr(box, "selftest"):
            wait_until(arm.clock, lambda: box.selftest() is not None, 2.0)
            st = box.selftest()
            if st is None or not st[0]:
                why = "no answer (old sketch or wrong port?)" if st is None else st[1]
                say(f"  Relay self-test FAILED: {why}. Servo power stays off.")
                problems.append(f"relay self-test failed: {why}")
                log_event("selftest_fail", reason=why, box=box.hello())
                return False
            say(f"  relay self-test passed (box {box.hello()})")
            log_event("selftest_pass", box=box.hello())
        if not wait_until(arm.clock, lambda: box.relay(), 2.0):
            problems.append("the box did not switch the servo relay on")
            say("  The box did not switch the relay on.")
            return False
        if hasattr(box, "feedback") and not wait_until(arm.clock, lambda: box.feedback(), 1.0):
            problems.append("relay read-back does not confirm power on")
            say("  The relay read-back does not show power on: check the mirror contacts / FB wire.")
            box.off()
            return False
        if hasattr(box, "clamp") and box.clamp() is None:
            say("  (no clamp switch fitted: make sure the base is clamped)")
        arm.clock.sleep(0.5)  # servos boot
        rails = box.rails()
        if rails and any(rails):
            say(f"  rails: 24 V in {rails[0]:.1f} V, 12 V {rails[1]:.1f} V, 7.4 V {rails[2]:.1f} V")
    ok = True
    for n in names:
        s = arm.specs[n]
        b, sid = arm.bus(n)
        model = b.ping(sid)
        if model is None:
            say(f"  {n:9s} id {sid}: NO REPLY. Check its power, the 3-pin cable, and that its id is {sid} (`scan`).")
            problems.append(f"{n}: no reply from servo id {sid}")
            ok = False
            continue
        good, v = arm.check_volts(n)
        lo, hi = VOLTS[s.model]
        flag = "ok" if good else f"WRONG: needs {lo}-{hi} V"
        say(f"  {n:9s} id {sid}: answers, {v:.1f} V  {flag}")
        if not good:
            problems.append(f"{n}: {v:.1f} V, needs {lo}-{hi} V" + (" (an STS3215 on the 12 V chain is overvolted!)" if s.model == "sts3215" and v > 9 else ""))
            ok = False
    return ok


def check_servos(arm: Arm, names, say, problems: list, torque_pct: dict | None = None) -> bool:
    ok = True
    for n in names:
        s = arm.specs[n]
        model = arm.read(n, ft.MODEL_NUMBER)
        temp = arm.read(n, ft.PRESENT_TEMP)
        errs = ft.status_errors(arm.read(n, ft.STATUS))
        name = ft.MODELS.get(model, f"model {model}")
        line = f"  {n:9s} {name}, {temp} C"
        if model != FEETECH_MODEL[s.model]:
            problems.append(f"{n}: expected {s.model}, found {name}")
            line += f"  WRONG SERVO (expected {s.model})"
            ok = False
        if errs:
            problems.append(f"{n}: servo reports {', '.join(errs)}")
            log_event("servo_fault", joint=n, errors=errs)
            line += "  FAULT: " + ", ".join(errs)
            ok = False
        if temp > 50:
            problems.append(f"{n}: already {temp} C before moving")
            ok = False
        changed = arm.configure_eeprom(n)
        if changed:
            line += f"  (set: {', '.join(changed)})"
        arm.configure_ram(n, (torque_pct or {}).get(n))
        line += f"  torque cap {arm.torque_cap_pct(n):g} %"
        say(line)
    return ok


def check_sensors(arm: Arm, names, say, problems: list, bench: bool) -> None:
    box = arm.box
    for n in names:
        s = arm.specs[n]
        if not s.encoder:
            continue
        vals = []
        for _ in range(10):
            v = box.encoder(s.encoder)
            if v is not None:
                vals.append(v)
            arm.clock.sleep(0.02)
        if len(vals) < 8:
            say(f"  AS5600 {s.encoder}: NO READING. Check its wires and that the magnet is on the joint.")
            problems.append(f"AS5600 {s.encoder}: no reading")
            continue
        spread = max(vals) - min(vals)
        if spread > 180:  # around 0/360
            vals = [(v + 180) % 360 for v in vals]
            spread = max(vals) - min(vals)
        verdict = "steady" if spread < 1.0 else "NOISY: magnet too far, off centre or the wire picks up noise"
        say(f"  AS5600 {s.encoder}: {vals[-1]:.1f} deg, spread {spread:.2f} deg  {verdict}")
        if spread >= 1.0:
            problems.append(f"AS5600 {s.encoder}: spread {spread:.1f} deg")
    age = box.tof_age_s()
    if age is not None and age < 0.5:
        say(f"  wrist distance sensor: sending, nearest {box.tof_nearest_mm() or 0:.0f} mm")
    elif bench:
        say("  wrist distance sensor: not seen (fine for a bench test)")
    else:
        say("  wrist distance sensor: NOT SEEN. The arm will treat this as stop when it runs the assistant.")
        problems.append("wrist distance sensor not sending")


def check_stop_button(arm: Arm, names, ask, say, problems: list, relay_wired: bool = True) -> bool:
    box = arm.box
    ask("  Press the stop button (or pull the hand stop) and keep it pressed. Press ENTER first, then press the stop within 15 s. ")
    note(box, "press-stop")
    if not wait_until(arm.clock, lambda: box.estop(), 15.0):
        say("  The box did not see the stop. Check the e-stop's second contact to GPIO34 and the hand stop loop.")
        problems.append("stop button not seen by the box")
        return False
    say("  seen: stop chain open")
    if relay_wired:
        b, sid = arm.bus(names[0])
        cut = wait_until(arm.clock, lambda: b.ping(sid) is None, 1.5)
        if cut:
            say("  servo power dropped (relay off)")
        else:
            say("  servo power did NOT drop within 1.5 s. Check the relay, its off-delay timer and the e-stop's first contact.")
            problems.append("stop did not cut servo power")
            return False
    ask("  Now release the stop button (plug the hand stop back in), then press ENTER. ")
    note(box, "release-stop")
    if not wait_until(arm.clock, lambda: not box.estop(), 15.0):
        problems.append("stop chain still open after release")
        say("  Still open.")
        return False
    box.arm()
    if not wait_until(arm.clock, lambda: box.relay(), 2.0):
        problems.append("relay did not come back on")
        return False
    arm.clock.sleep(0.5)
    say("  power back on")
    log_event("stop_test_pass")
    # the watchdog: if the laptop stops sending heartbeats, the box must drop the relays by itself within 200 ms
    box.stop_heartbeat()
    t0 = arm.clock.now()
    dropped = wait_until(arm.clock, lambda: not box.relay(), 1.0, dt=0.01)
    dt = arm.clock.now() - t0
    if not dropped or dt > 0.4:
        say(f"  WATCHDOG: relay {'did not drop' if not dropped else f'dropped only after {dt:.2f} s'} when the heartbeat stopped.")
        problems.append("watchdog did not drop the relay within 0.4 s")
        log_event("watchdog_test_fail", seconds=dt if dropped else None)
        return False
    say(f"  watchdog: relay dropped {dt:.2f} s after the heartbeat stopped")
    log_event("watchdog_test_pass", seconds=round(dt, 3))
    box.arm()
    if not wait_until(arm.clock, lambda: box.relay(), 2.0):
        problems.append("relay did not come back on after the watchdog test")
        return False
    arm.clock.sleep(0.5)
    for n in names:  # power was cut: the RAM settings (torque cap!) are back at the servo's defaults
        arm.configure_ram(n)
    say("  power back on, torque caps written again")
    return True


# ---------------------------------------------------------------- step 5


def ask_guess(spec: JointSpec, ask) -> float | None:
    ans = ask(f"  Where is the {spec.name} now? ENTER = at its rest mark ({spec.rest_deg:g} deg), z = at its zero mark, "
              f"or type the angle you see (within +-{spec.turn_window_deg / 2:.0f} deg): ").strip().lower()  # fmt: skip
    if ans in ("", "r", "rest"):
        return spec.rest_deg
    if ans in ("z", "zero", "0"):
        return 0.0
    try:
        return float(ans)
    except ValueError:
        return None


def find_angles(arm: Arm, names, ask, say, problems: list, assume: dict | None = None) -> bool:
    ok = True
    for n in names:
        s = arm.specs[n]
        try:
            if arm.encoder_deg(n) is not None:
                r = arm.resolve(n)
            else:
                g = (assume or {}).get(n)
                if g is None:
                    g = ask_guess(s, ask)
                if g is None:
                    problems.append(f"{n}: no angle given")
                    ok = False
                    continue
                r = arm.resolve(n, g, "your answer")
        except ArmError as e:
            say(f"  {n}: {e}")
            problems.append(str(e))
            ok = False
            continue
        sure = "" if r.sure else "  UNSURE: the guess is far from any servo turn. Check the marks / the AS5600 and run again."
        say(f"  {n:9s} {r.joint_deg:7.1f} deg (from {r.source}, guess {r.guess_deg:.1f}){sure}")
        if not r.sure:
            problems.append(f"{n}: angle unsure")
            ok = False
    return ok


def prepare(arm: Arm, names, ask, say, assume: dict | None = None, torque_pct: dict | None = None) -> list:
    """Steps 1, 2 and 5 without questions about the stop button: what every bench test needs. Returns problems."""
    problems: list = []
    if power_up(arm, names, say, problems) and check_servos(arm, names, say, problems, torque_pct):
        if find_angles(arm, names, ask, say, problems, assume):
            arm.torque_on(names)
    return problems


# ---------------------------------------------------------------- calibration (one time per joint, and after rebuilding it)


def calibrate(arm: Arm, names, ask, say, save: bool = True) -> int:
    """Per joint: which way it turns, then jog it to its zero mark and store the servo position there (and the AS5600's)."""
    import time

    problems: list = []
    if not (power_up(arm, names, say, problems) and check_servos(arm, names, say, problems)):
        for p in problems:
            say("  - " + p)
        return 1
    for n in names:
        spec = arm.specs[n]
        cal = arm.cal.get(n)
        span = spec.upper_deg - spec.lower_deg
        arm.specs[n] = replace(spec, lower_deg=-span, upper_deg=span)  # unknown angle yet: allow jogging in a "here = 0" frame
        try:
            cal.sign, cal.zero_ticks, cal.ratio_used = 1.0, 0, spec.ratio
            arm.offset[n] = float(arm.raw(n))
            arm.torque_on([n])
            say(f"\n{n.upper()}: first which way it turns. It moves 3 deg now.")
            e0 = arm.box.encoder(spec.encoder) if (arm.box is not None and spec.encoder) else None
            move(arm, {n: 3.0})
            e1 = arm.box.encoder(spec.encoder) if (arm.box is not None and spec.encoder) else None
            ans = ask(f"  Did it move the way that {spec.word_plus}? y / n / x = it did not move: ").strip().lower()
            if ans.startswith("x"):
                say(f"  {n} did not move: check the gear/belt and the torque cap ({arm.torque_cap_pct(n):g} %).")
                return 1
            if ans.startswith("n"):
                cal.sign = -1.0
                arm.offset[n] = float(arm.raw(n))
                arm.goal_deg[n] = 0.0
            else:
                arm.goal_deg[n] = 3.0
            if e0 is not None and e1 is not None:
                de = (e1 - e0 + 180) % 360 - 180
                joint_moved = 3.0 if cal.sign > 0 else -3.0
                cal.encoder_sign = 1.0 if de * joint_moved > 0 else -1.0  # the joint really moved joint_moved
                say(f"  AS5600 moved {de:+.1f} deg for 3 deg of joint" + ("" if abs(abs(de) - 3) < 1 else "  CHECK: should be about 3 (wrong ratio, or the magnet is on the servo side?)"))
            say(f"  Now jog the {n} to its ZERO mark. Type a move in joint degrees (+5, -1, +0.2), ENTER repeats the last one, "
                "'done' when the marks line up.")  # fmt: skip
            last = 0.0
            while True:
                a = ask(f"  {n} at {arm.goal_deg[n]:+.1f} from start> ").strip().lower()
                if a in ("done", "d"):
                    break
                if a in ("q", "quit"):
                    say("  stopped, nothing saved")
                    return 1
                try:
                    step = float(a) if a else last
                except ValueError:
                    continue
                step = max(-20.0, min(20.0, step))
                last = step
                target = arm.goal_deg[n] + step
                try:
                    move(arm, {n: max(-span, min(span, target))})
                except MotionStopped as e:
                    say(f"  stopped: {e}")
            raw = arm.raw(n)
            cal.zero_ticks = int(raw % ft.TICKS_PER_TURN)
            if spec.encoder and arm.box is not None:
                v = arm.box.encoder(spec.encoder)
                cal.encoder_zero_deg = v
                say(f"  AS5600 at zero: {v:.1f} deg" if v is not None else "  AS5600: no reading, zero not stored")
            cal.calibrated = time.strftime("%Y-%m-%d")
            arm.offset[n] = raw
            arm.goal_deg[n] = 0.0
            say(f"  {n}: zero stored (servo {cal.zero_ticks} of 4096, sign {cal.sign:+.0f})")
        except MotionStopped as e:
            say(f"  stopped: {e}")
            return 1
        finally:
            arm.specs[n] = spec
    if save:
        say(f"\nSaved {arm.cal.save()}")
    return 0


# ---------------------------------------------------------------- the whole start-up


def startup(arm: Arm, names, ask=input, say=print, bench: bool = False, assume: dict | None = None,
            relay_wired: bool = True, log_folder=None) -> int:  # fmt: skip
    problems: list = []
    log = Log("startup", "+".join(names) if len(names) < 6 else "arm", arm.clock, log_folder)

    def fail(step: str) -> int:
        say(f"\nSTOPPED at {step}. Fix these first:")
        for p in problems:
            say("  - " + p)
        arm.torque_off(names)
        log.finish(False, stopped_at=step, problems=problems)
        log_event("startup_fail", step=step, problems=problems, joints=list(names))
        return 1

    if arm.box is None:
        say("No safety box: steps 3 and 4 are skipped. Your only stop is the power switch: keep a hand on it.")
        if not yes(ask("Type 'yes' when your hand is on the servo power switch: ")):
            return fail("start")

    say("\nSTEP 1 of 7: power")
    if not power_up(arm, names, say, problems):
        return fail("STEP 1 power")

    say("\nSTEP 2 of 7: each servo, one at a time (torque stays off)")
    if not check_servos(arm, names, say, problems):
        return fail("STEP 2 servos")

    say("\nSTEP 3 of 7: sensors")
    if arm.box is None:
        say("  skipped (no safety box)")
    else:
        check_sensors(arm, names, say, problems, bench)
        if problems:
            return fail("STEP 3 sensors")

    say("\nSTEP 4 of 7: stop button")
    if arm.box is None:
        say("  skipped (no safety box)")
    elif not check_stop_button(arm, names, ask, say, problems, relay_wired):
        return fail("STEP 4 stop button")

    say("\nSTEP 5 of 7: find each joint's angle (before any torque)")
    uncal = [n for n in names if arm.cal.get(n).zero_ticks is None]
    if uncal:
        say(f"  not calibrated yet: {', '.join(uncal)}")
        if not yes(ask("  Calibrate them now (jog each to its zero mark)? yes / no: ")) or calibrate(arm, uncal, ask, say) != 0:
            problems.append(f"not calibrated: {', '.join(uncal)}")
            return fail("STEP 5 angles")
        assume = {**(assume or {}), **{n: 0.0 for n in uncal}}  # they were just left on their zero mark
    if not find_angles(arm, names, ask, say, problems, assume):
        return fail("STEP 5 angles")

    say("\nSTEP 6 of 7: torque on, then each joint 5 deg and back")
    arm.torque_on(names)
    start = {n: arm.goal_deg[n] for n in names}
    flipped = []
    try:
        for n in names:
            s = arm.specs[n]
            q = start[n]
            step = 5.0 if q + 5.0 <= s.upper_deg - 2 else -5.0
            enc0 = arm.encoder_deg(n)
            # encoder check off for this one move: a wrong sign would trip it, and we want to say so plainly below
            move(arm, {n: q + step}, log=log, watch=Watch(arm, [n], log, check_encoder=False))
            moved = arm.joint_deg(n) - q
            enc1 = arm.encoder_deg(n)
            if enc0 is not None and enc1 is not None and (enc1 - enc0) * step < 0 and abs(enc1 - enc0) > 2:
                say(f"  {n}: the AS5600 moved {enc1 - enc0:+.1f} deg the OTHER way: the stored direction is wrong.")
                move(arm, {n: q}, log=log, watch=Watch(arm, [n], log, check_encoder=False))
                flipped.append(n)
                continue
            way = s.word_plus if step > 0 else "goes the other way from: " + s.word_plus
            extra = f", AS5600 {enc1 - enc0:+.1f}" if enc0 is not None and enc1 is not None else ""
            say(f"  {n}: asked {step:+.0f} deg, servo says {moved:+.1f}{extra}. It should have: {way}.")
            ans = ask("  Right way? y / n = the other way / x = it did not move: ").strip().lower()
            move(arm, {n: q}, log=log)
            if ans.startswith("n"):
                flipped.append(n)
            elif ans.startswith("x") or abs(moved - step) > 1.5:
                problems.append(f"{n}: asked {step:+.0f} deg, moved {moved:+.1f} (answer '{ans}')")
    except MotionStopped as e:
        problems.append(str(e))
        return fail("STEP 6 directions")
    if flipped:
        for n in flipped:
            c = arm.cal.get(n)
            c.sign = -c.sign
        arm.cal.save()
        problems.append(f"direction flipped and saved for {', '.join(flipped)}: run startup again (every joint should then be 'y')")
        return fail("STEP 6 directions")
    if problems:
        return fail("STEP 6 directions")

    say("\nSTEP 7 of 7: first slow move")
    try:
        if set(names) >= set(READY_POSE):
            if not yes(ask("  The arm goes slowly to the ready pose and back. Clear the space around it, then type 'yes': ")):
                say("  skipped")
            else:
                for n in names:  # one joint at a time, base first
                    move(arm, {n: READY_POSE[n]}, log=log)
                ask("  In the ready pose. Look it over, then press ENTER to go back. ")
                for n in reversed(names):
                    move(arm, {n: start[n]}, log=log)
        else:
            for n in names:
                s = arm.specs[n]
                lo, hi = max(s.lower_deg + 2, start[n] - 15), min(s.upper_deg - 2, start[n] + 15)
                if not yes(ask(f"  {n} sweeps slowly {lo:.0f} .. {hi:.0f} deg twice. Type 'yes': ")):
                    continue
                for _ in range(2):
                    move(arm, {n: hi}, log=log)
                    move(arm, {n: lo}, log=log)
                move(arm, {n: start[n]}, log=log)
    except MotionStopped as e:
        problems.append(str(e))
        return fail("STEP 7 first move")

    say("\nALL 7 STEPS PASSED.")
    say(f"Log: {log.csv_path}")
    log.finish(True, joints=list(names), angles_deg={n: arm.goal_deg[n] for n in names})
    log_event("startup_pass", joints=list(names), box=arm.box.hello() if arm.box is not None else None)
    ans = ask("Torque off now? The geared joints do not fall (the gears hold them), the wrist and roll can sag. "
              "Hold the hand, then ENTER = torque off, 'keep' = leave it holding: ").strip().lower()  # fmt: skip
    if ans != "keep":
        arm.torque_off(names)
    return 0


def first_move(arm: Arm, names, ask=input, say=print, assume: dict | None = None, log_folder=None) -> int:
    """Stage 6: the whole arm, one joint at a time to the ready pose, then back in reverse order."""
    problems = prepare(arm, names, ask, say, assume)
    if problems:
        for p in problems:
            say("  - " + p)
        arm.torque_off(names)
        return 1
    log = Log("first-move", "+".join(names) if len(names) < 6 else "arm", arm.clock, log_folder)
    start = {n: arm.goal_deg[n] for n in names}
    try:
        for n in names:
            target = READY_POSE.get(n, start[n])
            if not yes(ask(f"  {n}: {start[n]:.0f} -> {target:.0f} deg at {arm.specs[n].first_speed_deg_s:g} deg/s. Type 'yes': ")):
                continue
            st = move(arm, {n: target}, log=log)
            say(f"    done in {st.seconds:.1f} s, max load {st.max_load_pct:.0f} %, max lag {st.max_lag_deg:.2f} deg")
        ask("  Ready pose. Press ENTER to go back, one joint at a time. ")
        for n in reversed(names):
            move(arm, {n: start[n]}, log=log)
    except MotionStopped as e:
        say(f"  stopped: {e}")
        log.finish(False, stopped=str(e))
        return 1
    log.finish(True, joints=list(names))
    say(f"PASS  log {log.csv_path.name}")
    return 0
