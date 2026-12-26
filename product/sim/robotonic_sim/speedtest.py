"""Speed and load test of the redesigned arm in MuJoCo: "get my cup" -> bring it to the mouth marker -> put it back.

Plans with the fast closed-form IK (retarget.fastik) on the same URDF that Isaac Sim imports, then runs the moves in
MuJoCo with position servos whose force is capped at each drive's torque. Reports per move how long it takes and
which limit sets that time, the peak torque per joint against its rating, and how far the hand lags the plan.

Same speed rules as so101_sim.assist: hand at most 20 cm/s, 2.5 cm/s inside the 14 cm slow zone round the mouth,
stop 6 cm short of the mouth, 0.8 s to close the fingers. Joint caps come from model.JOINTS (shoulder 15 deg/s is
the CAD note for the RA-1 1:14 drive; a bench check may allow more).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

from . import model

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "teach"))
from retarget.fastik import FastIK, chain_from_urdf_text  # noqa: E402

CTRL_HZ = 50
V_FREE, V_SLOW = 0.20, 0.025  # m/s
SLOW_ZONE, SERVE_GAP = 0.14, 0.06  # m from the mouth
JOINT_ACCEL = math.radians(120.0)  # rad/s^2 cap per joint (gentle with a full cup)
GRIP_S = 0.8
PITCH, ROLL = 0.0, math.pi / 2  # fingers level, close sideways (cup stays upright)
MOUTH = np.array([0.25, -0.40, 0.42])  # seated person beside the arm (wheelchair mount); same as the scene marker
CUP = np.array([0.40, 0.20, 0.06])


def use_cad(path: Path | None = None, standin: bool = False) -> bool:
    """Load the CAD export into the model (once). Returns True if the CAD model is in use."""
    from . import cad

    if standin:
        return False
    path = path or cad.default_export()
    if path and model.MODEL_NAME != "robotonic_arm_cad":
        cad.load(path)
    return model.MODEL_NAME == "robotonic_arm_cad"


def _ik():
    return FastIK(chain_from_urdf_text(model.to_urdf()))


def _quintic(s: np.ndarray) -> np.ndarray:
    return 10 * s**3 - 15 * s**4 + 6 * s**5


def joint_move(ik: FastIK, q0, p1) -> tuple[list[np.ndarray], str]:
    """Smooth joint-space move from q0 to the pose at p1; duration set by the slowest limit. Returns ticks, reason."""
    q1 = np.array(ik.solve(*p1, PITCH, ROLL, q_prev=list(q0)))
    d = np.abs(q1 - q0)
    vmax = np.radians([j.speed_deg_s for j in model.JOINTS])
    t_speed = 1.875 * d / vmax  # quintic peak speed = 1.875 d / T
    t_acc = np.sqrt(5.774 * d / JOINT_ACCEL)  # quintic peak accel = 5.774 d / T^2
    p0 = np.array(ik.fk(list(q0)))
    t_hand = 1.875 * np.linalg.norm(np.asarray(p1) - p0) / V_FREE  # straight-line estimate of the hand speed
    cands = {f"{model.JOINTS[i].name} speed": t_speed[i] for i in range(5)}
    cands |= {f"{model.JOINTS[i].name} accel": t_acc[i] for i in range(5)}
    cands["hand 20 cm/s"] = t_hand
    reason = max(cands, key=cands.get)
    T = max(cands[reason], 0.2)
    n = max(int(math.ceil(T * CTRL_HZ)), 1)
    s = _quintic(np.arange(1, n + 1) / n)
    return [q0 + si * (q1 - q0) for si in s], reason


def line_move(ik: FastIK, q0, p0, p1, v: float) -> list[np.ndarray]:
    """Straight hand line at constant speed v (slow zone), one IK per tick."""
    L = float(np.linalg.norm(np.asarray(p1) - p0))
    n = max(int(math.ceil(L / v * CTRL_HZ)), 1)
    out, q = [], list(q0)
    for k in range(1, n + 1):
        p = np.asarray(p0) + (np.asarray(p1) - p0) * k / n
        q = ik.solve(*p, PITCH, ROLL, q_prev=q)
        out.append(np.array(q))
    return out


def plan(ik: FastIK) -> list[tuple[str, list[np.ndarray], str]]:
    u = np.array([-MOUTH[0], -MOUTH[1], 0.0])
    u /= np.linalg.norm(u)  # from the mouth towards the arm, level
    edge, serve = MOUTH + SLOW_ZONE * u, MOUTH + SERVE_GAP * u
    above = CUP + [0, 0, 0.08]
    q = np.zeros(5)
    segs = []

    def jm(label, p):
        nonlocal q
        ticks, why = joint_move(ik, q, p)
        segs.append((label, ticks, why))
        q = ticks[-1]

    def hold(label, s):
        segs.append((label, [q.copy()] * int(s * CTRL_HZ), "fingers close/open"))

    def lm(label, p0, p1):
        nonlocal q
        ticks = line_move(ik, q, p0, p1, V_SLOW)
        segs.append((label, ticks, "slow zone 2.5 cm/s"))
        q = ticks[-1]

    jm("home -> above cup", above)
    jm("down to cup", CUP)
    hold("grip", GRIP_S)
    jm("lift", above)
    jm("to slow-zone edge", edge)
    lm("slow approach", edge, serve)
    hold("drink (not timed)", 0.0)
    jm("back out", edge)  # leaving the face: today also normal speed planning, no slow line
    jm("to above cup", above)
    jm("put down", CUP)
    hold("release", GRIP_S)
    jm("home", np.array(ik.fk([0, 0, 0, 0, 0])))
    return segs


def run(payload_kg: float = 0.35, video: Path | None = None, shoulder_deg_s: float | None = None) -> dict:
    import mujoco

    old = model.JOINTS[1].speed_deg_s
    if shoulder_deg_s:  # what if the shoulder drive were faster (bench check, other ratio)?
        model.JOINTS[1].speed_deg_s = shoulder_deg_s
    try:
        return _run(payload_kg, video)
    finally:
        model.JOINTS[1].speed_deg_s = old


def _run(payload_kg: float, video: Path | None, segs=None, mjcf: str | None = None, frames: list | None = None,
         cam_cfg=((0.2, 0.0, 0.25), 1.35, 135, -20)) -> dict:
    """Run planned segments in MuJoCo. frames: a list to collect rendered RGB frames into (instead of a video)."""
    import mujoco

    ik = _ik()
    segs = segs if segs is not None else plan(ik)
    m = mujoco.MjModel.from_xml_string(mjcf or model.to_mjcf(payload_kg=payload_kg))
    d = mujoco.MjData(m)
    tool = m.site("tool").id
    sh = m.joint("shoulder_lift").dofadr[0]
    substeps = int(round(1.0 / CTRL_HZ / m.opt.timestep))
    names = [j.name for j in model.JOINTS]
    peak = np.zeros(5)
    worst_lag = 0.0
    sat = np.zeros(5)  # ticks at the torque cap
    renderer = None
    if video or frames is not None:
        frames = frames if frames is not None else []
        renderer = mujoco.Renderer(m, 480, 640)
        cam = mujoco.MjvCamera()
        cam.lookat[:] = cam_cfg[0]
        cam.distance, cam.azimuth, cam.elevation = cam_cfg[1:]
    rows = []
    for label, ticks, why in segs:
        t0 = d.time
        for qt in ticks:
            d.ctrl[:5] = qt
            for _ in range(substeps):
                # balance springs on the shoulder (CAD): pull the arm back towards upright
                d.qfrc_applied[sh] = -model.SHOULDER_SPRING_NM * math.sin(d.qpos[sh])
                mujoco.mj_step(m, d)
            f = np.abs(d.actuator_force[:5])
            peak = np.maximum(peak, f)
            sat += f >= np.array([j.torque_nm for j in model.JOINTS]) * 0.999
            lag = np.linalg.norm(d.site_xpos[tool] - np.array(ik.fk(list(qt))))
            worst_lag = max(worst_lag, lag)
            if renderer and len(frames) < 100000 and int(round(d.time * CTRL_HZ)) % 2 == 0:
                renderer.update_scene(d, cam)
                frames.append(renderer.render())
        rows.append({"move": label, "seconds": round(d.time - t0, 2), "limited_by": why})
    total = sum(r["seconds"] for r in rows)
    res = {
        "payload_kg": payload_kg,
        "shoulder_cap_deg_s": model.JOINTS[1].speed_deg_s,
        "arm_mass_kg": round(model.total_mass(), 2),
        "total_s": round(total, 1),
        "moves": rows,
        "peak_torque_nm": {n: round(float(p), 2) for n, p in zip(names, peak)},
        "rated_torque_nm": {j.name: j.torque_nm for j in model.JOINTS},
        "ticks_at_torque_cap": {n: int(s) for n, s in zip(names, sat)},
        "worst_hand_lag_mm": round(worst_lag * 1000, 1),
        "model": model.MODEL_NAME,
        "shoulder_spring_nm": model.SHOULDER_SPRING_NM,
    }
    if video and frames:
        import cv2

        h, w = frames[0].shape[:2]
        vw = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), CTRL_HZ // 2, (w, h))
        for fr in frames:
            vw.write(cv2.cvtColor(fr, cv2.COLOR_RGB2BGR))
        vw.release()
        res["video"] = str(video)
    return res


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m robotonic_sim speed", description=__doc__)
    ap.add_argument("--payload", type=float, default=0.35, help="kg in the hand (cup of water ~0.35, design max 1.0)")
    ap.add_argument("--video", type=Path)
    ap.add_argument("--shoulder-speed", type=float, help="deg/s cap for the shoulder (default 25, bench-check first)")
    ap.add_argument("--cad", type=Path, help="CAD export folder (arm-sim.json + meshes/); default: the shared one if found")
    ap.add_argument("--standin", action="store_true", help="use the box stand-in even if the CAD export is there")
    a = ap.parse_args(argv)
    use_cad(a.cad, a.standin)
    print(json.dumps(run(a.payload, a.video, a.shoulder_speed), indent=2))
    return 0
