"""The twin behind the same interface as LeRobot's SO-101 follower, so the real-arm code path can be tested in sim.

`TwinRobot` answers get_observation / send_action / bus.read / bus.write / bus.sync_read like
lerobot.robots.so_follower.SO101Follower with use_degrees=True (joints in degrees, gripper 0-100 %), and
steps the MuJoCo physics by one control tick on every send_action. What it models of the servo:
  - Goal_Position: the twin's position actuator (kp/kv from the official SO-101 model).
  - max_relative_target: goals clipped to this many degrees from the measured joint, like LeRobot.
  - Torque_Limit (0-1000 = 0-100 %): the actuator's force range is scaled, so the joint cannot push harder.
  - Present_Load: actuator force as 0.1 % steps of full torque, signed.
Wrap it with retarget.safety.guard_robot exactly like `retarget.robot.connect` does.
"""

from __future__ import annotations

import mujoco
import numpy as np

from . import scene

MOTORS = (*scene.ARM_JOINTS, "gripper")


class TwinBus:
    def __init__(self, twin: "TwinRobot"):
        self.twin = twin
        self.writes: list[tuple[str, str, int]] = []

    def write(self, name: str, motor: str, value, *, normalize: bool = True, num_retry: int = 0) -> None:
        self.writes.append((name, motor, int(value)))
        if name == "Torque_Limit":
            self.twin.set_torque_limit(motor, int(value))
        elif name == "Torque_Enable":
            self.twin.torque_on = bool(value)

    def read(self, name: str, motor: str, *, normalize: bool = True, num_retry: int = 0):
        if name == "Torque_Limit":
            return self.twin.torque_limit[motor]
        if name == "Present_Load":
            return self.twin.load(motor)
        raise KeyError(name)

    def sync_read(self, name: str, motors=None, *, normalize: bool = True, num_retry: int = 0) -> dict:
        motors = MOTORS if motors is None else ([motors] if isinstance(motors, str) else motors)
        return {m: self.read(name, m) for m in motors}

    def disable_torque(self, motors=None, num_retry: int = 0) -> None:
        self.twin.torque_on = False


class TwinRobot:
    def __init__(self, q0: np.ndarray, gripper_open: float = 1.0, hz: float = 30.0, max_relative_target: float | None = 15.0,
                 mapping=None, model_data=None, full_torque_nm: float | None = None):  # fmt: skip
        from retarget.robot import JointMapping

        self.model, self.data = model_data or scene.load()
        self.mapping = mapping or JointMapping()
        self.hz = hz
        self.max_rel = max_relative_target
        self.t = 0.0
        self.torque_on = True
        # Nm at 100 %: the model's own value (3.35), or the servo you have (STS3215 at 7.4 V stalls at 1.9 Nm)
        self.full = {m: float(full_torque_nm or self.model.actuator(m).forcerange[1]) for m in MOTORS}
        self.torque_limit = {m: 1000 for m in MOTORS}
        for m in MOTORS:
            self.model.actuator(m).forcerange[:] = (-self.full[m], self.full[m])
        self.substeps = max(1, round((1.0 / hz) / self.model.opt.timestep))
        scene.set_pose(self.model, self.data, np.asarray(q0, float), gripper_open)
        self.bus = TwinBus(self)
        self.sent: list[tuple[float, dict]] = []

    # -------------------------------------------------- servo-level model

    def set_torque_limit(self, motor: str, value: int) -> None:
        self.torque_limit[motor] = int(np.clip(value, 0, 1000))
        f = self.full[motor] * self.torque_limit[motor] / 1000
        self.model.actuator(motor).forcerange[:] = (-f, f)

    def load(self, motor: str) -> int:
        return int(round(float(self.data.actuator(motor).force[0]) / self.full[motor] * 1000))

    # -------------------------------------------------- LeRobot interface

    def connect(self) -> None:
        pass

    def disconnect(self) -> None:
        self.torque_on = False

    def _deg(self) -> dict[str, float]:
        q = np.array([self.data.joint(j).qpos[0] for j in scene.ARM_JOINTS])
        g = (self.data.joint("gripper").qpos[0] - scene.GRIPPER_CLOSED_RAD) / (scene.GRIPPER_OPEN_RAD - scene.GRIPPER_CLOSED_RAD)
        return self.mapping.to_action(q, float(g))

    def get_observation(self) -> dict[str, float]:
        return self._deg()

    def send_action(self, action: dict[str, float]) -> dict[str, float]:
        goal = dict(action)
        if self.max_rel is not None:
            now = self._deg()
            goal = {k: float(np.clip(v, now[k] - self.max_rel, now[k] + self.max_rel)) if k in now else v for k, v in goal.items()}
        m = self.mapping
        for j in scene.ARM_JOINTS:
            if f"{j}.pos" in goal:
                self.data.actuator(j).ctrl[0] = np.radians((goal[f"{j}.pos"] - m.offsets_deg[j]) / m.signs[j])
        if "gripper.pos" in goal:
            g = (goal["gripper.pos"] - m.gripper_closed_pct) / (m.gripper_open_pct - m.gripper_closed_pct)
            self.data.actuator("gripper").ctrl[0] = scene.gripper_angle(float(np.clip(g, -0.2, 1.2)))
        self.sent.append((self.t, goal))
        self.step()
        return goal

    def step(self, ticks: int = 1) -> None:
        """Advance the physics by `ticks` control ticks (send_action does one)."""
        for _ in range(ticks * self.substeps):
            if not self.torque_on:
                self.data.ctrl[:] = 0
                self.model.actuator_forcerange[:] = 0
            mujoco.mj_step(self.model, self.data)
        self.t += ticks / self.hz

    # -------------------------------------------------- measurements for tests

    def clock(self) -> float:
        return self.t

    def tool(self) -> np.ndarray:
        return self.data.site(scene.TCP_SITE).xpos.copy()

    def joints(self) -> np.ndarray:
        return np.array([self.data.joint(j).qpos[0] for j in scene.ARM_JOINTS])

    def contact_force(self, geom_a: str, body_prefix: str = "") -> float:
        """Total normal force (N) between geom `geom_a` (e.g. "table") and anything of the arm."""
        ga = self.model.geom(geom_a).id
        total = 0.0
        f6 = np.zeros(6)
        for i in range(self.data.ncon):
            c = self.data.contact[i]
            if ga not in (c.geom1, c.geom2):
                continue
            other = c.geom2 if c.geom1 == ga else c.geom1
            if self.model.body(self.model.geom_bodyid[other]).name == "part":
                continue
            mujoco.mj_contactForce(self.model, self.data, i, f6)
            total += abs(f6[0])
        return total
