"""Bundle for the one-hour Isaac Sim test (see product/sim/isaac/TEST_PLAN.md).

Everything that needs no graphics card is done here, before the paid hour: the URDF and meshes, the joint
targets of every test move (planned with the same fast IK and timing as MuJoCo), the scenes, and MuJoCo's own
results to compare with. Isaac Sim then only replays the targets with its own physics and renders the camera.

    python -m robotonic_sim isaac-export OUT_DIR [--picks 40] [--shots 60]
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path

import numpy as np

from . import model, speedtest
from .speedtest import CTRL_HZ


def _ticks(segs) -> list[list[float]]:
    return [[round(float(v), 6) for v in q] for _, ticks, _ in segs for q in ticks]


def _fk(ik, rows) -> list[list[float]]:
    return [[round(float(v), 5) for v in ik.fk(list(q[:5]))] for q in rows]


def speed_task(ik) -> dict:
    """T3/T4: cup to mouth with 1 kg, the whole planned cycle."""
    segs = speedtest.plan(ik)
    ref = speedtest._run(1.0, None, segs=segs)
    rows = _ticks(segs)
    return {"name": "cup_to_mouth_1kg", "payload_kg": 1.0, "hz": CTRL_HZ, "targets": rows, "tool_plan": _fk(ik, rows),
            "segments": [{"move": l, "ticks": len(t)} for l, t, _ in segs], "mujoco": ref}


def hold_task(ik) -> dict:
    """T3: from upright, move out to full reach at shoulder height with 1 kg and hold 5 s (worst case)."""
    move, _ = speedtest.joint_move(ik, np.zeros(5), (0.52, 0.0, 0.43))
    segs = [("move out", move, ""), ("hold stretched", [move[-1]] * (5 * CTRL_HZ), "")]
    ref = speedtest._run(1.0, None, segs=segs)
    rows = _ticks(segs)
    return {"name": "stretched_hold_1kg", "payload_kg": 1.0, "hz": CTRL_HZ, "targets": rows, "tool_plan": _fk(ik, rows),
            "segments": [{"move": l, "ticks": len(t)} for l, t, _ in segs], "mujoco": ref}


def sweep_task() -> dict:
    """T2: each joint end to end at its speed cap, the others at a safe pose; looks for self-collision."""
    rows = []
    home = [0.0, 0.3, -1.2, 0.6, 0.0]
    for i, j in enumerate(model.JOINTS):
        lo, hi = math.radians(j.limit_deg[0]) * 0.98, math.radians(j.limit_deg[1]) * 0.98
        v = math.radians(j.speed_deg_s)
        for a, b in ((home[i], lo), (lo, hi), (hi, home[i])):
            n = max(int(abs(b - a) / v * CTRL_HZ), 2)
            for k in range(1, n + 1):
                q = list(home)
                q[i] = a + (b - a) * k / n
                rows.append([round(x, 6) for x in q])
    return {"name": "joint_sweep", "payload_kg": 0.0, "hz": CTRL_HZ, "targets": rows,
            "limits_deg": {j.name: list(j.limit_deg) for j in model.JOINTS}}


def job_tasks(ik) -> list[dict]:
    """T8: the 8 care home jobs (v7.2 arm), same plans as `robotonic_sim jobs`."""
    from . import jobs

    out = []
    for job in jobs.JOBS:
        segs, problems = jobs.plan_job(ik, job)
        ref = jobs.run_job(job)
        rows = _ticks(segs)
        out.append({"name": f"job_{job.key}", "title": job.title, "payload_kg": job.mass_kg, "hz": CTRL_HZ,
                    "targets": rows, "tool_plan": _fk(ik, rows), "mujoco": ref})
    return out


def pick_tasks(n: int, start_seed: int = 500000) -> list[dict]:
    """T6: cup picks. MuJoCo runs the whole trial (camera, OmDet stand-in, IK); we keep the arm's targets from the
    last look pose onwards, the cups, and MuJoCo's result. Isaac replays the same targets with PhysX contact."""
    from . import pickbench

    det = pickbench.make_detector("colour")  # targets only; the camera test is T7
    pickbench.PLANNER.update(pickbench.V2_PLANNER)  # sprint 2: flatter grips first, -45 deg last
    out = []
    orig_step, orig_tp, orig_tpk = pickbench.Sim.step, pickbench.Sim._teleport, pickbench.Sim._teleport_keep_cups
    for seed in range(start_seed, start_seed + n):
        log: dict = {"rows": [], "start": None}

        def step(self, k=1, _log=log):
            for _ in range(k):
                orig_step(self, 1)
                self._mjn = getattr(self, "_mjn", 0) + 1
                if self._mjn % self.substeps == 0:
                    _log["rows"].append([round(float(v), 6) for v in self.d.ctrl[:6]])

        def tp(self, q, _log=log, _f=orig_tp):
            _f(self, q)
            _log["rows"].clear()
            _log["start"] = [round(float(v), 6) for v in list(q) + [self.grip]]

        def tpk(self, q, _log=log, _f=orig_tpk):
            _f(self, q)
            _log["rows"].clear()
            _log["start"] = [round(float(v), 6) for v in list(q) + [self.grip]]

        pickbench.Sim.step, pickbench.Sim._teleport, pickbench.Sim._teleport_keep_cups = step, tp, tpk
        try:
            rng = np.random.default_rng(seed)
            cups, box, light, wood = pickbench.make_scene(rng)
            res = pickbench.trial(seed, det)
        finally:
            pickbench.Sim.step, pickbench.Sim._teleport, pickbench.Sim._teleport_keep_cups = orig_step, orig_tp, orig_tpk
        if not res.get("ik_ok"):
            continue  # nothing physical to replay
        out.append({"name": f"pick_{seed}", "seed": seed, "hz": CTRL_HZ, "start": log["start"], "targets": log["rows"],
                    "cups": [{"colour": c.colour, "xy": list(c.xy), "r": c.r, "h": c.h, "mass": c.mass} for c in cups],
                    "box": list(box) if box else None, "mujoco": res})
    return out


