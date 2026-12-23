"""Fast exact IK for a "turning base + planar arm + wrist roll" (SO-101 and the redesigned Robotonic arm).

Both arms have the same layout: shoulder_pan turns about a vertical axis; shoulder_lift, elbow_flex and wrist_flex
turn about three parallel horizontal axes (a planar 3-link arm); wrist_roll turns the gripper about its fingers.
For that layout the IK has a closed form, so there is no search at all:

    pan          = direction of the target seen from above, corrected for the arm's sideways offset
    wrist point  = tool point minus the last link, which is fixed once pitch and roll are given
    lift, elbow  = the two-link triangle (law of cosines) to the wrist point, elbow up or down
    wrist_flex   = what is left to give the asked pitch
    wrist_roll   = asked directly

What is new compared with retarget.kinematics.SO101IK: the tool point's offset from the roll axis is worked out
for the asked roll (SO101IK took it at roll 0 and then polished with 6-20 Jacobian steps). So the answer is exact
in one pass, and the code uses plain floats instead of small numpy arrays, which is where the time went.

Measured on a 4-core cloud CPU (python -m retarget.fastik bench): about 7 us per solve and 2 um worst error, against
~650 us for SO101IK.solve() and ~750 us for the old level-hand solve in so101_sim.assist. A planned move needs one solve per 20 ms tick, so IK is far below 1 % of the time budget,
also on a Jetson Orin Nano's slower ARM cores.

Everything is read from a URDF, so a new arm is a new URDF: export one from the CAD, or write the few numbers into
planar_arm_urdf() below. robotonic_v4_urdf() is the redesigned arm from the CAD. Nothing in the solver is SO-101 specific.
"""

from __future__ import annotations

import math
import time
from pathlib import Path

import numpy as np

from .kinematics import SerialChain

TWO_PI = 2 * math.pi


def _wrap(a: float) -> float:
    return (a + math.pi) % TWO_PI - math.pi


def _rot(x: float, z: float, ang: float) -> tuple[float, float]:
    """Turn a 2D (x, z) vector by ang (counter-clockwise with x right, z up)."""
    c, s = math.cos(ang), math.sin(ang)
    return c * x - s * z, s * x + c * z


