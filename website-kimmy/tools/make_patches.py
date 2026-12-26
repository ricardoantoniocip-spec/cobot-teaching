"""Writes app/patches.json: what changed in public/ since the version of the free app that is online now.

    python tools/make_patches.py FOLDER_WITH_THE_ONLINE_FILES      (app.js, speech.js, ears.js and style.css, downloaded from the app's address)

The Space builds the app from the files that are online plus these changes, so a small change doesn't need the big files again."""
import difflib, hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
out, sums = [], {}
for name in ("app.js", "speech.js", "ears.js", "style.css"):
    was, now = (Path(p, name).read_text() for p in (sys.argv[1], ROOT / "public"))
    was = re.sub(r"\nkimmyApp\(\{.*\}\);(?=\n\}\)\(\);)", "", was)          # build.mjs adds this line itself
    sums[name] = hashlib.sha256(now.encode()).hexdigest()
    a, b = (re.findall(r"\s+|[^\s\"]+|\"", t) for t in (was, now))
    pos_a, pos_b = [0], [0]
    for x in a: pos_a.append(pos_a[-1] + len(x))
    for x in b: pos_b.append(pos_b[-1] + len(x))
    spots = [[pos_a[i], pos_a[j], pos_b[k], pos_b[l]] for op, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal"]
    joined = []
    for s in spots:                                                        # changes close together become one
        if joined and s[0] - joined[-1][1] < 60:
            joined[-1][1], joined[-1][3] = s[1], s[3]
        else:
            joined.append(s)
    text = was
    for i, j, k, l in joined:
        n = 12
        while was.count(was[max(0, i - n) : j + n]) != 1 or text.count(was[max(0, i - n) : j + n]) != 1:
            n += 8
            if n > 400: raise SystemExit("no unique spot near: " + was[i : i + 80])
        pair = [was[max(0, i - n) : j + n], was[max(0, i - n) : i] + now[k:l] + was[j : j + n]]
        out.append([name, *pair])
        text = text.replace(*pair)
    assert text == now, name
(ROOT / "app/patches.json").write_text('{ "sums":' + json.dumps(sums) + ',\n"changes":[\n' + ",\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n]}\n")
print(len(out), "changes,", (ROOT / "app/patches.json").stat().st_size, "bytes")
