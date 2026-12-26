"""A fake arm for testing the start-up software without hardware: fake servos behind a fake serial port, a fake
safety box, and a clock that runs as fast as the computer can (a 5 minute hold test takes a second).

The fake servos speak the real Feetech packet protocol, so the bus code is tested byte for byte. What they model:
  - multi-turn mode (angle limits 0): after power up the count starts inside one turn (0..4095), as we expect the
    real STS servos to do; single-turn mode reports position mod 4096
  - speed cap (Goal_Velocity and the servo's no-load speed), torque cap (Torque_Limit), RAM reset at power off
  - a gear + joint: ratio, which way it turns, where the zero mark is; an AS5600 on the joint output
  - a load (gravity) as a function of the joint angle, a hard stop, backlash in the gear
What they do NOT model: servo PID behaviour, real friction, heat, bus timing on Windows, the real firmware's quirks.
Passing here proves the logic, not the hardware.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from . import feetech as ft
from .config import NO_LOAD_DEG_S, JointSpec


class FakeClock:
    def __init__(self, world=None):
        self.t = 0.0
        self.world = world

    def now(self) -> float:
        return self.t

    def sleep(self, dt: float) -> None:
        if self.world is not None:
            self.world.advance(dt)
        else:
            self.t += dt


@dataclass
class FakeServo:
    servo_id: int
    model: str
    volts: float
    ratio: float = 1.0
    true_sign: float = 1.0  # how the joint really turns for + servo ticks
    zero_pos: float = 0.0  # true servo shaft position (ticks, continuous) at the joint's zero mark
    pos: float = 0.0  # true servo shaft position, continuous
    load_fn: object = None  # joint_deg -> % of full torque needed to hold (+ = pulls joint to +)
    block_deg: tuple | None = None  # (lo, hi): a hard stop the joint cannot pass
    backlash_deg: float = 0.0  # joint-side play between servo and output
    powered: bool = True
    regs: dict = field(default_factory=dict)
    count_base: float = 0.0
    temp: float = 25.0
    out_offset_deg: float = 0.0  # backlash state: output lags the gear by up to backlash
    hand_pct: float = 0.0  # a person pushing the joint (joint direction, % of servo full torque); the servo resists
    load_noise_pct: float = 0.0  # random noise on Present_Load (the real STS reading is a jumpy PWM duty)
    sag_deg_s: float = 0.0  # unpowered: how fast the joint sinks under its load (0 = gears/brake hold it)

    def __post_init__(self):
        self.reset_ram(eeprom=True)
        self.power_on()

    @property
    def tpd(self) -> float:
        return 4096 / 360 * self.ratio

    def reset_ram(self, eeprom: bool = False):
        if eeprom:
            self.regs.update({ft.ID.addr: self.servo_id, ft.MIN_POS_LIMIT.addr: 0, ft.MAX_POS_LIMIT.addr: 4095,
                              ft.MODE.addr: 0, ft.HOMING_OFFSET.addr: 0, ft.MAX_TEMP.addr: 70})  # fmt: skip
        self.regs.update({ft.TORQUE_ENABLE.addr: 0, ft.ACCELERATION.addr: 0, ft.TORQUE_LIMIT.addr: 1000,
                          ft.GOAL_VELOCITY.addr: 0, ft.LOCK.addr: 1, ft.GOAL_POSITION.addr: 0})  # fmt: skip
        self.load = 0.0

    def multi(self) -> bool:
        return self.regs[ft.MIN_POS_LIMIT.addr] == 0 and self.regs[ft.MAX_POS_LIMIT.addr] == 0

    def power_on(self):
        self.powered = True
        self.reset_ram()
        self.count_base = self.pos - (self.pos % 4096)  # the count restarts inside one turn

    def power_off(self):
        self.powered = False

    def present(self) -> int:
        return int(round(self.pos - self.count_base)) if self.multi() else int(round(self.pos)) % 4096

    def joint_deg(self) -> float:
        return self.true_sign * (self.pos - self.zero_pos) / self.tpd

    def output_deg(self) -> float:
        return self.joint_deg() + self.out_offset_deg

    def step(self, dt: float):
        if not self.powered:
            need = self.load_fn(self.output_deg()) if (self.load_fn and self.sag_deg_s) else 0.0
            if need:
                self.pos -= math.copysign(self.sag_deg_s * dt * self.tpd, need) * self.true_sign
            return
        need = self.load_fn(self.output_deg()) if self.load_fn else 0.0  # % to hold against gravity
        cap = self.regs[ft.TORQUE_LIMIT.addr] / 10.0
        if not self.regs[ft.TORQUE_ENABLE.addr]:
            self.load = 0.0
            self.temp += (25.0 - self.temp) * dt / 300
            return
        goal = self.regs[ft.GOAL_POSITION.addr]
        target = goal + self.count_base if self.multi() else goal
        err = target - self.pos
        v_max = NO_LOAD_DEG_S[self.model] * 4096 / 360
        gv = self.regs[ft.GOAL_VELOCITY.addr]
        if gv:
            v_max = min(v_max, gv)
        step = max(-v_max * dt, min(v_max * dt, err))
        if abs(need) > cap and step != 0 and math.copysign(1, step) == math.copysign(1, need):
            step = 0.0  # too weak to push against the load; the gear is not back-drivable, so it does not sag either
        new = self.pos + step
        if self.block_deg is not None:
            j = self.true_sign * (new - self.zero_pos) / self.tpd
            lo, hi = self.block_deg
            if j < lo or j > hi:
                new = self.pos
                self.load = math.copysign(cap, err)
                self.pos = new
                return
        # backlash: the output follows the gear only once the play is taken up
        if self.backlash_deg:
            dj = self.true_sign * (new - self.pos) / self.tpd
            self.out_offset_deg = max(-self.backlash_deg / 2, min(self.backlash_deg / 2, self.out_offset_deg - dj))
        self.pos = new
        # the hand's push shows up as the servo working against it (servo direction); gear is not back-drivable
        self.load = max(-cap, min(cap, need - self.true_sign * self.hand_pct + 0.02 * err / max(self.tpd, 1)))
        self.temp += (abs(self.load) / 100 * 2.0 - (self.temp - 25.0) / 300) * dt

    # ------------------------------------------------------------ registers
    def read_bytes(self, addr: int, n: int) -> bytes:
        out = []
        a = addr
        while a < addr + n:
            v, size, reg = self.reg_value(a)
            out += ft.encode(v, reg) if reg else [v & 0xFF]
            a += size
        return bytes(out[:n])

    def reg_value(self, a: int):
        if a == ft.MODEL_NUMBER.addr:
            return {"sts3215": 777, "sts3250": 2825}[self.model], 2, ft.MODEL_NUMBER
        if a == ft.PRESENT_POS.addr:
            return self.present(), 2, ft.PRESENT_POS
        if a == ft.PRESENT_SPEED.addr:
            return 0, 2, ft.PRESENT_SPEED
        if a == ft.PRESENT_LOAD.addr:
            noisy = self.load + (random.gauss(0, self.load_noise_pct) if self.load_noise_pct else 0.0)
            return int(round(max(-102.3, min(102.3, noisy)) * 10)), 2, ft.PRESENT_LOAD
        if a == ft.PRESENT_VOLT.addr:
            return int(round(self.volts * 10)), 1, None
        if a == ft.PRESENT_TEMP.addr:
            return int(self.temp), 1, None
        if a == ft.STATUS.addr:
            return 0, 1, None
        if a == ft.PRESENT_CURRENT.addr:
            return int(abs(self.load) / 100 * 3000 / ft.CURRENT_MA_PER_UNIT), 2, ft.PRESENT_CURRENT
        for reg in (ft.MIN_POS_LIMIT, ft.MAX_POS_LIMIT, ft.GOAL_POSITION, ft.GOAL_VELOCITY, ft.TORQUE_LIMIT, ft.HOMING_OFFSET):
            if a == reg.addr:
                return self.regs.get(a, 0), 2, reg
        return self.regs.get(a, 0), 1, None

    def write_reg(self, addr: int, data: list[int]):
        for reg in (ft.MIN_POS_LIMIT, ft.MAX_POS_LIMIT, ft.GOAL_POSITION, ft.GOAL_VELOCITY, ft.TORQUE_LIMIT, ft.HOMING_OFFSET):
            if addr == reg.addr:
                self.regs[addr] = ft.decode(data, reg)
                return
        if addr == ft.ID.addr:
            self.servo_id = data[0]
        self.regs[addr] = data[0]


class FakeSerial:
    """Servos on one fake port. Every transaction takes ~0.3 ms of fake time."""

    def __init__(self, world: "FakeWorld", servos: list[FakeServo]):
        self.world, self.servos, self.out = world, servos, b""

    def reset_input_buffer(self):
        self.out = b""

    def close(self):
        pass

    def read(self, n: int) -> bytes:
        r, self.out = self.out[:n], self.out[n:]
        return r

    def write(self, data: bytes):
        self.world.advance(0.0003)
        if len(data) < 6 or data[:2] != b"\xff\xff":
            return
        sid, length, inst = data[2], data[3], data[4]
        params = list(data[5 : 5 + length - 2])
        if ft.checksum(list(data[2:-1])) != data[-1]:
            return
        if inst == ft.SYNC_WRITE:
            addr, size = params[0], params[1]
            body = params[2:]
            for i in range(0, len(body), size + 1):
                for s in self._servo(body[i]):
                    s.write_reg(addr, body[i + 1 : i + 1 + size])
            return
        hits = self._servo(sid)
        if len(hits) > 1:  # two servos with one id: replies collide
            self.out = b"\xff\xff\x00"
            return
        for s in hits:
            payload = []
            if inst == ft.READ:
                payload = list(s.read_bytes(params[0], params[1]))
            elif inst == ft.WRITE:
                s.write_reg(params[0], params[1:])
            body = [sid, len(payload) + 2, 0, *payload]
            self.out = bytes([0xFF, 0xFF, *body, ft.checksum(body)])

    def _servo(self, sid):
        return [s for s in self.servos if s.powered and s.servo_id == sid]


class FakeBox:
    """Same methods as box.SafetyBox. The stop chain cuts servo power 0.5 s after it opens (the off-delay relay)."""

    def __init__(self, world: "FakeWorld", encoders: dict[str, tuple[FakeServo, float, float]] | None = None, tof: bool = True,
                 relay_wired: bool = True):  # fmt: skip
        self.world = world
        self.encoders = encoders or {}  # name -> (servo, offset_deg, sign)
        self.tof = tof
        self.relay_wired = relay_wired
        self._estop = False
        self._relay = False
        self._armed = False
        self._hb = True
        self._cut_at: float | None = None
        self.recording: list | None = None
        self.scheduled: list[tuple[float, str]] = []
        self.noise_deg = 0.05
        self.auto_press = True  # note("press-stop") presses it 0.5 s later, like a person would
        self.welded = False  # fault injection: a relay contact welded -> the self-test fails
        self.clamped: bool | None = None  # None = no clamp switch fitted
        self._selftest = None
        self._mains = True
        self.bank_farads = 30.0
        self.bank_v = 23.5
        self.bank_w = 40.0  # what the arm draws from the bank while on backup (set by tests)
        self.brake_closed = True
        world.box = self

    def hello(self):
        return "arm_safety 1 (fake)"

    def estop(self):
        return self._estop

    def relay(self):
        return self._relay

    def rails(self):
        return (24.1, 12.0 if self._relay else 0.0, 7.4 if self._relay else 0.0)

    def arm(self):
        if self._estop:
            self._selftest = (False, "stop chain open")
        elif self.clamped is False:
            self._selftest = (False, "clamp open")
        elif self.welded:
            self._selftest = (False, "read-back says a relay is on while both are off (welded contact or wiring)")
        else:
            self._selftest = (True, "")
            self._armed, self._hb = True, True
            self._set_relay(True)

    def selftest(self):
        return self._selftest

    def mains(self):
        return self._mains

    def bank_volts(self):
        return self.bank_v

    def cut_mains(self):
        self._mains = False

    def restore_mains(self):
        self._mains = True

    def brake(self, closed: bool):
        self.brake_closed = closed or not self._relay

    def feedback(self):
        return self._relay or self.welded

    def clamp(self):
        return self.clamped

    def off(self):
        self._armed = False
        self._set_relay(False)

    def stop_heartbeat(self):
        self._hb = False
        self._cut_at = self.world.clock.t + 0.2

    def encoder(self, name, max_age_s=0.3):
        if name not in self.encoders:
            return None
        servo, off, sign = self.encoders[name]
        return (off + sign * servo.output_deg() + random.gauss(0, self.noise_deg)) % 360.0

    def tof_age_s(self):
        return 0.05 if self.tof else None

    def tof_nearest_mm(self):
        return 412.0 if self.tof else None

    def note(self, event: str):
        if self.auto_press:
            self.scheduled.append((self.world.clock.t + 0.5, event))

    def press_stop(self):
        self._estop = True
        self._cut_at = self.world.clock.t + 0.5

    def release_stop(self):
        self._estop = False

    def start_recording(self):
        self.recording = []

    def stop_recording(self):
        r, self.recording = self.recording or [], None
        return r

    def close(self):
        self.off()

    def _set_relay(self, on: bool):
        self._relay = on
        self.brake_closed = not on
        if self.relay_wired:
            for s in self.world.servos:
                if on and not s.powered:
                    s.power_on()
                elif not on and s.powered:
                    s.power_off()

    def advance(self, t: float):
        dt = t - getattr(self, "_t_last", t)
        self._t_last = t
        if not self._mains and dt > 0:  # the bank feeds the rail: E = C V^2 / 2 drains at bank_w while the relays are on
            w = self.bank_w if self._relay else 3.0
            e = max(0.0, 0.5 * self.bank_farads * self.bank_v**2 - w * dt)
            self.bank_v = math.sqrt(2 * e / self.bank_farads)
            if self.bank_v < 13.0 and self._relay:  # bucks drop out: servo power gone
                self._armed = False
                self._set_relay(False)
        elif self._mains and self.bank_v < 23.5 and dt > 0:  # recharge through the 2 A limiter
            self.bank_v = min(23.5, self.bank_v + 2.0 * dt / self.bank_farads)
        for when, ev in list(self.scheduled):
            if t >= when:
                self.scheduled.remove((when, ev))
                {"press-stop": self.press_stop, "release-stop": self.release_stop}.get(ev, lambda: None)()
        if self._relay and self.clamped is False:
            self._armed = False
            self._set_relay(False)
        if self._cut_at is not None and t >= self._cut_at:
            self._cut_at = None
            if self._estop or not self._hb:
                self._armed = False
                self._set_relay(False)
        if self.recording is not None and (not self.recording or t - self.recording[-1][0] >= 0.02):
            self.recording.append((t, {n: self.encoder(n) for n in self.encoders}, self._estop, self._relay))


class FakeWorld:
    def __init__(self):
        self.clock = FakeClock(self)
        self.servos: list[FakeServo] = []
        self.box: FakeBox | None = None

    def advance(self, dt: float):
        n = max(1, int(math.ceil(dt / 0.005)))
        for _ in range(n):
            self.clock.t += dt / n
            for s in self.servos:
                s.step(dt / n)
            if self.box is not None:
                self.box.advance(self.clock.t)


def fake_arm(specs: list[JointSpec], start_deg: dict[str, float] | None = None, signs: dict[str, float] | None = None,
             loads: dict | None = None, box: bool = True, seed: int = 1, backlash_deg: float = 0.3):  # fmt: skip
    """A world with one fake servo per joint at the right voltage, gear and starting angle, one shared port, and a box."""
    rnd = random.Random(seed)
    world = FakeWorld()
    start_deg, signs, loads = start_deg or {}, signs or {}, loads or {}
    servos = []
    for s in specs:
        volts = 12.0 if s.model == "sts3250" else 7.4
        fs = FakeServo(s.servo_id, s.model, volts, ratio=s.ratio, true_sign=signs.get(s.name, 1.0),
                       zero_pos=rnd.uniform(-20000, 20000), load_fn=loads.get(s.name), backlash_deg=backlash_deg if s.ratio > 1 else 0.0)  # fmt: skip
        fs.pos = fs.zero_pos + fs.true_sign * start_deg.get(s.name, s.rest_deg if s.lower_deg <= s.rest_deg <= s.upper_deg else 0.0) * fs.tpd
        fs.power_on()
        fs.name = s.name
        servos.append(fs)
    world.servos = servos
    port = FakeSerial(world, servos)
    fbox = None
    if box:
        enc = {s.encoder: (fs, rnd.uniform(0, 360), 1.0) for s, fs in zip(specs, servos) if s.encoder}
        fbox = FakeBox(world, enc)
        for fs in servos:  # with a box, servo power comes through its relay: off until ARM
            fs.power_off()
    return world, port, fbox
