"""Hand guiding: teach Kimmy by pushing his arm, without the arm ever going limp.

The SO-101 Freedrive switched the motors OFF, so the person had to hold the arm up. Kimmy's joints are servos
behind 1:3 to 1:14 gears that you can't push by hand anyway, and the arm must never drop when someone lets go.
So here the motors stay ON and holding the whole time. The software feels the hand instead:

  1. Every servo reports how hard it is working (Present_Load, % of its full torque).
  2. A gravity model says how hard it SHOULD be working just to hold the arm in this pose (MuJoCo model of the
     arm, corrected per joint by `teach learn`, and re-zeroed by itself whenever nobody is guiding).
  3. The difference is the hand: a push forward makes the shoulder servo work less (or more, the other way).
  4. Each joint then moves its goal a little in the direction of the push (admittance control):
         speed = gain x (hand - deadband), capped at a slow teaching speed.
  5. Let go -> the difference falls inside the deadband -> the speed is 0 -> the goal stays put and the servo,
     which never stopped holding, keeps the arm exactly there. Nothing to switch, nothing to fall.

Safety (on every tick, 50 Hz): only moves while the enable button is held (or guiding is switched on); stops and
holds on the stop button, servo fault, overheating, the AS5600 disagreeing with the servo, a push that is much
too hard (a bump, not a guide), or the servo sitting at its torque cap. Slows down near the joint limits.

UNTESTED ON HARDWARE (26 Dec 2026). Tested on the fake servos and the MuJoCo model only. Present_Load on the STS
servos is a PWM duty reading, so its noise, friction and sign on the real arm decide the deadband and gain;
`teach learn` measures them before the first guide.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .arm import Arm
from .config import LOG_DIR, STALL_NM, JointSpec
from .events import log_event
from .feetech import status_errors
from .motion import ENC_DEG, HOT_C, MotionStopped

GRAVITY_FILE = LOG_DIR.parent / "robotonic_arm_handguide.json"
EFF_DEFAULT = 0.8  # gear efficiency, same as simcheck


# ------------------------------------------------------------------ settings


@dataclass
class GuideSettings:
    """Starting values for the first bench day. `teach learn` measures the noise and suggests the deadband."""

    deadband_pct: dict = field(default_factory=lambda: {"yaw": 3.0, "shoulder": 3.0, "elbow": 3.5, "wrist": 3.5, "roll": 4.0})
    # How easily the hand moves: tool speed per newton of push. Each joint turns at  K x torque / lever^2,  where the
    # lever is that joint's distance to the grip point in this pose, so a push feels the same whichever joint takes it.
    tool_mm_s_per_n: float = 20.0
    lever_m: dict = field(default_factory=lambda: {"yaw": 0.30, "shoulder": 0.40, "elbow": 0.28, "wrist": 0.20, "roll": 0.05})  # without a model
    min_lever_m: float = 0.08
    max_tool_mm_s: float = 200.0  # hand-guiding speed cap at the grip point (ISO 10218-2 uses 250 mm/s)
    teach_speed_deg_s: dict = field(default_factory=lambda: {"yaw": 20.0, "shoulder": 20.0, "elbow": 30.0, "wrist": 40.0, "roll": 40.0})
    filter_s: float = 0.06  # low-pass on the load reading (servo PWM is noisy)
    release_fraction: float = 0.6  # hysteresis: starts above the deadband, stops below 0.6 x deadband
    bump_n: float = 60.0  # a push above this (at the grip point) is a bump or a stuck joint, not guiding: stop and hold
    limit_slow_deg: float = 12.0  # slow down over the last 12 deg before a joint limit
    limit_margin_deg: float = 2.0  # never closer than this to a limit
    rezero_s: float = 1.5  # while not guiding, the model offset follows the reading with this time constant
    hz: float = 50.0
    max_payload_kg: float = 1.5  # the arm's rated payload is 1 kg

    def get(self, table: dict, name: str, default: float) -> float:
        return float(table.get(name, default))


# ------------------------------------------------------------------ gravity model


def nm_to_pct(spec: JointSpec, nm: float, eff: float = EFF_DEFAULT) -> float:
    """Joint torque (N m) -> servo load in % of the servo's full torque, through its gear."""
    return nm / (STALL_NM[spec.model] * spec.ratio * eff) * 100.0


