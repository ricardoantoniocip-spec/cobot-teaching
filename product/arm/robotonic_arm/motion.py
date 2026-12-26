"""Slow, watched joint moves, and the CSV log every test writes.

Every move: a smooth (cosine) profile no faster than the joint's speed cap, the servo's own speed cap set behind it,
and these checks on every control tick. Any one of them holds the arm where it is and raises MotionStopped:
  - the stop chain is open (safety box ESTOP) or Ctrl-C
  - the joint lags its goal by more than LAG_DEG for LAG_S (blocked, or the torque cap is too low for the load)
  - the servo load sits at its torque cap for CAP_S
  - the servo and the AS5600 disagree by more than ENC_DEG (belt skipped a tooth, loose magnet, gear backlash)
  - a servo reports a fault (Status) or is hotter than HOT_C
"""

from __future__ import annotations

import csv
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

from .arm import Arm
from .config import LOG_DIR
from .events import log_event
from .feetech import status_errors

LAG_DEG, LAG_S = 3.0, 0.5
CAP_FRACTION, CAP_S = 0.95, 0.6
ENC_DEG = 3.0
HOT_C = 60
SETTLE_DEG, SETTLE_S = 0.5, 2.0

COLUMNS = ["t_s", "joint", "goal_deg", "servo_deg", "encoder_deg", "load_pct", "current_ma", "temp_c", "volts", "estop"]


class MotionStopped(Exception):
    pass


class Log:
    """product/arm/logs/YYYYMMDD-HHMMSS-<test>-<joint>.csv plus a -summary.json (written by finish())."""

    def __init__(self, test: str, joint: str, clock, folder: Path | None = None):
        folder = Path(folder) if folder else LOG_DIR
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.csv_path = folder / f"{stamp}-{test}-{joint}.csv"
        self.summary_path = folder / f"{stamp}-{test}-{joint}-summary.json"
        self.test, self.joint, self.clock = test, joint, clock
        self.t0 = clock.now()
        self._f = self.csv_path.open("w", newline="")
        self._w = csv.writer(self._f)
        self._w.writerow(COLUMNS)
        self.rows = 0

    def row(self, joint, goal, servo, enc, tel=None, estop=None, t=None):
        t = (self.clock.now() if t is None else t) - self.t0
        f = lambda v, n=2: "" if v is None else f"{v:.{n}f}"  # noqa: E731
        self._w.writerow([f"{t:.3f}", joint, f(goal), f(servo), f(enc),
                          f(tel.load_pct if tel else None, 1), f(tel.current_ma if tel else None, 0),
                          tel.temp_c if tel else "", f(tel.volts if tel else None, 1), "" if estop is None else int(estop)])  # fmt: skip
        self.rows += 1

    def finish(self, passed: bool, **summary) -> Path:
        self._f.close()
        out = {"test": self.test, "joint": self.joint, "passed": bool(passed), "csv": self.csv_path.name, "rows": self.rows,
               "date": time.strftime("%Y-%m-%d %H:%M:%S"), **summary}  # fmt: skip
        self.summary_path.write_text(json.dumps(out, indent=2, default=float))
        return self.summary_path


@dataclass
class MoveStats:
    max_lag_deg: float = 0.0
    max_load_pct: float = 0.0
    max_current_ma: float = 0.0
    max_temp_c: int = 0
    max_enc_diff_deg: float = 0.0
    seconds: float = 0.0
    per_joint: dict = field(default_factory=dict)


