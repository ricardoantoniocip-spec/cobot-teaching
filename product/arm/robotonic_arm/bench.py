"""Bench tests for one joint (build book stages 1A, 1B, 2, 5) and the box check (stage 3).

    python -m robotonic_arm bench <test> --port COM6 --box COM5 --joints shoulder [--ratio 7]

ratio       servo turns against the AS5600 over a 40 deg stroke -> measured gear ratio (pass: within 2 %)
backlash    approach the same point from both sides, the AS5600 tells the play (pass: under --max-deg, default 1.0)
sweep       no-load sweep --from/--to, --cycles times, logging load, current and temperature (pass: no stop, under 50 C)
hold        hold --deg for --minutes, log at 2 Hz (pass: drift < 0.5 deg, no fault, under 60 C)
sag         hold --deg, cut servo power, log the AS5600 at 50 Hz for --seconds (pass: sag < --max-deg, default 2)
torque-cap  push into a fixed block: the load must flatten at the cap (pass: peak <= cap + 5 points)
stop        pull the hand stop during a move: distance from the stop signal to standstill (pass: < --max-deg, default 2)
endurance   --cycles between --from and --to at --speed, backlash every 50 cycles (pass: all cycles, backlash grows < 0.5)
grip-force  close the gripper on a part: load at the cap -> estimated thumb torque (pass: <= 0.5 N m)
box-check   no servos: relay self-test and read-back, stop chain, off-delay, watchdog, rails (stage 3)

Every test writes product/arm/logs/<stamp>-<test>-<joint>.csv and -summary.json.
UNTESTED ON HARDWARE: logic tested against the fake servos in robotonic_arm.fake.
"""

from __future__ import annotations

import math

from .arm import Arm
from .config import STALL_NM, RATED_NM
from .motion import Log, MotionStopped, Watch, move
from .events import log_event
from .startup import note, prepare, wait_until, yes

GEAR_EFFICIENCY = 0.8  # printed planetary + belt, a guess until the torque-cap test measures it


def joint_torque_nm(arm: Arm, name: str, load_pct: float) -> float:
    s = arm.specs[name]
    return abs(load_pct) / 100 * STALL_NM[s.model] * s.ratio * GEAR_EFFICIENCY


def _range(arm, n, args, default_span=30.0):
    s = arm.specs[n]
    lo = args.get("from")
    hi = args.get("to")
    q = arm.goal_deg[n]
    lo = max(s.lower_deg + 1, q - default_span) if lo is None else lo
    hi = min(s.upper_deg - 1, q + default_span) if hi is None else hi
    return float(lo), float(hi)


def _need_encoder(arm, n, say):
    if arm.encoder_deg(n) is None:
        say(f"  {n}: this test needs the AS5600 on the joint (and the box). None found.")
        return False
    return True


def _enc_avg(arm, n, k=10):
    vals = []
    for _ in range(k):
        v = arm.encoder_deg(n)
        if v is not None:
            vals.append(v)
        arm.clock.sleep(0.02)
    return sum(vals) / len(vals) if vals else None


# ---------------------------------------------------------------- tests


def t_ratio(arm, n, args, log, ask, say):
    if not _need_encoder(arm, n, say):
        return False, {}
    q = arm.goal_deg[n]
    s = arm.specs[n]
    a, b = max(s.lower_deg + 2, q - 20), min(s.upper_deg - 2, q + 20)
    move(arm, {n: a}, log=log)
    sa, ea = arm.joint_deg(n), _enc_avg(arm, n)
    move(arm, {n: b}, log=log)
    sb, eb = arm.joint_deg(n), _enc_avg(arm, n)
    move(arm, {n: q}, log=log)
    servo_turns = (sb - sa) * s.ratio / 360
    measured = s.ratio * (sb - sa) / (eb - ea)
    err = (measured - s.ratio) / s.ratio * 100
    say(f"  servo turned {servo_turns:.2f} turns, joint (AS5600) moved {eb - ea:.2f} deg -> ratio 1:{measured:.3f} (expected 1:{s.ratio:g}, {err:+.1f} %)")
    arm.cal.get(n).ratio_measured = round(measured, 4)
    arm.cal.save()
    return abs(err) < 2.0, {"ratio_expected": s.ratio, "ratio_measured": measured, "error_pct": err, "servo_turns": servo_turns}


