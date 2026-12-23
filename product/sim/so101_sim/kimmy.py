"""Kimmy: the assistive arm's spoken assistant. "Hey Kimmy, can you get me the glass?" -> the arm fetches it and
Kimmy answers, in English, Dutch or Portuguese. Everything can run offline on the arm's own computer
(Jetson Orin Nano Super 8 GB, planned) or on the laptop now.

    microphone -> stop words (Vosk, always on, never through the LLM) ------------------> arm holds at once
              -> sentence (Whisper, any language) -> wake word "Kimmy"? -> brain -> one fixed command -> arm
                                                                               -> short reply -> voice

The brain is either:
  rules   instant, offline, no model (built-in word lists for en/nl/pt), or
  llm     a small local LLM (Qwen3 / Gemma 3 via llama.cpp or Ollama) behind an OpenAI-style HTTP API. It
          understands free speech ("I'm thirsty, could you pass me something to drink?") and can chat, but it
          can only PICK one of the fixed commands below; it never moves the arm itself. If it is slow, wrong or
          down, Kimmy falls back to the rules.

Safety rules (on top of the ones in voice.py):
  1. Stop words never need "Kimmy" and never go through the LLM.
  2. Lines said near a moving arm are fixed text (translated from a table), not LLM text, so they are predictable.
  3. Anything Kimmy says is checked: no stop word in any language, at most 30 words, else a fixed line is used.
  4. The LLM runs in a background thread; the 50 Hz control loop never waits for it.
"""

from __future__ import annotations

import json
import queue
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from . import assist as A

NAME = "Kimmy"
# Speech-to-text often writes the name differently. "Jimmy" and "Timmy" are left out on purpose (real names, more
# false wakes); add them if tests with real people show Kimmy is often missed.
WAKE_NAMES = ("kimmy", "kimmie", "kimi", "kimmi", "kimmey", "kimy", "kemmy", "kimmy's")
WAKE_PREFIX = ("hey", "hi", "he", "ok", "okay", "hallo", "hoi", "ola", "oi", "ei")
FOLLOW_S = 8.0  # after "Hey Kimmy", the next sentences within this time don't need the name again
LANGS = ("en", "nl", "pt")
# Stop words. STRONG ones stop the arm wherever they are in a sentence and are the only ones the fast Vosk listener
# knows. WEAK ones are also everyday words ("traz o copo PARA mim", "I can't WAIT"), so they only count when the
# sentence is short (up to 3 words, e.g. "Para, Kimmy!") or starts with them.
STRONG_STOP = ("stop", "stopp", "halt", "freeze", "pare", "wacht")
WEAK_STOP = ("para", "wait")
STOP_WORDS = STRONG_STOP + WEAK_STOP
MAX_SAY_WORDS = 30


def plain(text: str) -> str:
    """Lower case, no accents, letters only: "Chávena!" -> "chavena"."""
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return re.sub(r"[^a-z' ]", " ", t).strip()


def has_stop_word(text: str) -> bool:
    """Is this a stop? Used for what the person says AND to check every line Kimmy says (so her own voice can't stop the arm)."""
    words = [w for w in plain(text).split() if w not in WAKE_NAMES and w not in WAKE_PREFIX]
    if any(w in STRONG_STOP for w in words):
        return True
    return bool(words) and (words[0] in WEAK_STOP or (len(words) <= 3 and any(w in WEAK_STOP for w in words)))


# ------------------------------------------------------------------ 1. wake word


class Wake:
    """Is this sentence for Kimmy? "Hey Kimmy ..." or anything said within FOLLOW_S after Kimmy last spoke or heard."""

    def __init__(self, follow_s: float = FOLLOW_S):
        self.follow_s = follow_s
        self.until = -1.0

    def feed(self, text: str, now: float) -> tuple[bool, str, bool]:
        """-> (for Kimmy?, the sentence without the name, name was said)."""
        words = plain(text).split()
        hit = next((i for i, w in enumerate(words) if w in WAKE_NAMES), None)
        if hit is not None:
            rest = words[:hit] + words[hit + 1:]
            if hit > 0 and words[hit - 1] in WAKE_PREFIX:
                rest = words[: hit - 1] + words[hit + 1:]
            self.until = now + self.follow_s
            return True, " ".join(rest), True
        if now <= self.until:
            self.until = now + self.follow_s
            return True, " ".join(words), False
        return False, " ".join(words), False

    def keep_awake(self, now: float) -> None:
        """Kimmy just spoke: the person may answer without the name."""
        self.until = max(self.until, now + self.follow_s)


