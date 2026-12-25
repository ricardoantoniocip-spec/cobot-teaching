"""AI against rules: who decides better what Kimmy should pick, or when to ask?

Kimmy hears a request ("I'd like a coffee", "tenho fome", "the red one", "my glasses") and sees the table with the
wrist camera's start-up scan. Something has to decide: pick object N, ask the person, or say it isn't there.
Today that is word lists + detector labels (rules). Here a small local model (the size that fits the Jetson) gets
the same request and the same list of seen objects and makes the same decision. Motion, IK, grip, stop and safety
limits stay as they are: the AI only chooses WHAT, the fast solver works out HOW.

Two steps, so the slow part runs once:

    python -m robotonic_sim decide scan --start-seed 1000 --scenes 150 --out ai/scenes.jsonl     # sim + detector, once
    python -m robotonic_sim decide judge --scenes ai/scenes.jsonl --brain rules|llm|vlm|hybrid --out ai/rules.jsonl
    python -m robotonic_sim decide pick  --scenes ai/scenes.jsonl --decisions ai/hybrid.jsonl --out ai/pick.jsonl
    python -m robotonic_sim decide report ai/*.jsonl

`judge` scores decisions only (right object / asked when it should / wrong object). `pick` runs the whole pick in
MuJoCo from the chosen object, so the end result (lifted) is comparable with the rule-based kitchen bench.

Brains:
  rules   word lists (en/nl/pt) -> object kind/colour, then the detector's label with the best score
  llm     a small text model (Qwen3 1.7B / 4B) in llama-server: the request + a numbered list of what the camera
          saw (labels with scores, colour, size, distance)
  vlm     a small vision-language model (Qwen3-VL 2B / 4B): the same, plus the scan pictures with numbered boxes
  hybrid  rules when the request names a known object and exactly one fits; otherwise the AI (`--ai llm|vlm`)

Speeds here are on a 4-core cloud CPU, not the Jetson.
"""

from __future__ import annotations

import json
import math
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np

from . import kitchen as kt
from . import pickbench as pb

NAMES = ["mug", "cup", "bowl", "plate", "banana", "apple"]
TRUE_COLOUR = {"mug": "red", "bowl": "red", "plate": "red", "banana": "yellow", "apple": "red"}  # YCB textures
HSV_RANGES = {"red": [(0, 10), (165, 180)], "yellow": [(18, 35)], "green": [(40, 85)], "blue": [(95, 130)]}
DRINK = {"mug", "cup"}
FRUIT = {"apple", "banana"}
MISSING = [("en", "Kimmy, can you get me my glasses?"), ("en", "Pass me the TV remote, please."),
           ("pt", "Kimmy, traz-me o meu telemóvel."), ("nl", "Kimmy, geef me mijn sleutels."),
           ("en", "Can I have a bottle of water?"), ("pt", "Dá-me o livro, por favor.")]  # fmt: skip
INDIRECT = {  # (lang, text, which kinds are a right answer)
    "mug": [("en", "I'd love a coffee, can you bring it over?", DRINK), ("nl", "Mag ik mijn koffie?", DRINK),
            ("pt", "Apetece-me um chá, trazes-mo?", DRINK)],
    "bowl": [("en", "I want my cereal, can you get the thing it's in?", {"bowl"}), ("nl", "Geef me de kom, alsjeblieft.", {"bowl"}),
             ("pt", "Traz-me a taça da sopa.", {"bowl"})],
    "plate": [("en", "Pass me something to put my sandwich on.", {"plate"}), ("nl", "Kun je het bord pakken?", {"plate"}),
              ("pt", "Passa-me o prato, se faz favor.", {"plate"})],
    "banana": [("en", "Can I have the long yellow fruit?", {"banana"}), ("nl", "Ik heb zin in een banaan.", {"banana"}),
               ("pt", "Dá-me a banana, por favor.", {"banana"})],
    "apple": [("en", "I'm a bit hungry, something healthy to eat?", FRUIT), ("nl", "Ik heb honger, geef me wat fruit.", FRUIT),
              ("pt", "Tenho fome, dá-me uma maçã.", {"apple"})],
}  # fmt: skip
CATEGORIES = ("direct", "indirect", "colour", "missing", "generic")

