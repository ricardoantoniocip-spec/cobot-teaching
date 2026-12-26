"""Are the start-up torque caps high enough to hold the arm, and low enough to protect the printed gears?

    python -m robotonic_arm limits [--payload 1.0]

Uses the MuJoCo model of the v6 arm (product/sim/robotonic_sim, CAD masses when the export is on this machine, the
stand-in boxes otherwise) and the balance springs as a shoulder assist. For every pose on a 10 deg grid it works out
the torque each joint needs to hold still, then compares the worst case with what the servo can give at its cap:
    cap torque at the joint = cap % x stall torque x gear ratio x gear efficiency (0.8)
Needs `pip install mujoco`. Static holding only: moving adds a little (slow moves) and friction is not modelled.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from .config import RATED_NM, STALL_NM, V6_JOINTS

SIM_DIR = Path(__file__).resolve().parents[2] / "sim"
EFF = 0.8
SIM_NAMES = {"yaw": "shoulder_pan", "shoulder": "shoulder_lift", "elbow": "elbow_flex", "wrist": "wrist_flex", "roll": "wrist_roll"}


def worst_holding_torques(payload_kg: float = 1.0, step_deg: float = 10.0) -> tuple[dict[str, float], str]:
    if str(SIM_DIR) not in sys.path:
        sys.path.insert(0, str(SIM_DIR))
    import mujoco
    import numpy as np
    from robotonic_sim import model
    from robotonic_sim.speedtest import use_cad

    cad = use_cad()
    m = mujoco.MjModel.from_xml_string(model.to_mjcf(payload_kg=payload_kg, scene=False))
    d = mujoco.MjData(m)
    idx = {k: m.joint(v).qposadr[0] for k, v in SIM_NAMES.items()}
    dof = {k: m.joint(v).dofadr[0] for k, v in SIM_NAMES.items()}
    spec = {j.name: j for j in V6_JOINTS}
    worst = {k: 0.0 for k in SIM_NAMES}
    for sh in np.arange(spec["shoulder"].lower_deg, spec["shoulder"].upper_deg + 0.1, step_deg):
        for el in np.arange(spec["elbow"].lower_deg, spec["elbow"].upper_deg + 0.1, step_deg):
            for wr in np.arange(spec["wrist"].lower_deg, spec["wrist"].upper_deg + 0.1, step_deg):
                d.qpos[:] = 0
                d.qpos[idx["shoulder"]] = math.radians(sh)
                d.qpos[idx["elbow"]] = math.radians(el)
                d.qpos[idx["wrist"]] = math.radians(wr)
                d.qvel[:] = 0
                mujoco.mj_forward(m, d)
                for k in SIM_NAMES:
                    tau = d.qfrc_bias[dof[k]]
                    if k == "shoulder":
                        tau += model.SHOULDER_SPRING_NM * math.sin(d.qpos[idx[k]])  # the springs carry part of it
                    worst[k] = max(worst[k], abs(tau))
    return worst, ("CAD masses" if cad else "stand-in masses")


def cap_table(payload_kg: float = 1.0) -> list[dict]:
    worst, src = worst_holding_torques(payload_kg)
    rows = []
    for j in V6_JOINTS:
        if j.name not in worst:
            continue
        cap_nm = j.torque_limit_pct / 100 * STALL_NM[j.model] * j.ratio * EFF
        rated_nm = RATED_NM[j.model] * j.ratio * EFF
        need_pct = worst[j.name] / (STALL_NM[j.model] * j.ratio * EFF) * 100
        rows.append({"joint": j.name, "need_nm": worst[j.name], "cap_pct": j.torque_limit_pct, "cap_nm": cap_nm,
                     "rated_nm": rated_nm, "need_pct": need_pct, "margin": cap_nm / max(worst[j.name], 1e-6), "source": src})  # fmt: skip
    return rows


def main(payload_kg: float = 1.0) -> int:
    rows = cap_table(payload_kg)
    print(f"Worst static holding torque over all poses, {payload_kg:g} kg in the hand ({rows[0]['source']}):")
    print("  joint      needs     cap      at cap   rated    margin")
    ok = True
    for r in rows:
        flag = "ok" if r["margin"] >= 1.3 else "TOO LOW: raise the cap or the arm stalls"
        ok &= r["margin"] >= 1.3
        margin = "  -  " if r["need_nm"] < 0.05 else f"{r['margin']:4.1f}x"
        print(f"  {r['joint']:9s} {r['need_nm']:5.2f} Nm  {r['cap_pct']:4.0f} %  {r['cap_nm']:5.2f} Nm  {r['rated_nm']:5.2f} Nm  {margin}  {flag}")
    return 0 if ok else 1
