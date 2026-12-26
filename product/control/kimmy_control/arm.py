"""Kimmy's checked skills, shared by every backend (simulator now, real arm later).

Fixed code moves the joints. Callers (screen, iPhone, Opus pilot) can only pick from these skills; each one is
planned in full and checked against safety.py BEFORE anything moves, then run with the stop latch read every tick.

Backends implement five things: q(), _run(trajectory), _grip(close), objects(), jpeg(camera).
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, field

from . import safety
from .safety import LIMITS, Refused

DT = 0.02  # 50 Hz control tick
SAMPLE_MM = 5.0
GRASP_BACKOFF_MM = 60.0
LIFT_MM = 80.0
MOUTH_GAP_MM = 60.0  # where the held cup stops in front of the mouth marker (keep-out is 50)


@dataclass
class Obj:
    name: str  # "red cup"
    pos_mm: tuple  # centre of its base on the table
    height_mm: float
    width_mm: float
    colour: str = ""


@dataclass
class Event:
    t: float
    who: str  # "screen", "opus", "system"
    text: str


@dataclass
class ArmState:
    q_deg: list
    hand_mm: list
    holding: str | None
    hand_closed: bool
    busy: str | None
    stopped: bool
    stop_reason: str
    backend: str
    events: list = field(default_factory=list)


class Arm:
    backend = "base"
    REST_HAND_MM = (300.0, 0.0, 420.0)  # ready pose: hand in front of the base, level, facing forward

    def __init__(self, ik, joint_caps_deg_s, mouth_mm):
        self.ik = ik
        self.caps = [math.radians(c) for c in joint_caps_deg_s]
        self.mouth_mm = tuple(mouth_mm)
        self.latch = safety.StopLatch()
        self.holding: str | None = None
        self.hand_closed = False
        self.busy: str | None = None
        self._lock = threading.Lock()
        self.events: list[Event] = []
        self.home_spots: dict[str, tuple] = {}  # where each object was picked from (for put back)

    # ------------------------------------------------------------------ backend hooks
    def q(self) -> list[float]:
        raise NotImplementedError

    def _run(self, traj: list[list[float]]) -> bool:
        """Play joint angles (rad), one per DT. Return False if the stop latch cut it short (arm holds)."""
        raise NotImplementedError

    def _grip(self, close: bool) -> str | None:
        """Close/open the hand. On close, return the name of the object now held (or None)."""
        raise NotImplementedError

    def objects(self) -> dict[str, Obj]:
        raise NotImplementedError

    def cameras(self) -> list[str]:
        return []

    def jpeg(self, camera: str) -> bytes | None:
        return None

    # ------------------------------------------------------------------ helpers
    def log(self, who: str, text: str) -> None:
        self.events.append(Event(time.time(), who, text))
        del self.events[:-200]

    def hand_mm(self, q=None) -> tuple:
        p = self.ik.fk(q if q is not None else self.q())
        return tuple(v * 1000.0 for v in p)

    def stop(self, reason: str = "stop button") -> None:
        self.latch.press(reason)
        self.log("system", f"STOP ({reason}). Arm holds. A person must press Reset stop.")

    def reset_stop(self) -> None:
        self.latch.reset()
        self.log("screen", "Stop reset by a person.")

    def state(self) -> ArmState:
        q = self.q()
        return ArmState(
            q_deg=[round(math.degrees(v), 1) for v in q],
            hand_mm=[round(v, 1) for v in self.hand_mm(q)],
            holding=self.holding,
            hand_closed=self.hand_closed,
            busy=self.busy,
            stopped=self.latch.pressed,
            stop_reason=self.latch.reason,
            backend=self.backend,
            events=[e.__dict__ for e in self.events[-40:]],
        )

    # ------------------------------------------------------------------ planning (no motion)
    def _solve(self, p_mm, q_prev):
        x, y, z = (v / 1000.0 for v in p_mm)
        q = self.ik.solve(x, y, z, 0.0, 0.0, q_prev=q_prev)
        err = safety.dist(self.hand_mm(q), p_mm)
        if err > LIMITS.reach_tol_mm:
            raise Refused(f"can't reach ({p_mm[0]:.0f}, {p_mm[1]:.0f}, {p_mm[2]:.0f}) mm: {err:.0f} mm short")
        return q

    def plan_line(self, p1_mm, q0=None) -> list[list[float]]:
        """Straight line of the hand to p1, hand level. Every 5 mm: IK, reach, workspace, face keep-out."""
        q0 = list(q0 if q0 is not None else self.q())
        p0 = self.hand_mm(q0)
        p1 = tuple(float(v) for v in p1_mm)
        safety.check_point(p1, self.mouth_mm)
        n = max(1, math.ceil(safety.dist(p0, p1) / SAMPLE_MM))
        qs, q_prev = [q0], q0
        for i in range(1, n + 1):
            p = tuple(a + (b - a) * i / n for a, b in zip(p0, p1))
            safety.check_point(p, self.mouth_mm)
            q_prev = self._solve(p, q_prev)
            qs.append(q_prev)
        return self._timed(qs)

    def plan_joints(self, q1, q0=None) -> list[list[float]]:
        """Joint-space move to q1: the hand point is checked every few mm along the way (workspace, face)."""
        q0 = list(q0 if q0 is not None else self.q())
        span = max(safety.dist(self.hand_mm(q0), self.hand_mm(q1)), max(abs(a - b) for a, b in zip(q0, q1)) * 300)
        n = max(2, math.ceil(span / SAMPLE_MM))
        qs = [[a + (b - a) * i / n for a, b in zip(q0, q1)] for i in range(n + 1)]
        for q in qs[1:]:
            safety.check_point(self.hand_mm(q), self.mouth_mm)
        return self._timed(qs)

    def plan_move(self, p1_mm, q0=None) -> list[list[float]]:
        """Straight line if the arm can follow one; otherwise a joint move to the same end (both fully checked)."""
        try:
            return self.plan_line(p1_mm, q0)
        except Refused:
            q0 = list(q0 if q0 is not None else self.q())
            safety.check_point(p1_mm, self.mouth_mm)
            return self.plan_joints(self._solve(p1_mm, q0), q0)

    def _timed(self, qs) -> list[list[float]]:
        """Time a path: speed cap at each point (slow near the face, slower holding), joint caps, soft ends."""
        pts = [self.hand_mm(q) for q in qs]
        seg = [safety.dist(a, b) for a, b in zip(pts, pts[1:])]
        length = sum(seg)
        holding = self.holding is not None
        ts, done = [0.0], 0.0
        for k, ds in enumerate(seg):
            done += ds
            v = safety.speed_at(pts[k + 1], self.mouth_mm, holding)
            d_end = min(done, length - done)
            soft = 1.0 + 1.5 * max(0.0, 1.0 - d_end / 40.0)  # gentle start and stop
            dq = max(abs(a - b) / c for a, b, c in zip(qs[k + 1], qs[k], self.caps))
            ts.append(ts[-1] + max(ds / v * soft, dq * soft, 1e-4))
        return _resample(qs, ts)

    # ------------------------------------------------------------------ running
    def _go(self, traj) -> None:
        if self.latch.pressed:
            raise Refused("stopped: a person must press Reset stop first")
        if not self._run(traj):
            raise Refused("stopped during the move; the arm holds where it is")

    def _skill(self, name: str, who: str, fn):
        if not self._lock.acquire(blocking=False):
            raise Refused(f"busy with '{self.busy}'")
        try:
            if self.latch.pressed:
                raise Refused("stopped: a person must press Reset stop first")
            self.busy = name
            self.log(who, f"{name} ...")
            msg = fn()
            self.log(who, f"{name}: {msg}")
            return msg
        except Refused as e:
            self.log(who, f"{name} refused: {e}")
            raise
        finally:
            self.busy = None
            self._lock.release()

    # ------------------------------------------------------------------ the skills
    def home(self, who="screen") -> str:
        def run():
            self._go(self.plan_move(self.REST_HAND_MM))
            return "at rest"

        return self._skill("go home", who, run)

    def open_hand(self, who="screen") -> str:
        def run():
            name = self.holding
            self._grip(False)
            self.hand_closed, self.holding = False, None
            return f"hand open{', let go of the ' + name if name else ''}"

        return self._skill("open hand", who, run)

    def close_hand(self, who="screen") -> str:
        def run():
            got = self._grip(True)
            self.hand_closed, self.holding = True, got
            return f"holding the {got}" if got else "hand closed, holding nothing"

        return self._skill("close hand", who, run)

    def nudge(self, dx=0.0, dy=0.0, dz=0.0, who="screen") -> str:
        step = math.sqrt(dx * dx + dy * dy + dz * dz)
        if step > LIMITS.max_jog_mm + 1e-6:
            raise Refused(f"a nudge is at most {LIMITS.max_jog_mm:.0f} mm (asked {step:.0f})")

        def run():
            p = self.hand_mm()
            self._go(self.plan_move((p[0] + dx, p[1] + dy, p[2] + dz)))
            return "hand at ({:.0f}, {:.0f}, {:.0f}) mm".format(*self.hand_mm())

        return self._skill("nudge", who, run)

    def move_hand_to(self, x, y, z, who="screen") -> str:
        def run():
            self._go(self.plan_move((x, y, z)))
            return "hand at ({:.0f}, {:.0f}, {:.0f}) mm".format(*self.hand_mm())

        return self._skill("move hand", who, run)

    def pick(self, name: str, who="screen") -> str:
        def run():
            objs = self.objects()
            if self.holding:
                raise Refused(f"already holding the {self.holding}")
            if name not in objs:
                raise Refused(f"no '{name}' on the table (I see: {', '.join(objs) or 'nothing'})")
            o = objs[name]
            if o.width_mm > 95:
                raise Refused(f"the {name} is {o.width_mm:.0f} mm wide; the hand opens to 95 mm")
            g, pre = _grasp_points(o)
            for p in (g, pre, (g[0], g[1], g[2] + LIFT_MM)):  # check the whole skill before moving
                safety.check_point(p, self.mouth_mm)
                self._solve(p, self.q())
            self._grip(False)
            self.hand_closed = False
            here = self.hand_mm()
            if safety.dist(here[:2], pre[:2]) > 30:  # come in from above the table clutter
                self._go(self.plan_move((pre[0], pre[1], max(here[2], pre[2] + 60))))
            self._go(self.plan_move(pre))
            self._go(self.plan_move(g))
            got = self._grip(True)
            self.hand_closed, self.holding = True, got
            if got != name:
                raise Refused(f"closed the hand but am not holding the {name}")
            self.home_spots[name] = o.pos_mm
            self._go(self.plan_move((g[0], g[1], g[2] + LIFT_MM)))
            return f"holding the {name}"

        return self._skill(f"pick {name}", who, run)

    def bring_to_mouth(self, who="screen") -> str:
        def run():
            if not self.holding:
                raise Refused("not holding anything")
            m = self.mouth_mm
            here = self.hand_mm()
            # stop 60 mm in front of the mouth marker, on the side the hand comes from (level with the mouth)
            vx, vy = here[0] - m[0], here[1] - m[1]
            n = math.hypot(vx, vy) or 1.0
            target = (m[0] + vx / n * MOUTH_GAP_MM, m[1] + vy / n * MOUTH_GAP_MM, m[2])
            self._go(self.plan_move(target))
            return f"the {self.holding} is {MOUTH_GAP_MM:.0f} mm from the mouth marker; waiting"

        return self._skill("bring to mouth", who, run)

    def put_back(self, who="screen") -> str:
        def run():
            if not self.holding:
                raise Refused("not holding anything")
            o = self.objects()[self.holding]
            spot = self.home_spots.get(o.name, o.pos_mm)
            g, pre = _grasp_points(Obj(o.name, spot, o.height_mm, o.width_mm))
            above = (g[0], g[1], g[2] + LIFT_MM)
            here = self.hand_mm()
            if safety.dist(here, self.mouth_mm) < LIMITS.slow_zone_mm + 20:  # back away from the face first
                vx, vy = here[0] - self.mouth_mm[0], here[1] - self.mouth_mm[1]
                n = math.hypot(vx, vy) or 1.0
                self._go(self.plan_move((here[0] + vx / n * 120, here[1] + vy / n * 120, here[2])))
            self._go(self.plan_move(above))
            self._go(self.plan_move(g))
            name = self.holding
            self._grip(False)
            self.hand_closed, self.holding = False, None
            self._go(self.plan_move(pre))
            return f"the {name} is back where it was"

        return self._skill("put back", who, run)


def _grasp_points(o: Obj):
    """Side grasp, hand level, coming straight out from the arm's base."""
    x, y, _ = o.pos_mm
    r = math.hypot(x, y) or 1.0
    ux, uy = x / r, y / r
    gz = max(LIMITS.z[0] + 5, min(o.height_mm * 0.5, 70.0))
    g = (x, y, gz)
    pre = (x - ux * GRASP_BACKOFF_MM, y - uy * GRASP_BACKOFF_MM, gz)
    return g, pre


def _resample(qs, ts):
    total = ts[-1]
    n = max(1, math.ceil(total / DT))
    out, j = [], 0
    for i in range(1, n + 1):
        t = min(total, i * DT)
        while j < len(ts) - 2 and ts[j + 1] < t:
            j += 1
        span = ts[j + 1] - ts[j] or 1.0
        a = (t - ts[j]) / span
        out.append([u + (v - u) * a for u, v in zip(qs[j], qs[j + 1])])
    return out
