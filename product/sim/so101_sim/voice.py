"""The arm's voice: it speaks its replies, and listens for requests. Everything runs on the laptop, offline.

Speaking (pick one with --speak):
  system  Windows' own voices (pyttsx3). Nothing to download. Dutch and Portuguese voices can be added in
          Windows Settings > Time & language > Speech.
  piper   Piper neural voices (pip install piper-tts, one .onnx voice file of ~60 MB, e.g. en_US-lessac-medium,
          nl_NL-pim-medium, pt_PT-tugão-medium). About 25x faster than real time on a laptop CPU, first sound
          after ~40 ms. Note: piper-tts 1.3+ is GPL-3.0; each voice has its own dataset licence (check before selling).
  none    print only.

Listening: see assist.listen_voice (Vosk, offline). The stop word is acted on from Vosk's partial result.

Three rules keep voice safe around the arm:
  1. The robot never says a stop word ("stop", "wait", ...). So its own voice, picked up by the microphone,
     can never stop or start anything by accident. A test checks every spoken line.
  2. While the robot talks, sentences it hears are ignored (it would hear itself) but the stop word is not.
  3. "stop" cuts the robot off mid-sentence (barge-in) and the arm holds at once; talking never waits for motion
     and motion never waits for talking.
"""

from __future__ import annotations

import queue
import re
import threading
import time
from pathlib import Path

import numpy as np

WORDS_PER_S = 2.6  # speaking rate used when the real length is not known


def estimate_s(text: str) -> float:
    return 0.3 + len(text.split()) / WORDS_PER_S


class Speaker:
    """Base: prints. Subclasses speak in a background thread; say() never blocks the control loop."""

    def __init__(self):
        self.busy_until = 0.0  # monotonic time when the current line ends

    def say(self, text: str) -> None:
        print(f"robot says: {text}")

    def interrupt(self) -> None:
        self.busy_until = 0.0

    def speaking(self) -> bool:
        return time.monotonic() < self.busy_until


class _Threaded(Speaker):
    def __init__(self):
        super().__init__()
        self.q: queue.Queue = queue.Queue()
        self.cut = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def say(self, text: str) -> None:
        self.busy_until = max(self.busy_until, time.monotonic()) + estimate_s(text)
        self.q.put(text)

    def interrupt(self) -> None:
        while not self.q.empty():
            self.q.get_nowait()
        self.cut.set()
        self.busy_until = 0.0

    def _run(self) -> None:
        while True:
            text = self.q.get()
            self.cut.clear()
            self._speak(text)

    def _speak(self, text: str) -> None:
        raise NotImplementedError


class SystemSpeaker(_Threaded):
    """Windows SAPI / macOS / espeak voices through pyttsx3 (pip install pyttsx3)."""

    def __init__(self, voice_hint: str | None = None, rate: int = 165):
        import pyttsx3

        self.engine = pyttsx3.init()
        self.engine.setProperty("rate", rate)
        if voice_hint:  # e.g. "Dutch", "Portuguese", "Zira"
            for v in self.engine.getProperty("voices"):
                if voice_hint.lower() in (v.name + " " + str(v.languages)).lower():
                    self.engine.setProperty("voice", v.id)
                    break
        super().__init__()

    def _speak(self, text: str) -> None:
        self.engine.say(text)
        self.engine.runAndWait()

    def interrupt(self) -> None:
        super().interrupt()
        self.engine.stop()


class PiperSpeaker(_Threaded):
    """Piper neural voice, played in 0.1 s blocks so "stop" can cut it off within 0.1 s."""

    def __init__(self, voice_path: str | Path):
        self.voice = load_piper(voice_path)
        super().__init__()

    def _speak(self, text: str) -> None:
        import sounddevice as sd

        audio, rate = synth(self.voice, text)
        self.busy_until = time.monotonic() + len(audio) / rate
        block = rate // 10
        with sd.OutputStream(samplerate=rate, channels=1, dtype="int16") as out:
            for i in range(0, len(audio), block):
                if self.cut.is_set():
                    break
                out.write(audio[i:i + block])
        self.busy_until = 0.0


