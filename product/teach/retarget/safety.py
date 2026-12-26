"""One safety path for every command that goes to the real SO-101.

Every program that moves the real arm gets it through `retarget.robot.connect`, and every move ends in
`robot.send_action(...)`. `connect` now wraps the LeRobot robot in a `GuardedRobot`, so this check runs
before every command, whoever sends it (replay, bringup, teach pendant, live mode, the assistant demo):

  stop  -> the arm holds where it is NOW (goal = measured position) and ignores new goals until someone
           calls `robot.reset()` and every sensor is "ok" again. The stop is latched: a hand that leaves the
           sensor's view does not restart the arm by itself.
  slow  -> every joint moves at most `slow_deg_s` (default 15 deg/s) towards the asked goal.
  ok    -> the command goes through, capped at `max_deg_s` (default 90 deg/s) so the arm never jumps to
           catch up after a slow spell.

What can say stop or slow (any number of these, the worst one wins):
  - the wrist distance sensor (retarget.tof.ToFReader): something too close, the ESP32's STOP button or NEAR
    line, or no new frame for 0.5 s (unplugged, crashed). No data counts as stop.
  - a StopLatch: the stop word, a key, a button on the laptop side. `latch.trip("stop word")`.
  - contact: a servo working harder than `load_stop_pct` of its full torque (Present_Load), e.g. the arm
    pushing on someone's hand. Off unless set.
  - an error inside a check is itself a stop (fail safe).

Torque limit: `apply_torque_limits` writes each servo's Torque_Limit (RAM, 0-100 % of full torque) after
connecting. The servo then cannot push harder than that, whatever goal it gets. RAM goes back to the
servo's own maximum when the power goes off, so `connect` writes it every time. The numbers come from the
twin: `python -m so101_sim torque-limits` works out what each joint needs to carry the arm and a cup, adds a
margin, and writes product/teach/so101_safety.json.

Settings (product/teach/so101_safety.json, all optional):
  {"torque_limit_pct": {"shoulder_lift": 70, ...}, "load_stop_pct": 60, "slow_deg_s": 15,
   "tof_port": "COM5", "stop_below_mm": 60, "slow_below_mm": 150,
   "button_only": false}   # true while the ESP32 has only the stop button (no distance sensor yet)
"""

from __future__ import annotations

import json
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

SAFETY_FILE = Path(__file__).resolve().parents[1] / "so101_safety.json"
ORDER = {"ok": 0, "slow": 1, "stop": 2}
ARM_MOTORS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")


@dataclass
class SafetyConfig:
    torque_limit_pct: dict[str, float] = field(default_factory=dict)  # motor -> % of full torque; missing = leave as is
    load_stop_pct: float | None = None  # stop when an arm servo's load is above this % (None = off)
    slow_deg_s: float = 15.0  # joint speed cap while "slow"
    max_deg_s: float = 90.0  # joint speed cap always: no runaway goal
    ramp_s: float = 1.0  # after a slow spell the cap rises back from slow_deg_s to max_deg_s over this time
    tof_port: str | None = None  # wrist distance sensor ESP32, e.g. "COM5"
    tof_mount: str | None = None  # tof.json
    stop_below_mm: float = 60.0
    slow_below_mm: float = 150.0
    max_sensor_age_s: float = 0.5
    contact_s: float = 0.2  # contact = load above load_stop_pct AND the joint not moving, for this long
    button_only: bool = False  # ESP32 has only the stop button (no distance sensor yet): its heartbeat is enough

    @classmethod
    def load(cls, path: Path | None = None) -> "SafetyConfig":
        path = Path(path) if path else SAFETY_FILE
        if not path.exists():
            return cls()
        d = json.loads(path.read_text())
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    def save(self, path: Path | None = None) -> Path:
        path = Path(path) if path else SAFETY_FILE
        path.write_text(json.dumps(asdict(self), indent=2))
        return path


