"""Kimmy's answers to open questions, for the free web app. Runs on Hugging Face's free ZeroGPU hardware.
hello:   wakes this up and gives the page his "let me think" sentences
talk:    what the visitor said -> a short answer, sentence by sentence, as text and sound; or which place's weather to look up
ask:     the same, in one piece
weather: the forecast numbers the page got from MET Norway -> one spoken sentence
Nothing a visitor says is stored or logged. Moving the arm is not done here: the page does that itself, with fixed word rules."""
import base64, contextvars, csv, io, json, queue, re, subprocess, tarfile, threading, time, unicodedata, urllib.request, zipfile

import gradio as gr
import numpy as np

from rules import RULES, honest
from think import think, took

LANGS = ("en", "nl", "pt")


def clean(v, n):
    return re.sub(r"\s+", " ", v).strip()[:n] if isinstance(v, str) else ""


# ---------- voice: George (Pocket TTS) for English and Dutch, Tugão (Piper) for Portuguese from Portugal ----------
from pocket_tts import TTSModel
import sherpa_onnx

TUGAO = "vits-piper-pt_PT-tugao-medium"
with urllib.request.urlopen(f"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{TUGAO}.tar.bz2") as r:
    tarfile.open(fileobj=io.BytesIO(r.read()), mode="r:bz2").extractall("voices", filter="data")
_d = f"voices/{TUGAO}/"
tugao = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(num_threads=2, vits=sherpa_onnx.OfflineTtsVitsModelConfig(
    model=_d + "pt_PT-tugao-medium.onnx", tokens=_d + "tokens.txt", data_dir=_d + "espeak-ng-data", length_scale=0.97, noise_scale=0.5, noise_scale_w=0.6))))
george = {}
for _l, _name in {"en": "english", "nl": "dutch"}.items():
    _m = TTSModel.load_model(language=_name)
    george[_l] = (_m, _m.get_state_for_audio_prompt("george"))
voice_lock = threading.Lock()


def speak(text, lang):
    """The sentence as MP3, in base64; empty if it fails (the page then uses the device's own voice)."""
    try:
        with voice_lock:
            if lang == "pt":
                o = tugao.generate(text)
                x, rate = np.array(o.samples, np.float32), int(o.sample_rate * 0.92)      # a little lower, closer to George
            else:
                m, state = george[lang]
                x, rate = m.generate_audio(state, text).cpu().numpy().astype(np.float32), int(m.sample_rate)
        loud = x[np.abs(x) > 0.01]
        x = np.tanh(x * 0.11 / (np.sqrt(np.mean(loud**2)) + 1e-6) * 1.05) / 1.05      # as loud as the recorded sentences
        cmd = ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", "-b:a", "40k", "-f", "mp3", "-"]
        return base64.b64encode(subprocess.run(cmd, input=x.astype("<f4").tobytes(), stdout=subprocess.PIPE, check=True).stdout).decode()
    except Exception as e:
        print("voice failed:", type(e).__name__)
        return ""


# ---------- places: GeoNames, towns above 15,000 people (CC BY 4.0) ----------
def plain(s):
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))).strip()


with urllib.request.urlopen("https://download.geonames.org/export/dump/cities15000.zip") as r:
    _rows = zipfile.ZipFile(io.BytesIO(r.read())).read("cities15000.txt").decode()
places, zones = {}, {}
for row in sorted(csv.reader(io.StringIO(_rows), delimiter="\t", quoting=csv.QUOTE_NONE), key=lambda r: int(r[14] or 0)):
    p = {"place": row[1], "lat": round(float(row[4]), 2), "lon": round(float(row[5]), 2)}
    for name in row[3].split(","):
        if plain(name):
            places.setdefault(plain(name), p) if len(name) <= 3 else places.__setitem__(plain(name), p)
    zones[row[17]] = p                                    # the biggest town of each time zone comes last