def pct_to_nm(spec: JointSpec, pct: float, eff: float = EFF_DEFAULT) -> float:
    return pct / 100.0 * STALL_NM[spec.model] * spec.ratio * eff


@dataclass
class JointFit:
    """measured_hold_pct = scale x model_pct + offset (joint direction). From `teach learn`; 1 and 0 until then."""

    scale: float = 1.0
    offset: float = 0.0
    noise_pct: float | None = None  # standard deviation of the load while holding still
    load_sign: float = 1.0  # +1 when Present_Load is + while the servo pushes its shaft toward + ticks


@dataclass
class GravityFit:
    joints: dict[str, JointFit] = field(default_factory=dict)
    learned: str | None = None

    @classmethod
    def load(cls, path: Path | None = None) -> "GravityFit":
        p = Path(path) if path else GRAVITY_FILE
        if not p.exists():
            return cls()
        d = json.loads(p.read_text())
        return cls({k: JointFit(**v) for k, v in d.get("joints", {}).items()}, d.get("learned"))

    def save(self, path: Path | None = None) -> Path:
        p = Path(path) if path else GRAVITY_FILE
        p.write_text(json.dumps({"learned": self.learned, "joints": {k: asdict(v) for k, v in self.joints.items()}}, indent=2))
        return p

    def get(self, name: str) -> JointFit:
        return self.joints.setdefault(name, JointFit())


class MujocoGravity:
    """Holding torque per joint from the MuJoCo model of the arm (CAD masses when the export is on this machine)."""

    SIM_NAMES = {"yaw": "shoulder_pan", "shoulder": "shoulder_lift", "elbow": "elbow_flex", "wrist": "wrist_flex", "roll": "wrist_roll"}

    def __init__(self, specs: dict[str, JointSpec], payload_kg: float = 0.0, standin: bool = False):
        import sys

        from .simcheck import SIM_DIR

        if str(SIM_DIR) not in sys.path:
            sys.path.insert(0, str(SIM_DIR))
        import mujoco
        from robotonic_sim import model
        from robotonic_sim.speedtest import use_cad

        self.cad = use_cad(standin=standin)
        self.mujoco, self.model = mujoco, model
        self.m = mujoco.MjModel.from_xml_string(model.to_mjcf(payload_kg=payload_kg, scene=False))
        self.d = mujoco.MjData(self.m)
        self.specs = specs
        self.qadr = {k: self.m.joint(v).qposadr[0] for k, v in self.SIM_NAMES.items()}
        self.dadr = {k: self.m.joint(v).dofadr[0] for k, v in self.SIM_NAMES.items()}

    def hold_nm(self, pose: dict[str, float]) -> dict[str, float]:
        d = self.d
        d.qpos[:] = 0
        d.qvel[:] = 0
        for k, a in self.qadr.items():
            d.qpos[a] = math.radians(pose.get(k, 0.0))
        self.mujoco.mj_forward(self.m, d)
        out = {}
        for k, a in self.dadr.items():
            tau = float(d.qfrc_bias[a])
            if k == "shoulder":
                tau += self.model.SHOULDER_SPRING_NM * math.sin(d.qpos[self.qadr[k]])
            out[k] = tau
        return out

    def __call__(self, pose: dict[str, float]) -> dict[str, float]:
        """Holding effort per joint in % of servo full torque (joint direction)."""
        return {k: nm_to_pct(self.specs[k], v) for k, v in self.hold_nm(pose).items() if k in self.specs}

    def lever_m(self, pose: dict[str, float]) -> dict[str, float]:
        """Each joint's distance from its axis to the grip point (m), this pose. Call after __call__."""
        import numpy as np

        p = self.d.site_xpos[self.m.site("tool").id]
        out = {}
        for k, v in self.SIM_NAMES.items():
            jid = self.m.joint(v).id
            a, u = self.d.xanchor[jid], self.d.xaxis[jid]
            r = p - a
            out[k] = float(np.linalg.norm(r - np.dot(r, u) * u))
        return out

    def per_kg(self, pose: dict[str, float]) -> dict[str, float]:
        """Extra holding effort per joint (%) for each kg held at the grip point, in this pose (J^T x m g).
        Call right after __call__ with the same pose (it reuses the forward pass)."""
        import numpy as np

        jacp = np.zeros((3, self.m.nv))
        self.mujoco.mj_jacSite(self.m, self.d, jacp, None, self.m.site("tool").id)
        tau = jacp.T @ np.array([0.0, 0.0, 9.81])
        return {k: nm_to_pct(self.specs[k], float(tau[a])) for k, a in self.dadr.items() if k in self.specs}


