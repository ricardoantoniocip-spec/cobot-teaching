"""What Kimmy does when the power is cut or something fails, and the slow move to rest on backup power.

Ricardo's ask (26 Dec 2026): if the power is cut or anything happens, Kimmy goes to his rest position and never just
collapses. Moving needs power and moving near a face can be worse than holding still, so each failure gets its own
reaction (REACTIONS below; reasons in hardware/power-loss/README.md):

  power cut (mains or wheelchair battery gone)  -> run on the backup bank (~25 s): back out from the face along the way in,
                                                   set down what he holds, go to rest, brakes on, power off
  stop button (e-stop)                          -> stop within 0.5 s, power off, brakes hold. Never moves by itself after
  stop word ("Kimmy, stop")                     -> stop and hold on the spot, powered. Rest only when asked
  laptop/Jetson stops (no heartbeat)            -> the ESP32 drops servo power after 200 ms, brakes hold
  servo fault, overload, encoder mismatch       -> hold on the spot, powered; ask for the carer. No automatic move
  backup nearly empty                           -> finish clearing the face first, then stop, brakes hold

Whatever happens, the last line of defence is passive: springs, gear friction and (if the bench says they are needed)
spring-applied brakes keep the arm up with no power at all. That is bench action A1 (`bench sag`).

The move itself:
  1. clear the face: replay the breadcrumbs (poses the skill passed on the way in) backwards, slow-zone speed,
     until the first pose that was not near the face
  2. if he holds something and a set-down pose is known: put it down there and open; otherwise keep it level
  3. go to rest: elbow folds first (hand comes in towards the arm, away from the person), then shoulder, yaw, wrist
Before each step it checks that the backup bank has the energy for it (plus a reserve). If not, it stops there; the
face step is never skipped, it has its own reserve.

UNTESTED ON HARDWARE (26 Dec 2026). Tested against the fake arm and box only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum

from .config import BACKUP, REST_HOLDING_POSE, JointSpec
from .events import log_event
from .motion import MotionStopped, move


class Event(str, Enum):
    MAINS_LOST = "mains_lost"
    MAINS_BACK = "mains_back"
    ESTOP = "estop"
    STOP_WORD = "stop_word"
    HOST_LOST = "host_lost"
    SERVO_FAULT = "servo_fault"
    BACKUP_LOW = "backup_low"


@dataclass(frozen=True)
class Reaction:
    stop: str  # how the motion stops (IEC 60204-1 stop category)
    then: str  # what happens after
    power: str  # servo power afterwards
    say: str  # what Kimmy says (the voice program speaks it, when it still can)


REACTIONS: dict[Event, Reaction] = {
    Event.MAINS_LOST: Reaction("controlled stop, power kept (cat 2) on the backup bank",
                               "clear the face, set down, go to rest, brakes on", "off once at rest",
                               "The power is off. I'm moving slowly to my rest position."),
    Event.MAINS_BACK: Reaction("none", "finish the move to rest, then wait for the person", "on",
                               "The power is back. Tell me when you want to carry on."),
    Event.ESTOP: Reaction("controlled stop within 0.5 s, then power off (cat 1)",
                          "hold on the brakes; never moves on its own afterwards", "off",
                          "Stopped. Release the button and say 'Kimmy, rest' when you're ready."),
    Event.STOP_WORD: Reaction("controlled stop, power kept (cat 2)", "hold on the spot until 'rest' or 'carry on'", "on",
                              "Stopping."),
    Event.HOST_LOST: Reaction("ESP32 drops power after 200 ms (cat 0 with the 0.5 s off-delay as cat 1)",
                              "hold on the brakes; carer restarts", "off", ""),
    Event.SERVO_FAULT: Reaction("controlled stop, power kept (cat 2)", "hold on the spot, ask for the carer; no automatic move",
                                "on", "Something is wrong with my arm. Please call your carer."),
    Event.BACKUP_LOW: Reaction("controlled stop", "finish clearing the face, then brakes on and power off", "off",
                               "My backup power is low. I'm stopping here."),
}  # fmt: skip


# ------------------------------------------------------------------ energy of the backup bank
def bank_energy_j(volts: float, farads: float | None = None, v_min: float | None = None) -> float:
    """Usable energy left in a capacitor bank at `volts`, down to the voltage where the 12 V / 7.4 V bucks drop out."""
    farads = BACKUP["farads"] if farads is None else farads
    v_min = BACKUP["v_min"] if v_min is None else v_min
    return max(0.0, 0.5 * farads * (volts * volts - v_min * v_min))


def draw_w(specs: list[JointSpec], moving: bool = True) -> float:
    """Planning estimate of what the arm takes from the 24 V bank during a slow move (servos + brakes + box + host)."""
    servo = sum(BACKUP["w_sts3250"] if s.model == "sts3250" else BACKUP["w_sts3215"] for s in specs)
    return servo + (BACKUP["w_moving"] if moving else 0.0) + BACKUP["w_fixed"]


# ------------------------------------------------------------------ breadcrumbs and the plan
@dataclass
class Crumb:
    pose: dict[str, float]
    near_face: bool


@dataclass
class Breadcrumbs:
    """Poses the skill passed through, newest last. The skill adds one at every waypoint and says if it is near the face
    (inside the slow zone). Cleared whenever the arm is back at a safe pose (rest or ready)."""

    crumbs: list[Crumb] = field(default_factory=list)
    keep: int = 200

    def add(self, pose: dict[str, float], near_face: bool) -> None:
        self.crumbs.append(Crumb(dict(pose), near_face))
        del self.crumbs[: -self.keep]

    def clear(self) -> None:
        self.crumbs.clear()

    def way_out(self) -> list[dict[str, float]]:
        """The way back out of the face zone: crumbs newest-first up to and including the first one not near the face.
        Empty when the arm is not near the face now."""
        if not self.crumbs or not self.crumbs[-1].near_face:
            return []
        out = []
        for c in reversed(self.crumbs):
            out.append(c.pose)
            if not c.near_face:
                break
        return out


@dataclass
class Step:
    name: str  # "clear face" / "set down" / "open" / "rest: elbow" ...
    targets: dict[str, float]
    speed_deg_s: float | dict
    priority: str = "normal"  # "face" steps use the reserve too
    seconds: float = 0.0
    joules: float = 0.0


def hand_pitch(pose: dict[str, float]) -> float:
    """Hand tilt from level, + = tips down (shoulder + elbow + wrist with this arm's zero pose and signs)."""
    return pose.get("shoulder", 0.0) + pose.get("elbow", 0.0) + pose.get("wrist", 0.0)


def _clamp(spec: JointSpec, deg: float) -> float:
    return max(spec.lower_deg, min(spec.upper_deg, deg))


def plan_safe_rest(current: dict[str, float], specs: dict[str, JointSpec], crumbs: Breadcrumbs | None = None,
                   holding: bool = False, set_down: dict[str, float] | None = None) -> list[Step]:  # fmt: skip
    """The steps from where the arm is now to rest. Pure: no hardware, so it can be tested and drawn."""
    steps: list[Step] = []
    face_speed = BACKUP["face_speed_deg_s"]
    slow = {n: specs[n].max_speed_deg_s * BACKUP["rest_speed_fraction"] for n in specs}
    names = [n for n in current if n in specs]
    pose = dict(current)

    def add(name, targets, speed, priority="normal"):
        targets = {n: _clamp(specs[n], v) for n, v in targets.items() if n in specs}
        if any(abs(targets[n] - pose[n]) > 0.2 for n in targets):
            steps.append(Step(name, targets, speed, priority))
            pose.update(targets)

    # 1. back out along the way in
    for p in (crumbs or Breadcrumbs()).way_out():
        k = sum(1 for s in steps if s.priority == "face") + 1
        add(f"clear face {k}", {n: p[n] for n in names if n in p and n != "grip"}, face_speed, "face")

    level = hand_pitch(pose)
    # 2. set down, or keep it level
    if holding and set_down:
        add("set down", {n: set_down[n] for n in names if n in set_down and n != "grip"}, slow)
        if "grip" in specs:
            add("open", {"grip": min(specs["grip"].upper_deg, 25.0)}, slow)
        holding = False

    # 3. rest. Elbow folds first: the hand comes in towards the arm. While holding, the wrist keeps the hand level.
    if holding:
        target = {n: REST_HOLDING_POSE[n] for n in names if n in REST_HOLDING_POSE and n != "grip"}
    else:
        target = {n: specs[n].rest_deg for n in names if n != "grip"}
    order = [["elbow"], ["shoulder"], ["yaw", "roll"], ["wrist"]]
    for group in order:
        t = {n: target[n] for n in group if n in target}
        if holding and "wrist" in names:
            t["wrist"] = level - {**pose, **t}.get("shoulder", 0.0) - {**pose, **t}.get("elbow", 0.0)
        if t:
            add("rest: " + "+".join(group), t, slow)
    if not holding and "grip" in specs:
        add("rest: grip", {"grip": specs["grip"].rest_deg}, slow)
    return steps


def cost(steps: list[Step], start: dict[str, float], specs: dict[str, JointSpec]) -> tuple[float, float]:
    """Fills in seconds and joules for every step (cosine profile, as motion.move). Returns (seconds, joules) total."""
    pose = dict(start)
    w = draw_w(list(specs.values()))
    tot_s = tot_j = 0.0
    for st in steps:
        T = 0.3
        for n, tgt in st.targets.items():
            v = st.speed_deg_s.get(n) if isinstance(st.speed_deg_s, dict) else st.speed_deg_s
            v = min(v or specs[n].first_speed_deg_s, specs[n].max_speed_deg_s)
            T = max(T, math.pi / 2 * abs(tgt - pose[n]) / v)
        st.seconds = T + 0.5  # settle
        st.joules = st.seconds * w
        tot_s += st.seconds
        tot_j += st.joules
        pose.update(st.targets)
    return tot_s, tot_j


# ------------------------------------------------------------------ running it
@dataclass
class Report:
    done: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    stopped: str | None = None
    seconds: float = 0.0
    joules_planned: float = 0.0
    bank_v_start: float | None = None
    bank_v_end: float | None = None
    at_rest: bool = False
    said: list[str] = field(default_factory=list)


def run_safe_rest(arm, crumbs: Breadcrumbs | None = None, holding: bool = False, set_down: dict | None = None,
                  say=print, power_off_at_rest: bool = True, event: Event = Event.MAINS_LOST) -> Report:  # fmt: skip
    """Mains is gone (or the person asked for rest): move to rest on the backup bank. Returns what was done.

    `arm.box` must give bank_volts() and mains() (SafetyBox or FakeBox). Without a box it trusts the plan's energy."""
    box = arm.box
    names = list(arm.specs)
    current = {n: arm.goal_deg.get(n, arm.joint_deg(n)) for n in names}
    steps = plan_safe_rest(current, arm.specs, crumbs, holding, set_down)
    total_s, total_j = cost(steps, current, arm.specs)
    rep = Report(joules_planned=total_j)
    t0 = arm.clock.now()

    def bank_v():
        return box.bank_volts() if box is not None and hasattr(box, "bank_volts") else None

    def speak(text):
        if text:
            rep.said.append(text)
            say(text)

    rep.bank_v_start = bank_v()
    log_event("safe_rest_start", trigger=event.value, steps=[s.name for s in steps], seconds=round(total_s, 1),
              joules=round(total_j), bank_v=rep.bank_v_start)  # fmt: skip
    speak(REACTIONS[event].say)
    reserve = BACKUP["reserve_j"]
    mains_back_said = False
    for i, st in enumerate(steps):
        v = bank_v()
        if v is not None and box is not None and hasattr(box, "mains") and not box.mains():
            left = bank_energy_j(v)
            need = st.joules + (0 if st.priority == "face" else reserve)
            if left < need:
                rep.skipped = [s.name for s in steps[i:]]
                rep.stopped = f"backup low before '{st.name}': {left:.0f} J left, step needs {need:.0f} J"
                speak(REACTIONS[Event.BACKUP_LOW].say)
                log_event("safe_rest_backup_low", step=st.name, left_j=round(left), need_j=round(need))
                break
        if box is not None and hasattr(box, "mains") and box.mains() and event == Event.MAINS_LOST and not mains_back_said:
            speak(REACTIONS[Event.MAINS_BACK].say)
            mains_back_said = True
        try:
            move(arm, st.targets, st.speed_deg_s)
        except MotionStopped as e:
            rep.stopped = f"'{st.name}' stopped: {e}"
            rep.skipped = [s.name for s in steps[i:]]
            break
        rep.done.append(st.name)
    rep.at_rest = rep.stopped is None
    rep.seconds = arm.clock.now() - t0
    rep.bank_v_end = bank_v()
    on_backup = box is not None and hasattr(box, "mains") and not box.mains()
    if power_off_at_rest and (on_backup or rep.stopped) and box is not None:
        box.off()  # the brakes (if fitted) close the moment their coils lose power
    log_event("safe_rest_end", done=rep.done, skipped=rep.skipped, stopped=rep.stopped, seconds=round(rep.seconds, 1),
              bank_v=rep.bank_v_end, at_rest=rep.at_rest)  # fmt: skip
    return rep


def watch_mains(arm, crumbs: Breadcrumbs | None = None, holding=lambda: False, set_down=lambda: None, say=print):
    """Call every control tick from the skill loop. Returns a Report once mains has gone and the move ran, else None."""
    box = arm.box
    if box is None or not hasattr(box, "mains") or box.mains() is not False:
        return None
    arm.hold()
    return run_safe_rest(arm, crumbs, holding(), set_down(), say)


# ------------------------------------------------------------------ the drill (bench and --fake)
DRILL_WAY_IN = [  # ready -> above the tray -> at the mouth MARKER (never a real face)
    ({"yaw": 0.0, "shoulder": 10.0, "elbow": -60.0, "wrist": 40.0, "roll": 0.0}, False),
    ({"yaw": 15.0, "shoulder": 30.0, "elbow": -40.0, "wrist": 10.0, "roll": 0.0}, False),
    ({"yaw": 18.0, "shoulder": 40.0, "elbow": -28.0, "wrist": -5.0, "roll": 0.0}, True),
    ({"yaw": 20.0, "shoulder": 45.0, "elbow": -20.0, "wrist": -10.0, "roll": 0.0}, True),
]


def print_plan(start: dict[str, float], specs: dict[str, JointSpec], crumbs: Breadcrumbs | None, holding: bool,
               set_down: dict | None, say=print) -> tuple[float, float]:  # fmt: skip
    steps = plan_safe_rest(start, specs, crumbs, holding, set_down)
    total_s, total_j = cost(steps, start, specs)
    bank = bank_energy_j(BACKUP["v_full"])
    for st in steps:
        tg = "  ".join(f"{n} {v:.0f}" for n, v in st.targets.items())
        say(f"  {st.name:16s} {st.seconds:5.1f} s {st.joules:6.0f} J   {tg}")
    say(f"  total {total_s:.1f} s, {total_j:.0f} J of {bank:.0f} J in a full bank ({BACKUP['farads']:g} F at "
        f"{BACKUP['v_full']:g} V, down to {BACKUP['v_min']:g} V)")  # fmt: skip
    return total_s, total_j


def drill(arm, names, ask=input, say=print, assume=None, holding: bool = False) -> int:
    """Bench drill: whole arm to the mouth marker along DRILL_WAY_IN, the person pulls the mains plug, Kimmy must
    back out and reach rest on the bank. Pass: at rest, bank never below v_min + 1 V, done within 45 s."""
    from .startup import prepare, yes

    box = arm.box
    if box is None or not hasattr(box, "mains") or box.mains() is None:
        say("The drill needs the safety box with the MAINS input wired (hardware/power-loss/README.md).")
        return 1
    if set(names) != set(arm.specs):
        say("The drill needs the whole arm (leave out --joints).")
        return 1
    problems = prepare(arm, names, ask, say, assume)
    if problems:
        for p in problems:
            say("  - " + p)
        arm.torque_off(names)
        return 1
    say("Power-cut drill. Mouth MARKER only, never a person in reach. Hand on the stop button.")
    crumbs = Breadcrumbs()
    try:
        for pose, near in DRILL_WAY_IN:
            move(arm, pose)
            crumbs.add(pose, near)
    except MotionStopped as e:
        say(f"  stopped on the way in: {e}")
        return 1
    if hasattr(box, "cut_mains"):  # fake box: the 'plug' is pulled for you
        ask("  At the marker. Press ENTER and the fake mains goes off. ")
        box.cut_mains()
    else:
        if not yes(ask("  At the marker. Pull the MAINS plug now (leave the stop button alone), then type 'yes': ")):
            return 1
    t0 = arm.clock.now()
    while box.mains() is not False:
        if arm.clock.now() - t0 > 10:
            say("  FAIL: the box did not see the mains go within 10 s (MAINS input / divider wiring?)")
            return 1
        arm.clock.sleep(0.05)
    lowest = [box.bank_volts() or 99.0]
    real_sleep = arm.clock.sleep

    def sleep_and_watch(dt):
        real_sleep(dt)
        v = box.bank_volts()
        if v is not None:
            lowest[0] = min(lowest[0], v)

    arm.clock.sleep = sleep_and_watch
    try:
        rep = run_safe_rest(arm, crumbs, holding, None, say)
    finally:
        arm.clock.sleep = real_sleep
    ok = rep.at_rest and lowest[0] >= BACKUP["v_min"] + 1.0 and rep.seconds <= 45
    say(f"  done: {', '.join(rep.done)}")
    if rep.skipped:
        say(f"  skipped: {', '.join(rep.skipped)}  ({rep.stopped})")
    say(f"  {rep.seconds:.1f} s, bank {rep.bank_v_start:.1f} -> {rep.bank_v_end:.1f} V (lowest {lowest[0]:.1f} V)")
    say("PASS" if ok else "FAIL")
    log_event("power_cut_drill", passed=ok, seconds=round(rep.seconds, 1), lowest_v=lowest[0], done=rep.done)
    return 0 if ok else 1