def camera_shots(n: int, start_seed: int = 600000) -> list[dict]:
    """T7: wrist camera poses over random tables. Isaac renders them ray-traced; OmDet runs on the pictures later
    (on a CPU, after the paid hour). MuJoCo's own picture of each shot is saved too, for the same detector."""
    import cv2

    from . import pickbench

    shots = []
    for seed in range(start_seed, start_seed + n):
        rng = np.random.default_rng(seed)
        scene = pickbench.make_scene(rng)
        cups, box, light, wood = scene
        sim = pickbench.Sim(scene, seed)
        xy = np.array(cups[0].xy) + rng.normal(0, 0.01, 2)  # second-look pose above the asked cup
        q = sim.look_from(xy)
        shots.append({"name": f"shot_{seed}", "seed": seed, "q": [float(v) for v in q], "grip": float(sim.grip),
                      "base_to_cam": sim.base_to_cam().tolist(), "intrinsics": sim.intrinsics().matrix.tolist(),
                      "width": pickbench.W, "height": pickbench.H, "fovy_deg": pickbench.FOVY,
                      "light": list(light), "wood": list(wood), "box": list(box) if box else None,
                      "cups": [{"colour": c.colour, "xy": list(c.xy), "r": c.r, "h": c.h,
                                "rgb": list(pickbench.COLOURS[c.colour])} for c in cups],
                      "_img": sim.picture()})
    return shots


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="robotonic_sim isaac-export")
    ap.add_argument("out", type=Path)
    ap.add_argument("--picks", type=int, default=40)
    ap.add_argument("--shots", type=int, default=60)
    a = ap.parse_args(argv)
    import cv2

    out = a.out
    (out / "tasks").mkdir(parents=True, exist_ok=True)
    (out / "mujoco_pictures").mkdir(exist_ok=True)
    arm = out / "arm"
    arm.mkdir(exist_ok=True)
    meshes = arm / "meshes"
    meshes.mkdir(exist_ok=True)
    keep = {}
    for link in model.LINKS + model.FINGER_LINKS:
        if link.mesh:
            shutil.copy(link.mesh, meshes / Path(link.mesh).name)
            keep[link.name] = link.mesh
            link.mesh = f"meshes/{Path(link.mesh).name}"  # relative in the URDF
    (arm / "collision").mkdir(exist_ok=True)
    model.COLLISION_DIR = str(arm / "collision")
    try:
        (arm / "robotonic_arm.urdf").write_text(model.to_urdf())
        (arm / "robotonic_arm_1kg.urdf").write_text(model.to_urdf(payload_kg=1.0))
    finally:
        for link in model.LINKS + model.FINGER_LINKS:
            if link.name in keep:
                link.mesh = keep[link.name]
    ik = speedtest._ik()
    tasks = [sweep_task(), hold_task(ik), speed_task(ik)] + job_tasks(ik)
    spring, model.SHOULDER_SPRING_NM = model.SHOULDER_SPRING_NM, 0.0  # same hold without the balance spring (S1)
    try:
        t = hold_task(ik)
    finally:
        model.SHOULDER_SPRING_NM = spring
    t["name"] = "stretched_hold_1kg_nospring"
    tasks.append(t)
    for t in tasks:
        (out / "tasks" / f"{t['name']}.json").write_text(json.dumps(t, default=float))
    picks = pick_tasks(a.picks)
    (out / "tasks" / "picks.json").write_text(json.dumps(picks, default=float))
    shots = camera_shots(a.shots)
    for s in shots:
        cv2.imwrite(str(out / "mujoco_pictures" / f"{s['name']}.png"), s.pop("_img"))
    (out / "tasks" / "camera_shots.json").write_text(json.dumps(shots, default=float))
    meta = {"model": model.MODEL_NAME, "arm_mass_kg": round(model.total_mass(), 3), "ctrl_hz": CTRL_HZ,
            "joints": [{"name": j.name, "limit_deg": list(j.limit_deg), "speed_deg_s": j.speed_deg_s,
                        "torque_nm": j.torque_nm, "armature": j.armature,
                        "kp": j.torque_nm / math.radians(1.0),
                        "kv": 2.0 * math.sqrt(j.torque_nm / math.radians(1.0) * max(j.armature, 0.01)) * 2}
                       for j in model.JOINTS],
            "mujoco_timestep": 0.002, "tool_offset_in_hand": [model.TOOL_X, 0.0, -0.001], "payload_pos": list(model.PAYLOAD_POS),
            "shoulder_spring_nm": model.SHOULDER_SPRING_NM, "tool_link": "gripper_frame_link",
            "links_mass_kg": {l.name: l.mass for l in model.LINKS + model.FINGER_LINKS},
            "grip_open": float(__import__("robotonic_sim.pickbench", fromlist=["x"]).GRIP_OPEN),
            "grip_closed": float(__import__("robotonic_sim.pickbench", fromlist=["x"]).GRIP_CLOSED),
            "table_top_z": 0.0, "n_picks": len(picks), "n_shots": len(shots)}
    (out / "meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps({k: meta[k] for k in ("model", "arm_mass_kg", "n_picks", "n_shots")}), len(tasks), "tasks")
    return 0
