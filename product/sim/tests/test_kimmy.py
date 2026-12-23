"""Kimmy: wake word, stop words, rule brain in 3 languages, LLM answer checks, translations, and the twin demo."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from so101_sim import kimmy as K  # noqa: E402

SEEN = ["red cup", "yellow bottle"]


@pytest.mark.parametrize(
    "text,for_me,rest",
    [
        ("Hey Kimmy, can you get me the glass?", True, "can you get me the glass"),
        ("Kimmy, traz-me o copo", True, "traz me o copo"),
        ("Hé Kimmy, pak het glas", True, "pak het glas"),
        ("hey kimi get my cup", True, "get my cup"),  # how speech-to-text often spells it
        ("can you get me the glass", False, "can you get me the glass"),  # not for Kimmy (TV, visitor...)
    ],
)
def test_wake_word(text, for_me, rest):
    got = K.Wake().feed(text, 0.0)
    assert got[:2] == (for_me, rest)


def test_follow_up_needs_no_name_for_a_few_seconds():
    w = K.Wake()
    w.feed("Hey Kimmy, get me a cup", 0.0)
    assert w.feed("the red one", 5.0)[0]
    assert not w.feed("the red one", 5.0 + K.FOLLOW_S + 0.1)[0]


@pytest.mark.parametrize(
    "text,stop",
    [
        ("Stop!", True), ("Kimmy, para!", True), ("Pare", True), ("wacht even", True), ("no wait, stop", True),
        ("traz o copo para mim", False),  # "para" = "for" in Portuguese
        ("I can't wait to have a drink", False),
        ("Estou aqui para ti, sempre.", False),
    ],
)  # fmt: skip
def test_stop_words(text, stop):
    assert K.has_stop_word(text) is stop


@pytest.mark.parametrize(
    "text,action,obj,lang",
    [
        ("can you get me the glass", "fetch", "cup", "en"),
        ("I'm thirsty, could you pass me something to drink?", "fetch", "cup", "en"),
        ("bring me the yellow bottle please", "fetch", "yellow bottle", "en"),
        ("traz-me o copo vermelho, por favor", "fetch", "red cup", "pt"),
        ("pak de gele fles alsjeblieft", "fetch", "yellow bottle", "nl"),
        ("thanks, put it back", "back", "", "en"),
        ("bedankt, ik ben klaar", "back", "", "nl"),
        ("obrigado, já acabei", "back", "", "pt"),
        ("ga maar door", "resume", "", "nl"),
        ("go back to your rest position", "home", "", "en"),
        ("how are you", "chat", "", "en"),
        ("hoe heet je", "chat", "", "nl"),
        ("get me the green apple", "unknown", "", "en"),  # can't see one: not a fetch
    ],
)
def test_rule_brain(text, action, obj, lang):
    d = K.RuleBrain().decide(text, SEEN)
    assert (d.action, d.object, d.lang) == (action, obj, lang)


class _FakeLLM(K.LLMBrain):
    def __init__(self, answer, **kw):
        super().__init__(**kw)
        self.answer, self.calls = answer, 0

    def ask(self, messages):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_llm_free_speech_goes_to_the_llm_and_clear_commands_do_not():
    b = _FakeLLM(json.dumps({"action": "chat", "object": "", "lang": "en", "say": "I'm here with you."}))
    assert b.decide("get me the glass", SEEN).source == "rules" and b.calls == 0
    d = b.decide("I feel a bit lonely today", SEEN)
    assert (d.action, d.say, d.source, b.calls) == ("chat", "I'm here with you.", "llm", 1)
    assert b.decide("don't bring me the cup", SEEN).source == "llm"  # negation: never the quick path


@pytest.mark.parametrize(
    "answer",
    [
        "not json at all",
        json.dumps({"action": "open_door", "object": "", "lang": "en", "say": "ok"}),  # not a fixed command
        json.dumps({"action": "chat", "object": "", "lang": "en", "say": "Stop worrying!"}),  # a stop word
        json.dumps({"action": "fetch", "object": "", "lang": "en", "say": ""}),  # fetch what?
        TimeoutError("slow"),
    ],
)
def test_bad_llm_answers_fall_back_to_rules(answer):
    d = _FakeLLM(answer, rules_first=False).decide("how are you", SEEN)
    assert d.source.startswith("llm-fallback") and d.action == "chat"


def test_llm_object_and_language_are_checked():
    b = _FakeLLM(json.dumps({"action": "fetch", "object": "the glass", "lang": "en", "say": "Sure!"}), rules_first=False)
    d = b.decide("traz-me o copo, por favor", SEEN)
    assert (d.action, d.object, d.lang) == ("fetch", "cup", "pt")  # language from the words, object in camera terms


def test_every_line_kimmy_can_say_has_no_stop_word():
    """Her own voice in the microphone must never stop the arm, in any language."""
    lines = []
    for lang in K.LANGS:
        lines += [v[lang] for v in K.OWN.values()]
        lines += [lines_[lang] for _, lines_ in K.CHAT.values() if lines_]
        for pat, nl, pt in K.LINES:
            lines += [nl, pt]
    import so101_sim.assist as A

    strict = set(A.STOP_WORDS) | set(K.STOP_WORDS)
    bad = [ln for ln in lines if any(w in strict for w in K.plain(ln).split())]
    assert not bad, bad


@pytest.mark.parametrize(
    "line,lang,want",
    [
        ("Okay, getting your red cup.", "pt", "Está bem, vou buscar o copo vermelho."),
        ("Okay, getting your yellow bottle.", "pt", "Está bem, vou buscar a garrafa amarela."),
        ("Okay, getting your red cup.", "nl", "Oké, ik pak je rode beker."),
        ("I see a red cup and a blue cup. Which one?", "nl", "Ik zie een rode beker en een blauwe beker. Welke?"),
        ("I see a red cup and a blue cup. Which one?", "pt", "Vejo um copo vermelho e um copo azul. Qual?"),
        ("Holding still.", "pt", "Fico quieto."),
        ("Something new.", "nl", "Something new."),  # unknown lines stay as they are
    ],
)
def test_translations(line, lang, want):
    assert K.translate(line, lang) == want


def test_kimmy_demo_in_twin():
    """Hey Kimmy, get me the glass -> red cup to the mouth marker -> chat while carrying -> back -> again in Portuguese."""
    pytest.importorskip("mujoco")
    from so101_sim import assist_scene as S

    try:
        S.ensure_model()
    except OSError as e:
        pytest.skip(f"SO-101 model not downloaded: {e}")
    r = K.run_demo(None, quiet=True)
    heard = r["kimmy"]["heard"]
    assert heard[0]["action"] == "fetch" and heard[0]["object"] == "cup"
    assert heard[1]["action"] == "chat"
    assert heard[3]["lang"] == "pt" and heard[3]["object"] == "cup"
    said = [s["text"] for s in r["kimmy"]["said"]]
    assert said[0].startswith("Hi, I'm Kimmy, a robot")  # AI Act Art. 50: says it's a machine
    assert "Okay, getting your red cup." in said and "Está bem, vou buscar o copo vermelho." in said
    assert r["red_cup_back_mm"] < 15 and r["red_cup_upright"]
    assert r["nearest_to_mouth_cm"] >= 5.0 and not r["protective_stops"] and r["most_cup_tilt_deg"] < 10


def test_thanks_without_holding_anything_is_just_polite():
    """Company talk: "thank you, you're kind" must not trigger "I'm not holding anything"."""
    from so101_sim.voice import Speaker

    said = []

    class _Arm:
        t = 0.0

    class _A:  # just enough of assist.Assistant
        arm, held, task, state, pending, finder, heard = _Arm(), None, None, "idle", [], None, ""

        def __init__(self):
            self.speaker = Speaker()

        def reply(self, text, spoken=None):
            said.append(spoken or text)

    k = K.Kimmy(_A(), K.RuleBrain(), lang="nl")
    k.hear("Dank je Kimmy, je bent lief.")
    assert said == ["Graag gedaan!"]
