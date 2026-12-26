"""T7 after the paid hour, on a CPU: run OmDet-Turbo on the wrist camera pictures (Isaac's ray-traced ones and
MuJoCo's of the same shots) and measure how often the asked cup is found and how far off its position is.

    cd product/sim && python isaac/detect_pictures.py BUNDLE_DIR PICTURE_DIR [--detector omdet|colour]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "teach"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle", type=Path)
    ap.add_argument("pictures", type=Path)
    ap.add_argument("--detector", default="omdet")
    a = ap.parse_args(argv)
    import cv2
    from retarget.find import find_object

    from robotonic_sim.pickbench import CUP_H_ASSUMED, make_detector

    det = make_detector(a.detector)
    shots = json.loads((a.bundle / "tasks" / "camera_shots.json").read_text())
    rows = []
    for s in shots:
        p = a.pictures / f"{s['name']}.png"
        if not p.exists():
            continue
        img = cv2.imread(str(p))
        cam = SimpleNamespace(matrix=np.array(s["intrinsics"]), dist=np.zeros(5))
        name = f"{s['cups'][0]['colour']} cup"
        f, _ = find_object(img, name, det, cam=cam, base_to_cam=np.array(s["base_to_cam"]), height_m=CUP_H_ASSUMED,
                           cross_check=False)
        truth = np.array(s["cups"][0]["xy"])
        err = None
        right = None
        if f is not None and f.xyz_mm is not None:
            est = np.array(f.xyz_mm[:2]) / 1000
            err = round(float(np.linalg.norm(est - truth)) * 1000, 1)
            near = int(np.argmin([np.linalg.norm(est - np.array(c["xy"])) for c in s["cups"]]))
            right = near == 0
        rows.append({"shot": s["name"], "ask": name, "found": err is not None, "right_cup": right, "err_mm": err,
                     "n_cups": len(s["cups"])})
    found = [r for r in rows if r["found"]]
    errs = sorted(r["err_mm"] for r in found if r["right_cup"])
    out = {"pictures": str(a.pictures), "n": len(rows), "found": len(found),
           "right_cup": sum(bool(r["right_cup"]) for r in found),
           "err_median_mm": errs[len(errs) // 2] if errs else None,
           "err_p90_mm": errs[int(len(errs) * 0.9)] if errs else None, "rows": rows}
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
    (a.pictures / f"detections_{a.detector}.json").write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