# ----------------------------------------------------------------------------------------------- requests


def make_request(seed: int, objs) -> dict:
    """One request for this table, with what counts as right. Category by seed so every brain gets the same."""
    rng = np.random.default_rng(seed + 9001)
    cat = CATEGORIES[(seed // 5) % len(CATEGORIES)]  # kind = seed % 5 in kitchen, so all kinds meet all categories
    t = objs[0]
    kinds = [o.kind for o in objs]
    colours = [o.colour if o.kind == "cup" else TRUE_COLOUR[o.kind] for o in objs]
    if cat == "direct":
        lang, text, ok = "en", f"Kimmy, can you get me the {kt.ask_name(t)}?", [0]
    elif cat == "indirect":
        lang, text, want = INDIRECT[t.kind][int(rng.integers(len(INDIRECT[t.kind])))]
        ok = [i for i, k in enumerate(kinds) if k in want]
    elif cat == "colour":
        c = colours[0]
        lang, text = "en", f"Kimmy, pass me the {c} thing, please."
        ok = [i for i, cc in enumerate(colours) if cc == c]
    elif cat == "missing":
        lang, text = MISSING[int(rng.integers(len(MISSING)))]
        ok = []
    else:  # generic: "something to drink from" -> mug or any cup; asked object is the target kind's family
        fam = DRINK if t.kind in DRINK else FRUIT if t.kind in FRUIT else {t.kind}
        text = {"mug": "Can I have something to drink from?", "apple": "Give me a piece of fruit.",
                "banana": "Give me a piece of fruit.", "bowl": "I need a bowl.", "plate": "Get me a plate."}[t.kind]
        lang, ok = "en", [i for i, k in enumerate(kinds) if k in fam]
    return {"category": cat, "lang": lang, "text": text, "ok": ok,
            # with two or more right answers, asking "which one?" is also fine
            "ask_ok": len(ok) != 1}


# ----------------------------------------------------------------------------------------------- scan


def colour_of(img, box) -> str:
    import cv2

    x0, y0, x1, y1 = box
    cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * 0.25, (y1 - y0) * 0.25
    crop = img[int(max(cy - hh, 0)):int(cy + hh) + 1, int(max(cx - hw, 0)):int(cx + hw) + 1]
    if crop.size == 0:
        return "unknown"
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    sat = hsv[(hsv[:, 1] > 90) & (hsv[:, 2] > 50)]
    if len(sat) < 0.15 * len(hsv):
        return "white or grey"
    votes = {c: sum(((sat[:, 0] >= lo) & (sat[:, 0] <= hi)).sum() for lo, hi in rs) for c, rs in HSV_RANGES.items()}
    return max(votes, key=votes.get)


def scan_scene(seed: int, detector, pic_dir: Path | None = None) -> dict:
    """Start-up scan like kitchen.trial, but keep everything seen: merged into objects with labels/scores/colour/size."""
    from retarget.find import locate

    rng = np.random.default_rng(seed)
    ask = kt.KINDS[seed % len(kt.KINDS)]
    objs, box, light, wood = kt.make_scene(rng, ask, "normal")
    sim = pb.Sim((objs, box, light, wood), seed)
    cam = sim.intrinsics()
    raw, pics = [], []
    for k, (rad, a) in enumerate((r, a) for r, angs in pb.STARTUP_SCAN for a in angs):
        sim.look_from(rad * np.array([math.cos(math.radians(a)), math.sin(math.radians(a))]))
        img = sim.picture()
        b2c = sim.base_to_cam()
        h_img, w_img = img.shape[:2]
        for d in detector.find(img, NAMES, min_score=0.2):
            x0, y0, x1, y1 = d.box
            if x0 < 3 or y0 < 3 or x1 > w_img - 3 or y1 > h_img - 3:
                continue  # cut off by the picture edge: position and size unreliable, the next view sees it whole
            c, size, *_ = locate(d.box, cam, b2c, 0.0, kt.ASSUMED_H.get(d.label, 0.06))
            raw.append({"view": k, "label": d.label, "score": round(d.score, 3), "box": [round(v, 1) for v in d.box],
                        "xy": [float(c[0]), float(c[1])], "width_mm": round(max(size[0], size[1])), "colour": colour_of(img, d.box)})
        pics.append(img)
    seen = merge(raw, objs)
    if pic_dir is not None:
        save_board(pics, seen, pic_dir / f"{seed}.jpg")
    req = make_request(seed, objs)
    return {"seed": seed, "objects": [{"kind": o.kind, "colour": o.colour or TRUE_COLOUR[o.kind],
                                       "xy_mm": [round(v * 1000) for v in o.xy]} for o in objs],
            "raw": raw, "seen": seen, "request": req}


def merge(raw: list[dict], objs) -> list[dict]:
    """Detections from all scan views -> one entry per thing on the table. Two boxes are the same thing when their
    table positions are closer than half the wider one's width (a bowl's centre wanders more than a cup's)."""
    groups: list[list[dict]] = []
    for d in sorted(raw, key=lambda d: -d["score"]):
        for g in groups:
            c = np.mean([e["xy"] for e in g], 0)
            w = max(d["width_mm"], float(np.median([e["width_mm"] for e in g]))) / 1000
            if math.dist(d["xy"], c) < max(0.06, 0.5 * w):
                g.append(d)
                break
        else:
            groups.append([d])
    # one weak sighting is usually a false box (the arm's shadow, the table edge)
    groups = [g for g in groups if len({e["view"] for e in g}) >= 2 or g[0]["score"] >= 0.4]
    groups = [g for g in groups if np.median([e["width_mm"] for e in g]) <= 400]
    seen = []
    for i, g in enumerate(groups):
        labels: dict = {}
        for e in g:
            labels[e["label"]] = max(labels.get(e["label"], 0), e["score"])
        cols = [e["colour"] for e in g]
        xy = np.mean([e["xy"] for e in g], 0)
        gap = [math.dist(xy, o.xy) - o.r for o in objs]  # distance to the object's edge (a plate is 26 cm wide)
        truth = int(np.argmin(gap))
        if gap[truth] > 0.03:
            truth = -1  # nothing real there (a false box, or the arm)
        seen.append({"id": i + 1, "labels": dict(sorted(labels.items(), key=lambda kv: -kv[1])),
                     "colour": max(set(cols), key=cols.count), "width_mm": int(np.median([e["width_mm"] for e in g])),
                     "xy_mm": [round(v * 1000) for v in xy], "dist_cm": round(float(np.hypot(*xy)) * 100),
                     "n_views": len({e["view"] for e in g}), "truth": truth,
                     "best_view": g[0]["view"], "best_box": g[0]["box"]})
    return seen


def save_board(pics, seen, path: Path):
    """The scan pictures that show something, side by side, each object's best box drawn with its number."""
    import cv2

    use = sorted({s["best_view"] for s in seen}) or [0]
    tiles = []
    for v in use:
        im = cv2.resize(pics[v], (320, 240))
        sx = 320 / pics[v].shape[1]
        for s in seen:
            if s["best_view"] == v:
                x0, y0, x1, y1 = (int(c * sx) for c in s["best_box"])
                cv2.rectangle(im, (x0, y0), (x1, y1), (255, 255, 255), 2)
                cv2.putText(im, str(s["id"]), (x0 + 3, y0 + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4)
                cv2.putText(im, str(s["id"]), (x0 + 3, y0 + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        tiles.append(im)
    while len(tiles) % 2:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[i:i + 2]) for i in range(0, len(tiles), 2)]
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])


# ----------------------------------------------------------------------------------------------- brains


def plain(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in t if not unicodedata.combining(c)))