for row in csv.reader(io.StringIO(_rows), delimiter="\t", quoting=csv.QUOTE_NONE):      # a town's own name beats another town's nickname
    old = places.get(plain(row[1]))
    if int(row[14] or 0) > 100000 or not old:
        p = {"place": row[1], "lat": round(float(row[4]), 2), "lon": round(float(row[5]), 2), "n": int(row[14] or 0)}
        if not old or p["n"] > old.get("n", 0):
            places[plain(row[1])] = p

# ---------- is it about the weather, and where? ----------
places |= {k: places[v] | {"place": n} for k, v, n in (("madeira", "funchal", "Madeira"), ("azores", "ponta delgada", "Azores"), ("acores", "ponta delgada", "Açores"), ("algarve", "faro", "Algarve"))}
NO_PLACE = {"en": "I look up the weather by town. Which town do you mean, or which bigger one is near it?", "nl": "Ik zoek het weer op per stad. Welke stad bedoel je, of welke grotere ligt in de buurt?", "pt": "Procuro o tempo por cidade. Que cidade quer dizer, ou qual é a maior que fica perto?"}
WEATHER = re.compile(r"\b(weather|forecast|(is|will) it (be |going to )?(rain|raining|cold|warm|hot|sunny|dry|snow|snowing|windy)|how (cold|warm|hot) is it|what s the temperature|umbrella"
                     r"|weerbericht|(het|wat voor|welk) weer|(gaat|zal) het (\w+ )?(regenen|sneeuwen)|regent het|(is|wordt|blijft) het (\w+ )?(koud|warm|droog|zonnig|heet)|hoeveel graden is het|paraplu"
                     r"|meteorologia|previsao do tempo|que tempo|(como|qual) (esta|e|vai estar|vai ser) o tempo|o tempo (hoje|amanha|la fora|em|no|na)|(vai|esta a) chover|(faz|esta|vai estar|vai fazer) (muito )?(frio|calor|sol)|quantos graus (estao|esta|faz)|guarda chuva)\b")
SMALL_WORDS = set("the a an my our here there today tonight tomorrow now moment morning afternoon evening weekend week home outside bed general de het een mijn ons deze dit hier daar vandaag vanavond morgen nu ochtend middag avond buurt huis bed "
                  "o a os as um uma meu minha este esta aqui ali hoje amanha agora manha tarde noite casa fim semana cama geral".split())


def where(said, zone):
    """The place in a weather question; the biggest town of the visitor's time zone when they name none; None for a place we don't know."""
    names = said.replace("?", " ").replace(",", " ").replace(".", " ").split()
    for i, w in enumerate(names[:-1]):
        if plain(w) not in ("in", "at", "for", "near", "te", "voor", "bij", "em", "no", "na", "para", "de"):
            continue
        for n in (4, 3, 2, 1):
            part = names[i + 1 : i + 1 + n]
            if len(part) == n and plain(part[0]) not in SMALL_WORDS and plain(" ".join(part)) in places:
                return places[plain(" ".join(part))] | {"place": " ".join(x[0].upper() + x[1:] for x in part)}      # their own name for it: Lisboa, Den Haag
        if names[i + 1][0].isupper() and plain(names[i + 1]) not in SMALL_WORDS and plain(w) in ("in", "em", "near"):
            return None
    return zones.get(zone) or places["eindhoven"]