def _backlash_at(arm, n, p, log, approach=5.0):
    move(arm, {n: p + approach}, log=log)
    move(arm, {n: p}, log=log)
    e_from_above = _enc_avg(arm, n)
    move(arm, {n: p - approach}, log=log)
    move(arm, {n: p}, log=log)
    e_from_below = _enc_avg(arm, n)
    return abs(e_from_above - e_from_below)


def t_backlash(arm, n, args, log, ask, say):
    if not _need_encoder(arm, n, say):
        return False, {}
    s = arm.specs[n]
    q = max(s.lower_deg + 6, min(s.upper_deg - 6, arm.goal_deg[n]))
    bl = _backlash_at(arm, n, q, log)
    limit = args.get("max_deg") or 1.0
    say(f"  backlash at {q:.0f} deg: {bl:.2f} deg at the joint (limit {limit:g})")
    return bl < limit, {"backlash_deg": bl, "at_deg": q, "limit_deg": limit}


def t_sweep(arm, n, args, log, ask, say):
    lo, hi = _range(arm, n, args)
    cycles = int(args.get("cycles") or 3)
    q = arm.goal_deg[n]
    w = Watch(arm, [n], log)
    for _ in range(cycles):
        move(arm, {n: hi}, args.get("speed"), watch=w)
        move(arm, {n: lo}, args.get("speed"), watch=w)
    move(arm, {n: q}, args.get("speed"), watch=w)
    st = w.stats
    say(f"  {cycles} sweeps {lo:.0f}..{hi:.0f} deg: max load {st.max_load_pct:.0f} %, max current {st.max_current_ma:.0f} mA, "
        f"max {st.max_temp_c} C, max lag {st.max_lag_deg:.2f} deg")  # fmt: skip
    return st.max_temp_c < 50, {"from_deg": lo, "to_deg": hi, "cycles": cycles, "max_load_pct": st.max_load_pct,
                                "max_current_ma": st.max_current_ma, "max_temp_c": st.max_temp_c, "max_lag_deg": st.max_lag_deg}  # fmt: skip


def t_hold(arm, n, args, log, ask, say):
    deg = float(args.get("deg") if args.get("deg") is not None else arm.goal_deg[n])
    minutes = float(args.get("minutes") or 5)
    move(arm, {n: deg}, log=log)
    if not yes(ask(f"  Hang the test load now if the test needs one, then type 'yes' to hold {deg:g} deg for {minutes:g} min: ")):
        return False, {"skipped": True}
    w = Watch(arm, [n], log, check_encoder=True)
    s0, e0 = arm.joint_deg(n), arm.encoder_deg(n)
    end = arm.clock.now() + minutes * 60
    while arm.clock.now() < end:
        w.tick({n: deg})
        arm.clock.sleep(0.5)
    s1, e1 = arm.joint_deg(n), arm.encoder_deg(n)
    drift = abs((e1 - e0) if e0 is not None and e1 is not None else (s1 - s0))
    st = w.stats
    tq = joint_torque_nm(arm, n, st.max_load_pct)
    say(f"  held {minutes:g} min: drift {drift:.2f} deg, max load {st.max_load_pct:.0f} % (~{tq:.1f} N m at the joint), max {st.max_temp_c} C")
    return drift < 0.5 and st.max_temp_c < 60, {"deg": deg, "minutes": minutes, "drift_deg": drift, "max_load_pct": st.max_load_pct,
                                                 "joint_torque_nm_est": tq, "max_temp_c": st.max_temp_c}  # fmt: skip


