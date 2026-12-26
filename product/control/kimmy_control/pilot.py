"""Opus test pilot: Claude Opus looks through Kimmy's cameras and chooses his next checked skill.

FOR TESTING ONLY (Ricardo's request, 26 Dec 2026). Camera pictures go to Anthropic's cloud, which the product's
privacy rules (docs/compliance/privacy-and-ai-law.md) do not allow for real users. Use it with the simulator, or
with the real arm in a test set-up with no people in the pictures.

What Opus can and can't do:
- It calls tools that map one-to-one to the skills in arm.py. Every call goes through the same safety checks as a
  screen button; a refusal comes back to Opus as an error it must accept.
- "Ask me first" mode (default, and the only mode on the real arm): every motion waits for a person to press
  Allow on the screen. "Auto" mode (simulator only) runs motions without asking.
- It has no tool to reset the stop, change limits or speeds, or talk to the ESP32. STOP on the screen also ends
  the pilot.
- Each run has a spending cap (default USD 0.50) and a step cap (default 20 API calls).

Brains:
- OpusBrain: the real thing, needs an Anthropic API key (ANTHROPIC_API_KEY, or `ant auth login`).
- PracticeBrain: a fixed script, no AI and free, so the screen and the approval flow can be tried without a key.
"""

from __future__ import annotations

import base64
import io
import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .safety import Refused

MODEL = "claude-opus-5-6"
# USD per million tokens for Claude Opus 5.6 (Anthropic's model price table, Dec 2026). Cache writes 1.25x input.
PRICE_IN, PRICE_OUT, PRICE_CACHE_READ, PRICE_CACHE_WRITE = 4.00, 20.00, 0.20, 5.00
IMG_W, IMG_H = 512, 384
LOG_DIR = Path(__file__).resolve().parents[1] / "logs"

MOTION_TOOLS = {"pick", "bring_to_mouth", "put_back", "open_hand", "close_hand", "go_home", "nudge", "move_hand_to"}


def _tool(name, desc, props=None, required=None):
    props = props or {}
    return {
        "name": name,
        "description": desc,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": props,
            "required": required if required is not None else list(props),
            "additionalProperties": False,
        },
    }


_NUM = {"type": "number"}
TOOLS = [
    _tool("look", "Get fresh pictures from Kimmy's cameras (wrist camera and room camera) and his state."),
    _tool("find_objects", "List the objects the object finder sees on the table, with positions in mm."),
    _tool("pick", "Pick up an object by its exact name from find_objects (side grip, hand level).",
          {"object": {"type": "string"}}),
    _tool("bring_to_mouth", "Bring the held object to 60 mm in front of the person's mouth marker (slow near the face)."),
    _tool("put_back", "Put the held object back where it was picked from and move the hand away."),
    _tool("open_hand", "Open the hand (lets go of anything held)."),
    _tool("close_hand", "Close the hand."),
    _tool("go_home", "Move the arm to its ready pose."),
    _tool("nudge", "Move the hand by a small step, at most 50 mm in total. dx forward, dy left, dz up (mm).",
          {"dx": _NUM, "dy": _NUM, "dz": _NUM}),
    _tool("move_hand_to", "Move the hand point to x, y, z in mm (robot base frame), hand level.",
          {"x": _NUM, "y": _NUM, "z": _NUM}),
    _tool("say", "Say a short sentence to the person (shown on the screen).", {"text": {"type": "string"}}),
    _tool("done", "Finish the task: say what happened and whether it worked.",
          {"summary": {"type": "string"}, "success": {"type": "boolean"}}),
]

SYSTEM = """You are the test pilot for Kimmy, an assistive robot arm for people who can't use their arms well \
(ALS, stroke, older people). You are running in a {backend}, during engineering tests, with an engineer watching \
the screen.

You see through two cameras (a wrist camera on the hand, looking forward and down, and a room camera) and you \
control Kimmy only through the tools. Fixed code plans and checks every move; a safety layer refuses anything \
unsafe and the engineer can press STOP at any time.

Frame: robot base, millimetres. +x forward, +y to the arm's left, +z up, table top at z = 0. The person's mouth \
marker (green dot in front of the head) is at {mouth}. The hand never goes closer than 50 mm to it.

How to work:
- Start with look and find_objects. Use the pictures to check what the object finder says.
- Choose the simplest skill that does the job (pick, bring_to_mouth, put_back) before small nudges.
- After each move, check the result in the picture that comes back.
- If a tool is refused or denied by the engineer, accept it: don't try to get around it with other moves. Try \
one different, sensible approach at most, or finish.
- If the request is unclear or the object isn't there, say so with say and finish with done.
- Keep say texts short and kind. Finish every task with done."""


