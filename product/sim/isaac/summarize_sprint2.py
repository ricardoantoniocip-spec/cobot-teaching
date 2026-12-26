"""Print a compact digest of sprint 2 results (results.json in the bucket) for comparison with MuJoCo.

    python summarize_sprint2.py /work/results/sprint2-sprint/results.json
Per test: counts, then one token per trial "seed:kind:result[:reason code]".
"""

import json
import sys

CODES = {"not found in scan": "NS", "lost on second look": "LL", "IK: no grip pose in reach": "IK",
         "detector picked the wrong cup": "WR", "detector picked the wrong object": "WR",
         "position error: fingers missed the cup": "MI", "cup knocked over by the fingers": "KO", "knocked over": "KO",
         "cup slipped out of the fingers": "SL", "fingers missed or slipped": "MS", "slipped while lifting": "SW",
         "cup tipped in the fingers": "TI", "tipped in the fingers": "TI"}

r = json.load(open(sys.argv[1]))
for k, v in r.items():
    if not isinstance(v, dict):
        print(k, v)
        continue
    rows = v.get("rows")
    head = {kk: vv for kk, vv in v.items() if kk not in ("rows", "trace")}
    if k.startswith(("S0", "S1", "S2")) or not rows:
        print(k, json.dumps(head, default=float)[:1500])
        continue
    print(k, "n", len(rows), "lifted", sum(x["result"] == "success" for x in rows), json.dumps(head.get("summary"), default=float)[:1200])
    toks = []
    for x in rows:
        t = f'{x["seed"]}:{x.get("kind", "c")[:2]}:{"OK" if x["result"] == "success" else CODES.get(x.get("reason"), "ER")}'
        if x.get("kind") == "mug" and x["result"] == "success":
            t += f':{x.get("tilt_max_lift_deg")}'
        toks.append(t)
    print(" ".join(toks))