# ------------------------------------------------------------------ 2. brain: words -> one fixed command + reply


@dataclass
class Decision:
    action: str  # fetch / back / home / resume / chat / unknown
    object: str = ""  # English, as the camera names things: "red cup", "cup", "bottle"
    lang: str = "en"
    say: str = ""  # only for chat; motion lines come from the fixed table
    source: str = "rules"  # rules / llm / llm-fallback
    ms: float = 0.0  # time taken


ACTIONS = ("fetch", "back", "home", "resume", "chat", "unknown")

# word -> (language, meaning). Plain spelling (no accents).
COLOUR_WORDS = {
    "red": "red", "blue": "blue", "green": "green", "yellow": "yellow", "white": "white", "black": "black",
    "rood": "red", "rode": "red", "blauw": "blue", "blauwe": "blue", "groen": "green", "groene": "green",
    "geel": "yellow", "gele": "yellow", "wit": "white", "witte": "white", "zwart": "black", "zwarte": "black",
    "vermelho": "red", "vermelha": "red", "azul": "blue", "verde": "green", "amarelo": "yellow", "amarela": "yellow",
    "branco": "white", "branca": "white", "preto": "black", "preta": "black",
}  # fmt: skip
KIND_WORDS = {
    "cup": "cup", "mug": "cup", "glass": "cup", "drink": "cup", "water": "cup", "bottle": "bottle",
    "beker": "cup", "kop": "cup", "kopje": "cup", "glas": "cup", "glaasje": "cup", "mok": "cup", "drinken": "cup",
    "fles": "bottle", "flesje": "bottle",
    "copo": "cup", "caneca": "cup", "chavena": "cup", "agua": "cup", "bebida": "cup", "garrafa": "bottle",
}  # fmt: skip
FETCH = r"\b(get|bring|fetch|give|pass|hand|want|need|grab|thirsty|pak|haal|geef|breng|wil|mag|dorst|traz|trazer|traga|da|de|buscar|busca|quero|passa|passe|sede|apanha)\b"
RESUME = ("continue", "go on", "carry on", "resume", "ga door", "ga maar door", "verder", "continua", "continue", "podes continuar", "pode continuar")
BACK = ("put it back", "take it away", "i'm done", "im done", "finished", "thanks", "thank you", "zet terug", "zet het terug",
        "dank je", "dankjewel", "bedankt", "ik ben klaar", "obrigado", "obrigada", "poe no lugar", "pousa", "ja acabei")  # fmt: skip
HOME = ("go home", "rest", "park", "ga rusten", "naar huis", "descansa", "vai descansar")
LANG_HINTS = {
    "nl": {"pak", "haal", "geef", "breng", "de", "het", "een", "mijn", "me", "mij", "alsjeblieft", "kun", "je", "wil", "graag", "beker",
           "glas", "fles", "dank", "bedankt", "ga", "door", "hoe", "gaat", "wie", "ben", "jij", "rode", "blauwe", "gele", "ik", "wat"},
    "pt": {"traz", "traga", "me", "o", "a", "um", "uma", "meu", "minha", "por", "favor", "copo", "garrafa", "obrigado", "obrigada",
           "podes", "pode", "quero", "como", "estas", "esta", "quem", "es", "vermelho", "azul", "amarela", "continua", "eu", "que"},
    "en": {"get", "bring", "me", "the", "a", "my", "please", "can", "you", "could", "cup", "glass", "bottle", "thanks", "thank",
           "how", "are", "who", "what", "is", "red", "blue", "yellow", "i", "want", "your", "name"},
}  # fmt: skip
CHAT = {  # small talk the rule brain can answer; the LLM does far more
    "name": (r"\b(your name|who are you|wie ben je|hoe heet je|quem es|como te chamas|como se chama)\b",
             {"en": "I'm Kimmy, a robot helper.", "nl": "Ik ben Kimmy, een robothulp.", "pt": "Sou o Kimmy, um robô assistente."}),
    "how": (r"\b(how are you|hoe gaat het|alles goed|como estas|como esta|tudo bem)\b",
            {"en": "I'm fine, thank you. How are you?", "nl": "Goed, dank je. Hoe gaat het met jou?", "pt": "Estou bem, muito bem. E você?"}),
    "time": (r"\b(what time|hoe laat|que horas)\b", {}),
    "hello": (r"^(hello|hi|hey|hallo|hoi|ola|oi|bom dia|goedemorgen|good morning)$",
              {"en": "Hello! What can I do for you?", "nl": "Hallo! Wat kan ik voor je doen?", "pt": "Olá! Em que posso ajudar?"}),
}  # fmt: skip