@dataclass
class PilotRun:
    task: str
    mode: str  # "ask" or "auto"
    brain: str  # "opus" or "practice"
    max_usd: float
    max_steps: int
    status: str = "running"  # running, waiting, done, failed, cancelled, stopped
    cost_usd: float = 0.0
    steps: int = 0
    log: list = field(default_factory=list)
    pending: dict | None = None  # {"id", "tool", "args"} while waiting for Allow/Deny
    summary: str = ""


class Pilot:
    def __init__(self, arm, brain, approve, run: PilotRun):
        """approve(tool, args) -> bool blocks until a person answers (only asked for motion tools in ask mode)."""
        self.arm, self.brain, self.approve, self.run = arm, brain, approve, run
        self.cancelled = threading.Event()
        self._log_file = None
        self.who = "opus" if run.brain == "opus" else "practice"

    # ------------------------------------------------------------------ tools
    def pictures(self) -> list[dict]:
        from PIL import Image

        out = []
        for cam in self.arm.cameras():
            jpg = self.arm.jpeg(cam)
            if not jpg:
                continue
            im = Image.open(io.BytesIO(jpg)).convert("RGB").resize((IMG_W, IMG_H))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=80)
            out.append({"type": "text", "text": f"{cam} camera:"})
            out.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.standard_b64encode(buf.getvalue()).decode()}})
        return out

    def state_text(self) -> str:
        s = self.arm.state()
        return (f"hand at ({s.hand_mm[0]:.0f}, {s.hand_mm[1]:.0f}, {s.hand_mm[2]:.0f}) mm, "
                f"hand {'closed' if s.hand_closed else 'open'}, holding: {s.holding or 'nothing'}, "
                f"stopped: {'yes' if s.stopped else 'no'}")

    def call(self, name: str, args: dict) -> tuple[list | str, bool]:
        """Run one tool. Returns (content, is_error)."""
        a = self.arm
        if name == "look":
            return [{"type": "text", "text": self.state_text()}, *self.pictures()], False
        if name == "find_objects":
            objs = a.objects()
            lines = [f"{o.name}: at ({o.pos_mm[0]:.0f}, {o.pos_mm[1]:.0f}) mm, {o.height_mm:.0f} mm tall, "
                     f"{o.width_mm:.0f} mm wide" for o in objs.values()]
            return "\n".join(lines) or "nothing found", False
        if name == "say":
            self.note("kimmy", args.get("text", ""))
            return "said", False
        if name not in MOTION_TOOLS:
            return f"unknown tool {name}", True
        if self.run.mode == "ask" or a.backend != "simulator":
            self.run.status = "waiting"
            ok = self.approve(name, args)
            self.run.status = "running"
            if self.cancelled.is_set():
                return "the run was cancelled", True
            if not ok:
                self.note("system", f"engineer denied {name}")
                return "The engineer denied this move. Don't try to get around it.", True
        try:
            fn = {
                "pick": lambda: a.pick(str(args["object"]), who="opus"),
                "bring_to_mouth": lambda: a.bring_to_mouth(who="opus"),
                "put_back": lambda: a.put_back(who="opus"),
                "open_hand": lambda: a.open_hand(who="opus"),
                "close_hand": lambda: a.close_hand(who="opus"),
                "go_home": lambda: a.home(who="opus"),
                "nudge": lambda: a.nudge(float(args["dx"]), float(args["dy"]), float(args["dz"]), who="opus"),
                "move_hand_to": lambda: a.move_hand_to(float(args["x"]), float(args["y"]), float(args["z"]),
                                                       who="opus"),
            }[name]
            msg = fn()
            time.sleep(0.3)  # let the cameras catch up
            return [{"type": "text", "text": f"{msg}. Now: {self.state_text()}"}, *self.pictures()], False
        except Refused as e:
            return f"Refused by the safety layer: {e}. Now: {self.state_text()}", True

    # ------------------------------------------------------------------ loop
    def note(self, who: str, text: str) -> None:
        self.run.log.append({"t": time.time(), "who": who, "text": text})
        if self._log_file:
            self._log_file.write(json.dumps({"t": time.time(), "who": who, "text": text}) + "\n")
            self._log_file.flush()

    def go(self) -> PilotRun:
        r = self.run
        LOG_DIR.mkdir(exist_ok=True)
        with open(LOG_DIR / time.strftime("pilot-%Y%m%d-%H%M%S.jsonl"), "w", encoding="utf-8") as f:
            self._log_file = f  # text only: pictures are never saved
            self.note("engineer", f"task ({r.brain}, {r.mode}): {r.task}")
            try:
                self._loop()
            except Exception as e:  # API down, no key, ...: the arm just stays where it is
                r.status = "failed"
                r.summary = f"{type(e).__name__}: {e}"
                self.note("system", f"pilot failed: {r.summary}")
            self._log_file = None
        return r

    def _loop(self) -> None:
        r = self.run
        messages = [{"role": "user", "content": [{"type": "text", "text": r.task}]}]
        while True:
            if self.cancelled.is_set():
                r.status, r.summary = "cancelled", r.summary or "cancelled on the screen"
                return
            if self.arm.latch.pressed:
                r.status, r.summary = "stopped", "STOP pressed; pilot ended"
                return
            if r.steps >= r.max_steps:
                r.status, r.summary = "failed", f"step cap reached ({r.max_steps})"
                return
            if r.cost_usd >= r.max_usd:
                r.status, r.summary = "failed", f"spending cap reached (USD {r.max_usd:.2f})"
                return
            resp = self.brain.next(messages, self)
            r.steps += 1
            r.cost_usd += cost_of(getattr(resp, "usage", None))
            for b in resp.content:
                if _get(b, "type") == "text" and _get(b, "text", "").strip():
                    self.note(self.who, _get(b, "text"))
            if resp.stop_reason == "end_turn":
                r.status = "done"
                return
            if resp.stop_reason != "tool_use":  # refusal, max_tokens, schema failure: run none of its calls
                r.status, r.summary = "failed", f"model stopped: {resp.stop_reason}"
                return
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            finished = None
            for b in resp.content:
                if _get(b, "type") != "tool_use":
                    continue
                name, args = _get(b, "name"), _get(b, "input") or {}
                self.note(self.who, f"→ {name} {json.dumps(args) if args else ''}".strip())
                if name == "done":
                    finished = args
                    content, err = "ok", False
                elif finished is not None or self.cancelled.is_set() or self.arm.latch.pressed:
                    content, err = "skipped", True
                else:
                    content, err = self.call(name, args)
                text = content if isinstance(content, str) else " ".join(
                    c["text"] for c in content if c["type"] == "text" and not c["text"].endswith("camera:"))
                pics = 0 if isinstance(content, str) else sum(c["type"] == "image" for c in content)
                text += f" (+{pics} pictures)" if pics else ""
                self.note("arm", text[:300])
                results.append({"type": "tool_result", "tool_use_id": _get(b, "id"), "content": content,
                                **({"is_error": True} if err else {})})
            messages.append({"role": "user", "content": results})
            if finished is not None:
                r.status = "done" if finished.get("success", True) else "failed"
                r.summary = finished.get("summary", "")
                self.note(self.who, f"done: {r.summary}")
                return