def zero_gravity(pose: dict[str, float]) -> dict[str, float]:
    """No model: the auto re-zero alone. Fine for yaw and roll, and for short strokes on the others."""
    return {}


# ------------------------------------------------------------------ the controller


@dataclass
class JointState:
    hand_pct: float = 0.0  # filtered estimate of the hand's push, joint direction (+ = pushes the joint to +)
    speed_deg_s: float = 0.0
    moving: bool = False
    offset_pct: float = 0.0  # running correction learned while hands-off (constant part of the model error)
    raw_load_pct: float = 0.0


@dataclass
class GuideTick:
    pose: dict[str, float]
    joints: dict[str, JointState]
    enabled: bool
    moving: bool


class HandGuide:
    """Call start(), then tick() at `settings.hz` (it sleeps on the arm's clock), then stop()."""

    def __init__(self, arm: Arm, names, gravity=zero_gravity, fit: GravityFit | None = None,
                 settings: GuideSettings | None = None, enable=None, check_encoder: bool = True):  # fmt: skip
        self.arm, self.names = arm, [n for n in names if n != "grip"]
        self.gravity, self.fit = gravity, fit or GravityFit()
        self.s = settings or GuideSettings()
        self.enable = enable or (lambda: True)
        self.check_encoder = check_encoder
        self.state = {n: JointState() for n in self.names}
        self.goals: dict[str, float] = {}
        self.started = False
        self.payload_kg = 0.0  # what Kimmy seems to be holding, estimated while nobody guides (needs per_kg)

    # -------------------------------------------------- helpers
    def _measured_pct(self, name: str, load_pct: float) -> float:
        """Servo load (servo direction) -> effort the servo puts on the joint, joint direction."""
        return self.arm.cal.get(name).sign * self.fit.get(name).load_sign * load_pct

    def _expected_pct(self, name: str, model_pct: dict) -> float:
        f = self.fit.get(name)
        return f.scale * model_pct.get(name, 0.0) + f.offset

    def _limit_speed(self, name: str, v: float, goal: float) -> float:
        sp, s = self.arm.specs[name], self.s
        lo, hi = sp.lower_deg + s.limit_margin_deg, sp.upper_deg - s.limit_margin_deg
        room = (hi - goal) if v > 0 else (goal - lo)
        if room <= 0:
            return 0.0
        if room < s.limit_slow_deg:
            v *= max(room / s.limit_slow_deg, 0.1)
        return v

    def _speeds(self, excess_nm: dict, lever_of: dict) -> dict[str, float]:
        """Joint speeds (deg/s) from the hand's torques: each joint turns at K x torque / lever^2, so the grip point
        moves at about K mm/s per newton whichever joint takes the push. Capped per joint (teach speed, and the
        grip-point speed cap through that joint's lever).

        (Tried 26 Dec: a full Jacobian version, qdot = K (J^T J + R)^-1 tau. In the MuJoCo test it moved the wrist
        and yaw too little, so they ran into their torque caps. The per-joint version passed; keep it simple.)"""
        s = self.s
        K = s.tool_mm_s_per_n / 1000.0
        out = {}
        for n in self.names:
            lever = max(lever_of.get(n, 0.3), s.min_lever_m)
            v = math.degrees(K * excess_nm.get(n, 0.0) / lever**2)
            cap = min(s.get(s.teach_speed_deg_s, n, 10.0), self.arm.specs[n].max_speed_deg_s, math.degrees(s.max_tool_mm_s / 1000 / lever))
            out[n] = max(-cap, min(cap, v))
        return out

    def _check_mains(self) -> None:
        """Power cut while teaching: stop guiding, then hand over to the power-cut code (safe_rest.watch_mains, from
        the "Keep Kimmy safe in power cuts" work, when it is installed) so it behaves the same as in any skill."""
        box = self.arm.box
        if box is None or not hasattr(box, "mains") or box.mains() is not False:
            return
        self.hold()
        log_event("hand_guide_mains_lost", joints=self.names, goal_deg=dict(self.goals))
        try:
            from .safe_rest import watch_mains  # type: ignore[import-not-found]
        except ImportError:
            watch_mains = None
        if watch_mains is not None:
            watch_mains(self.arm)
            raise MotionStopped("mains power lost while teaching: went to rest on the backup bank")
        raise MotionStopped("mains power lost while teaching: holding (no backup-power code installed)")

    def _stop(self, reason: str, kind: str):
        self.hold()
        log_event(kind, reason=reason, joints=self.names, mode="hand_guide", goal_deg=dict(self.goals))
        raise MotionStopped(reason)

    # -------------------------------------------------- public
    def start(self) -> None:
        """Torque must already be on (after `startup`). Goals start where the joints are."""
        for n in self.names:
            self.goals[n] = self.arm.goal_deg.get(n, self.arm.joint_deg(n))
        self.started = True
        log_event("hand_guide_start", joints=self.names)

    def hold(self) -> None:
        """Freeze the goals where they are now. The servos keep holding."""
        for st in self.state.values():
            st.speed_deg_s, st.moving = 0.0, False
        if self.goals:
            try:
                self.arm.command(dict(self.goals))
            except Exception:  # noqa: BLE001 - a hold must never raise on top of a stop
                self.arm.hold(self.names)

    def stop(self) -> None:
        self.hold()
        self.started = False
        log_event("hand_guide_stop", joints=self.names, goal_deg=dict(self.goals))

    def tick(self) -> GuideTick:
        arm, s = self.arm, self.s
        dt = 1.0 / s.hz
        box = arm.box
        if box is not None and box.estop():
            self._stop("the stop button (or hand stop) was pressed", "estop")
        self._check_mains()
        enabled = bool(self.enable())
        tel = {n: arm.telemetry(n) for n in self.names}
        pose = {n: arm.joint_deg(n, t.raw) for n, t in tel.items()}
        full_pose = {**arm.goal_deg, **pose}
        model_pct = self.gravity(full_pose)
        per_kg = self.gravity.per_kg(full_pose) if hasattr(self.gravity, "per_kg") else {}
        levers = self.gravity.lever_m(full_pose) if hasattr(self.gravity, "lever_m") else {}
        excess_nm: dict[str, float] = {}
        lever_of: dict[str, float] = {}
        a = min(1.0, dt / max(s.filter_s, 1e-6))
        a_rezero = min(1.0, dt / max(s.rezero_s, 1e-6))
        any_moving = False
        new_goals = dict(self.goals)
        measured = {n: self._measured_pct(n, tel[n].load_pct) for n in self.names}
        if not enabled and per_kg:
            # A held cup changes the load differently in every pose, so a fixed offset can't absorb it: estimate
            # the payload mass from the joints that feel it (least squares on J^T m g), quickly (0.5 s).
            num = den = 0.0
            for n in self.names:
                p = per_kg.get(n, 0.0)
                r = measured[n] - (self._expected_pct(n, model_pct) + self.state[n].offset_pct + self.payload_kg * p)
                num, den = num + r * p, den + p * p
            if den > 1.0:
                self.payload_kg = max(-0.5, min(s.max_payload_kg, self.payload_kg + min(1.0, dt / 0.5) * num / den))
        for n in self.names:
            t, st = tel[n], self.state[n]
            errs = status_errors(t.status)
            if errs:
                self._stop(f"{n}: servo reports {', '.join(errs)}", "servo_fault")
            if t.temp_c > HOT_C:
                self._stop(f"{n}: servo at {t.temp_c} C (limit {HOT_C})", "servo_hot")
            if self.check_encoder:
                enc = arm.encoder_deg(n)
                if enc is not None and abs(enc - pose[n]) > ENC_DEG:
                    self._stop(f"{n}: servo says {pose[n]:.1f} deg, the AS5600 says {enc:.1f}", "encoder_mismatch")
            st.raw_load_pct = t.load_pct
            expected = self._expected_pct(n, model_pct) + st.offset_pct + self.payload_kg * per_kg.get(n, 0.0)
            hand_now = expected - measured[n]  # servo works less than needed -> something else (the hand) helps
            st.hand_pct += a * (hand_now - st.hand_pct)
            db = s.get(s.deadband_pct, n, 3.0)
            if not enabled:
                # nobody is guiding: whatever is left is model error. Learn it slowly (only when it is small).
                if abs(hand_now) < 3 * db:
                    st.offset_pct -= a_rezero * hand_now
                st.speed_deg_s, st.moving = 0.0, False
                continue
            lever = max(levers.get(n, s.get(s.lever_m, n, 0.3)), s.min_lever_m)
            if abs(pct_to_nm(arm.specs[n], st.hand_pct)) / lever > s.bump_n:
                self._stop(f"{n}: push of about {abs(pct_to_nm(arm.specs[n], st.hand_pct)) / lever:.0f} N is far more than a hand "
                           f"guide ({s.bump_n:g} N). A bump, a blocked joint or a wrong gravity model.", "guide_bump")  # fmt: skip
            if abs(t.load_pct) >= 0.97 * arm.torque_cap_pct(n):
                self._stop(f"{n}: servo at its torque cap ({t.load_pct:.0f} %)", "cap_trip")
            start_at, stop_at = db, db * s.release_fraction
            mag = abs(st.hand_pct)
            st.moving = mag > start_at or (st.moving and mag > stop_at)
            excess_nm[n] = pct_to_nm(arm.specs[n], math.copysign(max(mag - stop_at, 0.0), st.hand_pct)) if st.moving else 0.0
            lever_of[n] = lever
        if enabled:
            speeds = self._speeds(excess_nm, lever_of)
            for n in self.names:
                v = self._limit_speed(n, speeds[n], new_goals[n])
                self.state[n].speed_deg_s = v
                any_moving |= v != 0.0
                if v:
                    # the goal may not run far ahead of the joint: if the arm can't follow (blocked, too weak) the
                    # goal must not wind up and spring the arm on later. 1.5 deg leaves room for the servo's droop.
                    g = new_goals[n] + v * dt
                    lim = max(abs(v) * 0.2, 1.5)
                    new_goals[n] = min(g, pose[n] + lim) if v > 0 else max(g, pose[n] - lim)
        if any_moving:
            for n in self.names:
                arm.set_servo_speed(n, max(abs(self.state[n].speed_deg_s) * 1.5, 2.0))
            arm.command(new_goals)
            self.goals = new_goals
        arm.clock.sleep(dt)
        return GuideTick(pose, self.state, enabled, any_moving)