def t_sag(arm, n, args, log, ask, say):
    if arm.box is None or not _need_encoder(arm, n, say):
        say("  sag needs the box (it cuts the power and reads the AS5600 at 50 Hz)")
        return False, {}
    deg = float(args.get("deg") if args.get("deg") is not None else arm.goal_deg[n])
    seconds = float(args.get("seconds") or 60)
    move(arm, {n: deg}, log=log)
    if not yes(ask(f"  At {deg:g} deg with the test load on. Type 'yes' to cut servo power and log {seconds:g} s: ")):
        return False, {"skipped": True}
    arm.box.start_recording()
    e0 = arm.encoder_deg(n)
    arm.box.off()
    arm.clock.sleep(seconds)
    rec = arm.box.stop_recording()
    enc_name = arm.specs[n].encoder
    c = arm.cal.get(n)
    t0 = rec[0][0] if rec else 0
    vals = []
    for t, enc, estop, relay in rec:
        v = enc.get(enc_name)
        if v is not None and not math.isnan(v):
            j = (c.encoder_sign * (v - c.encoder_zero_deg) + 180) % 360 - 180
            vals.append(j)
            log.row(n, deg, None, j, None, estop, t=log.t0 + (t - t0))
    sag = max(abs(v - e0) for v in vals) if vals else float("nan")
    limit = args.get("max_deg") or 2.0
    say(f"  power off {seconds:g} s: the joint moved at most {sag:.2f} deg ({len(vals)} AS5600 samples). Limit {limit:g}.")
    say("  Power is still off. Run startup (or the next test) to switch it back on: it reads the AS5600 before torque.")
    arm.offset.pop(n, None)
    return sag < limit, {"deg": deg, "seconds": seconds, "sag_deg": sag, "samples": len(vals), "limit_deg": limit}


def t_torque_cap(arm, n, args, log, ask, say):
    s = arm.specs[n]
    cap = arm.torque_cap_pct(n)
    step = float(args.get("deg") or 8.0)
    if not yes(ask(f"  Fix a solid block {step / 2:g}-{step:g} deg on the + side of the {n} (it {s.word_plus}). Type 'yes': ")):
        return False, {"skipped": True}
    q = arm.goal_deg[n]
    w = Watch(arm, [n], log, cap_check=False, lag_check=False)  # it is SUPPOSED to lag and sit at the cap here
    try:
        move(arm, {n: min(s.upper_deg, q + step)}, watch=w)
        t_end = arm.clock.now() + 2.0
        while arm.clock.now() < t_end:
            w.tick({n: min(s.upper_deg, q + step)})
            arm.clock.sleep(0.02)
    finally:
        arm.hold([n])
    peak = w.stats.max_load_pct
    move(arm, {n: q}, log=log)
    tq = joint_torque_nm(arm, n, peak)
    say(f"  peak load {peak:.0f} % against a cap of {cap:g} % -> about {tq:.1f} N m at the joint "
        f"(servo rated {RATED_NM[s.model]} N m x 1:{s.ratio:g})")  # fmt: skip
    return peak <= cap + 5, {"cap_pct": cap, "peak_load_pct": peak, "joint_torque_nm_est": tq}


def t_stop(arm, n, args, log, ask, say):
    if arm.box is None:
        say("  stop needs the box (it sees the hand stop)")
        return False, {}
    lo, hi = _range(arm, n, args)
    speed = args.get("speed") or arm.specs[n].first_speed_deg_s
    move(arm, {n: lo}, log=log)
    ask(f"  The {n} now moves {lo:.0f} -> {hi:.0f} deg at {speed:g} deg/s. Press ENTER, then PULL THE HAND STOP during the move. ")
    note(arm.box, "press-stop")
    arm.box.start_recording()
    at_stop = None
    try:
        move(arm, {n: hi}, speed, log=log)
        say("  the move finished before the stop: try again and pull earlier")
    except MotionStopped as e:
        say(f"  stopped: {e}")
    arm.clock.sleep(1.5)
    rec = arm.box.stop_recording()
    c, enc_name = arm.cal.get(n), arm.specs[n].encoder
    js = [(t, (c.encoder_sign * (enc[enc_name] - c.encoder_zero_deg) + 180) % 360 - 180, es) for t, enc, es, _ in rec
          if enc_name and enc.get(enc_name) is not None and c.encoder_zero_deg is not None]  # fmt: skip
    for t, j, es in js:
        if es and at_stop is None:
            at_stop = (t, j)
    if at_stop is None or not js:
        return False, {"error": "no stop seen in the AS5600 log"}
    final = js[-1][1]
    dist = abs(final - at_stop[1])
    limit = args.get("max_deg") or 2.0
    say(f"  from the stop signal to standstill: {dist:.2f} deg (limit {limit:g})")
    ask("  Release the stop, then press ENTER. ")
    note(arm.box, "release-stop")
    wait_until(arm.clock, lambda: not arm.box.estop(), 15)
    arm.offset.pop(n, None)
    return dist < limit, {"speed_deg_s": speed, "stop_distance_deg": dist, "limit_deg": limit}


