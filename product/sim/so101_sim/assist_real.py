"""The real SO-101 behind the same Assistant loop as the twin (NOT yet run on hardware: first test January 2027).

Same safety code as in the twin. What is different on the real arm:
  - where things are: no table camera yet in this command. Give the cup position with --cup-mm X,Y
    (measure it, or read it from `python -m retarget.find look ... --json` in PR #27).
  - where the mouth is: the MOUTH marker position in assist_scene.MOUTH_POS (base frame). Put a marker on a stand
    there, never a real face during these tests.
  - the head distance check uses the twin's arm shape at the real arm's measured joints (a mirror twin), so the
    keep-out and slow zone work the same way.
"""

from __future__ import annotations

import numpy as np

from . import assist as A
from . import assist_scene as sc

STEP_CAP_DEG = 10.0  # LeRobot rejects any single command more than this from the measured joint


class RealArm:
    def __init__(self, port: str, robot_id: str = "follower", open_pct: float | None = None):
        from retarget import robot as rr

        self.rr = rr
        self.latch = None
        try:  # PR #38: connect() wraps the arm in retarget.safety.GuardedRobot; the stop word trips its StopLatch
            from retarget.safety import StopLatch

            self.latch = StopLatch()
            self.robot = rr.connect(port, robot_id, max_step_deg=STEP_CAP_DEG, sources=[self.latch])
        except ImportError:  # before PR #38 is merged: only the checks in assist.Safety
            self.robot = rr.connect(port, robot_id, max_step_deg=STEP_CAP_DEG)
        self.mapping = rr.JointMapping.load()
        if open_pct is not None:  # a cup needs the jaw opened wider than a block (twin: 1.6 rad instead of 1.2)
            self.mapping.gripper_open_pct = open_pct
        self.twin = A.TwinArm()  # used only as a shape model for distances (no physics stepping)
        self.t = 0.0
        q, g = self.joints()
        self._mirror(q, g)

    def joints(self) -> tuple[np.ndarray, float]:
        obs = self.robot.get_observation()
        q = self.mapping.from_observation(obs)
        m = self.mapping
        g = (float(obs["gripper.pos"]) - m.gripper_closed_pct) / (m.gripper_open_pct - m.gripper_closed_pct)
        return q, float(np.clip(g, 0.0, 1.0))

    def _mirror(self, q: np.ndarray, g: float) -> None:
        import mujoco

        d = self.twin.data
        for name, v in zip(sc.scene.ARM_JOINTS, q):
            d.joint(name).qpos[0] = v
        d.joint("gripper").qpos[0] = A.JAW_CLOSED_RAD + g * (A.JAW_OPEN_RAD - A.JAW_CLOSED_RAD)
        mujoco.mj_kinematics(self.twin.model, d)
        mujoco.mj_comPos(self.twin.model, d)

    def send(self, q: np.ndarray, g: float) -> None:
        self.robot.send_action(self.mapping.to_action(q, g))
        self.t += A.DT
        self._mirror(*self.joints())

    def tool(self) -> np.ndarray:
        return self.twin.tool()

    # ---- hooks into the arm's own safety layer (GuardedRobot, PR #38); no-ops without it

    def on_stop(self, reason: str) -> None:
        if self.latch is not None:
            self.latch.trip(reason)

    def on_resume(self) -> bool:
        """True if the arm may move again (every safety source says ok)."""
        if self.latch is not None:
            self.latch.clear()
        reset = getattr(self.robot, "reset", None)
        return bool(reset()) if reset else True

    def guard_stop(self) -> str | None:
        """The arm's own safety layer stopped it (distance sensor, contact, ...): its reason, else None."""
        if getattr(self.robot, "halted", False):  # GuardedRobot.halted is a property (bool)
            guard = getattr(self.robot, "guard", None)
            return (getattr(guard, "tripped", "") if guard else "") or "arm safety stop"  # the latched cause
        return None

    def approach(self):
        """Going to the cup on purpose: the wrist distance sensor slows the arm instead of stopping it."""
        from contextlib import nullcontext

        return self.robot.approach() if hasattr(self.robot, "approach") else nullcontext()

    def distances(self, held: str | None) -> tuple[float, float]:
        return self.twin.distances(None)  # the real cup is not tracked: the margin (5 cm) has to cover it

    def place(self, q, g) -> None:  # the real arm starts where it is
        pass

    def close(self) -> None:
        print("Closing: the motors switch off now, the arm goes limp. Keep a hand near it.")
        self.robot.disconnect()


def fixed_finder(cup_mm: list[str]):
    """--cup-mm 300,120 (one cup) or --cup-mm red:300,120 --cup-mm blue:310,-30 (several)."""

    def f():
        out = []
        for item in cup_mm or []:
            colour, _, xy = item.rpartition(":")
            x, y = (float(v) / 1000 for v in xy.split(","))
            out.append(A.Seen(colour or "red", "cup", np.array([x, y]), (0, 0), 0.036))
        return out

    return f
