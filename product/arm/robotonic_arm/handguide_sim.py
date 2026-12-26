"""Hand guiding in the MuJoCo model of the arm: a pretend person pushes the hand, lets go, and we measure.

    python -m robotonic_arm teach-sim [--payload 0.5]

The arm's joints are stiff position servos (full torque at 1 deg of error, capped at the drive torque), like the
real STS servos behind their gears. The software sees only what the real servos report: joint angle and a noisy
load in % (1 % noise, 0.1 % steps). Its gravity model is deliberately 10 % off and does not know about a held
payload, so the auto re-zero and the deadband have to cope, as on the real arm.

A pretend person takes the hand and leads it 160 mm at 80 mm/s (forward, down, up, left, back-and-up), pulling it
along like a firm spring, then lets go.

Pass marks (proposed, for the PoC):
  - the arm follows at least 60 % of the lead, in the right direction (cos > 0.8), with less than 40 N of pull
  - after letting go the hand drifts less than 2 mm in the next 2 s (it does not fall)
  - hands off, the estimated push stays inside the deadband (no creeping on its own)
  - the hand never goes faster than 250 mm/s (ISO 10218-2 / ISO/TS 15066 hand-guiding speed)
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from .arm import Telemetry
from .config import READY_POSE, V6_JOINTS, JointCal
from .handguide import GuideSettings, HandGuide, MujocoGravity, nm_to_pct
from .motion import MotionStopped

GUIDED = ["yaw", "shoulder", "elbow", "wrist"]


class _Clock:
    def __init__(self, sim):
        self.sim = sim

    def now(self):
        return self.sim.d.time

    def sleep(self, dt):
        self.sim.advance(dt)


class _Cal:
    def get(self, name):
        return JointCal(sign=1.0)


@dataclass
class Push:
    """A person takes the hand and leads it: their hand moves at `speed_mm_s` along `direction` from t0 to t1, and
    pulls the arm's hand along like a spring (HAND_K) with damping, never harder than HAND_MAX_N. Then lets go."""

    t0: float
    t1: float
    direction: tuple  # world frame
    label: str
    speed_mm_s: float = 80.0


HAND_K, HAND_C, HAND_MAX_N = 400.0, 25.0, 40.0  # N/m, N s/m: a firm grip on the hand


@dataclass
class PushResult:
    label: str
    led_mm: float  # how far the person's hand went
    peak_force_n: float
    mean_force_n: float
    moved_mm: float
    direction_cos: float
    drift_after_release_mm: float
    peak_speed_mm_s: float


@dataclass
class SimReport:
    pushes: list = field(default_factory=list)
    hands_off_max_pct: dict = field(default_factory=dict)
    deadband_pct: dict = field(default_factory=dict)
    cad_masses: bool = False
    payload_kg: float = 0.0
    trace: list = field(default_factory=list)  # (t, tool xyz, pushing)
    stopped: str | None = None  # the guide stopped itself (and held): why, and during which lead

    def passed(self) -> bool:
        ok = all(p.moved_mm >= 0.6 * p.led_mm and p.direction_cos > 0.8 and p.drift_after_release_mm < 2.0
                 and p.peak_speed_mm_s <= 250 and p.peak_force_n < HAND_MAX_N for p in self.pushes)  # fmt: skip
        return ok and not self.stopped and all(self.hands_off_max_pct[n] < self.deadband_pct[n] for n in self.hands_off_max_pct)