def talk(request: str) -> str:                             # (it gives several: Gradio wants to know the kind of each)
    """{text, lang, history:[{who, text}], now, zone} -> {lang, say, audio} for each sentence, or {lang, weather:{place, lat, lon, day}}"""
    try:
        q = json.loads(request[:6000])
    except ValueError:
        return
    said, lang = clean(q.get("text"), 300), q.get("lang") if q.get("lang") in LANGS else "en"
    if not said:
        return
    p = plain(said)
    if WEATHER.search(p) and len(p.split()) <= 16:
        w = where(said, clean(q.get("zone"), 60))
        if w:
            yield json.dumps({"lang": lang, "weather": {k: w[k] for k in ("place", "lat", "lon")} | {"day": "tomorrow" if re.search(r"\b(tomorrow|morgen|amanha)\b", p) else "today"}})
        else:
            yield json.dumps({"lang": lang, "say": NO_PLACE[lang], "audio": speak(NO_PLACE[lang], lang)})
        return
    turns = []                                            # his own turns and theirs, taking turns
    for h in (q.get("history") if isinstance(q.get("history"), list) else [])[-6:] + [{"who": "me", "text": said}]:
        t, who = clean(h.get("text"), 300) if isinstance(h, dict) else "", "user" if isinstance(h, dict) and h.get("who") == "me" else "model"
        if not t or not turns and who == "model":
            continue
        if turns and turns[-1][0] == who:
            turns[-1] = (who, turns[-1][1] + " " + t)
        else:
            turns.append((who, t))
    ready = queue.Queue()

    def write():                                          # goes on while the first sentence is being spoken
        try:
            text = ""
            for piece in think(RULES[lang] + "\n" + {"en": "It is ", "nl": "Het is ", "pt": "Agora é "}[lang] + clean(q.get("now"), 60) + ".", turns):
                text = re.sub(r"^.*<channel\|>", "", text + piece, flags=re.S)
                while m := re.match(r"\s*(\S.{4,}?[.!?])\s+(?=\S)", text, re.S):
                    ready.put((m[1], True))
                    text = text[m.end() :]
            ready.put((text, bool(re.search(r"[.!?]\W*$", text))))
        except Exception as e:
            print("answer failed:", type(e).__name__)
        ready.put(None)

    threading.Thread(target=contextvars.copy_context().run, args=(write,), daemon=True).start()      # with this visitor's own context: the free graphics card asks for it
    n, t0 = 0, time.time()
    while (part := ready.get()) and n < 3:                # never a speech
        say, whole = clean(re.sub(r"\([^)]*\)|[*_#`<>\[\]{}|~]|https?://\S+|[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]", "", part[0]), 400), part[1]
        if not re.search(r"\w", say) or n and not whole:    # cut off in the middle: leave it out
            continue
        ask_first = honest(say, said, lang)                 # "I'll get the banana": he can't, so he asks, and the visitor's yes moves the arm
        n, say, t1 = n + 1, ask_first or say, time.time()
        yield json.dumps({"lang": lang, "say": say, "audio": speak(say, lang), "by": ", ".join(f"{k} {v:.1f} s" for k, v in took.items()) + f", sentence {t1 - t0:.1f} s, voice {time.time() - t1:.1f} s"})
        if ask_first:
            return


def ask(request: str) -> str:
    parts = [json.loads(p) for p in talk(request)]
    if not parts or "weather" in parts[0]:
        return json.dumps(parts[0] if parts else {})
    return json.dumps(parts[0] | {"say": " ".join(p["say"] for p in parts), "audio": base64.b64encode(b"".join(base64.b64decode(p["audio"]) for p in parts)).decode()})


# ---------- the weather sentence ----------
UNITS = {"en": "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(),
         "nl": "nul één twee drie vier vijf zes zeven acht negen tien elf twaalf dertien veertien vijftien zestien zeventien achttien negentien".split(),
         "pt": "zero um dois três quatro cinco seis sete oito nove dez onze doze treze catorze quinze dezasseis dezassete dezoito dezanove".split()}
TENS = {"en": "twenty thirty forty fifty".split(), "nl": "twintig dertig veertig vijftig".split(), "pt": "vinte trinta quarenta cinquenta".split()}


