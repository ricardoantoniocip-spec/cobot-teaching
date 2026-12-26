"""The control app's web server (Python standard library only). Serves the screen and a small JSON API.

Laptop:  http://127.0.0.1:8765   (default: only this laptop can open it)
iPhone:  start with --lan; open http://<laptop-ip>:8765 in Safari on the same Wi-Fi and type the PIN the
         laptop prints. Safari "Add to Home Screen" makes it an app icon.

STOP needs no PIN, from any device that can reach the page. Everything else needs the PIN when --lan is on.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
import uuid
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import pilot as pl
from .safety import Refused

STATIC = Path(__file__).with_name("static")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
         ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json", ".png": "image/png"}


class App:
    """Holds the arm, the current pilot run and the pending Allow/Deny question."""

    def __init__(self, arm, pin: str | None = None, opus_client=None):
        self.arm = arm
        self.pin = pin
        self.opus_client = opus_client  # tests pass a fake; None = real Anthropic client when a run starts
        self.run: pl.PilotRun | None = None
        self.pilot: pl.Pilot | None = None
        self._answer = threading.Event()
        self._answer_ok = False
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ actions
    def state(self) -> dict:
        s = asdict(self.arm.state())
        s["cameras"] = self.arm.cameras()
        s["objects"] = [{"name": o.name, "colour": o.colour} for o in self.arm.objects().values()]
        s["pilot"] = None
        if self.run:
            r = self.run
            s["pilot"] = {"task": r.task, "mode": r.mode, "brain": r.brain, "status": r.status,
                          "cost_usd": round(r.cost_usd, 4), "max_usd": r.max_usd, "steps": r.steps,
                          "pending": r.pending, "summary": r.summary, "log": r.log[-60:]}
        s["opus_model"] = pl.MODEL
        return s

    def stop(self) -> None:
        self.arm.stop("STOP on the screen")
        if self.pilot:
            self.pilot.cancelled.set()
            self._answer_ok = False
            self._answer.set()

    def skill(self, name: str, args: dict) -> str:
        a = self.arm
        table = {
            "home": lambda: a.home(),
            "open": lambda: a.open_hand(),
            "close": lambda: a.close_hand(),
            "pick": lambda: a.pick(str(args.get("object", ""))),
            "mouth": lambda: a.bring_to_mouth(),
            "put_back": lambda: a.put_back(),
            "nudge": lambda: a.nudge(float(args.get("dx", 0)), float(args.get("dy", 0)), float(args.get("dz", 0))),
            "move": lambda: a.move_hand_to(float(args["x"]), float(args["y"]), float(args["z"])),
        }
        if name not in table:
            raise Refused(f"unknown skill {name}")
        if self.run and self.run.status in ("running", "waiting"):
            raise Refused("the pilot is running; cancel it first")
        if a.busy:
            raise Refused(f"busy with '{a.busy}'")

        def work():
            try:
                table[name]()
            except Refused:
                pass  # already in the event log

        threading.Thread(target=work, daemon=True).start()
        return "started"

    def start_pilot(self, task: str, mode: str, brain: str, max_usd: float, max_steps: int) -> str:
        with self._lock:
            if self.run and self.run.status in ("running", "waiting"):
                raise Refused("a pilot run is already going")
            if self.arm.latch.pressed:
                raise Refused("stopped: press Reset stop first")
            if not task.strip():
                raise Refused("type a task first")
            if mode == "auto" and self.arm.backend != "simulator":
                raise Refused("auto mode is for the simulator only")
            mode = "auto" if mode == "auto" else "ask"
            max_usd = max(0.01, min(float(max_usd), 5.0))
            if brain == "opus":
                b = pl.OpusBrain(client=self.opus_client)
            else:
                brain, b = "practice", pl.PracticeBrain()
            self.run = pl.PilotRun(task.strip()[:500], mode, brain, max_usd, max(1, min(int(max_steps), 40)))
            self.pilot = pl.Pilot(self.arm, b, self._ask, self.run)
            threading.Thread(target=self.pilot.go, daemon=True).start()
            return "started"

    def _ask(self, tool: str, args: dict) -> bool:
        self._answer.clear()
        self.run.pending = {"id": uuid.uuid4().hex[:8], "tool": tool, "args": args}
        ok = self._answer.wait(timeout=180) and self._answer_ok
        self.run.pending = None
        return ok

    def answer(self, pid: str, ok: bool) -> str:
        if not self.run or not self.run.pending or self.run.pending["id"] != pid:
            raise Refused("nothing waiting for an answer")
        self._answer_ok = bool(ok)
        self._answer.set()
        return "allowed" if ok else "denied"

    def cancel_pilot(self) -> str:
        if self.pilot:
            self.pilot.cancelled.set()
            self._answer_ok = False
            self._answer.set()
        return "cancelled"


def make_handler(app: App):
    class H(BaseHTTPRequestHandler):
        server_version = "Kimmy/0.1"

        def log_message(self, *a):  # quiet
            pass

        def _send(self, code, body: bytes, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode())

        def _authed(self, q) -> bool:
            if not app.pin:
                return True
            given = self.headers.get("X-Kimmy-Pin") or (q.get("pin") or [""])[0]
            return secrets.compare_digest(given, app.pin)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            p = u.path
            if p in ("/", "/index.html"):
                p = "/index.html"
            if not p.startswith("/api/"):
                f = (STATIC / p.lstrip("/")).resolve()
                if f.parent != STATIC.resolve() or not f.is_file():
                    return self._send(404, b"not found", "text/plain")
                return self._send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))
            if not self._authed(q):
                return self._json({"error": "PIN needed"}, HTTPStatus.UNAUTHORIZED)
            if p == "/api/state":
                return self._json(app.state())
            if p.startswith("/api/cam/") and p.endswith(".jpg"):
                jpg = app.arm.jpeg(p[len("/api/cam/"):-4])
                return self._send(200, jpg, "image/jpeg") if jpg else self._send(404, b"", "text/plain")
            return self._json({"error": "not found"}, 404)

        def do_POST(self):
            u = urlparse(self.path)
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                body = {}
            if u.path == "/api/stop":  # always allowed, no PIN
                app.stop()
                return self._json({"ok": True, "msg": "stopped"})
            if not self._authed(parse_qs(u.query)):
                return self._json({"error": "PIN needed"}, HTTPStatus.UNAUTHORIZED)
            try:
                if u.path == "/api/reset_stop":
                    app.arm.reset_stop()
                    msg = "reset"
                elif u.path == "/api/skill":
                    msg = app.skill(body.get("skill", ""), body.get("args") or {})
                elif u.path == "/api/scene/reset":
                    if not hasattr(app.arm, "reset_scene"):
                        raise Refused("only the simulator has a scene to reset")
                    app.arm.reset_scene(body.get("seed"))
                    msg = "scene reset"
                elif u.path == "/api/pilot/start":
                    msg = app.start_pilot(body.get("task", ""), body.get("mode", "ask"), body.get("brain", "practice"),
                                          body.get("max_usd", 0.5), body.get("max_steps", 20))
                elif u.path == "/api/pilot/answer":
                    msg = app.answer(body.get("id", ""), bool(body.get("ok")))
                elif u.path == "/api/pilot/cancel":
                    msg = app.cancel_pilot()
                else:
                    return self._json({"error": "not found"}, 404)
                return self._json({"ok": True, "msg": msg})
            except Refused as e:
                return self._json({"ok": False, "msg": str(e)}, 409)
            except (KeyError, ValueError, TypeError) as e:
                return self._json({"ok": False, "msg": f"bad request: {e}"}, 400)

    return H


def serve(app: App, host: str, port: int) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    httpd.daemon_threads = True
    return httpd


def wait_forever(httpd) -> None:
    try:
        httpd.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        time.sleep(0.1)
