"""Kimmy control app: safety, skills in the simulator, the pilot loop (fake Opus, no key, no cost) and the API.

Run from product/control:  python -m pytest tests -q
"""

from __future__ import annotations

import json
import sys
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kimmy_control import pilot as pl  # noqa: E402
from kimmy_control import safety  # noqa: E402
from kimmy_control.safety import Refused  # noqa: E402
from kimmy_control.server import App, serve  # noqa: E402
from kimmy_control.sim import SimArm  # noqa: E402


@pytest.fixture()
def arm():
    return SimArm(realtime=0)


# ---------------------------------------------------------------------- safety rules


def test_keepout_and_workspace():
    mouth = (250, -400, 420)
    with pytest.raises(Refused):
        safety.check_point((250, -380, 420), mouth)  # 20 mm from the mouth
    with pytest.raises(Refused):
        safety.check_point((400, 0, 10), mouth)  # too low
    safety.check_point((400, 0, 100), mouth)
    assert safety.speed_at((250, -300, 420), mouth, False) == safety.LIMITS.v_slow
    assert safety.speed_at((450, 100, 100), mouth, True) == safety.LIMITS.v_held


def test_nudge_limit_and_mouth_keepout(arm):
    with pytest.raises(Refused):
        arm.nudge(60, 0, 0)
    m = arm.mouth_mm
    with pytest.raises(Refused):
        arm.move_hand_to(m[0], m[1] + 30, m[2])  # inside the 50 mm keep-out
    assert arm.state().hand_mm == [300.0, 0.0, 420.0]  # nothing moved


def test_whole_line_checked_before_moving(arm):
    """A line that would pass through the face keep-out is refused before the arm moves at all."""
    m = arm.mouth_mm
    arm.move_hand_to(m[0] - 60, m[1], m[2])
    with pytest.raises(Refused, match="mouth"):
        arm.plan_line((m[0] + 60, m[1], m[2]))  # straight through the face: refused as a whole
    before = arm.state().hand_mm
    try:  # the joint-move fallback may find a way around the keep-out; if so it must stay 50 mm away
        traj = arm.plan_move((m[0] + 60, m[1], m[2]))
        assert min(safety.dist(arm.hand_mm(q), m) for q in traj) >= 49.5
    except Refused:
        assert arm.state().hand_mm == before


# ---------------------------------------------------------------------- skills


def test_fetch_drink_put_back(arm):
    assert arm.pick("red cup") == "holding the red cup"
    start = arm.home_spots["red cup"]
    arm.bring_to_mouth()
    gap = safety.dist(arm.hand_mm(), arm.mouth_mm)
    assert 55 <= gap <= 65
    arm.put_back()
    o = arm._objs["red cup"]
    assert safety.dist(o.pos_mm[:2], start[:2]) < 12.0 and o.pos_mm[2] == 0
    assert arm.holding is None
    assert arm.home() == "at rest"


def test_slow_near_face(arm):
    arm.pick("blue mug")
    m = arm.mouth_mm
    here = arm.hand_mm()
    vx, vy = here[0] - m[0], here[1] - m[1]
    n = (vx * vx + vy * vy) ** 0.5
    traj = arm.plan_move((m[0] + vx / n * 60, m[1] + vy / n * 60, m[2]))
    pts = [arm.hand_mm(q) for q in traj]
    from kimmy_control.arm import DT

    for a, b in zip(pts, pts[1:]):
        v = safety.dist(a, b) / DT
        if safety.dist(b, m) < safety.LIMITS.slow_zone_mm - 5:
            assert v <= safety.LIMITS.v_slow * 1.05
        assert v <= safety.LIMITS.v_held * 1.05  # holding a cup: 120 mm/s


def test_stop_latch_holds_and_needs_reset():
    arm = SimArm(realtime=4.0)  # moving, but quick
    t = threading.Thread(target=lambda: pytest.raises(Refused, arm.pick, "red cup"))
    t.start()
    time.sleep(0.4)
    arm.stop("test")
    t.join(5)
    p = arm.hand_mm()
    time.sleep(0.3)
    assert safety.dist(p, arm.hand_mm()) < 0.01  # holds
    with pytest.raises(Refused):
        arm.home()
    arm.reset_stop()
    assert arm.home() == "at rest"


def test_unknown_and_too_wide(arm):
    with pytest.raises(Refused, match="no 'teapot'"):
        arm.pick("teapot")


def test_cameras_render(arm):
    if not arm.cameras():
        pytest.skip("no OpenGL here")
    jpg = arm.jpeg("wrist")
    assert jpg[:2] == b"\xff\xd8" and len(jpg) > 3000


# ---------------------------------------------------------------------- pilot (fake Opus)