def number(n, lang):
    if n < 0:
        return {"en": "minus ", "nl": "min ", "pt": "menos "}[lang] + number(-n, lang)
    if n < 20:
        return UNITS[lang][n]
    t, u = TENS[lang][min(n // 10, 5) - 2], n % 10
    if not u:
        return t
    if lang == "nl":
        w = "een" if u == 1 else UNITS["nl"][u]
        return w + ("ën" if w.endswith("e") else "en") + t
    return t + ("-" if lang == "en" else " e ") + UNITS[lang][u]


SKY = {  # MET Norway's symbol, without _day/_night
    "clearsky": ("clear", "helder", "céu limpo"), "fair": ("mostly clear", "overwegend helder", "céu quase limpo"), "partlycloudy": ("partly cloudy", "half bewolkt", "céu parcialmente nublado"),
    "cloudy": ("cloudy", "bewolkt", "céu nublado"), "fog": ("foggy", "mistig", "nevoeiro"), "snow": ("snowy", "sneeuwachtig", "neve"), "sleet": ("sleety", "nat, met natte sneeuw", "chuva com neve"),
    "thunder": ("stormy, with thunder", "onweerachtig", "trovoada"), "rain": ("rainy", "regenachtig", "chuva")}


def weather(facts: str) -> str:
    """facts: {lang, place, day, now, high, low, rain, sky} -> {say, audio}"""
    try:
        f = json.loads(facts[:600])
        lang, tomorrow = f["lang"], f["day"] == "tomorrow"
        now, high, low = (max(-59, min(59, round(float(f[k])))) for k in ("now", "high", "low"))
        rain, symbol = float(f["rain"]), str(f["sky"])
        place = re.sub(r"[^\w' -]", "", clean(f["place"], 60))
        places[plain(place)]                              # only places we know get spoken
        i = LANGS.index(lang)
    except (KeyError, ValueError, TypeError):
        return "{}"
    sky = next((SKY[k][i] for k in ("thunder", "sleet", "snow", "rain", "clearsky", "fair", "partlycloudy", "cloudy", "fog") if k in symbol), SKY["cloudy"][i])
    n, h, lo = (number(x, lang) for x in (now, high, low))
    deg = lambda x: "grau" if abs(x) == 1 else "graus"
    wet = rain >= 0.3
    if lang == "en":
        a = f"Tomorrow in {place} it will be {sky}, between {lo} and {h} degrees." if tomorrow else f"In {place} it's {n} degrees now and {sky}." + (f" It will get up to {h}." if high > now else "")
        b = ("Take an umbrella, there's some rain coming." if wet else "It looks like it will stay dry.")
    elif lang == "nl":
        a = f"Morgen is het in {place} {sky}, tussen de {lo} en {h} graden." if tomorrow else f"In {place} is het nu {n} graden en {sky}." + (f" Het wordt hooguit {h} graden." if high > now else "")
        b = ("Neem een paraplu mee, er komt wat regen." if wet else "Het blijft waarschijnlijk droog.")
    else:
        a = f"Amanhã, {place}: {sky}, entre {lo} e {h} {deg(high)}." if tomorrow else f"{place}: {n} {deg(now)} neste momento, {sky}." + (f" A máxima será de {h}." if high > now else "")
        b = ("Leve guarda-chuva, porque vem aí alguma chuva." if wet else "Não deve chover.")
    say = a + " " + b
    return json.dumps({"lang": lang, "say": say, "audio": speak(say, lang)})


THINKING = {l: speak(t, l) for l, t in {"en": "Let me think.", "nl": "Even denken.", "pt": "Deixe-me pensar."}.items()}


def hello() -> str:
    return json.dumps(THINKING)


with gr.Blocks(title="Kimmy chat") as demo:
    gr.Markdown("This answers open questions for [Kimmy](https://ricardocipriano-kimmy.static.hf.space). Talk to him there.")
    gr.api(hello, api_name="hello")
    gr.api(talk, api_name="talk", concurrency_limit=2)
    gr.api(ask, api_name="ask", concurrency_limit=2)
    gr.api(weather, api_name="weather", concurrency_limit=2)
demo.queue(max_size=20).launch()
