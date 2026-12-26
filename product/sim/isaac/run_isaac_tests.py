"""Isaac Sim test hour for the v7.2 arm (TEST_PLAN.md). Runs headless inside the Isaac Sim 6.3 container:

    /isaac-sim/python.sh run_isaac_tests.py --bundle /work/bundle --out /work/results [--smoke] [--only T6,T7]

The bundle comes from `python -m robotonic_sim isaac-export` (no graphics card needed). Every task writes its
result to results.json as soon as it ends, so a stopped job keeps what it did. Nothing here plans motion: Isaac
replays the same joint targets MuJoCo used, with its own physics (PhysX) and its own renderer (RTX).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--bundle", type=Path, required=True)
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--smoke", action="store_true", help="2-minute check: import, 1 s of physics, 1 picture")
ap.add_argument("--only", default="", help="comma list of T1..T8")
ap.add_argument("--picks", type=int, default=0, help="limit the number of cup picks (0 = all)")
ap.add_argument("--shots", type=int, default=0, help="limit the number of camera shots (0 = all)")
ap.add_argument("--subframes", type=int, default=16, help="path-tracing samples per picture")
args = ap.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
(args.out / "pictures").mkdir(exist_ok=True)
RESULTS = args.out / "results.json"
results = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
T_START = time.time()


def log(*a):
    msg = f"[{time.time() - T_START:7.1f}s] " + " ".join(str(x) for x in a)
    print(msg, flush=True)
    with open(args.out / "log.txt", "a") as f:
        f.write(msg + "\n")


def save(key, value):
    results[key] = value
    RESULTS.write_text(json.dumps(results, indent=1, default=float))


def want(t):
    return not args.only or t in args.only.split(",")


from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True, "renderer": "RayTracedLighting", "width": 640, "height": 360})
log("Isaac Sim started")

import numpy as np  # noqa: E402
import omni.kit.commands  # noqa: E402
import omni.usd  # noqa: E402
from pxr import Gf, PhysxSchema, Sdf, UsdGeom, UsdLux, UsdPhysics, UsdShade  # noqa: E402

try:  # Isaac Sim 5.x names
    from isaacsim.core.api import World
    from isaacsim.core.prims import SingleArticulation as Articulation
    from isaacsim.core.utils.types import ArticulationAction
    API = "isaacsim.core (5.x)"
except ImportError:  # 4.x names
    from omni.isaac.core import World
    from omni.isaac.core.articulations import Articulation
    from omni.isaac.core.utils.types import ArticulationAction
    API = "omni.isaac.core (4.x)"
log("API", API)

meta = json.loads((args.bundle / "meta.json").read_text())
HZ = meta["ctrl_hz"]
PHYS_HZ = 500  # same 2 ms step as MuJoCo
SUB = PHYS_HZ // HZ
ARM = [j["name"] for j in meta["joints"]]
RATED = np.array([j["torque_nm"] for j in meta["joints"]])
URDF = args.bundle / "arm" / "robotonic_arm_1kg.urdf"  # with a payload link; its mass is set per task


def tool_offset() -> np.ndarray:
    for j in ET.parse(URDF).getroot().iter("joint"):
        if j.get("name") == "tool":
            return np.array([float(v) for v in j.find("origin").get("xyz").split()])
    return np.array(meta["payload_pos"])


TOOL = tool_offset()

# ------------------------------------------------------------------ T1: import the arm

world = World(physics_dt=1.0 / PHYS_HZ, rendering_dt=1.0 / HZ, stage_units_in_meters=1.0)
stage = omni.usd.get_context().get_stage()
world.scene.add_default_ground_plane(z_position=-0.75)

t0 = time.time()
root = None
try:  # Isaac Sim 6.x importer: URDF -> USD file, then referenced into the stage
    from isaacsim.asset.importer.urdf import URDFImporter, URDFImporterConfig

    usd_file = "/tmp/robotonic_usd"  # local disk: loading from the mounted bucket is slow
    kw = dict(urdf_path=str(URDF), usd_path=usd_file, merge_mesh=False, allow_self_collision=True)
    try:
        cfg = URDFImporterConfig(**kw)
    except TypeError:
        cfg = URDFImporterConfig(urdf_path=str(URDF), usd_path=usd_file)
    out_path = URDFImporter(cfg).import_urdf()
    log("importer 6.x wrote", out_path)
    arm_prim = stage.DefinePrim("/World/arm", "Xform")
    arm_prim.GetReferences().AddReference(str(out_path or usd_file))
    vs = arm_prim.GetVariantSets()
    if vs.HasVariantSet("Physics"):  # the converter keeps physics in a variant: pick PhysX
        names_ = vs.GetVariantSet("Physics").GetVariantNames()
        vs.GetVariantSet("Physics").SetVariantSelection("physx" if "physx" in names_ else "physics")
        log("physics variants", names_)
    for _ in range(2):
        app.update()
    for p in stage.Traverse():
        if str(p.GetPath()).startswith("/World/arm") and p.HasAPI(UsdPhysics.ArticulationRootAPI):
            root = str(p.GetPath())
            break
    log("articulation root", root)
    base = next((p for p in stage.Traverse() if str(p.GetPath()).startswith("/World/arm") and p.GetName() == "base_link"), None)
    has_fix = any(p.IsA(UsdPhysics.FixedJoint) and UsdPhysics.FixedJoint(p).GetBody0Rel().GetTargets() == []
                  for p in stage.Traverse() if str(p.GetPath()).startswith("/World/arm"))
    if base is not None and not has_fix:
        fj = UsdPhysics.FixedJoint.Define(stage, "/World/arm_fixed_to_table")
        fj.CreateBody1Rel().SetTargets([base.GetPath()])
        log("fixed base_link to the world")
    if root is None and base is not None:
        UsdPhysics.ArticulationRootAPI.Apply(base.GetParent() if base.GetParent() else base)
        root = str(base.GetParent().GetPath())
        log("added articulation root at", root)
except ImportError:  # Isaac Sim 4.x/5.x importer commands
    status, cfg = omni.kit.commands.execute("URDFCreateImportConfig")
    for k, v in dict(merge_fixed_joints=False, fix_base=True, make_default_prim=False, import_inertia_tensor=True,
                     self_collision=True, distance_scale=1.0, convex_decomp=True, create_physics_scene=False,
                     collision_from_visuals=False).items():
        try:
            setattr(cfg, k, v)
        except Exception as e:  # attribute renamed in this version
            log("config", k, "not set:", e)
    try:
        from isaacsim.asset.importer.urdf import _urdf

        cfg.default_drive_type = _urdf.UrdfJointTargetType.JOINT_DRIVE_POSITION
    except Exception as e:
        log("drive type not set:", e)
    status, root = omni.kit.commands.execute("URDFParseAndImportFile", urdf_path=str(URDF), import_config=cfg,
                                             get_articulation_root=True)
    log("imported", status, root)
robot_path = "/World/arm" if stage.GetPrimAtPath("/World/arm") else ("/" + root.strip("/").split("/")[0] if root else "/robotonic_arm_cad")


def find_prim(name):
    for p in stage.Traverse():
        if p.GetName() == name and str(p.GetPath()).startswith(robot_path):
            return p
    return None


# thumb and fingers touch each other in the CAD pose: no contact between them (same as MuJoCo)
th, fi = find_prim("thumb"), find_prim("fingers")
if th and fi:
    UsdPhysics.FilteredPairsAPI.Apply(th).CreateFilteredPairsRel().AddTarget(fi.GetPath())
payload_prim = find_prim("payload")


def set_payload(kg):
    if payload_prim:
        UsdPhysics.MassAPI.Apply(payload_prim).CreateMassAttr().Set(max(kg, 1e-4))


art = Articulation(prim_path=root or robot_path, name="arm")
world.scene.add(art)
world.reset()
names = list(art.dof_names)
idx = [names.index(n) for n in ARM]
grip_idx = [names.index(n) for n in ("grip", "fingers_turn") if n in names]
kp = np.zeros(len(names))
kd = np.zeros(len(names))
mx = np.full(len(names), 1.0)
for i, j in zip(idx, meta["joints"]):
    kp[i], kd[i], mx[i] = j["kp"], j["kv"], j["torque_nm"]
for i in grip_idx:
    kp[i], kd[i], mx[i] = 0.8335 / math.radians(5.0), 0.05, 0.8335
ctrl = art.get_articulation_controller()
ctrl.set_gains(kps=kp, kds=kd)
try:
    ctrl.set_max_efforts(mx)
except Exception:
    art.set_max_efforts(mx)
masses = {}
for p in stage.Traverse():
    if p.HasAPI(UsdPhysics.MassAPI) and str(p.GetPath()).startswith(robot_path):
        m = UsdPhysics.MassAPI(p).GetMassAttr().Get()
        if m:
            masses[p.GetName()] = round(float(m), 4)
want_mass = {k: v for k, v in meta["links_mass_kg"].items()}
arm_mass = sum(v for k, v in masses.items() if k != "payload")
cad_mass = round(sum(want_mass.values()), 3)  # all links incl. fingers (meta arm_mass_kg leaves the fingers out)
t1 = {"import_s": round(time.time() - t0, 1), "dof_names": names, "api": API, "root": root, "masses_kg": masses,
      "arm_mass_isaac_kg": round(arm_mass, 3), "arm_mass_cad_kg": cad_mass,
      "mass_diff_pct": round(100 * abs(arm_mass - cad_mass) / cad_mass, 2)}
t1["pass"] = bool(set(ARM) <= set(names) and t1["mass_diff_pct"] <= 1.0)
save("T1_import", t1)
log("T1", t1)

sh_i = idx[1]
hand_view = None


def views():
    global hand_view
    if hand_view is None:
        hand_view = world.physics_sim_view.create_rigid_body_view(str(find_prim("hand").GetPath()))
    return hand_view


def tool_pos():
    tf = views().get_transforms()[0]  # x y z qx qy qz qw
    p, (x, y, z, w) = tf[:3], tf[3:]
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    return p + r @ TOOL


def efforts():
    for f in ("get_measured_joint_efforts", "get_applied_joint_efforts"):
        try:
            return np.asarray(getattr(art, f)())
        except Exception:
            continue
    return np.zeros(len(names))


def put(q, grip=None):
    full = art.get_joint_positions().copy()
    full[idx] = q[:5]
    if grip is not None:
        full[grip_idx] = grip
    art.set_joint_positions(full)
    art.set_joint_velocities(np.zeros(len(names)))
    ctrl.apply_action(ArticulationAction(joint_positions=full))


def reset():
    global hand_view
    world.reset()
    hand_view = None  # physics views are rebuilt after a reset


def replay(rows, payload_kg, tool_plan=None, start=None, render=False):
    """Play joint targets at HZ with 2 ms physics; return peaks, lag, tracking."""
    set_payload(payload_kg)
    reset()
    first = start or rows[0]
    put(np.array(first[:5]), first[5] if len(first) > 5 else None)
    peak = np.zeros(5)
    sat = np.zeros(5, int)
    lag = 0.0
    track = 0.0
    full = art.get_joint_positions().copy()
    for k, q in enumerate(rows):
        full[idx] = q[:5]
        if len(q) > 5:
            full[grip_idx] = q[5]
        ctrl.apply_action(ArticulationAction(joint_positions=full))
        for _ in range(SUB):
            e = np.zeros(len(names))
            e[sh_i] = -meta["shoulder_spring_nm"] * math.sin(art.get_joint_positions()[sh_i])
            art.set_joint_efforts(e)
            world.step(render=render)
        f = np.abs(efforts()[idx])
        peak = np.maximum(peak, f)
        sat += f >= RATED * 0.999
        pos = art.get_joint_positions()
        track = max(track, float(np.max(np.abs(pos[idx] - np.array(q[:5])))))
        if tool_plan is not None:
            lag = max(lag, float(np.linalg.norm(tool_pos() - np.array(tool_plan[k]))))
    return {"peak_torque_nm": dict(zip(ARM, np.round(peak, 2).tolist())), "ticks_at_cap": dict(zip(ARM, sat.tolist())),
            "worst_hand_lag_mm": round(lag * 1000, 1), "worst_joint_error_deg": round(math.degrees(track), 2),
            "seconds": round(len(rows) / HZ, 2)}


def task(name):
    return json.loads((args.bundle / "tasks" / f"{name}.json").read_text())


def run(key, fn):
    if key in results and results[key].get("done"):
        log(key, "already done")
        return
    t = time.time()
    try:
        r = fn()
        r["done"] = True
    except Exception as e:  # keep going with the other tasks
        r = {"done": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-2000:]}
    r["wall_s"] = round(time.time() - t, 1)
    save(key, r)
    log(key, json.dumps({k: v for k, v in r.items() if k != "trace"}, default=float)[:600])


# ------------------------------------------------------------------ smoke check

if args.smoke:
    def smoke():
        put(np.zeros(5))
        for _ in range(PHYS_HZ):
            world.step(render=False)
        r = {"joint_pos_after_1s": np.round(art.get_joint_positions(), 4).tolist(), "tool_mm": np.round(tool_pos() * 1000, 1).tolist(),
             "efforts": np.round(efforts(), 3).tolist()}
        shot = json.loads((args.bundle / "tasks" / "camera_shots.json").read_text())[0]
        r["picture"] = render_shot(shot, subframes=4)
        return r

# ------------------------------------------------------------------ camera (T7) helpers

_cam = {}


def material(path, rgb, rough=0.5):
    mat = UsdShade.Material.Define(stage, path)
    sh = UsdShade.Shader.Define(stage, path + "/s")
    sh.CreateIdAttr("UsdPreviewSurface")
    sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb))
    sh.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(rough)
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), "surface")
    return mat


def bind(prim, mat):
    UsdShade.MaterialBindingAPI.Apply(prim).Bind(mat)


def build_table(scene_path, wood, cups, box, physics):
    """Table top at z=0 (0.6 m around the base), cups and a box. physics: rigid cups with mass and friction."""
    if stage.GetPrimAtPath(scene_path):
        world.stop()  # deleting bodies while the simulation runs invalidates every physics view (arm included)
        stage.RemovePrim(scene_path)
    UsdGeom.Xform.Define(stage, scene_path)
    top = UsdGeom.Cube.Define(stage, scene_path + "/table")
    top.CreateSizeAttr(1.0)
    xf = UsdGeom.XformCommonAPI(top)
    xf.SetTranslate(Gf.Vec3d(0.25, 0, -0.02))
    xf.SetScale(Gf.Vec3f(1.2, 1.2, 0.04))
    bind(top.GetPrim(), material(scene_path + "/m_table", wood, 0.7))
    UsdPhysics.CollisionAPI.Apply(top.GetPrim())
    pm = UsdShade.Material.Define(stage, scene_path + "/grip_material")
    pa = UsdPhysics.MaterialAPI.Apply(pm.GetPrim())
    pa.CreateStaticFrictionAttr(1.0)
    pa.CreateDynamicFrictionAttr(1.0)
    out = []
    for i, c in enumerate(cups):
        p = f"{scene_path}/cup{i}"
        cyl = UsdGeom.Cylinder.Define(stage, p)
        cyl.CreateRadiusAttr(c["r"])
        cyl.CreateHeightAttr(c["h"])
        cyl.CreateAxisAttr("Z")
        UsdGeom.XformCommonAPI(cyl).SetTranslate(Gf.Vec3d(c["xy"][0], c["xy"][1], c["h"] / 2 + 0.0005))
        bind(cyl.GetPrim(), material(p + "_m", c.get("rgb", (0.8, 0.2, 0.2)), 0.35))
        if physics:
            UsdPhysics.CollisionAPI.Apply(cyl.GetPrim())
            UsdPhysics.RigidBodyAPI.Apply(cyl.GetPrim())
            UsdPhysics.MassAPI.Apply(cyl.GetPrim()).CreateMassAttr(c["mass"])
            UsdShade.MaterialBindingAPI.Apply(cyl.GetPrim()).Bind(pm, UsdShade.Tokens.weakerThanDescendants, "physics")
        out.append(p)
    if box:
        b = UsdGeom.Cube.Define(stage, scene_path + "/box")
        b.CreateSizeAttr(1.0)
        x = UsdGeom.XformCommonAPI(b)
        x.SetTranslate(Gf.Vec3d(box[0], box[1], 0.04))
        x.SetScale(Gf.Vec3f(0.10, 0.07, 0.08))
        bind(b.GetPrim(), material(scene_path + "/m_box", (0.55, 0.40, 0.25), 0.8))
    return out


def lights(light):
    for p in ("/World/key", "/World/dome"):
        if stage.GetPrimAtPath(p):
            stage.RemovePrim(p)
    d = UsdLux.DistantLight.Define(stage, "/World/key")
    d.CreateIntensityAttr(1000 * light[0])
    d.CreateAngleAttr(1.0)
    ang = Gf.Rotation(Gf.Vec3d(0, 0, -1), Gf.Vec3d(-light[1], -light[2], -1.5).GetNormalized())
    UsdGeom.XformCommonAPI(d).SetRotate(Gf.Vec3f(*ang.Decompose(Gf.Vec3d.XAxis(), Gf.Vec3d.YAxis(), Gf.Vec3d.ZAxis())))
    UsdLux.DomeLight.Define(stage, "/World/dome").CreateIntensityAttr(200)


def render_shot(shot, subframes=None):
    import omni.replicator.core as rep
    from PIL import Image

    W, H = shot["width"], shot["height"]
    K = np.array(shot["intrinsics"])
    if "cam" not in _cam:
        cam = UsdGeom.Camera.Define(stage, "/World/wrist_cam")
        _cam["cam"] = cam
        _cam["rp"] = rep.create.render_product(str(cam.GetPath()), (W, H))
        _cam["rgb"] = rep.AnnotatorRegistry.get_annotator("rgb")
        _cam["rgb"].attach(_cam["rp"])
    cam = _cam["cam"]
    ha = 20.955
    cam.CreateHorizontalApertureAttr(ha)
    cam.CreateVerticalApertureAttr(ha * H / W)
    cam.CreateFocalLengthAttr(float(K[0, 0]) * ha / W)
    cam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 10.0))
    # OpenCV (x right, y down, z forward) -> USD camera (x right, y up, looks along -z)
    T = np.array(shot["base_to_cam"]) @ np.diag([1.0, -1.0, -1.0, 1.0])
    UsdGeom.Xformable(cam).ClearXformOpOrder()
    UsdGeom.Xformable(cam).AddTransformOp().Set(Gf.Matrix4d(T.T.tolist()))
    put(np.array(shot["q"]), shot.get("grip"))
    rebuilt = stage.GetPrimAtPath("/World/scene").IsValid()
    build_table("/World/scene", shot["wood"], shot["cups"], shot["box"], physics=False)
    lights(shot["light"])
    if rebuilt:
        reset()
    put(np.array(shot["q"]), shot.get("grip"))
    for _ in range(3):
        world.step(render=True)
    rep.orchestrator.step(rt_subframes=subframes or args.subframes)
    img = np.asarray(_cam["rgb"].get_data())[:, :, :3]
    path = args.out / "pictures" / f"{shot['name']}.png"
    Image.fromarray(img).save(path)
    return str(path.name)


if args.smoke:
    run("smoke", smoke)
    log("smoke done")
    app.close()
    sys.exit(0)

# ------------------------------------------------------------------ T2..T8


def t2_sweep():
    t = task("joint_sweep")
    r = replay(t["targets"], 0.0)
    r["pass"] = r["worst_joint_error_deg"] <= 5.0  # a self-collision would hold a joint back
    return r


def compare(t, r):
    mj = t["mujoco"]
    r["mujoco_peak_torque_nm"] = mj["peak_torque_nm"]
    r["mujoco_hand_lag_mm"] = mj.get("worst_hand_lag_mm", mj.get("hand_lag_mm"))
    diffs = {n: round(100 * abs(r["peak_torque_nm"][n] - mj["peak_torque_nm"][n]) / max(mj["peak_torque_nm"][n], 0.5), 1)
             for n in ARM[1:4]}
    r["torque_diff_pct"] = diffs
    r["under_rated"] = all(r["ticks_at_cap"][n] == 0 for n in ARM)
    return r


def t3_hold():
    t = task("stretched_hold_1kg")
    r = compare(t, replay(t["targets"], 1.0, t["tool_plan"]))
    r["pass"] = r["under_rated"] and max(r["torque_diff_pct"].values()) <= 15
    return r


def t4_speed():
    t = task("cup_to_mouth_1kg")
    r = compare(t, replay(t["targets"], 1.0, t["tool_plan"]))
    r["mujoco_total_s"] = t["mujoco"]["total_s"]
    r["pass"] = r["under_rated"] and r["worst_hand_lag_mm"] <= 20
    return r


def t5_jobs():
    out = {}
    for f in sorted((args.bundle / "tasks").glob("job_*.json")):
        t = json.loads(f.read_text())
        if t["name"] == "job_floor":
            continue  # planned 75 cm below the table: no floor in this scene, and MuJoCo already says out of reach
        r = compare(t, replay(t["targets"], t["payload_kg"], t["tool_plan"]))
        r["mujoco_works"] = t["mujoco"]["works"]
        r["isaac_works"] = r["under_rated"] and r["worst_hand_lag_mm"] <= 20
        r["agree"] = r["mujoco_works"] == r["isaac_works"]
        out[t["name"]] = r
        save("T5_jobs_partial", out)
    return {"jobs": out, "agree": sum(v["agree"] for v in out.values()), "of": len(out),
            "pass": all(v["agree"] for v in out.values())}


def cup_view(path):
    return world.physics_sim_view.create_rigid_body_view(path)


def t6_picks():
    picks = json.loads((args.bundle / "tasks" / "picks.json").read_text())
    if args.picks:
        picks = picks[: args.picks]
    rows = []
    for p in picks:
        cups = [dict(c, rgb=(0.8, 0.8, 0.8)) for c in p["cups"]]
        paths = build_table("/World/scene", (0.78, 0.66, 0.52), cups, p["box"], physics=True)
        set_payload(0.0)
        reset()
        views_ = [cup_view(x) for x in paths]
        put(np.array(p["start"][:5]), p["start"][5])
        full = art.get_joint_positions().copy()
        for q in p["targets"]:
            full[idx] = q[:5]
            full[grip_idx] = q[5]
            ctrl.apply_action(ArticulationAction(joint_positions=full))
            for _ in range(SUB):
                e = np.zeros(len(names))
                e[sh_i] = -meta["shoulder_spring_nm"] * math.sin(art.get_joint_positions()[sh_i])
                art.set_joint_efforts(e)
                world.step(render=False)
        tf = views_[0].get_transforms()[0]
        x, y, z, w = tf[3:]
        up_z = 1 - 2 * (x * x + y * y)
        tilt = math.degrees(math.acos(max(-1, min(1, up_z))))
        lift = tf[2] - p["cups"][0]["h"] / 2
        ok = lift >= 0.05 and tilt < 20
        rows.append({"seed": p["seed"], "isaac": "success" if ok else "fail", "lift_mm": round(float(lift) * 1000, 1),
                     "tilt_deg": round(float(tilt), 1), "grip_end": round(float(art.get_joint_positions()[grip_idx[0]]), 3) if grip_idx else None,
                     "arm_err_deg": round(math.degrees(float(np.max(np.abs(art.get_joint_positions()[idx] - np.array(p["targets"][-1][:5]))))), 2), "mujoco": p["mujoco"]["result"],
                     "mujoco_reason": p["mujoco"].get("reason"), "cup_r_mm": round(p["cups"][0]["r"] * 1000)})
        save("T6_picks_partial", rows)
    n = len(rows)
    iso = sum(r["isaac"] == "success" for r in rows)
    mjs = sum(r["mujoco"] == "success" for r in rows)
    agree = sum((r["isaac"] == "success") == (r["mujoco"] == "success") for r in rows)
    return {"n": n, "isaac_success": iso, "mujoco_success": mjs, "agree": agree, "rows": rows,
            "pass": n > 0 and abs(iso - mjs) / n <= 0.15}


def t7_camera():
    shots = json.loads((args.bundle / "tasks" / "camera_shots.json").read_text())
    if args.shots:
        shots = shots[: args.shots]
    done = []
    for s in shots:
        done.append(render_shot(s))
        save("T7_camera_partial", {"rendered": len(done)})
    return {"rendered": len(done), "note": "OmDet runs on these pictures afterwards (CPU), see TEST_PLAN.md",
            "pass": len(done) == len(shots)}


plan = [("T2_sweep", t2_sweep), ("T3_hold", t3_hold), ("T4_speed", t4_speed), ("T5_jobs", t5_jobs),
        ("T6_picks", t6_picks), ("T7_camera", t7_camera)]
for key, fn in plan:
    if want(key.split("_")[0]):
        run(key, fn)
save("finished_s", round(time.time() - T_START, 1))
log("all done")
app.close()