def _get(b, key, default=None):
    return b.get(key, default) if isinstance(b, dict) else getattr(b, key, default)


def cost_of(usage) -> float:
    if usage is None:
        return 0.0
    g = lambda k: (_get(usage, k) or 0)  # noqa: E731
    return (g("input_tokens") * PRICE_IN + g("output_tokens") * PRICE_OUT
            + g("cache_read_input_tokens") * PRICE_CACHE_READ
            + g("cache_creation_input_tokens") * PRICE_CACHE_WRITE) / 1e6


class OpusBrain:
    def __init__(self, client=None, model: str = MODEL, effort: str = "medium"):
        import anthropic

        self.client = client or anthropic.Anthropic()  # key from ANTHROPIC_API_KEY or `ant auth login`
        self.model, self.effort = model, effort

    def next(self, messages, pilot: Pilot):
        m = pilot.arm.mouth_mm
        system = SYSTEM.format(backend="simulator" if pilot.arm.backend == "simulator" else "real-arm test cell",
                               mouth=f"({m[0]:.0f}, {m[1]:.0f}, {m[2]:.0f}) mm")
        return self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=system,
            tools=TOOLS,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            cache_control={"type": "ephemeral"},  # the growing conversation is re-read from cache each step
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # if Opus declines, the API retries on a fallback model
        )


@dataclass
class _Resp:
    content: list
    stop_reason: str
    usage: dict | None = None


class PracticeBrain:
    """No AI, free: look, find, pick the object named in the task (or the first cup), bring it, put it back."""

    def __init__(self):
        self.i = 0

    def next(self, messages, pilot: Pilot):
        task = messages[0]["content"][0]["text"].lower()
        names = list(pilot.arm.objects())
        target = next((n for n in names if n in task or n.split()[-1] in task), None) or next(
            (n for n in names if "cup" in n), names[0])
        script = [("look", {}), ("find_objects", {}), ("say", {"text": f"Getting the {target} for you."}),
                  ("pick", {"object": target}), ("bring_to_mouth", {}), ("put_back", {}), ("go_home", {}),
                  ("done", {"summary": f"Practice run: fetched the {target} and put it back.", "success": True})]
        name, args = script[min(self.i, len(script) - 1)]
        self.i += 1
        return _Resp([{"type": "tool_use", "id": f"practice_{self.i}", "name": name, "input": args}], "tool_use")
