"""Records everything Kimmy can say on the website, with open voice models that run on a plain CPU:
Kyutai Pocket TTS for English and Dutch, and Piper's Tugão for Portuguese from Portugal (Pocket TTS sounds Brazilian).

    pip install pocket-tts "tokenizers<0.23" sherpa-onnx==1.13.8 faster-whisper librosa scipy      (also needs node and ffmpeg)
    python tools/make_voice.py --voice george --langs en,nl
    python tools/make_voice.py --voice tugao --langs pt --tugao FOLDER     # the unpacked folder of
        # https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-pt_PT-tugao-medium.tar.bz2
                                                       # --check re-records unclear sentences,
                                                       # --fix does that for a finished pack,
                                                       # --new records only sentences that are not in it yet

Reads the sentences from public/speech.js and writes, per voice and language, one pack of short MP3s
(public/audio/<voice>.<lang>.mp3) and an index (public/audio/<voice>.<lang>.json: sentence id -> [start, length]).
Model weights CC BY 4.0 (Kyutai); voices paul, george and michael come from the VCTK corpus, CC BY 4.0.
Tugão: a Piper voice made from CC0 recordings.
"""
import argparse, json, re, subprocess, unicodedata
from pathlib import Path

import numpy as np
import torch
from pocket_tts import TTSModel

ROOT = Path(__file__).resolve().parent.parent / "public"
MODEL = {"en": "english", "nl": "dutch", "pt": "portuguese"}
SAY = {  # written one way, spoken another
    "en": {"6 cm": "six centimetres", "112": "one one two"},
    "nl": {"6 cm": "zes centimeter", "112": "één één twee"},
    "pt": {"6 cm": "seis centímetros", "112": "um um dois"},
}


class Tugao:
    """The same settings as brain/app.py, so recorded and live sentences sound alike."""

    def __init__(self, folder, threads):
        import sherpa_onnx as so

        vits = so.OfflineTtsVitsModelConfig(model=f"{folder}/pt_PT-tugao-medium.onnx", tokens=f"{folder}/tokens.txt", data_dir=f"{folder}/espeak-ng-data", length_scale=0.97, noise_scale=0.5, noise_scale_w=0.6)
        self.tts = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=vits, num_threads=threads)))
        self.sample_rate = 24000

    def generate_audio(self, _state, text):
        out = self.tts.generate(text)
        audio, was = np.array(out.samples, np.float32), out.sample_rate * 0.92  # a little lower, closer to George
        return torch.from_numpy(np.interp(np.arange(0, len(audio), was / self.sample_rate), np.arange(len(audio)), audio).astype(np.float32))


def sentences():
    js = "const S=require(process.argv[1]);console.log(JSON.stringify(S.allSpoken().map(([l,s])=>[l,s,S.clipId(l,s)])))"
    return json.loads(subprocess.check_output(["node", "-e", js, str(ROOT / "speech.js")]))


def spoken(lang, text):
    for a, b in SAY[lang].items():
        text = text.replace(a, b)
    return text.replace('"', "")


def tidy(audio, rate):
    """Cut silence at both ends (keep 60 ms), set an even loudness, soften the edges."""
    level = np.convolve(np.abs(audio), np.ones(240) / 240, "same")
    on = np.flatnonzero(level > 0.012)
    if len(on):
        audio = audio[max(0, on[0] - int(0.06 * rate)) : on[-1] + int(0.10 * rate)]
    voiced = audio[np.abs(audio) > 0.01]
    audio = audio * (0.11 / (np.sqrt(np.mean(voiced**2)) + 1e-6))
    audio = np.tanh(audio * 1.05) / 1.05
    n = min(len(audio) // 2, int(0.02 * rate))
    audio[:n] *= np.linspace(0, 1, n)
    audio[-n:] *= np.linspace(1, 0, n)
    return audio


def mp3(audio, rate):
    cmd = ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", "-c:a", "libmp3lame", "-b:a", "40k", "-write_xing", "0", "-id3v2_version", "0", "-f", "mp3", "-"]
    return subprocess.run(cmd, input=audio.astype("<f4").tobytes(), stdout=subprocess.PIPE, check=True).stdout


def unmp3(data, rate):
    cmd = ["ffmpeg", "-v", "error", "-f", "mp3", "-i", "-", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-"]
    return np.frombuffer(subprocess.run(cmd, input=data, stdout=subprocess.PIPE, check=True).stdout, "<f4")


def words(text):
    text = unicodedata.normalize("NFD", text.lower())
    return re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in text if not unicodedata.combining(c))).split()