class SimArm:
    """Just enough of robotonic_arm.arm.Arm for HandGuide, on top of MuJoCo."""

    def __init__(self, payload_kg: float = 0.0, noise_pct: float = 1.0, seed: int = 3, standin: bool = False):
        import sys

        from .simcheck import SIM_DIR

        if str(SIM_DIR) not in sys.path:
            sys.path.insert(0, str(SIM_DIR))
        import mujoco
        from robotonic_sim import model
        from robotonic_sim.speedtest import use_cad

        self.cad = use_cad(standin=standin)
        self.mj = mujoco
        self.model = model
        self.m = mujoco.MjModel.from_xml_string(model.to_mjcf(payload_kg=payload_kg, scene=False))
        self.d = mujoco.MjData(self.m)
        self.specs = {j.name: j for j in V6_JOINTS}
        self.names = MujocoGravity.SIM_NAMES
        self.qadr = {k: self.m.joint(v).qposadr[0] for k, v in self.names.items()}
        self.act = {k: self.m.actuator(v).id for k, v in self.names.items()}
        self.tool = self.m.site("tool").id
        self.hand_body = self.m.body("hand").id
        self.clock = _Clock(self)
        self.cal = _Cal()
        self.box = None
        self.offset = {}
        self.goal_deg: dict[str, float] = {}
        self.noise, self.rnd = noise_pct, random.Random(seed)
        self.force = (0.0, 0.0, 0.0)
        for k in self.names:
            deg = READY_POSE.get(k, 0.0)
            self.d.qpos[self.qadr[k]] = math.radians(deg)
            self.d.ctrl[self.act[k]] = math.radians(deg)
            self.goal_deg[k] = deg
            self.offset[k] = 0.0
        mujoco.mj_forward(self.m, self.d)

    # physics
    def advance(self, dt):
        n = max(1, int(round(dt / self.m.opt.timestep)))
        sh = self.qadr["shoulder"]
        sh_dof = self.m.joint(self.names["shoulder"]).dofadr[0]
        for _ in range(n):
            self.d.qfrc_applied[:] = 0
            # the balance springs (not in the MuJoCo bodies; simcheck counts them the same way)
            self.d.qfrc_applied[sh_dof] = -self.model.SHOULDER_SPRING_NM * math.sin(self.d.qpos[sh])
            if any(self.force):
                import numpy as np

                self.mj.mj_applyFT(self.m, self.d, np.array(self.force, float), np.zeros(3),
                                   self.d.site_xpos[self.tool].copy(), self.hand_body, self.d.qfrc_applied)  # fmt: skip
            self.mj.mj_step(self.m, self.d)

    def tool_xyz(self):
        return tuple(float(v) for v in self.d.site_xpos[self.tool])

    # the Arm interface HandGuide uses
    def telemetry(self, name) -> Telemetry:
        q = math.degrees(self.d.qpos[self.qadr[name]])
        nm = float(self.d.actuator_force[self.act[name]])
        pct = nm_to_pct(self.specs[name], nm) + self.rnd.gauss(0, self.noise)
        return Telemetry(raw=int(round(q * 1000)), speed=0, load_pct=round(pct, 1), volts=12.0, temp_c=30, status=0, moving=0, current_ma=0.0)

    def joint_deg(self, name, raw=None):
        return (raw if raw is not None else self.telemetry(name).raw) / 1000.0

    def encoder_deg(self, name):
        return None

    def torque_cap_pct(self, name):
        return self.specs[name].torque_limit_pct

    def set_servo_speed(self, name, deg_s):
        pass

    def command(self, goals):
        for k, v in goals.items():
            sp = self.specs[k]
            if not sp.lower_deg - 0.5 <= v <= sp.upper_deg + 0.5:
                raise ValueError(f"{k} {v}")
            self.d.ctrl[self.act[k]] = math.radians(v)
            self.goal_deg[k] = v

    def hold(self, names=None):
        self.command({k: math.degrees(self.d.qpos[self.qadr[k]]) for k in (names or self.names)})


class _ScaledGravity:
    """The model the software uses: 10 % heavier than the 'real' (simulated) arm and without the payload."""

    def __init__(self, base: MujocoGravity, scale: float):
        self.base, self.scale = base, scale

    def __call__(self, pose):
        return {k: self.scale * v for k, v in self.base(pose).items()}

    def per_kg(self, pose):
        return {k: self.scale * v for k, v in self.base.per_kg(pose).items()}

    def lever_m(self, pose):
        return self.base.lever_m(pose)


DEFAULT_PUSHES = [
    Push(2.0, 4.0, (1.0, 0.0, 0.0), "forward"),
    Push(6.5, 8.5, (0.0, 0.0, -1.0), "down"),
    Push(11.0, 13.0, (0.0, 0.0, 1.0), "up"),
    Push(15.5, 17.5, (0.0, 1.0, 0.0), "left"),
    Push(20.0, 21.5, (-0.7, 0.0, 0.7), "back and up"),
]