# rule words (en / nl / pt) -> kind; the same idea as so101_sim.kimmy, extended to the kitchen objects
KIND_WORDS = {"mug": "mug", "mok": "mug", "caneca": "mug", "cup": "cup", "beker": "cup", "kop": "cup", "copo": "cup",
              "chavena": "cup", "bowl": "bowl", "kom": "bowl", "taca": "bowl", "tigela": "bowl", "plate": "plate",
              "bord": "plate", "prato": "plate", "banana": "banana", "banaan": "banana", "apple": "apple",
              "appel": "apple", "maca": "apple"}  # fmt: skip
COLOUR_WORDS = {"red": "red", "rood": "red", "rode": "red", "vermelho": "red", "vermelha": "red", "yellow": "yellow",
                "geel": "yellow", "gele": "yellow", "amarelo": "yellow", "amarela": "yellow", "blue": "blue",
                "blauw": "blue", "blauwe": "blue", "azul": "blue", "green": "green", "groen": "green", "verde": "green"}  # fmt: skip


def top_label(s: dict) -> str:
    """Rule label: the best-scoring name whose size fits (the round 3 size check), else the best score."""
    for lab in s["labels"]:
        if kt.fits(lab, s["width_mm"]):
            return lab
    return next(iter(s["labels"]))