class FastIK:
    """Closed-form IK and FK for pan + 3 parallel pitch joints + roll, built from a SerialChain.

    pitch: angle of the fingers in the arm's vertical plane: 0 = straight out, -pi/2 = straight down.
    roll:  turn of the gripper about its fingers (right-hand rule), 0 = as at wrist_roll 0.
    """

    def __init__(self, chain: SerialChain):
        if len(chain.active) != 5:
            raise ValueError("FastIK needs 5 joints: pan, 3 parallel pitch joints, roll")
        self.chain = chain
        tool, axes, pts = chain._fk_frames(np.zeros(5))
        if abs(abs(axes[0][2]) - 1) > 1e-3 or any(abs(abs(a[1]) - 1) > 1e-3 for a in axes[1:4]):
            raise ValueError("FastIK needs a vertical pan axis and three pitch axes parallel to y at zero")
        self.s_pan = float(np.sign(axes[0][2]))
        self.s_plane = tuple(float(np.sign(a[1])) for a in axes[1:4])
        self.ax, self.ay = float(pts[0][0]), float(pts[0][1])  # the pan axis: a vertical line at (ax, ay)
        xz = lambda p: (float(p[0]) - self.ax, float(p[2]))  # noqa: E731
        (sx, sz), (ex, ez), (wx, wz) = xz(pts[1]), xz(pts[2]), xz(pts[3])
        self.S = (sx, sz)
        self.W0 = (wx, wz)
        self.a = (ex - sx, ez - sz)
        self.b = (wx - ex, wz - ez)
        self.A, self.B = math.hypot(*self.a), math.hypot(*self.b)
        self.alpha0 = math.atan2(self.a[1], self.a[0])
        self.beta0 = math.atan2(self.b[1], self.b[0])
        f = tool[:3, 2]
        self.psi0 = float(math.atan2(f[2], f[0]))
        self.s_roll = float(np.sign(axes[4] @ f)) or 1.0
        self.lower = [float(v) for v in chain.lower]
        self.upper = [float(v) for v in chain.upper]
        self._last = (None, None)  # (roll, offsets): the roll rarely changes during a move

    # ------------------------------------------------------------------ geometry for a given roll

    def offsets(self, roll: float) -> tuple[float, float, float]:
        """(cx, cz, y_off): wrist_flex axis -> tool point in the arm's plane at plane angle 0, and the tool point's
        sideways offset from the pan axis, for this roll. Exact (from the URDF), cached for the last roll."""
        if self._last[0] == roll:
            return self._last[1]
        q = np.array([0.0, 0.0, 0.0, 0.0, roll * self.s_roll])
        t = self.chain.fk(q)[:3, 3]
        off = (float(t[0]) - self.ax - self.W0[0], float(t[2]) - self.W0[1], float(t[1]) - self.ay)
        self._last = (roll, off)
        return off

    # ------------------------------------------------------------------ IK

    def solve(self, x: float, y: float, z: float, pitch: float, roll: float = 0.0,
              q_prev=None) -> list[float]:  # fmt: skip
        """Joint angles (radians, 5) for the tool point at (x, y, z) m with this pitch and roll.

        Of the up to 4 answers (reach out in front or back over the pan axis, elbow up or down) it returns the one
        inside the joint limits that is closest to q_prev (no flipping). Out of reach: the arm stretches towards the
        point and the result is clipped to the limits; check with fk() how far off it is.
        """
        cx, cz, y_off = self.offsets(roll)
        px, py = x - self.ax, y - self.ay
        r2 = px * px + py * py
        xl = math.sqrt(max(r2 - y_off * y_off, 1e-12))
        tsum = self.psi0 - pitch  # = s1*lift + s2*elbow + s3*wrist
        wcx, wcz = _rot(cx, cz, -tsum)
        lo, hi = self.lower, self.upper
        s1, s2, s3 = self.s_plane
        qp = q_prev if q_prev is not None else (0.0, 0.0, 0.0, 0.0, 0.0)
        roll_q = roll * self.s_roll
        best, best_score = None, None
        base_ang = math.atan2(py, px)
        for side in (1.0, -1.0):
            pan = self.s_pan * _wrap(base_ang - math.atan2(y_off, side * xl))
            dx, dz = side * xl - wcx - self.S[0], z - wcz - self.S[1]
            dn2 = dx * dx + dz * dz
            k = (dn2 - self.A * self.A - self.B * self.B) / (2 * self.A * self.B)
            k = -1.0 if k < -1.0 else (1.0 if k > 1.0 else k)
            ang_d = math.atan2(dz, dx)
            for sgn in (1.0, -1.0):
                u_e = self.beta0 - self.alpha0 - sgn * math.acos(k)
                vb = self.beta0 - u_e
                vx = self.A * math.cos(self.alpha0) + self.B * math.cos(vb)
                vz = self.A * math.sin(self.alpha0) + self.B * math.sin(vb)
                u_l = math.atan2(vz, vx) - ang_d
                u_f = tsum - u_l - u_e
                q = [pan, _wrap(u_l / s1), _wrap(u_e / s2), _wrap(u_f / s3), roll_q]
                over = 0.0
                moved = 0.0
                for i in range(5):
                    if q[i] < lo[i]:
                        over += lo[i] - q[i]
                    elif q[i] > hi[i]:
                        over += q[i] - hi[i]
                    if i < 4:
                        moved += abs(q[i] - qp[i])
                score = (over > 1e-9, over, moved)
                if best_score is None or score < best_score:
                    best, best_score = q, score
        return [min(max(v, lo[i]), hi[i]) for i, v in enumerate(best)]

    # ------------------------------------------------------------------ FK (same model, also plain floats)

    def fk(self, q) -> tuple[float, float, float]:
        """Tool point (x, y, z) m for joint angles q. Same layout model as solve(); matches the URDF to ~0.1 mm."""
        s1, s2, s3 = self.s_plane
        ul, ue, uf = s1 * q[1], s2 * q[2], s3 * q[3]
        cx, cz, y_off = self.offsets(q[4] * self.s_roll)
        ax_, az_ = _rot(*self.a, -ul)
        bx_, bz_ = _rot(*self.b, -ul - ue)
        tx_, tz_ = _rot(cx, cz, -ul - ue - uf)
        xl = self.S[0] + ax_ + bx_ + tx_
        z = self.S[1] + az_ + bz_ + tz_
        phi = self.s_pan * q[0]
        c, s = math.cos(phi), math.sin(phi)
        return self.ax + c * xl - s * y_off, self.ay + s * xl + c * y_off, z

    def pitch_of(self, q) -> float:
        s1, s2, s3 = self.s_plane
        return self.psi0 - (s1 * q[1] + s2 * q[2] + s3 * q[3])


# ---------------------------------------------------------------------- a new arm from a few numbers