def load_piper(voice_path: str | Path):
    try:
        from piper_tts import PiperVoice  # piper-tts >= 1.4
    except ImportError:
        from piper import PiperVoice
    return PiperVoice.load(str(voice_path))


def synth(voice, text: str) -> tuple[np.ndarray, int]:
    """Text -> (int16 samples, sample rate)."""
    chunks = list(voice.synthesize(text))
    audio = np.concatenate([c.audio_int16_array for c in chunks])
    return audio, chunks[0].sample_rate


def make_speaker(kind: str, voice: str | None = None) -> Speaker:
    if kind == "piper":
        if not voice:
            raise SystemExit("--speak piper needs --tts-voice path/to/voice.onnx (download from huggingface.co/rhasspy/piper-voices)")
        return PiperSpeaker(voice)
    if kind == "system":
        return SystemSpeaker(voice)
    return Speaker()


# ------------------------------------------------------------------ demo video soundtrack


class Timeline(Speaker):
    """Records who says what and when (in sim seconds) for the demo video, without playing anything.

    Lengths come from the real Piper voice when one is given, else from an estimate, so the scripted user
    waits for the robot to finish talking, like a person would.
    """

    def __init__(self, clock, robot_voice=None, user_voice=None):
        super().__init__()
        self.clock = clock  # function -> sim time, s
        self.robot_voice, self.user_voice = robot_voice, user_voice
        self.lines: list[dict] = []  # {"t", "who", "text", "dur", "cut"}

    def _dur(self, text: str, voice) -> float:
        voice = pick(voice, text)
        if voice is None:
            return estimate_s(text)
        a, r = synth(voice, text)
        return len(a) / r

    def say(self, text: str) -> None:
        t = max(self.clock(), self.busy_until)
        d = self._dur(text, self.robot_voice)
        self.lines.append({"t": t, "who": "robot", "text": text, "dur": d, "cut": None})
        self.busy_until = t + d

    def user(self, text: str) -> float:
        """Length of the user's line; the line is placed so it ends now (recognised at the end)."""
        d = self._dur(text, self.user_voice)
        self.lines.append({"t": max(0.0, self.clock() - d), "who": "user", "text": text, "dur": d, "cut": None})
        return d

    def interrupt(self) -> None:
        now = self.clock()
        for ln in self.lines:
            if ln["who"] == "robot" and ln["t"] <= now < ln["t"] + ln["dur"]:
                ln["cut"] = now  # barge-in: the robot stops talking here
            elif ln["who"] == "robot" and ln["t"] > now:
                ln["cut"] = ln["t"]  # queued, never said
        self.busy_until = now

    def speaking(self) -> bool:
        return self.clock() < self.busy_until


def soundtrack(lines: list[dict], length_s: float, offset_s: float, robot_voice, user_voice, rate: int = 22050) -> np.ndarray:
    """Mix all lines into one int16 track (video time = sim time + offset_s)."""
    track = np.zeros(int((length_s + 1) * rate), np.float32)
    for ln in lines:
        voice = pick(robot_voice if ln["who"] == "robot" else user_voice, ln["text"])
        a, r = synth(voice, ln["text"])
        if r != rate:  # simple resample
            a = np.interp(np.linspace(0, len(a) - 1, int(len(a) * rate / r)), np.arange(len(a)), a).astype(np.int16)
        if ln["cut"] is not None:
            a = a[: max(0, int((ln["cut"] - ln["t"]) * rate))].copy()
            n = min(len(a), rate // 20)  # 50 ms fade so the cut does not click
            if n:
                a[-n:] = (a[-n:] * np.linspace(1, 0, n)).astype(np.int16)
        i = int((ln["t"] + offset_s) * rate)
        seg = a[: max(0, len(track) - i)].astype(np.float32) * (0.9 if ln["who"] == "robot" else 1.0)
        track[i:i + len(seg)] += seg
    return np.clip(track, -32768, 32767).astype(np.int16)


def pick(voice, text: str):
    """A voice, or a function text -> voice (one voice per language, for Kimmy)."""
    return voice(text) if callable(voice) and not hasattr(voice, "synthesize") else voice


def has_stop_word(text: str, stop_words) -> bool:
    return any(w in stop_words for w in re.sub(r"[^a-z' ]", " ", text.lower()).split())
