"""Joint-level access to the arm: servo ticks <-> joint degrees through the gear, and finding the joint angle at power up.

The geared joints are the tricky part. The servo's own encoder only knows where it is inside one servo turn, and
at 1:14 the servo turns 5+ times over the shoulder's range. So at every power up (and after every power cut):

  1. guess the joint angle: the AS5600 on the joint output (shoulder, elbow), else the rest pose the arm was
     parked in (the person confirms it), else the zero mark;
  2. the servo's position inside its turn plus the one-time calibration (servo ticks at the zero mark) give a
     short list of possible joint angles, one per servo turn; pick the one nearest the guess.
  3. torque goes on only after this, with the goal set to where the servo already is, so nothing jumps.

The guess must be within half a servo turn of the truth: shoulder 1:14 -> 12.9 deg, elbow 1:7 -> 25.7 deg,
wrist 1:3 -> 60 deg, yaw 1:6 -> 30 deg. The AS5600 is far better than that; the rest-pose guess needs the marks.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from . import feetech as ft
from .config import VOLTS, Calibration, JointSpec

TELEMETRY_ADDR, TELEMETRY_LEN = 56, 15  # present position .. present current in one read


class RealClock:
    now = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)


class ArmError(Exception):
    pass


@dataclass
class Telemetry:
    raw: int
    speed: int
    load_pct: float
    volts: float
    temp_c: int
    status: int
    moving: int
    current_ma: float


def parse_telemetry(data: bytes) -> Telemetry:
    d = list(data)
    return Telemetry(
        raw=ft.decode(d[0:2], ft.PRESENT_POS),
        speed=ft.decode(d[2:4], ft.PRESENT_SPEED),
        load_pct=ft.decode(d[4:6], ft.PRESENT_LOAD) / 10.0,
        volts=d[6] / 10.0,
        temp_c=d[7],
        status=d[9],
        moving=d[10],
        current_ma=ft.decode(d[13:15], ft.PRESENT_CURRENT) * ft.CURRENT_MA_PER_UNIT,
    )


def wrap180(deg: float) -> float:
    return (deg + 180.0) % 360.0 - 180.0


@dataclass
class Resolved:
    joint_deg: float
    guess_deg: float
    source: str
    off_by_turns: float  # |picked - guess| as a fraction of half a servo turn: < 0.5 is comfortable

    @property
    def sure(self) -> bool:
        return self.off_by_turns < 0.6


class Arm:
    def __init__(self, buses: dict[int, "ft.ServoBus"], specs: list[JointSpec], cal: Calibration, box=None, clock=None):
        self.buses = buses  # servo id -> bus
        self.specs = {s.name: s for s in specs}
        self.cal = cal
        self.box = box
        self.clock = clock or RealClock()
        self.offset: dict[str, float] = {}  # servo raw ticks at joint zero, this power-up
        self.goal_deg: dict[str, float] = {}
        self.cap_pct: dict[str, float] = {}  # Torque_Limit written this power-up

    # ------------------------------------------------------------ low level
    def bus(self, name: str):
        sid = self.specs[name].servo_id
        if sid not in self.buses:
            raise ArmError(f"no bus given for servo {sid} ({name}); check --port")
        return self.buses[sid], sid

    def read(self, name: str, reg) -> int:
        b, sid = self.bus(name)
        return b.read(sid, reg)

    def write(self, name: str, reg, value: int) -> None:
        b, sid = self.bus(name)
        b.write(sid, reg, value)

    def telemetry(self, name: str) -> Telemetry:
        b, sid = self.bus(name)
        _, data = b._txrx(sid, ft.READ, [TELEMETRY_ADDR, TELEMETRY_LEN])
        if len(data) != TELEMETRY_LEN:
            raise ft.BusError(f"servo {sid}: short telemetry")
        return parse_telemetry(data)

    def raw(self, name: str) -> int:
        return self.read(name, ft.PRESENT_POS)

    # ------------------------------------------------------------ setup
    def check_volts(self, name: str) -> tuple[bool, float]:
        s = self.specs[name]
        v = self.read(name, ft.PRESENT_VOLT) / 10.0
        lo, hi = VOLTS[s.model]
        return lo <= v <= hi, v

    def configure_eeprom(self, name: str) -> list[str]:
        """Multi-turn position mode: mode 0 with both angle limits 0. Only writes what differs (EEPROM wears)."""
        changed = []
        for reg, want, label in ((ft.MODE, 0, "mode 0 (position)"), (ft.MIN_POS_LIMIT, 0, "min limit 0"), (ft.MAX_POS_LIMIT, 0, "max limit 0 (multi-turn)")):
            if self.read(name, reg) != want:
                b, sid = self.bus(name)
                b.write_eeprom(sid, reg, want)
                changed.append(label)
        return changed

    def configure_ram(self, name: str, torque_pct: float | None = None) -> None:
        """RAM settings go back to the servo's defaults at every power up, so write them every time (after a stop too)."""
        s = self.specs[name]
        pct = torque_pct if torque_pct is not None else s.torque_limit_pct
        self.write(name, ft.TORQUE_LIMIT, int(round(10 * pct)))
        self.cap_pct[name] = pct
        self.write(name, ft.ACCELERATION, 20)  # 2000 steps/s^2 at the servo: a soft ramp, our own profile does the rest
        self.set_servo_speed(name, s.first_speed_deg_s)

    def torque_cap_pct(self, name: str) -> float:
        return self.cap_pct.get(name, self.specs[name].torque_limit_pct)

    def set_servo_speed(self, name: str, joint_deg_s: float) -> None:
        """The servo's own speed cap (Goal_Velocity, steps/s) as a second line behind our trajectory."""
        s = self.specs[name]
        steps = max(1, min(int(joint_deg_s * s.ticks_per_deg * 1.3), 32000))
        self.write(name, ft.GOAL_VELOCITY, steps)

    # ------------------------------------------------------------ angles
    def encoder_deg(self, name: str) -> float | None:
        """Joint angle from the AS5600 on the joint output, after calibration; None when there is none."""
        s, c = self.specs[name], self.cal.get(name)
        if not s.encoder or self.box is None or c.encoder_zero_deg is None:
            return None
        v = self.box.encoder(s.encoder)
        return None if v is None else wrap180(c.encoder_sign * (v - c.encoder_zero_deg))

    def resolve(self, name: str, guess_deg: float | None = None, source: str = "rest pose") -> Resolved:
        """Find the joint angle at power up (see module doc) and remember the servo offset for this session."""
        s, c = self.specs[name], self.cal.get(name)
        if c.zero_ticks is None:
            raise ArmError(f"{name} is not calibrated: run `python -m robotonic_arm calibrate --joints {name}`")
        if c.ratio_used is not None and abs(c.ratio_used - s.ratio) > 1e-6:
            raise ArmError(f"{name} was calibrated at ratio {c.ratio_used:g}, now {s.ratio:g}: calibrate again")
        enc = self.encoder_deg(name)
        if enc is not None:
            guess, source = enc, "AS5600"
        elif guess_deg is None:
            guess = s.rest_deg
        else:
            guess = guess_deg
        raw = self.raw(name)
        d = raw - c.zero_ticks
        turns = round((c.sign * guess * s.ticks_per_deg - d) / ft.TICKS_PER_TURN)
        ticks = d + turns * ft.TICKS_PER_TURN
        joint = c.sign * ticks / s.ticks_per_deg
        if not s.lower_deg - 5 <= joint <= s.upper_deg + 5:
            raise ArmError(f"{name}: found {joint:.1f} deg, outside its range {s.lower_deg:g}..{s.upper_deg:g}. The stored "
                           "direction or zero is probably wrong (or the AS5600 magnet moved): run calibrate again.")  # fmt: skip
        self.offset[name] = raw - c.sign * joint * s.ticks_per_deg
        for lim in (s.lower_deg, s.upper_deg):
            g = self.offset[name] + c.sign * lim * s.ticks_per_deg
            if abs(g) > 32000:
                raise ArmError(f"{name}: the servo count ({raw}) is too far from its usual range to reach {lim:g} deg. "
                               "Switch the servo power off and on (it restarts its turn count) and run again.")  # fmt: skip
        self.goal_deg[name] = joint
        return Resolved(joint, guess, source, abs(joint - guess) / s.turn_window_deg)

    def joint_deg(self, name: str, raw: int | None = None) -> float:
        s, c = self.specs[name], self.cal.get(name)
        if name not in self.offset:
            raise ArmError(f"{name}: angle not found yet (resolve first)")
        raw = self.raw(name) if raw is None else raw
        return c.sign * (raw - self.offset[name]) / s.ticks_per_deg

    def raw_for(self, name: str, deg: float) -> int:
        s, c = self.specs[name], self.cal.get(name)
        return int(round(self.offset[name] + c.sign * deg * s.ticks_per_deg))

    # ------------------------------------------------------------ motion primitives
    def command(self, goals: dict[str, float]) -> None:
        per_bus: dict[int, tuple] = {}
        for name, deg in goals.items():
            s = self.specs[name]
            if not s.lower_deg - 0.5 <= deg <= s.upper_deg + 0.5:
                raise ArmError(f"{name}: {deg:.1f} deg is outside {s.lower_deg:g}..{s.upper_deg:g}")
            b, sid = self.bus(name)
            per_bus.setdefault(id(b), (b, {}))[1][sid] = self.raw_for(name, deg)
            self.goal_deg[name] = deg
        for b, vals in per_bus.values():
            b.sync_write(ft.GOAL_POSITION, vals)

    def hold(self, names=None) -> None:
        """Stop where it is now: goal = present position."""
        for name in names or list(self.offset):
            try:
                raw = self.raw(name)
                self.write(name, ft.GOAL_POSITION, raw)
                self.goal_deg[name] = self.joint_deg(name, raw)
            except ft.BusError:
                pass

    def torque_on(self, names) -> None:
        """Goal = present first, then torque: the joint does not jump."""
        for name in names:
            raw = self.raw(name)
            self.write(name, ft.GOAL_POSITION, raw)
            self.write(name, ft.TORQUE_ENABLE, 1)
            if name in self.offset:
                self.goal_deg[name] = self.joint_deg(name, raw)

    def torque_off(self, names) -> None:
        for name in names:
            try:
                self.write(name, ft.TORQUE_ENABLE, 0)
            except ft.BusError:
                pass