# ------------------------------------------------------------------ learning the gravity correction


def learn(arm: Arm, names, gravity, poses: list[dict[str, float]] | None = None, say=print, settle_s: float = 1.0,
          samples: int = 25, speed_deg_s: float | None = None) -> GravityFit:  # fmt: skip
    """Move slowly through a few poses, hold still, average each servo's load, fit scale + offset per joint
    against the model. Also measures the load noise (sets the deadband). Nobody touches the arm meanwhile."""
    from .motion import move

    names = [n for n in names if n != "grip"]
    here = {n: arm.goal_deg[n] for n in names}
    if poses is None:
        poses = default_learn_poses(arm, names)
    rows: dict[str, list[tuple[float, float]]] = {n: [] for n in names}
    noise: dict[str, list[float]] = {n: [] for n in names}
    for i, p in enumerate(poses, 1):
        target = {n: p.get(n, here[n]) for n in names}
        say(f"  pose {i}/{len(poses)}: " + ", ".join(f"{n} {v:.0f}" for n, v in target.items()))
        move(arm, target, speed_deg_s)
        t_end = arm.clock.now() + settle_s
        while arm.clock.now() < t_end:
            arm.clock.sleep(0.02)
        loads: dict[str, list[float]] = {n: [] for n in names}
        for _ in range(samples):
            for n in names:
                loads[n].append(arm.cal.get(n).sign * arm.telemetry(n).load_pct)
            arm.clock.sleep(0.02)
        model = gravity({**arm.goal_deg})
        for n in names:
            m = sum(loads[n]) / len(loads[n])
            rows[n].append((model.get(n, 0.0), m))
            noise[n].append(_std(loads[n]))
    move(arm, here, speed_deg_s)
    fit = GravityFit(learned=_today())
    for n in names:
        xs, ys = zip(*rows[n])
        scale, offset = _line_fit(xs, ys)
        load_sign = 1.0
        if scale < 0:  # Present_Load reads the other way round on this servo
            load_sign, scale, offset = -1.0, -scale, -offset
        if max(xs) - min(xs) < 1.0:  # the model barely changes over these poses (yaw, roll): offset only, sign unknown
            load_sign, scale, offset = 1.0, 1.0, sum(ys) / len(ys) - sum(xs) / len(xs)
        fit.joints[n] = JointFit(scale=round(scale, 3), offset=round(offset, 2), noise_pct=round(max(noise[n]), 2), load_sign=load_sign)
    return fit


