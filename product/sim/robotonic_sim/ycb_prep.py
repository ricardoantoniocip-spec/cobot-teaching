"""Prepare YCB objects (mug, bowl, plate, banana, apple) for both simulators.

Downloads the Google 16k scans from the YCB benchmark site, keeps a lighter textured mesh for pictures and
splits the shape into convex pieces (CoACD) for contact, so MuJoCo and Isaac Sim touch the same shapes.
Output: assets/ycb/<name>.npz (+ <name>.png texture). YCB models: CC BY 4.0, Calli et al., ycbbenchmarks.com.

    pip install trimesh coacd fast-simplification
    python -m robotonic_sim.ycb_prep
"""

from __future__ import annotations

import io
import sys
import tarfile
import urllib.request
from pathlib import Path

import numpy as np

OBJECTS = {"mug": "025_mug", "bowl": "024_bowl", "plate": "029_plate", "banana": "011_banana", "apple": "013_apple"}
MASS_KG = {"mug": 0.30, "bowl": 0.15, "plate": 0.28, "banana": 0.12, "apple": 0.17}  # mug with a bit of coffee
URL = "https://ycb-benchmarks.s3.amazonaws.com/data/google/{}_google_16k.tgz"
OUT = Path(__file__).resolve().parents[1] / "assets" / "ycb"


def prep(name: str, code: str, faces: int = 0) -> dict:
    import coacd
    import trimesh

    raw = urllib.request.urlopen(URL.format(code), timeout=120).read()
    tmp = Path("/tmp/ycb_prep") / code
    tmp.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        t.extractall(tmp, filter="data")
    d = tmp / code / "google_16k"
    m = trimesh.load(d / "textured.obj", force="mesh", process=False)
    # object frame: centred in x/y, resting on z = 0, as the scan lies on the table
    lo, hi = m.bounds
    shift = np.array([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    v = np.asarray(m.vertices) + shift
    f = np.asarray(m.faces)
    uv = np.asarray(m.visual.uv)
    if faces and len(f) > faces:  # lighter picture mesh (scrambles the texture: off by default); keep uv by simplifying per vertex attributes
        import fast_simplification

        v2, f2, collapses = fast_simplification.simplify(v, f, target_count=faces, return_collapses=True)
        _, _, mapping = fast_simplification.replay_simplification(v, f, collapses)
        keep = np.zeros(len(v2), int)
        keep[mapping] = np.arange(len(v))  # some original vertex for each kept vertex
        v, f, uv = v2, f2, uv[keep]
    parts = coacd.run_coacd(coacd.Mesh(np.asarray(m.vertices) + shift, np.asarray(m.faces)), threshold=0.04,
                            max_convex_hull=16, preprocess_resolution=40)
    hulls = [np.asarray(p[0], np.float32) for p in parts]
    from PIL import Image

    Image.open(d / "texture_map.png").convert("RGB").resize((512, 512), Image.LANCZOS).save(OUT / f"{name}.png")
    np.savez_compressed(OUT / f"{name}.npz", v=v.astype(np.float32), f=f.astype(np.int32), uv=uv.astype(np.float32),
                        hull_n=np.array([len(h) for h in hulls]), hull_v=np.concatenate(hulls), mass=MASS_KG[name])
    size = v.max(0) - v.min(0)
    return {"name": name, "faces": len(f), "hulls": len(hulls), "size_mm": np.round(size * 1000).tolist()}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, code in OBJECTS.items():
        print(prep(name, code), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