def run(payload_kg: float = 0.0, pushes=None, model_error: float = 1.10, settings: GuideSettings | None = None,
        standin: bool = False, seed: int = 3) -> SimReport:  # fmt: skip
    sim = SimArm(payload_kg=payload_kg, seed=seed, standin=standin)
    gravity = _ScaledGravity(MujocoGravity({n: sim.specs[n] for n in GUIDED}, payload_kg=0.0, standin=standin), model_error)
    pushes = pushes or DEFAULT_PUSHES
    state = {"enabled": False}
    guide = HandGuide(sim, GUIDED, gravity, settings=settings, enable=lambda: state["enabled"], check_encoder=False)
    rep = SimReport(cad_masses=sim.cad, payload_kg=payload_kg, deadband_pct={n: guide.s.deadband_pct[n] for n in GUIDED})
    rep.hands_off_max_pct = {n: 0.0 for n in GUIDED}
    guide.start()
    t_end = max(p.t1 for p in pushes) + 2.5
    hz = guide.s.hz
    marks = {}
    speeds = {p.label: 0.0 for p in pushes}
    lead_start: dict = {}
    forces: dict = {}
    prev = sim.tool_xyz()
    while sim.d.time < t_end:
        t = sim.d.time
        state["enabled"] = t >= 1.5  # settle + re-zero for 1.5 s first, then guiding stays on (enable held)
        active = next((p for p in pushes if p.t0 <= t < p.t1), None)
        if active is not None:
            if active.label not in lead_start:
                lead_start[active.label] = sim.tool_xyz()
            u = active.direction
            nu = math.sqrt(sum(x * x for x in u))
            target = [lead_start[active.label][i] + u[i] / nu * active.speed_mm_s / 1000 * (t - active.t0) for i in range(3)]
            tool = sim.tool_xyz()
            vel = [(tool[i] - prev[i]) * hz for i in range(3)]
            f = [HAND_K * (target[i] - tool[i]) - HAND_C * vel[i] for i in range(3)]
            fn = math.sqrt(sum(x * x for x in f))
            if fn > HAND_MAX_N:
                f = [x * HAND_MAX_N / fn for x in f]
                fn = HAND_MAX_N
            forces.setdefault(active.label, []).append(fn)
            sim.force = tuple(f)
        else:
            sim.force = (0.0, 0.0, 0.0)
        try:
            tick = guide.tick()
        except MotionStopped as e:
            rep.stopped = f"{e} (during '{active.label if active else 'hands off'}' at {t:.1f} s)"
            pushes = [p for p in pushes if (p.label, "later") in marks]
            break
        xyz = sim.tool_xyz()
        v = math.dist(xyz, prev) * hz * 1000
        prev = xyz
        rep.trace.append((round(t, 3), xyz, active.label if active else ""))
        for p in pushes:
            if abs(t - p.t0) < 0.5 / hz:
                marks[(p.label, "start")] = xyz
            if abs(t - p.t1) < 0.5 / hz:
                marks[(p.label, "end")] = xyz
            if abs(t - (p.t1 + 0.3)) < 0.5 / hz:
                marks[(p.label, "settled")] = xyz
            if abs(t - (p.t1 + 2.3)) < 0.5 / hz:
                marks[(p.label, "later")] = xyz
            if p.t0 <= t < p.t1 + 0.3:
                speeds[p.label] = max(speeds[p.label], v)
        far_from_push = t >= 1.5 and active is None and all(not (p.t1 <= t < p.t1 + 0.5) for p in pushes)
        if far_from_push:
            for n in GUIDED:
                rep.hands_off_max_pct[n] = max(rep.hands_off_max_pct[n], abs(tick.joints[n].hand_pct))
    guide.stop()
    for p in pushes:
        a, b = marks[(p.label, "start")], marks[(p.label, "settled")]
        mv = [b[i] - a[i] for i in range(3)]
        dist = math.sqrt(sum(x * x for x in mv))
        f = math.sqrt(sum(x * x for x in p.direction))
        cos = sum(mv[i] * p.direction[i] for i in range(3)) / max(dist * f, 1e-9)
        drift = math.dist(marks[(p.label, "settled")], marks[(p.label, "later")]) * 1000
        fs = forces.get(p.label, [0.0])
        rep.pushes.append(PushResult(p.label, p.speed_mm_s * (p.t1 - p.t0), max(fs), sum(fs) / len(fs), dist * 1000, cos,
                                     drift, speeds[p.label]))  # fmt: skip
    return rep


def print_report(rep: SimReport, say=print) -> None:
    say(f"Hand guiding in MuJoCo ({'CAD masses' if rep.cad_masses else 'stand-in masses'}, payload {rep.payload_kg:g} kg "
        f"unknown to the software, gravity model 10 % off, 1 % load noise)")  # fmt: skip
    say("  lead            hand went   arm followed  direction  force needed (peak / mean)  drift 2 s after letting go  peak speed")
    for p in rep.pushes:
        say(f"  {p.label:14s} {p.led_mm:5.0f} mm    {p.moved_mm:5.0f} mm     cos {p.direction_cos:4.2f}   "
            f"{p.peak_force_n:4.1f} / {p.mean_force_n:4.1f} N               {p.drift_after_release_mm:5.2f} mm"
            f"                   {p.peak_speed_mm_s:4.0f} mm/s")  # fmt: skip
    say("  hands off, biggest push the software thought it felt (must stay under the deadband):")
    say("    " + "  ".join(f"{n} {rep.hands_off_max_pct[n]:.1f}/{rep.deadband_pct[n]:g} %" for n in rep.hands_off_max_pct))
    if rep.stopped:
        say(f"  STOPPED AND HELD: {rep.stopped}")
    say("PASS" if rep.passed() else "FAIL")


def main(payload_kg: float = 0.0) -> int:
    rep = run(payload_kg=payload_kg)
    print_report(rep)
    return 0 if rep.passed() else 1
