"""Kimmy's ears: one microphone, two listeners, all offline.

  1. Stop words: Vosk with a tiny grammar (only the stop words), fed every 0.1 s block. Acts on the PARTIAL
     result, so "stop" goes out before the person has finished the word. Only the STRONG stop words (stop, halt,
     pare, wacht...); "para" and "wait" are everyday words too and are caught from Whisper's sentence. Optional (--stop-model); without it the
     stop word is caught from Whisper's sentence, about 1 s later. Voice is never the only stop (ESP32 button).
  2. Sentences: a simple loudness check cuts speech into utterances (ends after 0.6 s of quiet), then
     faster-whisper turns each into text and tells which language it is (English, Dutch or Portuguese).

While Kimmy is talking, sentences are ignored (she would hear herself) but stop words never are.

pip install faster-whisper sounddevice   (+ vosk for the fast stop listener)
Whisper models download by name ("small", "base", ...) or use a folder. On the Jetson: "small" int8 on CUDA.
"""

from __future__ import annotations

import json
import queue
import time

import numpy as np

RATE = 16000
BLOCK = RATE // 10  # 0.1 s
LANGS = ("en", "nl", "pt")


class Utterances:
    """Loudness-based cutter: feed 0.1 s blocks of float audio, get whole utterances back."""

    def __init__(self, quiet_s: float = 0.6, min_s: float = 0.4, max_s: float = 12.0, threshold: float | None = None):
        self.quiet_blocks = int(quiet_s * 10)
        self.min_blocks, self.max_blocks = int(min_s * 10), int(max_s * 10)
        self.threshold = threshold  # RMS; None = learn the room's noise level
        self.noise = 0.003
        self.buf: list[np.ndarray] = []
        self.silent = 0

    def feed(self, block: np.ndarray) -> np.ndarray | None:
        rms = float(np.sqrt(np.mean(block**2)))
        thr = self.threshold or max(0.01, 3.0 * self.noise)
        loud = rms > thr
        if not self.buf and not loud:
            self.noise = 0.95 * self.noise + 0.05 * rms  # only learn from quiet
            self.pre = block
            return None
        if not self.buf:
            self.buf = [getattr(self, "pre", np.zeros_like(block))]  # keep 0.1 s before the first loud block
        self.buf.append(block)
        self.silent = 0 if loud else self.silent + 1
        if self.silent >= self.quiet_blocks or len(self.buf) >= self.max_blocks:
            out, self.buf, self.silent = np.concatenate(self.buf), [], 0
            return out if len(out) >= self.min_blocks * BLOCK else None
        return None


class Whisper:
    def __init__(self, model: str = "small", device: str = "auto", langs=LANGS):
        from faster_whisper import WhisperModel

        compute = "int8_float16" if device == "cuda" else "int8"
        self.m = WhisperModel(model, device=device, compute_type=compute)
        self.langs = langs

    def lang_of(self, audio: np.ndarray) -> str:
        """Most likely of the allowed languages (Whisper itself knows ~100; we only answer in three)."""
        try:
            _, _, probs = self.m.detect_language(audio)
            p = dict(probs)
            return max(self.langs, key=lambda k: p.get(k, 0.0))
        except Exception:
            return self.langs[0]

    def __call__(self, audio: np.ndarray, lang: str | None = None) -> tuple[str, str]:
        """float32 16 kHz audio -> (text, language)."""
        lang = lang or self.lang_of(audio)
        segs, _ = self.m.transcribe(audio, language=lang, beam_size=1, vad_filter=False, condition_on_previous_text=False,
                                    hotwords="Kimmy")  # fmt: skip
        return " ".join(s.text.strip() for s in segs).strip(), lang


def listen(q: queue.Queue, whisper_model: str = "small", stop_model: str | None = None, speaker=None, stop_words=("stop",),
           device: str = "auto") -> None:  # fmt: skip
    """Microphone -> q. Puts "stop" for a stop word, else the sentence as text, tagged with its language: "[pt] ..."."""
    import sounddevice as sd

    from .kimmy import has_stop_word

    asr = Whisper(whisper_model, device)
    rec = None
    if stop_model:
        import vosk

        rec = vosk.KaldiRecognizer(vosk.Model(stop_model), RATE, json.dumps(list(stop_words) + ["[unk]"]))
    audio: queue.Queue = queue.Queue()
    cut = Utterances()
    said_stop_at = -10.0
    with sd.InputStream(samplerate=RATE, blocksize=BLOCK, dtype="float32", channels=1, callback=lambda d, *_: audio.put(d[:, 0].copy())):
        print("Listening. Say: hey Kimmy, can you get me the glass?")
        while True:
            block = audio.get()
            if rec is not None:
                pcm = (np.clip(block, -1, 1) * 32767).astype(np.int16).tobytes()
                done = rec.AcceptWaveform(pcm)
                words = json.loads(rec.Result() if done else rec.PartialResult()).get("text" if done else "partial", "")
                if has_stop_word(words) and time.monotonic() - said_stop_at > 1.0:
                    q.put("stop")
                    said_stop_at = time.monotonic()
            utt = cut.feed(block)
            if utt is None:
                continue
            text, lang = asr(utt)
            if not text:
                continue
            if has_stop_word(text):
                if time.monotonic() - said_stop_at > 1.5:  # not already sent by Vosk
                    q.put("stop")
                continue
            if speaker is not None and speaker.speaking():
                continue  # Kimmy heard herself
            q.put(f"[{lang}] {text}")


def wav_utterances(path: str) -> list[np.ndarray]:
    """For tests: cut a wav file (any rate, mono) into utterances like the microphone would."""
    import wave

    with wave.open(path) as w:
        rate = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    if rate != RATE:
        a = np.interp(np.arange(0, len(a), rate / RATE), np.arange(len(a)), a).astype(np.float32)
    cut, out = Utterances(), []
    a = np.concatenate([a, np.zeros(RATE, np.float32)])
    for i in range(0, len(a) - BLOCK + 1, BLOCK):
        u = cut.feed(a[i:i + BLOCK])
        if u is not None:
            out.append(u)
    return out