def planar_arm_urdf(
    base_height: float = 0.12,
    upper_arm: float = 0.24,
    forearm: float = 0.22,
    wrist_to_tool: float = 0.12,
    limits_deg: dict | None = None,
    name: str = "robotonic_arm",
) -> str:
    """URDF text for a pan + shoulder + elbow + wrist + roll arm, all lengths in metres.

    At zero the arm points straight out along +x and the fingers along +x. Default lengths are PLACEHOLDERS for the
    redesigned arm (about 0.5 m reach); replace them with the CAD numbers. Default limits are the v4 CAD limits
    (shoulder -35..100, elbow -140..38, wrist +-100, roll +-170), measured from a different zero, so check the zero
    pose against the CAD before trusting them.
    """
    lim = {"shoulder_pan": (-170, 170), "shoulder_lift": (-35, 100), "elbow_flex": (-140, 38),
           "wrist_flex": (-100, 100), "wrist_roll": (-170, 170)}  # fmt: skip
    lim.update(limits_deg or {})
    joints = [  # name, parent, child, origin xyz, axis
        ("shoulder_pan", "base_link", "turret", (0, 0, base_height), (0, 0, 1)),
        ("shoulder_lift", "turret", "upper_arm", (0, 0, 0), (0, 1, 0)),
        ("elbow_flex", "upper_arm", "forearm", (upper_arm, 0, 0), (0, 1, 0)),
        ("wrist_flex", "forearm", "wrist", (forearm, 0, 0), (0, 1, 0)),
        ("wrist_roll", "wrist", "hand", (0, 0, 0), (1, 0, 0)),
    ]
    out = [f'<robot name="{name}">', '  <link name="base_link"/>']
    for jn, parent, child, xyz, axis in joints:
        lo, hi = (math.radians(v) for v in lim[jn])
        out += [f'  <link name="{child}"/>',
                f'  <joint name="{jn}" type="revolute"><parent link="{parent}"/><child link="{child}"/>'
                f'<origin xyz="{xyz[0]} {xyz[1]} {xyz[2]}" rpy="0 0 0"/><axis xyz="{axis[0]} {axis[1]} {axis[2]}"/>'
                f'<limit lower="{lo:.6f}" upper="{hi:.6f}" effort="10" velocity="3"/></joint>']  # fmt: skip
    # tool frame: z along the fingers (+x of the hand), as in the SO-101 URDF
    out += ['  <link name="gripper_frame_link"/>',
            '  <joint name="tool" type="fixed"><parent link="hand"/><child link="gripper_frame_link"/>'
            f'<origin xyz="{wrist_to_tool} 0 0" rpy="0 1.5707963267948966 0"/></joint>', "</robot>"]  # fmt: skip
    return "\n".join(out)


def robotonic_v4_urdf() -> str:
    """URDF of the redesigned Robotonic arm from the CAD (3D Builds version 1798019394-49a9, 23 Dec 2026).

    Home pose (all joints 0): upper arm vertical, forearm horizontal, +x forward, +z up. Yaw axis at z 110 mm,
    shoulder at z 215, elbow 200 mm above it, wrist pitch 170 mm forward of the elbow, roll axis from 80 mm past
    the wrist pitch, grip point 208 mm from the wrist pitch axis (three-finger gripper). Reach from the shoulder axis ~560 mm.
    """
    lim = {"shoulder_pan": (-170, 170), "shoulder_lift": (-35, 100), "elbow_flex": (-140, 38),
           "wrist_flex": (-100, 100), "wrist_roll": (-170, 170)}  # fmt: skip
    joints = [
        ("shoulder_pan", "base_link", "turret", (0, 0, 0.110), (0, 0, 1)),
        ("shoulder_lift", "turret", "upper_arm", (0, 0, 0.105), (0, 1, 0)),
        ("elbow_flex", "upper_arm", "forearm", (0, 0, 0.200), (0, 1, 0)),
        ("wrist_flex", "forearm", "wrist", (0.170, 0, 0), (0, 1, 0)),
        ("wrist_roll", "wrist", "hand", (0.080, 0, 0), (1, 0, 0)),
    ]
    return _urdf(joints, lim, 0.128, "robotonic_arm_v4", tool_z=-0.001)  # three-finger grip point (378, 0, 414) mm at home


# joint speed caps of the redesigned arm in the CAD model, deg/s (shoulder STS3250 through 1:14: bench-check before
# relying on more; the CAD thread suggests 25 deg/s with 1 kg, or ~30 with a 1:10.5 belt): pan, shoulder, elbow (not given in the CAD note: assumed same as wrist), wrist, roll
ROBOTONIC_V4_MAX_SPEED_DEG_S = (45.0, 15.0, 60.0, 60.0, 180.0)