class Watch:
    """The per-tick checks, with timers for the 'for this long' rules."""

    def __init__(self, arm: Arm, names, log: Log | None = None, check_encoder: bool = True, cap_check: bool = True, lag_check: bool = True):
        self.arm, self.names, self.log = arm, list(names), log
        self.check_encoder, self.cap_check, self.lag_check = check_encoder, cap_check, lag_check
        self.lag_since: dict[str, float | None] = {n: None for n in names}
        self.cap_since: dict[str, float | None] = {n: None for n in names}
        self.stats = MoveStats()

    def tick(self, goals: dict[str, float]) -> dict[str, float]:
        arm, now = self.arm, self.arm.clock.now()
        box = arm.box
        estop = box.estop() if box is not None else None
        if estop:
            self.stop("the stop button (or hand stop) was pressed", "estop")
        if box is not None and hasattr(box, "clamp") and box.clamp() is False:
            self.stop("the clamp switch says the base is not clamped", "clamp_open")
        pos = {}
        for n in self.names:
            tel = arm.telemetry(n)
            deg = arm.joint_deg(n, tel.raw)
            pos[n] = deg
            enc = arm.encoder_deg(n)
            goal = goals.get(n, arm.goal_deg.get(n, deg))
            lag = abs(goal - deg)
            st = self.stats
            st.max_lag_deg = max(st.max_lag_deg, lag)
            st.max_load_pct = max(st.max_load_pct, abs(tel.load_pct))
            st.max_current_ma = max(st.max_current_ma, tel.current_ma)
            st.max_temp_c = max(st.max_temp_c, tel.temp_c)
            pj = st.per_joint.setdefault(n, {"max_lag_deg": 0.0, "max_load_pct": 0.0, "max_enc_diff_deg": 0.0})
            pj["max_lag_deg"] = max(pj["max_lag_deg"], lag)
            pj["max_load_pct"] = max(pj["max_load_pct"], abs(tel.load_pct))
            if self.log:
                self.log.row(n, goal, deg, enc, tel, estop, t=now)
            errs = status_errors(tel.status)
            if errs:
                self.stop(f"{n}: servo reports {', '.join(errs)}", "servo_fault")
            if tel.temp_c > HOT_C:
                self.stop(f"{n}: servo at {tel.temp_c} C (limit {HOT_C})", "servo_hot")
            if self.lag_check and lag > LAG_DEG:
                self.lag_since[n] = self.lag_since[n] if self.lag_since[n] is not None else now
                if now - self.lag_since[n] > LAG_S:
                    self.stop(f"{n}: {lag:.1f} deg behind its goal for {LAG_S} s. Something blocks it, or the torque cap "
                              f"({arm.torque_cap_pct(n):g} %) is too low for the load. Load now {tel.load_pct:.0f} %.", "lag")  # fmt: skip
            else:
                self.lag_since[n] = None
            cap = arm.torque_cap_pct(n)
            if self.cap_check and abs(tel.load_pct) >= CAP_FRACTION * cap:
                self.cap_since[n] = self.cap_since[n] if self.cap_since[n] is not None else now
                if now - self.cap_since[n] > CAP_S:
                    self.stop(f"{n}: working at its torque cap ({tel.load_pct:.0f} of {cap:g} %) for {CAP_S} s", "cap_trip")
            else:
                self.cap_since[n] = None
            if enc is not None:
                diff = abs(enc - deg)
                st.max_enc_diff_deg = max(st.max_enc_diff_deg, diff)
                pj["max_enc_diff_deg"] = max(pj["max_enc_diff_deg"], diff)
                if self.check_encoder and diff > ENC_DEG:
                    self.stop(f"{n}: servo says {deg:.1f} deg, the AS5600 says {enc:.1f}. Belt skipped, gear slipped or magnet loose.", "encoder_mismatch")
        return pos

    def stop(self, reason: str, kind: str = "motion_stop"):
        self.arm.hold(self.names)
        log_event(kind, reason=reason, joints=self.names, goal_deg=dict(self.arm.goal_deg))
        raise MotionStopped(reason)


def move(arm: Arm, targets: dict[str, float], speed_deg_s: float | dict | None = None, log: Log | None = None,
         hz: float = 50.0, watch: Watch | None = None) -> MoveStats:  # fmt: skip
    """Move the given joints together to `targets` (degrees), at most `speed_deg_s` each (default: first_speed)."""
    names = list(targets)
    watch = watch or Watch(arm, names, log)
    start = {n: arm.goal_deg.get(n, arm.joint_deg(n)) for n in names}
    for n, t in targets.items():
        s = arm.specs[n]
        if not s.lower_deg <= t <= s.upper_deg:
            raise ValueError(f"{n}: target {t:g} outside {s.lower_deg:g}..{s.upper_deg:g}")

    def cap(n):
        v = speed_deg_s.get(n) if isinstance(speed_deg_s, dict) else speed_deg_s
        return min(v or arm.specs[n].first_speed_deg_s, arm.specs[n].max_speed_deg_s)

    # cosine profile: peak speed = pi/2 x average, so stretch the time to keep the PEAK under the cap
    T = max([math.pi / 2 * abs(targets[n] - start[n]) / cap(n) for n in names] + [0.3])
    for n in names:
        arm.set_servo_speed(n, max(math.pi / 2 * abs(targets[n] - start[n]) / T, 1.0))
    t0 = arm.clock.now()
    try:
        k = 0
        while True:
            k += 1
            t = min(k / hz, T)
            sfrac = 0.5 - 0.5 * math.cos(math.pi * t / T)
            goals = {n: start[n] + (targets[n] - start[n]) * sfrac for n in names}
            arm.command(goals)
            arm.clock.sleep(1.0 / hz)
            watch.tick(goals)
            if t >= T:
                break
        settle_end = arm.clock.now() + SETTLE_S
        while arm.clock.now() < settle_end:
            pos = watch.tick(targets)
            if all(abs(pos[n] - targets[n]) < SETTLE_DEG for n in names):
                break
            arm.clock.sleep(1.0 / hz)
    except KeyboardInterrupt:
        arm.hold(names)
        log_event("ctrl_c", joints=names)
        raise MotionStopped("Ctrl-C") from None
    watch.stats.seconds = arm.clock.now() - t0
    return watch.stats
