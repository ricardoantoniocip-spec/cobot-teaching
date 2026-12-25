"""Redesigned Robotonic arm. Run from product/sim:  python -m robotonic_sim <command>

  (all commands use the CAD export in arm-full-cad/sim-export if found; --cad DIR picks another, --standin the boxes)

  export DIR        write robotonic_arm.urdf (Isaac Sim, fast IK) and robotonic_arm.xml (MuJoCo) into DIR
  view              open the MuJoCo viewer with the arm and its servo sliders
  check             MuJoCo, URDF and the fast IK agree on where the hand is (should be < 0.1 mm)
  isaac-export      bundle for the one-hour Isaac Sim test (targets, scenes, MuJoCo results)
  lookrl            learn where the wrist camera takes its second look (policy search)
  griptrain         learn where/how to grip each kitchen object (cross-entropy search)
  aigrip            AI plans the grip for things it wasn't trained on (no name, only measurements)
  decide            AI against rules: what to pick, ask or say it isn't there (local LLM / VLM)
  kitchen           real objects (YCB mug, bowl, plate, banana, apple), a grip per object, hard scenes
  pickbench         cup picks with wrist camera + detector + IK + finger contact; success rates (--hours 4)
  jobs              care home jobs (cup, phone, remote, bottle, shelf, floor...): which work, which fail and why
  speed             "get my cup" -> mouth marker -> put back: time per move, what limits it, peak torques
"""

from __future__ import annotations

import sys
from pathlib import Path


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    from . import model
    from .speedtest import use_cad

    if cmd == "pickbench":
        from .pickbench import main as pb

        return pb(rest)
    if cmd == "aigrip":
        from .aigrip import main as ag

        return ag(rest)
    if cmd == "decide":
        from .decide import main as dm

        return dm(rest)
    if cmd == "kitchen":
        from .kitchen import main as km

        return km(rest)
    if cmd == "griptrain":
        from .griptrain import main as gt

        return gt(rest)
    if cmd == "widemug":
        from .widemug import main as wm

        return wm(rest)
    if cmd == "lookrl":
        from .lookrl import main as lr

        return lr(rest)
    if cmd == "jobs":
        from .jobs import main as jobs

        return jobs(rest)
    if cmd != "speed":  # speed has its own --cad / --standin
        standin = "--standin" in rest
        cad_dir = None
        if "--cad" in rest:
            i = rest.index("--cad")
            cad_dir = Path(rest[i + 1])
            del rest[i : i + 2]
        rest = [r for r in rest if r != "--standin"]
        print("model:", "CAD export" if use_cad(cad_dir, standin) else "box stand-in")

    if cmd == "isaac-export":
        from .isaac_export import main as ie

        return ie(rest)

    if cmd == "export":
        out = Path(rest[0] if rest else ".")
        out.mkdir(parents=True, exist_ok=True)
        import shutil

        for lk in model.LINKS + model.FINGER_LINKS:  # copy the meshes next to the files, relative paths
            if lk.mesh and Path(lk.mesh).is_absolute():
                (out / "meshes").mkdir(exist_ok=True)
                shutil.copy(lk.mesh, out / "meshes" / Path(lk.mesh).name)
                lk.mesh = f"meshes/{Path(lk.mesh).name}"
        (out / "robotonic_arm.urdf").write_text(model.to_urdf())
        (out / "robotonic_arm.xml").write_text(model.to_mjcf())
        print(f"wrote {out / 'robotonic_arm.urdf'} and {out / 'robotonic_arm.xml'}")
        return 0
    if cmd == "view":
        import mujoco
        import mujoco.viewer

        m = mujoco.MjModel.from_xml_string(model.to_mjcf())
        mujoco.viewer.launch(m)
        return 0
    if cmd == "check":
        from .check import check

        err = check()
        print(f"worst hand position difference MuJoCo vs fast IK: {err * 1000:.4f} mm")
        return 0 if err < 1e-4 else 1
    if cmd == "speed":
        from .speedtest import main as speed

        return speed(rest)
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