def default_learn_poses(arm: Arm, names) -> list[dict[str, float]]:
    """Five poses around where the arm is, each joint +-15 deg (inside its limits)."""
    here = {n: arm.goal_deg[n] for n in names}

    def clamp(n, v):
        sp = arm.specs[n]
        return max(sp.lower_deg + 5, min(sp.upper_deg - 5, v))

    out = [dict(here)]
    for k in (1, -1):
        out.append({n: clamp(n, here[n] + k * 15) for n in names if n in ("shoulder", "elbow", "wrist")})
        out.append({n: clamp(n, here[n] + k * (15 if n != "elbow" else -15)) for n in names if n in ("shoulder", "elbow", "wrist")})
    return out


def suggest_deadband(fit: GravityFit, settings: GuideSettings) -> dict[str, float]:
    """4 x the measured noise, at least 2 %: well above noise, still a light push."""
    out = {}
    for n, f in fit.joints.items():
        if f.noise_pct is not None:
            out[n] = round(max(2.0, 4 * f.noise_pct), 1)
            settings.deadband_pct[n] = out[n]
    return out


def _line_fit(xs, ys) -> tuple[float, float]:
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx < 1e-9:
        return 1.0, my - mx
    k = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return k, my - k * mx


def _std(v) -> float:
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))


def _today() -> str:
    import time

    return time.strftime("%Y-%m-%d")