def guess_lang(text: str, default: str = "en") -> str:
    words = set(plain(text).split())
    score = {k: len(words & v) for k, v in LANG_HINTS.items()}
    best = max(score, key=score.get)
    tied = [k for k, v in score.items() if v == score[best]]
    return default if score[best] == 0 or default in tied else best


def object_of(text: str) -> str:
    words = plain(text).split()
    colour = next((COLOUR_WORDS[w] for w in words if w in COLOUR_WORDS), "")
    kind = next((KIND_WORDS[w] for w in words if w in KIND_WORDS), "")
    return f"{colour} {kind}".strip()


class RuleBrain:
    """Word lists for en / nl / pt. Instant and offline; the fallback when the LLM is slow or down."""

    def decide(self, text: str, seen: list[str], lang: str = "en", pending: bool = False) -> Decision:
        t0 = time.perf_counter()
        t = plain(text)
        lang = guess_lang(t, lang)
        what = object_of(t)
        d = Decision("unknown", lang=lang)
        if any(p in t for p in RESUME):
            d.action = "resume"
        elif any(p in t for p in BACK):
            d.action = "back"
        elif any(p in t.split() or (" " in p and p in t) for p in HOME):
            d.action = "home"
        elif (what in ("cup", "bottle") or " " in what) and re.search(FETCH, t) or (what and pending):  # a thing, or a colour answering "which one?"
            d.action, d.object = "fetch", what
        else:
            for key, (pat, lines) in CHAT.items():
                if re.search(pat, t):
                    d.action = "chat"
                    d.say = time_line(lang) if key == "time" else lines[lang]
                    break
        d.ms = (time.perf_counter() - t0) * 1000
        return d


def time_line(lang: str) -> str:
    h, m = time.localtime()[3:5]
    return {"en": f"It is {h}:{m:02d}.", "nl": f"Het is {h}:{m:02d}.", "pt": f"São {h}:{m:02d}."}[lang]


SYSTEM_PROMPT = """You are Kimmy (male: use masculine forms for yourself in Dutch and Portuguese), a friendly robot arm on a table that helps a person who has trouble using their arms.
You are a machine and you say so if asked. You also keep the person company: listen, respond to what they
actually said (feelings, family, their day), be warm, and often end with one gentle question. At most 2 short
sentences, spoken style. The person is the user; never call them Kimmy.
You can only do these actions:
- fetch: bring an object to the person's mouth. "object" must be one of the things you can see.
- back: put the held object back on the table (also when they say thanks or they are done).
- home: go to the rest position.
- resume: carry on after a pause.
- chat: no movement, just talk (greetings, how are you, questions, company).
- unknown: you don't understand or can't do it; say so kindly and say what you can do.
A glass, mug, drink or water means a cup. If they ask for something you can't see, use unknown and say which things you see.
Never give medical advice. Never promise to do things you can't do (cooking, walking, opening doors).
Answer in the language the person used: en (English), nl (Dutch) or pt (European Portuguese).
Never use these words in "say": stop, halt, pare, wacht. Never start "say" with "wait" or "para".
Reply with JSON only: {"action": ..., "object": ..., "lang": ..., "say": ...}"""

SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": list(ACTIONS)},
        "object": {"type": "string"},
        "lang": {"type": "string", "enum": list(LANGS)},
        "say": {"type": "string"},
    },
    "required": ["action", "object", "lang", "say"],
}


@dataclass
class LLMBrain:
    """A local LLM behind an OpenAI-style /v1/chat/completions API: llama.cpp's llama-server, Ollama or vLLM.

    It only picks a fixed action; its object must be something the camera sees; its words are checked.
    """

    url: str = "http://127.0.0.1:8080/v1/chat/completions"
    model: str = "qwen3-1.7b"
    timeout_s: float = 8.0
    history: list[dict] = field(default_factory=list)  # last few turns, for conversation
    rules: RuleBrain = field(default_factory=RuleBrain)
    keep_turns: int = 6
    api_key: str | None = None
    rules_first: bool = True  # False: every sentence goes to the LLM (for testing the model)
    format: str = "json_schema"  # falls back to "json_object" by itself if the server doesn't know json_schema

    def ask(self, messages: list[dict]) -> str:
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 120,
            # The JSON grammar also keeps Qwen3 from "thinking" first (the answer must start with "{").
            "response_format": {"type": "json_schema", "json_schema": {"name": "kimmy", "schema": SCHEMA}}
            if self.format == "json_schema" else {"type": "json_object", "schema": SCHEMA},
        }
        head = {"Content-Type": "application/json"}
        if self.api_key:  # a cloud provider with an OpenAI-style API (Mistral, Gemini, Bedrock gateway); local needs none
            head["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.url, json.dumps(body).encode(), head)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                return json.loads(r.read())["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            if self.format == "json_schema" and e.code in (400, 422, 500):  # llama-cpp-python's server: json_object + schema
                self.format = "json_object"
                return self.ask(messages)
            raise

    def decide(self, text: str, seen: list[str], lang: str = "en", pending: bool = False) -> Decision:
        """Clear commands go the fast way (rules, ~1 ms); free speech, chat and anything with "don't" go to the LLM."""
        t0 = time.perf_counter()
        quick = self.rules.decide(text, seen, lang, pending)
        if self.rules_first and quick.action in ("fetch", "back", "home", "resume") and not re.search(NEGATION, plain(text)):
            self._remember(text, json.dumps({"action": quick.action, "object": quick.object, "lang": quick.lang, "say": ""}))
            return quick
        ctx = f"Things you can see now: {', '.join(seen) or 'nothing'}."
        if pending:
            ctx += " You just asked which one they want."
        msgs = [{"role": "system", "content": SYSTEM_PROMPT + "\n" + ctx}, *self.history, {"role": "user", "content": text}]
        try:
            raw = self.ask(msgs)
            d = check(json.loads(raw[raw.find("{"): raw.rfind("}") + 1]), seen, text)
            d.lang = guess_lang(text, d.lang)  # small models often answer "en" for Dutch or Portuguese input
            d.source = "llm"
        except Exception as e:  # down, slow, not JSON, unknown action...
            d = self.rules.decide(text, seen, lang, pending)
            d.source = f"llm-fallback ({type(e).__name__})"
            raw = json.dumps({"action": d.action, "object": d.object, "lang": d.lang, "say": d.say})
        self._remember(text, raw)
        d.ms = (time.perf_counter() - t0) * 1000
        return d


    def _remember(self, text: str, answer: str) -> None:
        self.history = (self.history + [{"role": "user", "content": text}, {"role": "assistant", "content": answer}])[-2 * self.keep_turns:]


NEGATION = r"\b(don't|dont|do not|not|never|no|niet|geen|nooit|nao|nunca)\b"


class BadAnswer(ValueError):
    pass


def check(j: dict, seen: list[str], text: str) -> Decision:
    """Turn the LLM's JSON into a Decision, or raise BadAnswer (-> rules)."""
    action = str(j.get("action", "")).lower()
    if action not in ACTIONS:
        raise BadAnswer(f"action {action!r}")
    lang = j.get("lang") if j.get("lang") in LANGS else guess_lang(text)
    obj = ""
    if action == "fetch":
        obj = object_of(str(j.get("object", ""))) or object_of(text)
        if not obj:
            raise BadAnswer("fetch without an object")
    say = str(j.get("say", "")).strip()
    if has_stop_word(say) or len(say.split()) > MAX_SAY_WORDS:
        say = ""  # never say a stop word; never ramble
    if action in ("chat", "unknown") and not say:
        raise BadAnswer("nothing safe to say")
    return Decision(action, obj, lang, say)


# ------------------------------------------------------------------ 3. what Kimmy says, in three languages

NOUN = {  # English camera name -> (Dutch, Portuguese, Portuguese gender)
    "cup": ("beker", "copo", "m"),
    "bottle": ("fles", "garrafa", "f"),
}
COLOUR = {  # English -> (Dutch with -e, Portuguese m, Portuguese f)
    "red": ("rode", "vermelho", "vermelha"), "blue": ("blauwe", "azul", "azul"), "green": ("groene", "verde", "verde"),
    "yellow": ("gele", "amarelo", "amarela"), "white": ("witte", "branco", "branca"), "black": ("zwarte", "preto", "preta"),
}  # fmt: skip


def name_in(thing: str, lang: str) -> tuple[str, str]:
    """"red cup" -> (name, Portuguese gender) in that language, e.g. ("copo vermelho", "m")."""
    parts = thing.split()
    kind = parts[-1] if parts else ""
    colour = parts[0] if len(parts) > 1 else ""
    if lang == "en" or kind not in NOUN:
        return thing, "m"
    nl, pt, g = NOUN[kind]
    if lang == "nl":
        return (f"{COLOUR[colour][0]} {nl}" if colour in COLOUR else nl), g
    return (f"{pt} {COLOUR[colour][1 if g == 'm' else 2]}" if colour in COLOUR else pt), g


def _art(g: str, definite: bool) -> str:
    return ("o" if g == "m" else "a") if definite else ("um" if g == "m" else "uma")


# The assistant's fixed English lines (assist.py) -> Dutch and Portuguese. {x} is an object name.
LINES = [
    (r"Holding still\.", "Ik sta stil.", "Fico quieto."),
    (r"Not yet, something is still too close\.", "Nog niet, er is nog iets te dichtbij.", "Ainda não, há algo muito perto."),
    (r"Carrying on\.", "Ik ga verder.", "Vou continuar."),
    (r"Putting it back\.", "Ik zet het terug.", "Vou pôr no lugar."),
    (r"Sorry, I did not get that\..*", "Sorry, dat begreep ik niet. Zeg bijvoorbeeld: Kimmy, pak de rode beker.",
     "Desculpe, não percebi. Diga por exemplo: Kimmy, traz o copo vermelho."),
    (r"I am holding the (?P<x>.+)\. Say: put it back\.", "Ik houd de {x} vast. Zeg: zet het terug.", "Estou a segurar {o} {x}. Diga: põe no lugar."),
    (r"I cannot see a (?P<x>.+)\.", "Ik zie geen {x}.", "Não vejo nenhum {x}."),
    (r"I cannot reach the (?P<x>.+?) with a level hand\..*", "Ik kan de {x} niet recht oppakken. Schuif hem een stukje verder van me af.",
     "Não consigo pegar {o} {x} direito. Afaste-o um pouco de mim, por favor."),
    (r"Okay, getting your (?P<x>.+)\.", "Oké, ik pak je {x}.", "Está bem, vou buscar {o} {x}."),
    (r"Got it\.", "Hebbes.", "Já está."),
    (r"Here is your drink\..*", "Hier is je drinken. Zeg dank je als je klaar bent.", "Aqui está a sua bebida. Diga obrigado quando acabar."),
    (r"Ready\.", "Gereed.", "Pronto."),
    (r"Coming to you slowly now\.", "Ik kom nu langzaam naar je toe.", "Vou devagar até si."),
    (r"I have paused for safety\..*", "Ik heb gepauzeerd voor de veiligheid. Vraag je verzorger om me te controleren.",
     "Fiz uma pausa por segurança. Peça ao seu cuidador que me verifique."),
    (r"I have paused\. Say continue.*", "Ik heb gepauzeerd. Zeg verder als het vrij is.", "Fiz uma pausa. Diga continua quando estiver livre."),
]
WHICH = {"nl": ("Ik zie {list}. Welke?", "een", " en "), "pt": ("Vejo {list}. Qual?", None, " e ")}
OWN = {  # Kimmy's own lines
    "hello": {"en": "Hi, I'm Kimmy, a robot helper. Say: hey Kimmy, when you need me.",
              "nl": "Hallo, ik ben Kimmy, een robothulp. Zeg: hé Kimmy, als je me nodig hebt.",
              "pt": "Olá, sou o Kimmy, um robô assistente. Diga: olá Kimmy, quando precisar de mim."},
    "yes": {"en": "Yes?", "nl": "Ja?", "pt": "Sim?"},
    "busy": {"en": "One moment, I'm still busy.", "nl": "Even geduld, ik ben nog bezig.", "pt": "Um momento, ainda estou ocupado."},
    "welcome": {"en": "You're welcome!", "nl": "Graag gedaan!", "pt": "De nada!"},
    "nothing_held": {"en": "I'm not holding anything.", "nl": "Ik houd niets vast.", "pt": "Não estou a segurar nada."},
}  # fmt: skip


def translate(line: str, lang: str) -> str:
    """A fixed English line from assist.py -> the same line in lang. Unknown lines stay in English."""
    if lang == "en":
        return line
    m = re.fullmatch(r"I see (?P<all>.+)\. Which one\?", line)
    if m:
        tmpl, a_nl, sep = WHICH[lang]
        names = re.findall(r"an? ([a-z]+ [a-z]+)", m["all"])
        items = []
        for n in names:
            nm, g = name_in(n, lang)
            items.append(f"{a_nl} {nm}" if lang == "nl" else f"{_art(g, False)} {nm}")
        return tmpl.format(list=sep.join(items))
    for pat, nl, pt in LINES:
        m = re.fullmatch(pat, line)
        if m:
            x = m.groupdict().get("x") or ""
            nm, g = name_in(x, lang)
            return (nl if lang == "nl" else pt).format(x=nm, o=_art(g, True))
    return line


class LangSpeaker:
    """Wraps a voice.Speaker: translates the fixed lines to the current language and checks every line."""

    def __init__(self, inner, kimmy: "Kimmy"):
        self.inner, self.k = inner, kimmy

    def say(self, text: str) -> None:
        line = translate(text, self.k.lang)
        if has_stop_word(line):  # can't happen with the tables above (a test checks), but never say one
            line = OWN["busy"][self.k.lang]
        if self.k.lang != "en":
            self.k.a.answer = line  # the screen shows what she said, in her language
        self.k.said.append((self.k.now(), self.k.lang, line))
        self.k.wake.keep_awake(self.k.now())
        self.inner.say(line)

    def interrupt(self) -> None:
        self.inner.interrupt()

    def speaking(self) -> bool:
        return self.inner.speaking()

    @property
    def busy_until(self) -> float:
        return self.inner.busy_until


# ------------------------------------------------------------------ 4. Kimmy: wake word + brain + assistant


class Kimmy:
    """Sits between the ears and the assistant. hear(text) from any thread-safe caller in the control loop; tick() each loop.

    With a slow brain (LLM) decisions are made in a background thread and applied in tick(), so the arm never waits.
    """

    def __init__(self, assistant: A.Assistant, brain=None, lang: str = "en", background: bool | None = None):
        self.a = assistant
        self.brain = brain or RuleBrain()
        self.lang = lang
        self.wake = Wake()
        self.said: list[tuple[float, str, str]] = []
        self.log: list[dict] = []
        self.background = isinstance(self.brain, LLMBrain) if background is None else background
        self._todo: queue.Queue = queue.Queue()
        self._done: queue.Queue = queue.Queue()
        self._thinking = 0
        assistant.speaker = LangSpeaker(assistant.speaker, self)
        assistant.label = NAME.upper()
        if self.background:
            threading.Thread(target=self._worker, daemon=True).start()

    def now(self) -> float:
        return self.a.arm.t

    def busy(self) -> bool:
        return self._thinking > 0

    def greet(self) -> None:
        self.a.reply(OWN["hello"]["en"], spoken=OWN["hello"][self.lang])  # AI Act Art. 50: say it's a machine

    def hear(self, text: str) -> None:
        m = re.match(r"\[(en|nl|pt)\]\s*(.*)", text, re.S)  # ears.py tags each sentence with its language
        if m:
            self.lang, text = m[1], m[2]
        if has_stop_word(text):  # 1. stop: no name needed, no LLM, at once
            self.a.do(A.Command("stop", text=text), text)
            return
        for_me, rest, named = self.wake.feed(text, self.now())
        self.log.append({"t": round(self.now(), 2), "heard": text, "for_kimmy": for_me})
        if not for_me:
            return
        if not rest.strip():  # just "Hey Kimmy"
            self.a.heard = text
            self.a.reply("Yes?", spoken=OWN["yes"][self.lang])
            return
        seen = self._seen()
        if self.background:
            self._thinking += 1
            self._todo.put((text, rest, seen, self.lang, bool(self.a.pending)))
        else:
            self._apply(text, self.brain.decide(rest, seen, self.lang, bool(self.a.pending)))

    def tick(self) -> None:
        while not self._done.empty():
            text, d = self._done.get()
            self._thinking -= 1
            self._apply(text, d)

    def _worker(self) -> None:
        while True:
            text, rest, seen, lang, pending = self._todo.get()
            self._done.put((text, self.brain.decide(rest, seen, lang, pending)))

    def _seen(self) -> list[str]:
        try:
            return sorted({s.name for s in (self.a.pending or self.a.finder())}) if self.a.finder else []
        except Exception:
            return []

    def _apply(self, text: str, d: Decision) -> None:
        self.lang = d.lang
        self.log[-1 if self.log else 0:] and self.log[-1].update({"action": d.action, "object": d.object, "lang": d.lang,
                                                                  "brain": d.source, "ms": round(d.ms, 1)})  # fmt: skip
        a = self.a
        if d.action == "fetch":
            if a.held:
                a.do(A.Command("fetch", d.object, text), text)  # says "I am holding the ..."
            elif a.task is not None and a.state not in ("idle",):
                a.reply("One moment, I'm still busy.", spoken=OWN["busy"][self.lang])
            else:
                a.do(A.Command("choose" if a.pending else "fetch", d.object, text), text)
        elif d.action == "back":
            if a.held:
                a.do(A.Command("back", text=text), text)
            elif re.search(r"\b(thanks|thank you|dank je|dankjewel|bedankt|obrigad[oa])\b", plain(text)):
                a.heard = text
                a.reply("You're welcome!", spoken=OWN["welcome"][self.lang])  # just being polite, nothing to put back
            else:
                a.reply("I'm not holding anything.", spoken=OWN["nothing_held"][self.lang])
        elif d.action in ("home", "resume"):
            a.do(A.Command(d.action, text=text), text)
        elif d.say:  # chat / unknown with something to say (checked words)
            a.heard = text
            a.reply(d.say)
        else:
            a.do(A.Command("unknown", text=text), text)


# ------------------------------------------------------------------ 5. demo + live


def kimmy_things():
    """Red cup + yellow bottle: "the glass" then means the one cup."""
    from . import assist_scene as sc

    return tuple(t for t in sc.THINGS if t.name in ("red cup", "yellow bottle"))


DEMO = [
    A.Cue("idle", 1.5, "Hey Kimmy, can you get me the glass?"),
    A.Cue("carrying", 1.2, "Kimmy, how are you today?"),
    A.Cue("serving", 3.5, "Thank you Kimmy, put it back."),
    A.Cue("idle", 1.0, "Kimmy, traz-me o copo outra vez, por favor."),  # Portuguese: "bring me the cup again"
    A.Cue("serving", 3.0, "Obrigada Kimmy, já acabei."),
]


def run_demo(video=None, brain=None, cues=DEMO, quiet: bool = False, robot_voice=None, user_voice=None, max_s: float = 150.0) -> dict:
    """Scripted Kimmy demo in the twin. (The yellow bottle is too thin for the cup grip: the twin tilts it ~50 deg.)"""
    holder = {}

    def listener(assistant, timeline):
        k = Kimmy(assistant, brain)
        holder["k"] = k
        k.greet()
        return k

    title = [("Robotonic - meet Kimmy", 1.4), ("Simulation of the SO-101 (digital twin)", 0.8), ("", 0.8),
             ('"Hey Kimmy, can you get me the glass?"', 0.8), ("Kimmy fetches it, answers, and speaks English,", 0.8),
             ("Dutch or Portuguese. Stop words work without her name.", 0.8)]  # fmt: skip
    rv = uv = None
    if robot_voice and user_voice:  # one Piper voice per language: "en=a.onnx,nl=b.onnx,pt=c.onnx" (a single path = all)
        from . import voice as vc

        def voices(spec):
            parts = dict(x.split("=", 1) if "=" in x else ("en", x) for x in spec.split(","))
            loaded = {k: vc.load_piper(v) for k, v in parts.items()}
            return lambda lang: loaded.get(lang) or loaded.get("en") or next(iter(loaded.values()))

        rvs, uvs = voices(robot_voice), voices(user_voice)

        def rv(text):  # Kimmy's line -> the language she said it in
            k = holder.get("k")
            lang = next((lg for _, lg, s in reversed(k.said) if s == text), "en") if k else "en"
            return rvs(lang)

        def uv(text):
            return uvs(guess_lang(text))

    res = A.run_demo(video, cues=cues, quiet=quiet, robot_voice=rv, user_voice=uv, things=kimmy_things(),
                     listener=listener, title=title, max_s=max_s)  # fmt: skip
    k = holder["k"]
    res["kimmy"] = {"heard": k.log, "said": [{"t": round(t, 2), "lang": lg, "text": s} for t, lg, s in k.said]}
    return res


def run_live(port, cup_mm, listen: str, brain, lang: str = "en", speak: str = "none", tts_voice=None, robot_id="follower",
             open_pct=None, stop_model=None, whisper_model: str = "small", webcam: int | None = None, camera_json=None,
             wrist_json=None, detector: bool = False) -> int:  # fmt: skip
    """Talk to Kimmy. listen: "keyboard", or "whisper" (microphone). Twin unless port is given."""
    from . import ears
    from .voice import make_speaker

    speaker = make_speaker(speak, tts_voice)
    words: queue.Queue = queue.Queue()
    if listen == "keyboard":
        threading.Thread(target=A.listen_keyboard, args=(words,), daemon=True).start()
    else:
        threading.Thread(target=ears.listen, args=(words, whisper_model, stop_model, speaker, STRONG_STOP), daemon=True).start()
    if port:
        from .assist_real import RealArm, fixed_finder

        arm = RealArm(port, robot_id, open_pct)
        if webcam is not None:  # the wrist camera and the object detector find the glass (so101_sim.vision)
            from .vision import real_finder

            finder = real_finder(arm, webcam, camera_json, wrist_json)
        else:
            finder = fixed_finder(cup_mm)
    else:
        arm = A.TwinArm(kimmy_things())
        arm.place(A.solve_level(A.SO101IK(A.SerialChain.from_urdf()), A.HOME)[0], A.GRIP_OPEN)
        if detector:
            from .vision import twin_finder

            finder = twin_finder(arm)
        else:
            finder = A.TwinView(arm).look
    a = A.Assistant(arm, finder, speaker=speaker)
    k = Kimmy(a, brain, lang)
    k.greet()
    print('Ready. Type: "Hey Kimmy, can you get me the glass?" (also Dutch / Portuguese). Empty ENTER = STOP. Ctrl+C quits.')
    if port:
        a.task, a.state = a.go_home(), "homing"
    try:
        while True:
            t0 = time.monotonic()
            while not words.empty():
                k.hear(words.get())
            k.tick()
            a.tick()
            time.sleep(max(0.0, A.DT - (time.monotonic() - t0)))
    except KeyboardInterrupt:
        pass
    finally:
        if hasattr(arm, "close"):
            arm.close()
    return 0
