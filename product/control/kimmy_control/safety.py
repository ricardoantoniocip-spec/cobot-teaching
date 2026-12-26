"""Safety rules that every move passes, whoever asked for it (screen buttons, iPhone, or the Opus pilot).

This is SOFTWARE safety for tests. On the real arm, the stop button and the power relays live on the ESP32 safety
box (hardware/esp32/arm_safety) and work without this program, the laptop or the AI. Nothing here replaces that.

Rules (numbers in mm and mm/s, robot base frame: +x forward, +y left, +z up, table top z = 0):
- Stop latch: once STOP is pressed, nothing moves until a person presses "Reset stop" on the screen. The AI has no
  tool that can reset it.
- Workspace box: the hand point stays inside the box below and at least 30 mm above the table.
- Face keep-out: never closer than 50 mm to the mouth marker; within 150 mm of it the hand moves at 50 mm/s.
- Speed caps: 200 mm/s free (JACO's top speed), 120 mm/s holding something, per-joint caps from the arm model.
- Jog steps: at most 50 mm per button press or AI request.
- Reach: a target the IK can't reach within 3 mm is refused, not "stretched towards".
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    x: tuple = (-150.0, 560.0)
    y: tuple = (-520.0, 520.0)
    z: tuple = (30.0, 600.0)
    keepout_mm: float = 50.0  # never closer to the mouth marker
    slow_zone_mm: float = 150.0  # slow speed inside this distance of the mouth marker
    v_free: float = 200.0
    v_held: float = 120.0
    v_slow: float = 50.0
    max_jog_mm: float = 50.0
    reach_tol_mm: float = 3.0


LIMITS = Limits()


class StopLatch:
    """Pressed = everything holds. Only reset() (a person on the screen) releases it."""

    def __init__(self) -> None:
        self._ev = threading.Event()
        self.reason = ""

    def press(self, reason: str = "stop button") -> None:
        self.reason = reason
        self._ev.set()

    def reset(self) -> None:
        self.reason = ""
        self._ev.clear()

    @property
    def pressed(self) -> bool:
        return self._ev.is_set()


class Refused(Exception):
    """A move or skill that the safety rules don't allow. The message says why, in plain words."""


def dist(a, b) -> float:
    return math.dist(a, b)


def check_point(p_mm, mouth_mm, lim: Limits = LIMITS) -> None:
    x, y, z = p_mm
    for v, (lo, hi), name in ((x, lim.x, "x"), (y, lim.y, "y"), (z, lim.z, "height")):
        if not lo <= v <= hi:
            raise Refused(f"{name} {v:.0f} mm is outside the allowed {lo:.0f}..{hi:.0f} mm")
    d = dist(p_mm, mouth_mm)
    if d < lim.keepout_mm - 0.5:
        raise Refused(f"{d:.0f} mm from the mouth marker; the minimum is {lim.keepout_mm:.0f} mm")


def speed_at(p_mm, mouth_mm, holding: bool, lim: Limits = LIMITS) -> float:
    if dist(p_mm, mouth_mm) < lim.slow_zone_mm:
        return lim.v_slow
    return lim.v_held if holding else lim.v_free