class Rules:
    name = "rules"

    def decide(self, req: dict, seen: list[dict], board: Path | None = None) -> dict:
        words = plain(req["text"]).split()
        kind = next((KIND_WORDS[w] for w in words if w in KIND_WORDS), None)
        colour = next((COLOUR_WORDS[w] for w in words if w in COLOUR_WORDS), None)
        if kind is None:
            return {"action": "ask", "say": "Sorry, which object do you mean?", "why": "no object word", "clear": False}
        fits = [s for s in seen if top_label(s) == kind or (kind in DRINK and top_label(s) in DRINK)]
        if colour:
            fits = [s for s in fits if s["colour"] == colour] or fits
        if not fits:
            return {"action": "not_here", "say": f"I can't see a {kind}.", "clear": True}
        best = max(fits, key=lambda s: s["labels"].get(kind, max(s["labels"].values())))
        return {"action": "pick", "id": best["id"], "clear": len(fits) == 1}


SYSTEM = """You are Kimmy, a robot arm that helps a person who cannot use their arms. You decide what to pick up.
You get the person's request (English, Dutch or Portuguese) and a numbered list of objects your camera saw on the table.
The camera's labels can be wrong: a bowl is often called "cup"; use the size to check (cup 45-115 mm wide, mug 55-135, apple 50-105, bowl 120-220, plate 190-330, banana long and yellow).
If an object's size and colour fit what was asked, it counts even when the camera's first label is another name.
Answer with ONE line of JSON and nothing else:
{"action": "pick", "id": N}  when one object clearly fits the request (if several fit equally, e.g. "a piece of fruit", pick any one of them);
{"action": "ask", "say": "..."}  when two or more different objects fit and the person would care which (e.g. "the red one" with several red things), or the request is unclear;
{"action": "not_here", "say": "..."}  when nothing on the table fits.
Write "say" in the person's language."""


def describe(seen: list[dict]) -> str:
    lines = []
    for s in seen:
        labs = ", ".join(f"{k} {v:.2f}" for k, v in s["labels"].items())
        lines.append(f'{s["id"]}: camera says {labs}; colour {s["colour"]}; about {s["width_mm"]} mm wide; '
                     f'{s["dist_cm"]} cm from me')
    return "\n".join(lines) or "(nothing seen)"


def parse(text: str, seen: list[dict]) -> dict:
    m = re.search(r"\{.*?\}", text, re.DOTALL)
    try:
        d = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        d = {}
    act = d.get("action")
    if act == "pick":
        try:
            i = int(d.get("id"))
        except (TypeError, ValueError):
            i = -1
        if any(s["id"] == i for s in seen):
            return {"action": "pick", "id": i}
        act = "ask"  # picked a number that isn't on the list: treat as unsure
    if act in ("ask", "not_here"):
        return {"action": act, "say": str(d.get("say", ""))[:200]}
    return {"action": "ask", "say": "", "why": "could not read the answer: " + text[:80]}