def letters_wrong(want, got):
    """Share of letters a listener (Whisper) got wrong; spaces don't count."""
    a, b = "".join(words(want)), "".join(words(got))
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1] / max(1, len(a))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--voice", default="paul")
    p.add_argument("--langs", default="en,nl,pt")
    p.add_argument("--tugao", help="folder with the Tugão voice, for --voice tugao")
    p.add_argument("--check", action="store_true", help="listen back with Whisper and re-record unclear sentences")
    p.add_argument("--fix", action="store_true", help="keep the finished pack, listen to it and re-record only the unclear sentences")
    p.add_argument("--new", action="store_true", help="keep the finished pack and record only sentences that are not in it yet")
    p.add_argument("--threads", type=int, default=2)
    a = p.parse_args()
    a.check |= a.fix
    torch.set_num_threads(a.threads)
    (ROOT / "audio").mkdir(exist_ok=True)
    ear = None
    if a.check:
        import librosa
        from faster_whisper import WhisperModel
        ear = WhisperModel("small", compute_type="int8", cpu_threads=a.threads)
    everything = sentences()
    for lang in a.langs.split(","):
        if a.voice == "tugao":
            model, state = Tugao(a.tugao, a.threads), None
        else:
            model = TTSModel.load_model(language=MODEL[lang])
            state = model.get_state_for_audio_prompt(a.voice)
        rate, pack, index, unclear = model.sample_rate, bytearray(), {}, []
        name = ROOT / "audio" / f"{a.voice}.{lang}"
        old = json.loads(name.with_suffix(name.suffix + ".json").read_text()) if a.fix or a.new else {}
        kept = name.with_suffix(name.suffix + ".mp3").read_bytes() if a.fix or a.new else b""

        def heard_wrong(say, audio, sr):
            heard = " ".join(s.text for s in ear.transcribe(librosa.resample(audio, orig_sr=sr, target_sr=16000), language=lang, beam_size=1)[0])
            return letters_wrong(say, heard)

        for _, text, key in [s for s in everything if s[0] == lang]:
            say, best = spoken(lang, text), None
            if key in old:
                was = kept[old[key][0] : sum(old[key])]
                if a.new or heard_wrong(say, unmp3(was, rate), rate) < 0.25:
                    index[key] = [len(pack), len(was)]
                    pack += was
                    continue
            for _ in range(8 if a.fix else 4):
                audio = tidy(model.generate_audio(state, say).numpy().astype(np.float32), rate)
                pace = len(say) / (len(audio) / rate)  # letters per second: far off means words were dropped or added
                score = 0 if 7 <= pace <= 24 or len(say) < 12 else 1
                if ear:
                    score += heard_wrong(say, audio, rate)
                if best is None or score < best[0]:
                    best = (score, audio)
                if score < (0.12 if ear else 1):
                    break
            if best[0] >= 0.25:
                unclear.append(f"{best[0]:.2f} {text}")
            data = mp3(best[1], rate)
            index[key] = [len(pack), len(data)]
            pack += data
        name.with_suffix(name.suffix + ".mp3").write_bytes(pack)
        name.with_suffix(name.suffix + ".json").write_text(json.dumps(index, separators=(",", ":")))
        print(f"{a.voice} {lang}: {len(index)} sentences, {len(pack)/1e6:.1f} MB, unclear: {len(unclear)}", *unclear, sep="\n  ", flush=True)


if __name__ == "__main__":
    main()