class StopLatch:
    """A stop that stays until cleared: the stop word, a key, a laptop-side button. Thread safe."""

    def __init__(self):
        self._lock = threading.Lock()
        self.reason: str | None = None

    def trip(self, reason: str = "stop") -> None:
        with self._lock:
            if self.reason is None:
                self.reason = reason

    def clear(self) -> None:
        with self._lock:
            self.reason = None

    def state(self) -> str:
        return "stop" if self.reason is not None else "ok"

    def __str__(self) -> str:
        return self.reason or "stop latch"


class ToFSource:
    """The wrist distance sensor as a safety source. In `approach` mode (fingers going to the object on purpose)
    near readings only slow the arm; no data, the STOP button and the ESP32's NEAR line still stop it."""

    def __init__(self, reader, cfg: SafetyConfig):
        self.reader, self.cfg = reader, cfg
        self.approach = False

    def state(self) -> str:
        r, c = self.reader, self.cfg
        s = r.state(c.max_sensor_age_s, button_only=c.button_only, stop_below_mm=c.stop_below_mm, slow_below_mm=c.slow_below_mm)
        if s == "stop" and self.approach and not r.stopped and r.age_s() is not None and r.age_s() <= c.max_sensor_age_s:
            return "slow"
        return s

    def clear(self) -> bool:
        """Forget the STOP button / NEAR line (Guard.reset calls this on a person's say-so)."""
        clear = getattr(self.reader, "clear_stop", None)
        return clear() if clear else False

    def __str__(self) -> str:
        r = self.reader
        if r.stopped:
            return "distance sensor: STOP button or NEAR line"
        age = r.age_s()
        if age is None or age > self.cfg.max_sensor_age_s:
            if self.cfg.button_only:
                return "stop button box: no heartbeat (unplugged?)"
            return "distance sensor: no new frame (unplugged?)"
        return f"distance sensor: nearest {r.latest.nearest_mm()} mm"


class Guard:
    """Combines sources (anything with .state() -> "ok"/"slow"/"stop"). The worst wins; a stop is latched."""

    def __init__(self, sources=()):
        self.sources = list(sources)
        self.tripped: str | None = None  # reason of the latched stop

    def trip(self, reason: str) -> None:
        if self.tripped is None:
            self.tripped = reason

    def check(self) -> tuple[str, str]:
        worst, why = "ok", ""
        for s in self.sources:
            try:
                st = s.state()
            except Exception as e:  # noqa: BLE001 - a broken check must not let the arm move
                st, desc = "stop", f"{s}: check failed ({e})"
            else:
                desc = str(s)
            if st not in ORDER:
                st, desc = "stop", f"{s}: unknown state {st!r}"
            if ORDER[st] > ORDER[worst]:
                worst, why = st, desc
        if worst == "stop":
            self.trip(why)
        if self.tripped is not None:
            return "stop", self.tripped
        return worst, why

    def reset(self) -> bool:
        """Clear the latched stop. Refused (False) while any source still says stop."""
        for s in self.sources:  # the ESP32's STOP button latch is cleared here too, once the button is released
            if isinstance(s, ToFSource):  # (a StopLatch is cleared by its owner, e.g. "continue" after the stop word)
                try:
                    s.clear()
                except Exception:  # noqa: BLE001 - the check below decides
                    pass
        saved, self.tripped = self.tripped, None
        st, why = self.check()
        if st == "stop":
            self.tripped = saved if saved else why
            return False
        return True