def _urdf(joints, lim, tool_x, name, tool_z: float = 0.0) -> str:
    out = [f'<robot name="{name}">', '  <link name="base_link"/>']
    for jn, parent, child, xyz, axis in joints:
        lo, hi = (math.radians(v) for v in lim[jn])
        out += [f'  <link name="{child}"/>',
                f'  <joint name="{jn}" type="revolute"><parent link="{parent}"/><child link="{child}"/>'
                f'<origin xyz="{xyz[0]} {xyz[1]} {xyz[2]}" rpy="0 0 0"/><axis xyz="{axis[0]} {axis[1]} {axis[2]}"/>'
                f'<limit lower="{lo:.6f}" upper="{hi:.6f}" effort="10" velocity="3"/></joint>']  # fmt: skip
    out += ['  <link name="gripper_frame_link"/>',
            '  <joint name="tool" type="fixed"><parent link="hand"/><child link="gripper_frame_link"/>'
            f'<origin xyz="{tool_x} 0 {tool_z}" rpy="0 1.5707963267948966 0"/></joint>', "</robot>"]  # fmt: skip
    return "\n".join(out)


def chain_from_urdf_text(text: str) -> SerialChain:
    import tempfile

    with tempfile.NamedTemporaryFile("w", suffix=".urdf", delete=False) as f:
        f.write(text)
    try:
        return SerialChain.from_urdf(Path(f.name))
    finally:
        Path(f.name).unlink()


# ---------------------------------------------------------------------- benchmark


def bench(n: int = 2000, urdf: Path | None = None) -> dict:
    """Time FastIK against the older solvers on random reachable targets with the hand level and rolled 90 deg."""
    from .kinematics import SO101IK

    chain = SerialChain.from_urdf(urdf) if urdf else SerialChain.from_urdf()
    fast = FastIK(chain)
    rng = np.random.default_rng(0)
    qs = []
    while len(qs) < n:  # random level-hand poses inside the limits -> their tool points are reachable targets
        q = rng.uniform(chain.lower, chain.upper)
        q[4] = math.pi / 2 * fast.s_roll
        q[3] = (fast.psi0 - 0.0 - fast.s_plane[0] * q[1] - fast.s_plane[1] * q[2]) / fast.s_plane[2]
        if chain.lower[3] <= q[3] <= chain.upper[3] and chain.fk(q)[2, 3] > 0.03:
            qs.append(q)
    targets = [chain.fk(q)[:3, 3] for q in qs]
    t0 = time.perf_counter()
    sols = [fast.solve(*p, 0.0, math.pi / 2) for p in targets]
    t_fast = (time.perf_counter() - t0) / n
    errs = [float(np.linalg.norm(chain.fk(np.array(q))[:3, 3] - p)) for q, p in zip(sols, targets)]
    t0 = time.perf_counter()
    for q in qs:
        fast.fk(q)
    t_fk_fast = (time.perf_counter() - t0) / n
    t0 = time.perf_counter()
    for q in qs[:300]:
        chain.fk(q)
    t_fk_urdf = (time.perf_counter() - t0) / 300
    old = SO101IK(chain)
    t0 = time.perf_counter()
    for p in targets[:300]:
        old.solve(p, 0.0, math.pi / 2)
    t_old = (time.perf_counter() - t0) / 300
    return {
        "targets": n,
        "fast_ik_us": round(t_fast * 1e6, 1),
        "old_ik_refine6_us": round(t_old * 1e6, 1),
        "fast_fk_us": round(t_fk_fast * 1e6, 1),
        "urdf_fk_us": round(t_fk_urdf * 1e6, 1),
        "worst_error_mm": round(max(errs) * 1000, 4),
        "median_error_mm": round(float(np.median(errs)) * 1000, 5),
    }


if __name__ == "__main__":
    import argparse
    import json

    ap = argparse.ArgumentParser(description="Benchmark the fast closed-form IK")
    ap.add_argument("cmd", choices=["bench"])
    ap.add_argument("--urdf", type=Path, help="another arm (default: SO-101)")
    ap.add_argument("--redesign", action="store_true", help="the redesigned arm (CAD numbers, robotonic_v4_urdf)")
    a = ap.parse_args()
    if a.redesign:
        import tempfile

        p = Path(tempfile.mkdtemp()) / "arm.urdf"
        p.write_text(robotonic_v4_urdf())
        a.urdf = p
    print(json.dumps(bench(urdf=a.urdf), indent=2))