class ServerBrain:
    """Any OpenAI-style chat server: llama.cpp's llama-server (what the Jetson would run, CUDA + Q4/Q8 GGUF) or,
    later, a cloud model. vision=True also sends the scan pictures with numbered boxes (needs a VL model + mmproj)."""

    def __init__(self, url: str = "http://127.0.0.1:8080", vision: bool = False, label: str = ""):
        self.url, self.vision = url.rstrip("/") + "/v1/chat/completions", vision
        self.name = ("vlm:" if vision else "llm:") + (label or "local")

    def decide(self, req: dict, seen: list[dict], board: Path | None = None) -> dict:
        import base64
        import urllib.request

        text = f'Request: "{req["text"]}"\nObjects seen:\n{describe(seen)}'
        if self.vision and board is not None and board.exists():
            b64 = base64.b64encode(board.read_bytes()).decode()
            user = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    {"type": "text", "text": "The picture shows your camera views with the numbered boxes.\n" + text}]
        else:
            user = text
        body = {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
                "temperature": 0, "max_tokens": 80, "chat_template_kwargs": {"enable_thinking": False}}
        rq = urllib.request.Request(self.url, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(rq, timeout=600) as r:
            out = json.loads(r.read())
        msg = out["choices"][0]["message"]["content"] or ""
        d = parse(msg, seen)
        d["raw"] = msg.strip()[:200]
        d["tokens_in"] = out.get("usage", {}).get("prompt_tokens")
        return d


class ClaudeBrain:
    """Cloud model (Claude API, official SDK). NOT RUN YET: needs an API key and Ricardo's yes to the cost.
    pictures=False sends only the text list (privacy rule PR-02: nothing seen or heard leaves the arm);
    pictures=True also sends the scan pictures, which for a real user means room pictures leave the home (consent,
    DPIA, EU region, no retention: docs/compliance/privacy-and-ai-law.md)."""

    def __init__(self, model: str = "claude-haiku-5-5", pictures: bool = False):
        import anthropic

        self.client, self.model, self.pictures = anthropic.Anthropic(), model, pictures
        self.name = f"cloud:{model}:{'pictures' if pictures else 'text'}"

    def decide(self, req: dict, seen: list[dict], board: Path | None = None) -> dict:
        import base64

        content = []
        if self.pictures and board is not None and board.exists():
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                        "data": base64.standard_b64encode(board.read_bytes()).decode()}})
        content.append({"type": "text", "text": f'Request: "{req["text"]}"\nObjects seen:\n{describe(seen)}'})
        r = self.client.messages.create(model=self.model, max_tokens=1024, system=SYSTEM, output_config={"effort": "low"},
                                        messages=[{"role": "user", "content": content}])
        text = "".join(b.text for b in r.content if b.type == "text")
        d = parse(text, seen)
        d.update(raw=text.strip()[:200], tokens_in=r.usage.input_tokens, tokens_out=r.usage.output_tokens)
        return d


class Hybrid:
    """Ricardo's rule: known job -> rules (instant, trained skills); the AI only when the rules don't understand
    the request (no object word they know)."""

    def __init__(self, ai):
        self.rules, self.ai = Rules(), ai
        self.name = "hybrid:" + ai.name

    def decide(self, req, seen, board=None):
        r = self.rules.decide(req, seen)
        if r.get("why") != "no object word":
            return {**r, "by": "rules"}
        return {**self.ai.decide(req, seen, board), "by": "ai"}


# ----------------------------------------------------------------------------------------------- scoring


def score(scene: dict, d: dict) -> str:
    req = scene["request"]
    ok = set(req["ok"])
    visible = {s["truth"] for s in scene["seen"]} & ok
    if d["action"] == "pick":
        t = next(s["truth"] for s in scene["seen"] if s["id"] == d["id"])
        return "right" if t in ok else "wrong object"
    if not ok:
        return "right (not here)" if d["action"] == "not_here" else "right (asked)"
    if not visible:
        return "camera missed it"  # nobody could pick it; not the brain's fault
    if d["action"] == "ask":
        return "right (asked)" if req["ask_ok"] else "needless question"
    return "said not here, but it is"