class GuardedRobot:
    """Wraps a LeRobot SO-101 robot. Everything else (get_observation, bus, disconnect) goes straight through."""

    def __init__(self, robot, guard: Guard | None = None, cfg: SafetyConfig | None = None, clock=time.monotonic, say=print):
        self.robot = robot
        self.guard = guard or Guard()
        self.cfg = cfg or SafetyConfig()
        self.clock, self.say = clock, say
        self._last: dict[str, float] | None = None  # last goal sent (deg / gripper %)
        self._last_t: float | None = None
        self._hold: dict[str, float] | None = None  # goal while stopped
        self.state = "ok"
        self.reason = ""
        self.log: list[str] = []
        self._load_since: dict[str, float] = {}  # joint -> when it became "high load, not moving"
        self._prev_pos: dict[str, float] | None = None
        self._slow_until: float | None = None  # when the last slow spell ended

    def __getattr__(self, name):  # only called for names not found on the wrapper
        return getattr(self.robot, name)

    @property
    def halted(self) -> bool:
        return self._hold is not None

    def _present(self) -> dict[str, float]:
        obs = self.robot.get_observation()
        return {k: float(v) for k, v in obs.items() if k.endswith(".pos")}

    def _contact(self, now: float) -> str | None:
        """A servo pushing hard (load above load_stop_pct) while its joint stands still, for contact_s: something
        is in the way. High load while the joint moves is normal (speeding up, lifting) and does not count."""
        lim = self.cfg.load_stop_pct
        if lim is None:
            return None
        loads = self.robot.bus.sync_read("Present_Load", list(ARM_MOTORS), normalize=False)
        pos = self._present()
        prev, self._prev_pos = self._prev_pos, pos
        for m, v in loads.items():
            pct = abs(float(v)) / 10.0  # 0.1 % steps
            moving = prev is not None and abs(pos.get(f"{m}.pos", 0.0) - prev.get(f"{m}.pos", 0.0)) > 0.3
            if pct > lim and not moving and prev is not None:
                t0 = self._load_since.setdefault(m, now)
                if now - t0 >= self.cfg.contact_s:
                    return f"contact: {m} pushing at {pct:.0f} % load and not moving (limit {lim:.0f} %)"
            else:
                self._load_since.pop(m, None)
        return None

    def behind(self, action: dict[str, float], tol_deg: float = 0.2) -> bool:
        """True while the last goal sent is still short of `action` (the slow or speed cap held it back)."""
        if self._last is None:
            return False
        return any(abs(self._last.get(k, v) - v) > tol_deg for k, v in action.items() if k.endswith(".pos") and not k.startswith("gripper"))

    def send_action(self, action: dict[str, float]) -> dict[str, float]:
        now = self.clock()
        try:
            st, why = self.guard.check()
            if st != "stop":
                c = self._contact(now)
                if c:
                    self.guard.trip(c)
                    st, why = "stop", c
        except Exception as e:  # noqa: BLE001
            self.guard.trip(f"safety check failed: {e}")
            st, why = "stop", self.guard.tripped
        if st != self.state:
            self.log.append(f"{now:.3f} {st}: {why}")
            if st != "ok":
                self.say(f"SAFETY {st.upper()}: {why}")
        self.state, self.reason = st, why
        if st == "stop":
            if self._hold is None:
                # Arm joints: hold where they are NOW, not where they were going. Gripper: keep its last goal, so it
                # keeps squeezing what it holds (its measured position is wider than the goal when it grips a cup).
                self._hold = self._present()
                if self._last is not None:
                    self._hold.update({k: v for k, v in self._last.items() if k.startswith("gripper")})
            self.robot.send_action(self._hold)
            self._last, self._last_t = dict(self._hold), now
            return dict(self._hold)
        goal = {k: float(v) for k, v in action.items()}
        if self._last is None:
            self._last = self._present()
        dt = 1 / 30 if self._last_t is None else min(max(now - self._last_t, 0.0), 0.1)
        c = self.cfg
        if st == "slow":
            cap, self._slow_until = c.slow_deg_s, now
        elif self._slow_until is not None and now - self._slow_until < c.ramp_s:
            cap = c.slow_deg_s + (c.max_deg_s - c.slow_deg_s) * (now - self._slow_until) / c.ramp_s  # no jump to catch up
        else:
            cap = c.max_deg_s
        step = cap * dt
        for k in goal:
            if k.endswith(".pos") and not k.startswith("gripper") and k in self._last:
                goal[k] = float(np.clip(goal[k], self._last[k] - step, self._last[k] + step))
        sent = self.robot.send_action(goal)
        self._last, self._last_t = dict(goal), now
        return sent

    def reset(self) -> bool:
        """Allow motion again after a stop (only if every source is ok now). Call it on a person's say-so only."""
        if not self.guard.reset():
            self.say(f"still stopped: {self.guard.tripped}")
            return False
        self._hold = None
        self._last = self._present()
        self._slow_until = self.clock()  # start again gently
        self.state, self.reason = "ok", ""
        return True

    def disconnect(self, ask=input, sleep=time.sleep) -> None:
        """End of a program. Normal end: as before, the servos go limp. After a safety stop the arm keeps HOLDING
        where it stopped (it does not drop, and a cup in the gripper is not let go) until a person answers:

          ENTER  go limp now (support the arm first: the STS3215 can't be pushed by hand while powered)
          o      open the gripper slowly (a finger or an object caught in it), then ask again

        The hold uses the same capped torque as the run (Torque_Limit from so101_safety.json: just enough for the
        arm and a cup, with margin), so it pushes no harder than it already could. If something is trapped against
        a link, ENTER (or the red emergency stop, which cuts servo power) frees it. Ctrl+C or no keyboard = limp."""
        if self._hold is not None:
            self.say(f"SAFETY STOP ({self.reason or self.guard.tripped}). The arm is HOLDING where it stopped and will not move by itself.")
            self.say("Check nothing is caught. Support the arm, then press ENTER to let it go limp. Type o + ENTER to open the gripper.")
            while True:
                try:
                    a = ask("ENTER = limp, o = open gripper > ").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    a = ""
                if a == "o":
                    self._open_gripper(sleep)
                    continue
                break
            self._hold = None
        self.robot.disconnect()

    def _open_gripper(self, sleep=time.sleep, to_pct: float = 100.0, seconds: float = 1.5) -> None:
        """Open only the gripper, slowly; every arm joint keeps its hold goal."""
        hold = dict(self._hold)
        g0 = float(hold.get("gripper.pos", to_pct))
        steps = max(int(seconds * 20), 1)
        for k in range(1, steps + 1):
            hold["gripper.pos"] = g0 + (to_pct - g0) * k / steps
            self.robot.send_action(dict(hold))
            sleep(1 / 20)
        self._hold = hold
        self.say("gripper open")

    @contextmanager
    def approach(self):
        """Going to the object on purpose: the distance sensor's near readings slow the arm instead of stopping it."""
        tofs = [s for s in self.guard.sources if isinstance(s, ToFSource)]
        for s in tofs:
            s.approach = True
        try:
            yield self
        finally:
            for s in tofs:
                s.approach = False


