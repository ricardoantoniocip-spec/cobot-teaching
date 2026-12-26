"""Decision brains (rules, hybrid) and scoring for the AI-against-rules test. No simulator or model needed."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "teach"))

import pytest

pytest.importorskip("mujoco")
from robotonic_sim import decide as D

SEEN = [
    {"id": 1, "labels": {"cup": 0.8, "bowl": 0.7}, "colour": "red", "width_mm": 150, "dist_cm": 40, "truth": 1},
    {"id": 2, "labels": {"cup": 0.79, "mug": 0.7}, "colour": "red", "width_mm": 95, "dist_cm": 35, "truth": 0},
    {"id": 3, "labels": {"banana": 0.9}, "colour": "yellow", "width_mm": 120, "dist_cm": 30, "truth": 2},
]


def scene(text, ok, ask_ok=False):
    return {"seen": SEEN, "request": {"text": text, "ok": ok, "ask_ok": ask_ok, "category": "x"}}


def test_rules_use_size_check_and_object_words():
    r = D.Rules()
    assert r.decide({"text": "get me the bowl"}, SEEN)["id"] == 1  # called "cup" first, but 150 mm fits a bowl only
    assert r.decide({"text": "geef me de banaan"}, SEEN)["id"] == 3
    assert r.decide({"text": "traz-me o prato"}, SEEN)["action"] == "not_here"
    assert r.decide({"text": "I'd love a coffee"}, SEEN)["why"] == "no object word"


class Fake:
    name = "fake"

    def decide(self, req, seen, board=None):
        return {"action": "pick", "id": 2}


def test_hybrid_calls_ai_only_when_rules_do_not_understand():
    h = D.Hybrid(Fake())
    assert h.decide({"text": "get me the banana"}, SEEN)["by"] == "rules"
    d = h.decide({"text": "I'd love a coffee"}, SEEN)
    assert d["by"] == "ai" and d["id"] == 2


def test_score_and_parse():
    assert D.score(scene("mug", [0]), {"action": "pick", "id": 2}) == "right"
    assert D.score(scene("mug", [0]), {"action": "pick", "id": 1}) == "wrong object"
    assert D.score(scene("mug", [0]), {"action": "ask"}) == "needless question"
    assert D.score(scene("fruit", [0, 2], True), {"action": "ask"}) == "right (asked)"
    assert D.score(scene("glasses", []), {"action": "not_here"}) == "right (not here)"
    assert D.parse('{"action": "pick", "id": 9}', SEEN)["action"] == "ask"  # a number that isn't there
    assert D.parse('sure! {"action": "pick", "id": 3}', SEEN) == {"action": "pick", "id": 3}
