"""Teach by hand: guide the arm, record waypoints, open/close the hand, save, play back.

    python -m robotonic_arm teach --port COM6 --box COM5            guide + record (after the 7-step startup)
    python -m robotonic_arm teach learn --port COM6 --box COM5      one time: measure the gravity correction + noise
    python -m robotonic_arm teach play NAME --port COM6 --box COM5  play a saved path
    python -m robotonic_arm teach --fake                            try it at the desk (type `push shoulder 8`)

Keys in the teach session (type, then ENTER; the arm keeps holding while you type):
    g        guiding on/off (or hold the enable button on the box, when it has one)
    w        record a waypoint here
    o / c    open / close the hand (recorded as a step)
    u        undo the last step         l   list the steps
    p        play the steps back (slow), from the first waypoint
    s NAME   save as paths/NAME.kimmy-path.json        load NAME   load one
    q        quit (the arm holds where it is; switch off with the normal power-down)
    push JOINT PCT   (only with --fake) a pretend hand pushes that joint; `push off` lets go

Path file (format robotonic-path/0.1): {"steps": [{"type": "move", "joints": {...}} | {"type": "grip", "deg": 40}]}.
Grip steps are what taskprog / Kimmy's skills can later turn into pick and place.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .arm import Arm
from .config import ARM_DIR
from .events import log_event
from .handguide import GravityFit, GuideSettings, HandGuide
from .motion import MotionStopped, move

PATH_DIR = ARM_DIR / "paths"
FORMAT = "robotonic-path/0.1"
GRIP_OPEN_DEG, GRIP_CLOSED_DEG = 45.0, 5.0


@dataclass
class TeachPath:
    steps: list = field(default_factory=list)

    def waypoint(self, pose: dict[str, float]) -> None:
        self.steps.append({"type": "move", "joints": {k: round(v, 2) for k, v in pose.items()}})

    def grip(self, deg: float) -> None:
        self.steps.append({"type": "grip", "deg": round(deg, 1)})

    def undo(self):
        return self.steps.pop() if self.steps else None

    def save(self, name: str, folder: Path | None = None) -> Path:
        folder = Path(folder) if folder else PATH_DIR
        folder.mkdir(parents=True, exist_ok=True)
        p = folder / f"{name}.kimmy-path.json"
        p.write_text(json.dumps({"format": FORMAT, "steps": self.steps}, indent=2))
        return p

    @classmethod
    def load(cls, name_or_path: str, folder: Path | None = None) -> "TeachPath":
        p = Path(name_or_path)
        if not p.exists():
            p = (Path(folder) if folder else PATH_DIR) / f"{name_or_path}.kimmy-path.json"
        d = json.loads(p.read_text())
        if d.get("format") != FORMAT:
            raise ValueError(f"{p.name}: not a {FORMAT} file")
        return cls(d["steps"])

    def describe(self) -> list[str]:
        out = []
        for i, st in enumerate(self.steps, 1):
            if st["type"] == "move":
                out.append(f"{i:2d} move  " + "  ".join(f"{k} {v:.0f}" for k, v in st["joints"].items()))
            else:
                out.append(f"{i:2d} grip  {st['deg']:.0f} deg ({'open' if st['deg'] > 20 else 'close'})")
        return out


def play(arm: Arm, path: TeachPath, speed_deg_s: float | None = None, say=print) -> None:
    """Play the steps with the normal watched moves (start-up speeds unless `speed_deg_s`). Raises MotionStopped."""
    for i, st in enumerate(path.steps, 1):
        if st["type"] == "move":
            target = {k: v for k, v in st["joints"].items() if k in arm.offset}
            say(f"  step {i}: move")
            move(arm, target, speed_deg_s)
        elif "grip" in arm.offset:
            say(f"  step {i}: grip {st['deg']:.0f} deg")
            move(arm, {"grip": st["deg"]}, speed_deg_s)


class TeachSession:
    """The guide loop runs in its own thread and owns the servo bus; the keyboard thread only sends it commands."""

    def __init__(self, arm: Arm, names, guide: HandGuide, say=print, fake_world=None):
        self.arm, self.names, self.guide, self.say = arm, list(names), guide, say
        self.path = TeachPath()
        self.cmds: queue.Queue = queue.Queue()
        self.guiding = False
        self.done = threading.Event()
        self.error: str | None = None
        self.world = fake_world
        guide.enable = self._enabled
        self.box_button = getattr(arm.box, "enable_button", None) if arm.box is not None else None

    def _enabled(self) -> bool:
        if self.box_button is not None:
            try:
                if self.box_button():
                    return True
            except Exception:  # noqa: BLE001
                pass
        return self.guiding

    # ---------------------------------------------- loop thread
    def run_loop(self, max_ticks: int | None = None) -> None:
        self.guide.start()
        k = 0
        try:
            while not self.done.is_set():
                self._handle_cmds()
                self.guide.tick()
                if self.world is not None:  # fake clock: run at roughly real speed so typing keeps up
                    time.sleep(1.0 / self.guide.s.hz)
                k += 1
                if max_ticks and k >= max_ticks:
                    break
        except MotionStopped as e:
            self.error = str(e)
            self.say(f"\n  STOPPED and holding: {e}\n  Fix the cause, then run teach again.")
        finally:
            self.guide.stop()
            self.done.set()

    def _handle_cmds(self) -> None:
        while True:
            try:
                cmd, arg = self.cmds.get_nowait()
            except queue.Empty:
                return
            self._do(cmd, arg)

    def _pose(self) -> dict[str, float]:
        return {n: self.arm.goal_deg[n] for n in self.names if n != "grip"}

    def _do(self, cmd: str, arg) -> None:
        say = self.say
        if cmd == "g":
            self.guiding = not self.guiding
            say(f"  guiding {'ON: push the arm where you want it' if self.guiding else 'OFF: holding'}")
        elif cmd == "w":
            self.path.waypoint(self._pose())
            say(f"  waypoint {len(self.path.steps)}: " + ", ".join(f"{k} {v:.0f}" for k, v in self._pose().items()))
        elif cmd in ("o", "c"):
            deg = GRIP_OPEN_DEG if cmd == "o" else GRIP_CLOSED_DEG
            self.path.grip(deg)
            if "grip" in self.arm.offset:
                self.guide.hold()
                move(self.arm, {"grip": deg})
            say(f"  hand {'open' if cmd == 'o' else 'closed'} (step {len(self.path.steps)})")
        elif cmd == "u":
            st = self.path.undo()
            say(f"  removed {st['type'] if st else 'nothing'}")
        elif cmd == "l":
            say("\n".join(self.path.describe()) or "  no steps yet")
        elif cmd == "p":
            if not self.path.steps:
                say("  nothing to play")
                return
            self.guiding = False
            self.guide.hold()
            say("  playing (stop button stops it)")
            play(self.arm, self.path, say=say)
            self.guide.start()  # goals = where playback ended
            say("  done, holding")
        elif cmd == "s":
            p = self.path.save(arg or "teach")
            log_event("teach_saved", path=str(p), steps=len(self.path.steps))
            say(f"  saved {p}")
        elif cmd == "load":
            self.path = TeachPath.load(arg)
            say(f"  loaded {len(self.path.steps)} steps")
        elif cmd == "push" and self.world is not None:
            for s in self.world.servos:
                s.hand_pct = 0.0
            if arg and arg[0] != "off":
                fs = next((s for s in self.world.servos if getattr(s, "name", "") == arg[0]), None)
                if fs is None:
                    say(f"  no joint {arg[0]}")
                    return
                fs.hand_pct = float(arg[1]) if len(arg) > 1 else 8.0
                say(f"  pretend hand pushes {arg[0]} with {fs.hand_pct:g} % (type `push off` to let go)")
            else:
                say("  hands off")
        elif cmd == "q":
            self.done.set()

    # ---------------------------------------------- keyboard thread
    def keyboard(self, ask=input) -> None:
        while not self.done.is_set():
            try:
                line = ask("teach> ").strip()
            except (EOFError, KeyboardInterrupt):
                line = "q"
            if not line:
                continue
            word, *rest = line.split()
            if word == "push":
                self.cmds.put(("push", rest))
            elif word in ("s", "save"):
                self.cmds.put(("s", rest[0] if rest else None))
            elif word == "load" and rest:
                self.cmds.put(("load", rest[0]))
            elif word in ("g", "w", "o", "c", "u", "l", "p", "q"):
                self.cmds.put((word, None))
            else:
                self.say("  keys: g w o c u l p, s NAME, load NAME, q" + (", push JOINT PCT" if self.world else ""))
            if word == "q":
                break


def session(arm: Arm, names, ask=input, say=print, gravity=None, fit: GravityFit | None = None,
            settings: GuideSettings | None = None, fake_world=None) -> int:  # fmt: skip
    from .handguide import zero_gravity

    fit = fit or GravityFit.load()
    if not fit.learned:
        say("  note: no gravity correction learned yet (`teach learn`); using the model as is + auto re-zero")
    guide = HandGuide(arm, names, gravity or zero_gravity, fit, settings)
    ts = TeachSession(arm, names, guide, say, fake_world)
    say("Teach mode: the motors stay ON and hold the arm. Type g to start guiding, then push the arm gently.\n"
        "  w = waypoint, o/c = open/close hand, p = play, s NAME = save, q = quit. Stop button stops everything.")  # fmt: skip
    t = threading.Thread(target=ts.run_loop, daemon=True)
    t.start()
    ts.keyboard(ask)
    ts.done.set()
    t.join(timeout=5)
    return 1 if ts.error else 0