def t_endurance(arm, n, args, log, ask, say):
    lo, hi = _range(arm, n, args)
    cycles = int(args.get("cycles") or 500)
    speed = args.get("speed") or 15.0
    has_enc = arm.encoder_deg(n) is not None
    w = Watch(arm, [n], None)
    bl = []
    done = 0
    try:
        for i in range(cycles):
            move(arm, {n: hi}, speed, watch=w)
            move(arm, {n: lo}, speed, watch=w)
            done = i + 1
            if has_enc and (i % 50 == 0 or i == cycles - 1):
                mid = (lo + hi) / 2
                bl.append((done, _backlash_at(arm, n, mid, None)))
                tel = arm.telemetry(n)
                log.row(n, mid, arm.joint_deg(n), arm.encoder_deg(n), tel)
                say(f"  cycle {done}: backlash {bl[-1][1]:.2f} deg, {tel.temp_c} C")
    except MotionStopped as e:
        say(f"  stopped after {done} cycles: {e}")
    growth = (bl[-1][1] - bl[0][1]) if len(bl) > 1 else 0.0
    st = w.stats
    say(f"  {done}/{cycles} cycles {lo:.0f}..{hi:.0f} deg at {speed:g} deg/s, backlash growth {growth:+.2f} deg, max {st.max_temp_c} C")
    return done == cycles and growth < 0.5, {"cycles_done": done, "cycles": cycles, "backlash_log": bl, "backlash_growth_deg": growth,
                                             "max_temp_c": st.max_temp_c, "max_load_pct": st.max_load_pct}  # fmt: skip


def t_grip_force(arm, n, args, log, ask, say):
    if n != "grip":
        say("  grip-force is for --joints grip")
        return False, {}
    if not yes(ask("  Put a firm part (or a kitchen scale pad) between the fingers. Type 'yes' to close on it: ")):
        return False, {"skipped": True}
    w = Watch(arm, [n], log, cap_check=False, lag_check=False)
    try:
        move(arm, {n: 0.0}, watch=w)
        t_end = arm.clock.now() + 2.0
        while arm.clock.now() < t_end:
            w.tick({n: 0.0})
            arm.clock.sleep(0.02)
    finally:
        arm.hold([n])
    peak = w.stats.max_load_pct
    s = arm.specs[n]
    tq = abs(peak) / 100 * STALL_NM[s.model] * s.ratio  # spur gears: efficiency ~1
    ans = ask("  If you used a scale, type what it shows in grams (ENTER to skip): ").strip()
    move(arm, {n: 30.0}, log=log)
    say(f"  peak load {peak:.0f} % -> about {tq:.2f} N m at the thumb (cap 0.5)")
    return tq <= 0.55, {"peak_load_pct": peak, "thumb_torque_nm_est": tq, "scale_g": ans or None}


TESTS = {"ratio": t_ratio, "backlash": t_backlash, "sweep": t_sweep, "hold": t_hold, "sag": t_sag, "torque-cap": t_torque_cap,
         "stop": t_stop, "endurance": t_endurance, "grip-force": t_grip_force}  # fmt: skip


def run(test: str, arm: Arm, names, args: dict, ask=input, say=print, assume=None, log_folder=None) -> int:
    if len(names) != 1:
        say("A bench test works on one joint: add --joints shoulder (or elbow, wrist, yaw, roll, grip).")
        return 2
    n = names[0]
    say(f"{test} test on the {n} (1:{arm.specs[n].ratio:g})")
    problems = prepare(arm, names, ask, say, assume)
    if problems:
        for p in problems:
            say("  - " + p)
        return 1
    log = Log(test, n, arm.clock, log_folder)
    try:
        passed, summary = TESTS[test](arm, n, args, log, ask, say)
    except MotionStopped as e:
        say(f"  stopped: {e}")
        passed, summary = False, {"stopped": str(e)}
    path = log.finish(passed, ratio=arm.specs[n].ratio, torque_cap_pct=arm.torque_cap_pct(n), **summary)
    log_event("bench", test=test, joint=n, passed=passed, summary=path.name)
    say(f"{'PASS' if passed else 'FAIL'}  log {log.csv_path.name}, summary {path.name}")
    return 0 if passed else 1


