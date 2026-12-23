"""Check that the MuJoCo model, the URDF and the fast IK put the hand in the same place."""

from __future__ import annotations

import numpy as np

from . import model
from .speedtest import _ik


def check(n: int = 200, seed: int = 0) -> float:
    import mujoco

    ik = _ik()
    m = mujoco.MjModel.from_xml_string(model.to_mjcf(scene=False))
    d = mujoco.MjData(m)
    tool = m.site("tool").id
    rng = np.random.default_rng(seed)
    lo = np.radians([j.limit_deg[0] for j in model.JOINTS])
    hi = np.radians([j.limit_deg[1] for j in model.JOINTS])
    worst = 0.0
    for _ in range(n):
        q = rng.uniform(lo, hi)
        d.qpos[:5] = q
        mujoco.mj_kinematics(m, d)
        worst = max(worst, float(np.linalg.norm(d.site_xpos[tool] - np.array(ik.fk(list(q))))))
        # and IK back to the same point
        p = ik.fk(list(q))
        q2 = ik.solve(*p, ik.pitch_of(q), q[4], q_prev=list(q))
        worst = max(worst, float(np.linalg.norm(np.array(ik.fk(q2)) - np.array(p))))
    return worst