def judged(lines):
    good = lambda r: r["score"].startswith("right")
    out = {"n": len(lines), "good_pct": round(100 * sum(map(good, lines)) / len(lines), 1)}
    out["outcomes"] = {}
    for r in lines:
        out["outcomes"][r["score"]] = out["outcomes"].get(r["score"], 0) + 1
    out["by_category"] = {c: f'{sum(good(r) for r in lines if r["category"] == c)}/{sum(r["category"] == c for r in lines)}'
                          for c in CATEGORIES}
    sec = [r["seconds"] for r in lines]
    out["seconds_median"] = round(float(np.median(sec)), 2)
    if any("by" in r for r in lines):
        out["ai_share_pct"] = round(100 * sum(r.get("by") == "ai" for r in lines) / len(lines), 1)
    return out


def compare(files: list[Path]) -> dict:
    """Rules, each model alone, and each model as the hybrid's helper (rules when they know the object word, the
    model's own answer otherwise; temperature 0 gives the same answer as a live hybrid run), on the seeds all files
    share. Pick files (pick-*.jsonl) are summarised separately: lifted out of all requests."""
    judge = {f.stem: {r["seed"]: r for r in load(f)} for f in files if not f.stem.startswith("pick-")}
    picks = {f.stem: load(f) for f in files if f.stem.startswith("pick-")}
    out: dict = {}
    if judge:
        seeds = sorted(set.intersection(*(set(v) for v in judge.values())))
        rules = judge.get("rules")
        out["tables"] = len(seeds)
        for name, rows in judge.items():
            variants = {name: [rows[s] for s in seeds]}
            if rules is not None and name != "rules" and not name.startswith("hybrid"):
                variants["hybrid+" + name] = [rules[s] if rules[s].get("why") != "no object word" else rows[s] for s in seeds]
            for v, lines in variants.items():
                j = judged(lines)
                out[v] = {"good_pct": j["good_pct"], "right_pick": j["outcomes"].get("right", 0),
                          "wrong_pick": j["outcomes"].get("wrong object", 0),
                          "needless_question": j["outcomes"].get("needless question", 0),
                          "said_not_here_wrongly": j["outcomes"].get("said not here, but it is", 0),
                          "by_category": j["by_category"], "seconds_median_ai": j["seconds_median"]}
    for name, rows in picks.items():
        n = len(rows)
        lifted = sum(r["result"] == "success" for r in rows)
        out[name] = {"requests": n, "lifted": lifted, "lifted_pct": round(100 * lifted / n, 1),
                     "picks_tried": sum(r["action"] == "pick" for r in rows),
                     "wrong_object": sum(r.get("reason") == "wrong object" for r in rows),
                     "no_pick_right_call": sum(r["result"] == "no pick" and r["right_call"] for r in rows),
                     "no_pick_but_should": sum(r["result"] == "no pick" and not r["right_call"] for r in rows)}
    return out


# ----------------------------------------------------------------------------------------------- closed loop


def pick_from_decision(scene: dict, d: dict, detector) -> dict:
    """Full MuJoCo pick starting from the brain's chosen object (its scan position and best label)."""
    seed = scene["seed"]
    base = {"seed": seed, "category": scene["request"]["category"], "action": d["action"]}
    if d["action"] != "pick":
        ok = scene["request"]["ok"]
        return {**base, "result": "no pick", "right_call": not ok or scene["request"]["ask_ok"]}
    s = next(s for s in scene["seen"] if s["id"] == d["id"])
    if s["truth"] != 0:
        return {**base, "result": "fail" if s["truth"] not in scene["request"]["ok"] else "other right object (not simulated)",
                "reason": "wrong object" if s["truth"] not in scene["request"]["ok"] else ""}
    r = kt.trial(seed, detector, start_xy=np.array(s["xy_mm"]) / 1000)
    return {**base, **{k: r.get(k) for k in ("result", "reason", "grip", "err2_mm")}}


