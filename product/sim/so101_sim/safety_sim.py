"""Test the real arm's safety path in the twin: the same GuardedRobot, move_to and torque limits as on COM4.

    python -m so101_sim safety-test                 # run every scenario, print what happened
    python -m so101_sim torque-limits --payload-g 250 --write     # work out the limits, save so101_safety.json

Scenarios (each runs `retarget.robot.move_to` through `retarget.safety.GuardedRobot` on a TwinRobot):
  stale    the distance sensor stops sending halfway through a move -> stop, hold, how far it coasts
  slow     a hand appears 10 cm in front of the wrist sensor for 1 s -> joint speed cap, no jump after
  latch    a hand 4 cm away -> stop; the hand goes away -> still stopped until reset()
  button   the ESP32 STOP button (or the stop word through a StopLatch) -> stop
  push     the arm is told to go 3 cm into the table: force on the table at full torque, with the torque
           limits, and with the contact stop
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import mujoco
import numpy as np

from . import scene
from .replay import SerialChain  # noqa: F401  (puts product/teach on the import path)
from .twin_robot import TwinRobot
from retarget import robot as rr  # noqa: E402
from retarget import safety, tof  # noqa: E402
from retarget.kinematics import SO101IK  # noqa: E402

HZ = 30.0
FULL_NM = 1.9  # STS3215 stall torque at 7.4 V (Waveshare); the twin's servos get this at 100 %
STILL_MM_S = 5.0


class SimToF(tof.ToFReader):
    """The wrist distance sensor, driven by a script on the twin's clock instead of a serial port.

    nearest(t) -> distance in mm of the nearest thing (None = nothing in range); frames stop at `dead_after` s.
    """

    def __init__(self, clock, nearest=lambda t: None, dead_after: float | None = None, table_mm: float = 400.0):
        self.clock, self.nearest, self.dead_after, self.table_mm = clock, nearest, dead_after, table_mm
        self.stopped = False
        self.near_mm = None
        self._frame_t: float | None = None
        self.latest = None
        self.latest_at = None
        self.update()

    def update(self) -> None:
        t = self.clock()
        if self.dead_after is not None and t >= self.dead_after:
            return  # no new frames: latest stays the last good one, as on the real reader
        mm = np.full((tof.N, tof.N), self.table_mm)
        d = self.nearest(t)
        if d is not None:
            mm[3:5, 3:5] = d
        self.latest, self._frame_t = tof.Frame(int(t * 1000), mm), t

    def age_s(self) -> float | None:
        return None if self._frame_t is None else self.clock() - self._frame_t

    def state(self, max_age_s: float = 0.5, **kw) -> str:
        self.update()
        return super().state(max_age_s, **kw)


def _no_sleep(_s: float) -> None:
    pass


def _arm(cfg: safety.SafetyConfig | None = None, sources=(), q0=None, gripper_open: float = 1.0):
    """TwinRobot wrapped exactly like retarget.robot.connect does (torque limits, sensor, guard)."""
    chain = SerialChain.from_urdf()
    ik = SO101IK(chain)
    q0 = q0 if q0 is not None else ik.solve(np.array([0.18, 0.10, 0.12]), pitch=np.radians(-45)).q
    twin = TwinRobot(q0, gripper_open, hz=HZ, full_torque_nm=FULL_NM)
    twin.step(15)  # settle under gravity
    cfg = cfg or safety.SafetyConfig()
    if cfg.torque_limit_pct:
        safety.apply_torque_limits(twin, cfg.torque_limit_pct, say=lambda s: None)
    srcs = [s(twin) if callable(s) and not hasattr(s, "state") else s for s in sources]
    g = safety.GuardedRobot(twin, safety.Guard(srcs), cfg, clock=twin.clock, say=lambda s: None)
    return twin, g, chain, ik


def _move(g, twin, ik, target_xyz, speed_deg_s: float = 45.0, record=None):
    """One move_to through the guard, recording tool position and joint angles every tick."""
    mapping = rr.JointMapping()
    q_from = rr.current_joints(g, mapping)
    q_to = ik.solve(np.asarray(target_xyz, float), pitch=np.radians(-45), q_prev=q_from).q
    rec = record if record is not None else []
    orig = twin.send_action

    def send(a):
        out = orig(a)
        rec.append((twin.t, twin.tool(), twin.joints(), g.state))
        return out

    twin.send_action = send
    old_sleep, rr.time.sleep = rr.time.sleep, _no_sleep
    try:
        rr.move_to(g, mapping, q_from, q_to, 1.0, np.radians(speed_deg_s), HZ)
        if g.halted:  # keep the control loop running for 1.5 s, as a real program would (it holds)
            for _ in range(int(1.5 * HZ)):
                g.send_action(mapping.to_action(q_to, 1.0))
    finally:
        rr.time.sleep = old_sleep
        twin.send_action = orig
    return rec


def _standstill(rec, t_stop: float):
    """Time from t_stop until the tool moves slower than 5 mm/s, and the distance it moved in that time."""
    pts = [(t, p) for t, p, _, _ in rec if t >= t_stop]
    for i in range(1, len(pts)):
        v = np.linalg.norm(pts[i][1] - pts[i - 1][1]) / (pts[i][0] - pts[i - 1][0]) * 1000
        if v < STILL_MM_S:
            return pts[i][0] - t_stop, float(np.linalg.norm(pts[i][1] - pts[0][1]) * 1000)
    return math.inf, float(np.linalg.norm(pts[-1][1] - pts[0][1]) * 1000)


def scenario_stale() -> dict:
    holder = {}
    twin, g, chain, ik = _arm(sources=[lambda tw: safety.ToFSource(holder.setdefault("r", SimToF(tw.clock, dead_after=tw.t + 0.3)), safety.SafetyConfig())])
    t_dead = holder["r"].dead_after
    rec = _move(g, twin, ik, [0.26, -0.10, 0.10], speed_deg_s=30.0)
    t_stop = next(t for t, _, _, s in rec if s == "stop")
    still_s, coast_mm = _standstill(rec, t_stop)
    drift = float(np.linalg.norm(rec[-1][1] - rec[-int(HZ)][1]) * 1000)
    return {"scenario": "stale", "sensor_dead_at_s": round(t_dead, 2), "stop_at_s": round(t_stop, 2),
            "detect_ms": round((t_stop - t_dead) * 1000), "standstill_ms": round(still_s * 1000), "coast_mm": round(coast_mm, 1),
            "drift_last_s_mm": round(drift, 1), "halted": g.halted, "reason": g.guard.tripped}  # fmt: skip


def scenario_slow() -> dict:
    holder = {}

    def src(tw):
        t0 = tw.t
        holder["r"] = SimToF(tw.clock, nearest=lambda t: 100.0 if t0 + 0.5 <= t < t0 + 1.5 else None)
        return safety.ToFSource(holder["r"], safety.SafetyConfig())

    twin, g, chain, ik = _arm(sources=[src])
    target = [0.26, -0.12, 0.10]
    rec = _move(g, twin, ik, target, speed_deg_s=45.0)
    goals = [(t, np.array([a[f"{j}.pos"] for j in scene.ARM_JOINTS])) for t, a in twin.sent]
    gd = [(goals[i][0], np.abs(goals[i][1] - goals[i - 1][1]).max() * HZ) for i in range(1, len(goals))]
    st = {round(t, 4): s for t, _, _, s in rec}
    slow_goal = [v for t, v in gd if st.get(round(t + 1 / HZ, 4)) == "slow"]
    qd = [(np.degrees(np.abs(rec[i][2] - rec[i - 1][2]).max()) * HZ, rec[i][3]) for i in range(1, len(rec))]
    slow_arm = [v for v, s in qd if s == "slow"]
    end_err = float(np.linalg.norm(rec[-1][1] - np.array(target)) * 1000)
    return {"scenario": "slow", "slow_ticks": len(slow_arm), "max_goal_deg_s_slow": round(max(slow_goal), 1) if slow_goal else None,
            "max_joint_deg_s_slow": round(max(slow_arm), 1) if slow_arm else None, "max_joint_deg_s_all": round(max(v for v, _ in qd), 1),
            "cap_slow": g.cfg.slow_deg_s, "cap_free": g.cfg.max_deg_s, "reached_target_mm": round(end_err, 1), "halted": g.halted}  # fmt: skip


def scenario_latch() -> dict:
    holder = {}

    def src(tw):
        t0 = tw.t
        holder["r"] = SimToF(tw.clock, nearest=lambda t: 40.0 if t0 + 0.5 <= t < t0 + 0.8 else None)
        return safety.ToFSource(holder["r"], safety.SafetyConfig())

    twin, g, chain, ik = _arm(sources=[src])
    _move(g, twin, ik, [0.26, -0.10, 0.10])
    halted_after_hand_left = g.halted
    ok = g.reset()
    return {"scenario": "latch", "halted_after_hand_left": halted_after_hand_left, "reset_ok": ok, "halted_after_reset": g.halted,
            "reason": g.reason or "", "log": g.log}  # fmt: skip


def scenario_button() -> dict:
    latch = safety.StopLatch()
    twin, g, chain, ik = _arm(sources=[latch])
    mapping = rr.JointMapping()
    q_from = rr.current_joints(g, mapping)
    q_to = ik.solve(np.array([0.26, -0.10, 0.10]), pitch=np.radians(-45), q_prev=q_from).q
    rec = []
    orig = twin.send_action

    def send(a):
        if twin.t > 0.5 + rec_t0[0] and latch.state() == "ok":
            latch.trip("stop word")
        out = orig(a)
        rec.append((twin.t, twin.tool(), twin.joints(), g.state))
        return out

    rec_t0 = [twin.t]
    twin.send_action = send
    old, rr.time.sleep = rr.time.sleep, _no_sleep
    try:
        rr.move_to(g, mapping, q_from, q_to, 1.0, np.radians(45), HZ)
        for _ in range(int(1.5 * HZ)):
            g.send_action(mapping.to_action(q_to, 1.0))
    finally:
        rr.time.sleep = old
        twin.send_action = orig
    t_stop = next(t for t, _, _, s in rec if s == "stop")
    still_s, coast = _standstill(rec, t_stop)
    return {"scenario": "button", "standstill_ms": round(still_s * 1000), "coast_mm": round(coast, 1), "halted": g.halted}


def scenario_push(limits: dict[str, float] | None = None, load_stop_pct: float | None = None) -> dict:
    """Tell the arm to put its tool point 3 cm into the table, hold 1.5 s, measure the force on the table."""
    cfg = safety.SafetyConfig(torque_limit_pct=limits or {}, load_stop_pct=load_stop_pct)
    twin, g, chain, ik = _arm(cfg)
    mapping = rr.JointMapping()
    q_from = rr.current_joints(g, mapping)
    q_to = ik.solve(np.array([0.22, 0.0, -0.03]), pitch=np.radians(-60), q_prev=q_from).q
    old, rr.time.sleep = rr.time.sleep, _no_sleep
    forces = []
    try:
        rr.move_to(g, mapping, q_from, q_to, 1.0, np.radians(30), HZ)
        for _ in range(int(1.5 * HZ)):
            g.send_action(mapping.to_action(q_to, 1.0))
            forces.append(twin.contact_force("table"))
    finally:
        rr.time.sleep = old
    return {"scenario": "push", "limits": limits or "none (100 %)", "load_stop_pct": load_stop_pct,
            "table_force_N_max": round(max(forces), 1), "table_force_N_end": round(forces[-1], 1),
            "halted": g.halted, "reason": g.guard.tripped}  # fmt: skip


# ------------------------------------------------------------------ torque limits from the twin


def needed_torques(payload_kg: float = 0.25, samples: int = 4000, seed: int = 0) -> dict[str, float]:
    """Largest gravity torque each joint needs (Nm), over random poses with the tool above the table, holding
    payload_kg at the tool point. Standing still: gravity only (moves are slow; the margin covers the rest)."""
    model, data = scene.load()
    rng = np.random.default_rng(seed)
    lo = np.array([model.joint(j).range[0] for j in scene.ARM_JOINTS])
    hi = np.array([model.joint(j).range[1] for j in scene.ARM_JOINTS])
    dof = [model.joint(j).dofadr[0] for j in scene.ARM_JOINTS]
    site = model.site(scene.TCP_SITE).id
    jacp = np.zeros((3, model.nv))
    worst = np.zeros(len(dof))
    for _ in range(samples):
        q = rng.uniform(lo, hi)
        for name, v in zip(scene.ARM_JOINTS, q):
            data.joint(name).qpos[0] = v
        data.qvel[:] = 0
        mujoco.mj_forward(model, data)
        if data.site(site).xpos[2] < 0.02:  # tool below the table top: not a pose it will hold
            continue
        mujoco.mj_jacSite(model, data, jacp, None, site)
        tau = data.qfrc_bias[dof] + jacp[:, dof].T @ np.array([0, 0, payload_kg * 9.81])
        worst = np.maximum(worst, np.abs(tau))
    return {j: float(v) for j, v in zip(scene.ARM_JOINTS, worst)}


def torque_limits(payload_kg: float = 0.25, margin: float = 1.5, full_torque_nm: float = FULL_NM, min_pct: float = 30.0) -> tuple[dict, dict]:
    """Torque_Limit per joint (%): what the joint needs x margin, as a part of the servo's full torque.

    full_torque_nm: the servo's stall torque at your supply voltage (STS3215 at 7.4 V: 1.9 Nm; less on 5 V).
    Returns (limits %, needed Nm). A joint that needs more than 100 % gets 100 % (it is then too weak anyway).
    """
    need = needed_torques(payload_kg)
    lim = {j: float(min(100.0, max(min_pct, math.ceil(n * margin / full_torque_nm * 100 / 5) * 5))) for j, n in need.items()}
    lim["gripper"] = 50.0  # what LeRobot itself sets for the gripper
    return lim, need


def scenario_free_move(limits: dict | None = None, load_stop_pct: float | None = 60.0) -> dict:
    """Normal moves with the torque limits and the contact stop on: the arm must still get there, and must NOT
    stop (no false alarm from speeding up or lifting)."""
    twin, g, chain, ik = _arm(safety.SafetyConfig(torque_limit_pct=limits or {}, load_stop_pct=load_stop_pct))
    errs = []
    for target in ([0.28, -0.10, 0.18], [0.16, 0.12, 0.06], [0.30, 0.0, 0.10]):
        rec = _move(g, twin, ik, target, speed_deg_s=45.0)
        twin.step(15)
        errs.append(float(np.linalg.norm(twin.tool() - np.array(target)) * 1000))
    return {"scenario": "free moves", "limits": limits or "none (100 %)", "load_stop_pct": load_stop_pct,
            "end_error_mm": [round(e, 1) for e in errs], "halted": g.halted, "reason": g.guard.tripped}  # fmt: skip


def run_all(limits: dict | None = None) -> list[dict]:
    out = [scenario_stale(), scenario_slow(), scenario_latch(), scenario_button(), scenario_free_move(), scenario_push()]
    if limits:
        out.append(scenario_free_move(limits))
        out.append(scenario_push(limits))
    out.append(scenario_push(limits, load_stop_pct=60.0))
    return out


def main_safety_test(limits_file: Path | None = None, as_json: bool = False) -> int:
    limits = None
    if limits_file and Path(limits_file).exists():
        limits = safety.SafetyConfig.load(limits_file).torque_limit_pct or None
    if limits is None:
        limits, _ = torque_limits()
    res = run_all(limits)
    if as_json:
        print(json.dumps(res, indent=2, default=str))
        return 0
    for r in res:
        r = {k: v for k, v in r.items() if k != "log"}
        print(" ".join(f"{k}={v}" for k, v in r.items()))
    return 0