class FakeClient:
    """Stands in for anthropic.Anthropic(): replays scripted tool calls and records what it was sent."""

    def __init__(self, script):
        self.script = list(script)
        self.sent = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.sent.append({**kw, "messages": list(kw["messages"])})
        step = self.script.pop(0)
        usage = {"input_tokens": 3000, "output_tokens": 200, "cache_read_input_tokens": 0,
                 "cache_creation_input_tokens": 0}
        if step == "END":
            return SimpleNamespace(content=[{"type": "text", "text": "All done."}], stop_reason="end_turn", usage=usage)
        blocks = [{"type": "tool_use", "id": f"t{len(self.sent)}_{i}", "name": n, "input": a} for i, (n, a) in enumerate(step)]
        return SimpleNamespace(content=blocks, stop_reason="tool_use", usage=usage)


def run_pilot(arm, script, mode="auto", approve=lambda t, a: True, max_usd=1.0):
    client = FakeClient(script)
    run = pl.PilotRun("get me the red cup", mode, "opus", max_usd, 20)
    p = pl.Pilot(arm, pl.OpusBrain(client=client), approve, run)
    p.go()
    return run, client


def test_pilot_fetch_and_request_shape(arm):
    run, client = run_pilot(arm, [
        [("look", {}), ("find_objects", {})],
        [("pick", {"object": "red cup"})],
        [("bring_to_mouth", {})],
        [("put_back", {})],
        [("done", {"summary": "fetched and put back", "success": True})],
    ])
    assert run.status == "done", run.summary
    assert arm.holding is None and "red cup" in arm.home_spots
    kw = client.sent[0]
    assert kw["model"] == "claude-opus-5-6" and kw["thinking"] == {"type": "adaptive"}
    assert all(t.get("strict") for t in kw["tools"])
    # pictures went back with the look result
    look_result = client.sent[1]["messages"][-1]["content"][0]["content"]
    assert any(c["type"] == "image" for c in look_result)
    assert run.cost_usd == pytest.approx(5 * (3000 * 4 + 200 * 20) / 1e6)


def test_pilot_refusal_goes_back_to_opus(arm):
    run, client = run_pilot(arm, [
        [("nudge", {"dx": 200, "dy": 0, "dz": 0})],
        [("done", {"summary": "couldn't", "success": False})],
    ])
    res = client.sent[1]["messages"][-1]["content"][0]
    assert res["is_error"] and "Refused" in res["content"]
    assert run.status == "failed"


def test_pilot_ask_mode_deny(arm):
    asked = []
    run, client = run_pilot(arm, [
        [("pick", {"object": "red cup"})],
        [("done", {"summary": "denied", "success": False})],
    ], mode="ask", approve=lambda t, a: asked.append(t) or False)
    assert asked == ["pick"] and arm.holding is None
    assert "denied" in client.sent[1]["messages"][-1]["content"][0]["content"]


def test_pilot_spending_cap(arm):
    run, _ = run_pilot(arm, [[("look", {})]] * 10, max_usd=0.03)
    assert run.status == "failed" and "spending cap" in run.summary


def test_pilot_stops_on_stop(arm):
    def approve(t, a):
        arm.stop("test")
        return True

    run, _ = run_pilot(arm, [[("pick", {"object": "red cup"})], [("look", {})]], mode="ask", approve=approve)
    assert run.status == "stopped" and arm.holding is None


def test_practice_brain(arm):
    run = pl.PilotRun("bring me the blue mug", "auto", "practice", 0.5, 20)
    pl.Pilot(arm, pl.PracticeBrain(), lambda t, a: True, run).go()
    assert run.status == "done" and "blue mug" in run.summary and "blue mug" in arm.home_spots


# ---------------------------------------------------------------------- web API


def _req(base, path, body=None, pin=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(base + path, data=data, method="POST" if data else "GET")
    if pin:
        r.add_header("X-Kimmy-Pin", pin)
    if data:
        r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=5) as f:
            return f.status, f.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_api_pin_stop_and_skill(arm):
    app = App(arm, pin="123456")
    httpd = serve(app, "127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        assert _req(base, "/")[0] == 200  # the page itself loads without the PIN
        assert _req(base, "/api/state")[0] == 401
        code, body = _req(base, "/api/state", pin="123456")
        s = json.loads(body)
        assert code == 200 and s["backend"] == "simulator" and len(s["objects"]) == 4
        assert _req(base, "/api/skill", {"skill": "pick", "args": {"object": "red cup"}}, pin="123456")[0] == 200
        for _ in range(100):
            if arm.holding == "red cup" and not arm.busy:
                break
            time.sleep(0.05)
        assert arm.holding == "red cup"
        assert _req(base, "/api/stop", {})[0] == 200  # STOP needs no PIN
        assert arm.latch.pressed
        assert _req(base, "/api/reset_stop", {})[0] == 401
        assert _req(base, "/api/reset_stop", {}, pin="123456")[0] == 200
        code, body = _req(base, "/api/pilot/start", {"task": "x", "brain": "practice", "mode": "auto"}, pin="123456")
        assert code == 200
        assert _req(base, "/api/cam/wrist.jpg?pin=123456")[0] in (200, 404)
        assert _req(base, "/../server.py")[0] == 404
    finally:
        app.cancel_pilot()
        httpd.shutdown()