# ----------------------------------------------------------------------------------------------- main


def load(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def setup_sim(cad: Path | None):
    pb.use_cad(cad)
    pb.scene_xml = kt.scene_xml
    pb.LOOK_PITCH = math.radians(-45)
    kt.SMART_PICK, kt.LIFT_V = True, 0.03
    kt.use_grip(Path(__file__).with_name("grip_r3.json"))
    return pb.make_detector("omdet")


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m robotonic_sim decide", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("scan", "judge", "pick", "report", "compare"))
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--start-seed", type=int, default=1000)
    ap.add_argument("--scenes", type=Path, help="scan output (judge/pick) or count with scan: --count")
    ap.add_argument("--count", type=int, default=150)
    ap.add_argument("--brain", choices=("rules", "llm", "vlm", "hybrid", "cloud-text", "cloud-pictures"), default="rules")
    ap.add_argument("--ai", choices=("llm", "vlm", "cloud-text", "cloud-pictures"), default="llm")
    ap.add_argument("--url", default="http://127.0.0.1:8080", help="llama-server (or other OpenAI-style) address")
    ap.add_argument("--model", help="label for the results, e.g. qwen3-1.7b-q8")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--decisions", type=Path)
    ap.add_argument("--cad", type=Path, default=Path("cad/sim-export-v7.5"))
    ap.add_argument("--out", type=Path, default=Path("decide.jsonl"))
    a = ap.parse_args(argv)

    if a.step == "compare":
        print(json.dumps(compare(a.files), indent=1))
        return 0
    if a.step == "report":
        for f in a.files:
            print(f.name, json.dumps(judged(load(f)), indent=1))
        return 0
    if a.step == "scan":
        det = setup_sim(a.cad)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        done = {r["seed"] for r in load(a.out)} if a.out.exists() else set()
        with a.out.open("a") as fh:
            for s in range(a.start_seed, a.start_seed + a.count):
                if s in done:
                    continue
                r = scan_scene(s, det, a.out.parent / "boards")
                fh.write(json.dumps(r) + "\n")
                fh.flush()
                print(s, r["request"]["category"], len(r["seen"]), "seen", flush=True)
        return 0
    scenes = load(a.scenes)[: a.limit]
    if a.step == "judge":
        mk = {"llm": lambda: ServerBrain(a.url, False, a.model or ""), "vlm": lambda: ServerBrain(a.url, True, a.model or ""),
              "cloud-text": lambda: ClaudeBrain(a.model or "claude-haiku-5-5", False),
              "cloud-pictures": lambda: ClaudeBrain(a.model or "claude-haiku-5-5", True)}
        brain = Rules() if a.brain == "rules" else Hybrid(mk[a.ai]()) if a.brain == "hybrid" else mk[a.brain]()
        done = {r["seed"] for r in load(a.out)} if a.out.exists() else set()
        with a.out.open("a") as fh:
            for sc in scenes:
                if sc["seed"] in done:
                    continue
                t0 = time.perf_counter()
                d = brain.decide(sc["request"], sc["seen"], a.scenes.parent / "boards" / f'{sc["seed"]}.jpg')
                row = {"seed": sc["seed"], "brain": brain.name, "category": sc["request"]["category"],
                       "text": sc["request"]["text"], **d, "seconds": round(time.perf_counter() - t0, 2)}
                row["score"] = score(sc, d)
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                fh.flush()
                print(sc["seed"], row["category"], d["action"], d.get("id", ""), "->", row["score"], f'{row["seconds"]}s', flush=True)
        print(json.dumps(judged(load(a.out)), indent=1))
        return 0
    det = setup_sim(a.cad)
    dec = {r["seed"]: r for r in load(a.decisions)}
    with a.out.open("a") as fh:
        for sc in scenes:
            if sc["seed"] not in dec:
                continue
            r = pick_from_decision(sc, dec[sc["seed"]], det)
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            print(sc["seed"], r["category"], r["action"], r["result"], r.get("reason", ""), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