# ---------------------------------------------------------------- stage 3: the box with no servos


def box_check(box, clock, ask=input, say=print, log_folder=None) -> int:
    results = {}
    say(f"box: {box.hello() or 'NO HELLO (wrong port, or the sketch is not running)'}")
    results["hello"] = box.hello() is not None
    if box.estop():
        ask("The stop chain is open: release the e-stop and plug the hand stop in, then press ENTER. ")
        note(box, "release-stop")
        wait_until(clock, lambda: not box.estop(), 15)
    box.arm()
    wait_until(clock, lambda: box.selftest() is not None, 2.0)
    st = box.selftest()
    results["selftest"] = "no answer" if st is None else ("pass" if st[0] else st[1])
    say(f"relay self-test: {results['selftest']}")
    results["relay_on"] = wait_until(clock, lambda: box.relay(), 2.0)
    results["readback_on"] = wait_until(clock, lambda: box.feedback(), 1.0)
    say(f"ARM -> relay {'ON' if results['relay_on'] else 'did NOT switch on'}, read-back {'confirms' if results['readback_on'] else 'does NOT confirm'}")
    rails = box.rails()
    if rails and any(rails):
        say(f"rails: 24 V in {rails[0]:.1f}, 12 V {rails[1]:.1f}, 7.4 V {rails[2]:.1f}")
        results["rails"] = rails
        results["rails_ok"] = 22 <= rails[0] <= 26 and 11.4 <= rails[1] <= 12.6 and 7.0 <= rails[2] <= 7.8
    for which in ("e-stop", "hand stop (pull the plug)"):
        ask(f"Press ENTER, then open the {which} within 15 s. ")
        note(box, "press-stop")
        t0 = clock.now()
        seen = wait_until(clock, lambda: box.estop(), 15, dt=0.01)
        t_seen = clock.now()
        dropped = wait_until(clock, lambda: not box.relay(), 1.5, dt=0.01)
        delay = clock.now() - t_seen
        key = which.split()[0]
        results[f"{key}_seen"] = seen
        results[f"{key}_relay_off_s"] = round(delay, 3) if dropped else None
        say(f"  {which}: {'seen' if seen else 'NOT seen'}, relay off after {delay:.2f} s" if dropped else f"  {which}: relay did NOT drop")
        ask(f"Close the {which} again, then press ENTER. ")
        note(box, "release-stop")
        wait_until(clock, lambda: not box.estop(), 15)
        box.arm()
        wait_until(clock, lambda: box.relay(), 2.0)
        _ = t0
    box.stop_heartbeat()  # the laptop "hangs": the box must drop the relay on its own
    t0 = clock.now()
    dropped = wait_until(clock, lambda: not box.relay(), 1.0, dt=0.01)
    results["watchdog_off_s"] = round(clock.now() - t0, 3) if dropped else None
    say(f"watchdog: relay off {clock.now() - t0:.2f} s after the heartbeat stopped" if dropped else "watchdog: relay did NOT drop (check the sketch)")
    box.off()
    ok = (results["hello"] and results["selftest"] == "pass" and results["relay_on"] and results["readback_on"] and all(results.get(f"{k}_seen") for k in ("e-stop", "hand"))
          and all(results.get(f"{k}_relay_off_s") is not None and results[f"{k}_relay_off_s"] <= 0.8 for k in ("e-stop", "hand"))
          and results["watchdog_off_s"] is not None and results["watchdog_off_s"] <= 0.4 and results.get("rails_ok", True))  # fmt: skip
    log = Log("box-check", "box", clock, log_folder)
    path = log.finish(ok, **results)
    log_event("box_check", passed=ok, box=box.hello(), **results)
    say(f"{'PASS' if ok else 'FAIL'}  summary {path.name}  (relay must drop 0.4-0.8 s after a stop: the 0.5 s off-delay)")
    return 0 if ok else 1