def apply_torque_limits(robot, limits_pct: dict[str, float], say=print) -> dict[str, float]:
    """Write Torque_Limit (RAM) on each servo and read it back. Returns what the servos report, in %."""
    got = {}
    for motor, pct in limits_pct.items():
        v = int(round(float(np.clip(pct, 5.0, 100.0)) * 10))
        robot.bus.write("Torque_Limit", motor, v, normalize=False)
        back = robot.bus.read("Torque_Limit", motor, normalize=False)
        got[motor] = float(back) / 10.0
        if int(back) != v:
            say(f"WARNING: {motor} Torque_Limit reads {back}, wrote {v}")
    if got:
        say("torque limits: " + ", ".join(f"{m} {p:.0f}%" for m, p in got.items()))
    return got


def guard_robot(robot, cfg: SafetyConfig | None = None, extra_sources=(), say=print) -> GuardedRobot:
    """Apply the torque limits, open the distance sensor if set, and wrap the robot. Used by robot.connect."""
    cfg = cfg or SafetyConfig.load()
    if cfg.torque_limit_pct:
        apply_torque_limits(robot, cfg.torque_limit_pct, say)
    sources = list(extra_sources)
    if cfg.tof_port:
        from . import tof

        reader = tof.ToFReader(cfg.tof_port)
        if cfg.button_only:
            t0 = time.monotonic()
            while reader.alive_at is None and time.monotonic() - t0 < 5.0:
                time.sleep(0.05)
            say(f"stop button box on {cfg.tof_port}: " + ("heartbeat ok (button only, no distance check)" if reader.alive_at
                else "no heartbeat yet. The arm stays stopped until it sends."))
        elif reader.wait_frame(5.0) is None:
            say(f"distance sensor on {cfg.tof_port}: no frames yet. The arm stays stopped until it sends.")
        sources.append(ToFSource(reader, cfg))
    return GuardedRobot(robot, Guard(sources), cfg, say=say)
