"""Isaac Sim sprint 2 (TEST_PLAN_2.md): the whole pick loop inside Isaac Sim, with real objects.

Camera pictures come from Isaac's RTX renderer, the detector (OmDet-Turbo) runs on the GPU, the arm moves with
PhysX contact, and the program is the same Python as the MuJoCo bench (pickbench / kitchen), so the two
simulators are compared on the same seeds. Run by job2.sh inside nvcr.io/nvidia/isaac-sim:6.3.0.

    python.sh sprint2.py --bundle bundle2 --cad ../cad/sim-export-v7.3 --out /work/results/sprint2 [--only S1,S3] [--minutes 110]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--bundle", type=Path, required=True)
ap.add_argument("--cad", type=Path, required=True)
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--only", default="", help="comma list of S1..S7")
ap.add_argument("--minutes", type=float, default=110.0, help="stop starting new trials after this")
ap.add_argument("--scale", type=float, default=1.0, help="share of each test's time budget (0.1 = short trial run)")
ap.add_argument("--redo", default="", help="comma list of result keys to throw away and run again")
ap.add_argument("--r3-fixes", default="pick,depth,slow,look", help="round 3 fixes to switch on in R3_fixes")
ap.add_argument("--r3-look", default="look_policy_v72.json", help="look policy file in robotonic_sim/ for R3_fixes")
ap.add_argument("--subframes", type=int, default=4, help="ray-tracing samples per camera picture")
args = ap.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
(args.out / "pictures").mkdir(exist_ok=True)
RESULTS = args.out / "results.json"
results = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
for _k in [k for k in args.redo.split(",") if k]:
    results.pop(_k, None)
T_START = time.time()
SIM_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(SIM_DIR.parent / "teach"))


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


def minutes_left():
    return args.minutes - (time.time() - T_START) / 60


from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True, "renderer": "RayTracedLighting", "width": 640, "height": 360})
log("Isaac Sim started")

import numpy as np  # noqa: E402
import omni.usd  # noqa: E402
from pxr import Gf, PhysxSchema, Sdf, UsdGeom, UsdLux, UsdPhysics, UsdShade, Vt  # noqa: E402
from isaacsim.core.api import World  # noqa: E402
from isaacsim.core.prims import SingleArticulation as Articulation  # noqa: E402
from isaacsim.core.utils.types import ArticulationAction  # noqa: E402

meta = json.loads((args.bundle / "meta.json").read_text())
HZ = meta["ctrl_hz"]
PHYS_HZ = 500
SUB = PHYS_HZ // HZ
ARM = [j["name"] for j in meta["joints"]]
RATED = np.array([j["torque_nm"] for j in meta["joints"]])
URDF = args.bundle / "arm" / "robotonic_arm_1kg.urdf"

world = World(physics_dt=1.0 / PHYS_HZ, rendering_dt=1.0 / HZ, stage_units_in_meters=1.0)
stage = omni.usd.get_context().get_stage()
world.scene.add_default_ground_plane(z_position=-0.75)

# ------------------------------------------------------------------ the arm (same import as round 1)
from isaacsim.asset.importer.urdf import URDFImporter, URDFImporterConfig  # noqa: E402

usd_file = "/tmp/robotonic_usd"
try:
    cfg = URDFImporterConfig(urdf_path=str(URDF), usd_path=usd_file, merge_mesh=False, allow_self_collision=True)
except TypeError:
    cfg = URDFImporterConfig(urdf_path=str(URDF), usd_path=usd_file)
out_path = URDFImporter(cfg).import_urdf()
arm_prim = stage.DefinePrim("/World/arm", "Xform")
arm_prim.GetReferences().AddReference(str(out_path or usd_file))
vs = arm_prim.GetVariantSets()
if vs.HasVariantSet("Physics"):
    nm = vs.GetVariantSet("Physics").GetVariantNames()
    vs.GetVariantSet("Physics").SetVariantSelection("physx" if "physx" in nm else "physics")
for _ in range(2):
    app.update()
root = next((str(p.GetPath()) for p in stage.Traverse()
             if str(p.GetPath()).startswith("/World/arm") and p.HasAPI(UsdPhysics.ArticulationRootAPI)), None)
base = next((p for p in stage.Traverse() if str(p.GetPath()).startswith("/World/arm") and p.GetName() == "base_link"), None)
has_fix = any(p.IsA(UsdPhysics.FixedJoint) and UsdPhysics.FixedJoint(p).GetBody0Rel().GetTargets() == []
              for p in stage.Traverse() if str(p.GetPath()).startswith("/World/arm"))
if base is not None and not has_fix:
    UsdPhysics.FixedJoint.Define(stage, "/World/arm_fixed_to_table").CreateBody1Rel().SetTargets([base.GetPath()])
if root is None and base is not None:
    UsdPhysics.ArticulationRootAPI.Apply(base.GetParent())
    root = str(base.GetParent().GetPath())
robot_path = "/World/arm"
log("arm imported, root", root)


def find_prim(name):
    for p in stage.Traverse():
        if p.GetName() == name and str(p.GetPath()).startswith(robot_path):
            return p
    return None


def physics_material(path, mu):
    m = UsdShade.Material.Define(stage, path)
    pa = UsdPhysics.MaterialAPI.Apply(m.GetPrim())
    pa.CreateStaticFrictionAttr(mu)
    pa.CreateDynamicFrictionAttr(mu)
    PhysxSchema.PhysxMaterialAPI.Apply(m.GetPrim()).CreateFrictionCombineModeAttr("max")  # MuJoCo takes the max too
    return m


th, fi = find_prim("thumb"), find_prim("fingers")
UsdPhysics.FilteredPairsAPI.Apply(th).CreateFilteredPairsRel().AddTarget(fi.GetPath())
for a_ in ("wrist", "hand"):  # same exclusions as MuJoCo: the wrist/hand pieces touch the fingers' roots
    pa_ = find_prim(a_)
    if pa_ is not None and a_ == "wrist":
        for b_ in (th, fi):
            UsdPhysics.FilteredPairsAPI.Apply(pa_).CreateFilteredPairsRel().AddTarget(b_.GetPath())
pad = physics_material("/World/finger_pads", 1.5)  # MuJoCo finger geoms: friction 1.5
n_pad = 0
for link in (th, fi):  # bound on the link: the colliders below it inherit it (they can be instance proxies)
    UsdShade.MaterialBindingAPI.Apply(link).Bind(pad, UsdShade.Tokens.strongerThanDescendants, "physics")
for p in stage.Traverse():  # colliders may sit in their own scope: match the link name anywhere in the path
    sp = str(p.GetPath())
    if sp.startswith(robot_path) and ("/thumb" in sp or "/fingers" in sp) and p.HasAPI(UsdPhysics.CollisionAPI):
        UsdShade.MaterialBindingAPI.Apply(p).Bind(pad, UsdShade.Tokens.strongerThanDescendants, "physics")
        n_pad += 1
log("finger pad material on", n_pad, "colliders")
if n_pad == 0:  # show where the colliders are, to fix this next time
    log("colliders:", [str(p.GetPath()) for p in stage.Traverse() if str(p.GetPath()).startswith(robot_path) and p.HasAPI(UsdPhysics.CollisionAPI)][:12])

art = Articulation(prim_path=root, name="arm")
world.scene.add(art)
world.reset()
names = list(art.dof_names)
idx = [names.index(n) for n in ARM]
grip_idx = [names.index(n) for n in ("grip", "fingers_turn") if n in names]
kp, kd, mx = np.zeros(len(names)), np.zeros(len(names)), np.full(len(names), 1.0)
for i, j in zip(idx, meta["joints"]):
    kp[i], kd[i], mx[i] = j["kp"], j["kv"], j["torque_nm"]
for i in grip_idx:
    kp[i], kd[i], mx[i] = 0.8335 / math.radians(5.0), 0.05, 0.8335
ctrl = art.get_articulation_controller()


def gains():
    ctrl.set_gains(kps=kp, kds=kd)
    try:
        ctrl.set_max_efforts(mx)
    except Exception:
        art.set_max_efforts(mx)


gains()
sh_i = idx[1]
payload_prim = find_prim("payload")


def set_payload(kg):
    if payload_prim:
        UsdPhysics.MassAPI.Apply(payload_prim).CreateMassAttr().Set(max(kg, 1e-4))


def efforts(kind="measured"):
    try:
        return np.asarray(getattr(art, f"get_{kind}_joint_efforts")())
    except Exception:
        return np.full(len(names), np.nan)


SPRING = {"on": True}


def step_spring(render=False):
    e = np.zeros(len(names))
    if SPRING["on"]:
        e[sh_i] = -meta["shoulder_spring_nm"] * math.sin(art.get_joint_positions()[sh_i])
    art.set_joint_efforts(e)
    world.step(render=render)


def reset():
    world.reset()
    gains()


def put(q, grip=None):
    full = art.get_joint_positions().copy()
    full[idx] = q[:5]
    if grip is not None:
        full[grip_idx] = grip
    art.set_joint_positions(full)
    art.set_joint_velocities(np.zeros(len(names)))
    ctrl.apply_action(ArticulationAction(joint_positions=full))


def run(key, fn):
    if key in results and results[key].get("done"):
        log(key, "already done")
        return
    t = time.time()
    try:
        r = fn()
        r["done"] = True
    except Exception as e:
        r = {"done": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-3000:]}
    r["wall_s"] = round(time.time() - t, 1)
    save(key, r)
    log(key, json.dumps({k: v for k, v in r.items() if k not in ("trace", "rows")}, default=float)[:800])


# ------------------------------------------------------------------ S1: shoulder spring and torque readings


def s1_spring():
    t = json.loads((args.bundle / "tasks" / "stretched_hold_1kg.json").read_text())
    t0 = json.loads((args.bundle / "tasks" / "stretched_hold_1kg_nospring.json").read_text())
    out = {}
    for label, on in (("spring_on", True), ("spring_off", False)):
        SPRING["on"] = on
        set_payload(1.0)
        reset()
        put(np.array(t["targets"][0][:5]))
        full = art.get_joint_positions().copy()
        for q in t["targets"]:
            full[idx] = q[:5]
            ctrl.apply_action(ArticulationAction(joint_positions=full))
            for _ in range(SUB):
                step_spring()
        m, a = efforts("measured"), efforts("applied")
        spring_now = -meta["shoulder_spring_nm"] * math.sin(art.get_joint_positions()[sh_i]) if on else 0.0
        out[label] = {"shoulder_measured_nm": round(float(m[sh_i]), 3), "shoulder_applied_nm": round(float(a[sh_i]), 3),
                      "spring_nm": round(spring_now, 3), "shoulder_deg": round(math.degrees(art.get_joint_positions()[sh_i]), 2),
                      "elbow_measured_nm": round(float(m[idx[2]]), 3)}
    SPRING["on"] = True
    out["mujoco_spring_on_peak"] = t["mujoco"]["peak_torque_nm"]
    out["mujoco_spring_off_peak"] = t0["mujoco"]["peak_torque_nm"]
    mj_on, mj_off = t["mujoco"]["peak_torque_nm"]["shoulder_lift"], t0["mujoco"]["peak_torque_nm"]["shoulder_lift"]
    iso_off = abs(out["spring_off"]["shoulder_measured_nm"])
    best_on = min(abs(out["spring_on"]["shoulder_measured_nm"]), abs(out["spring_on"]["shoulder_applied_nm"]),
                  abs(out["spring_on"]["shoulder_measured_nm"] - out["spring_on"]["spring_nm"]))
    out["diff_off_pct"] = round(100 * abs(iso_off - mj_off) / max(mj_off, 0.5), 1)
    out["diff_on_pct_best_reading"] = round(100 * abs(best_on - mj_on) / max(mj_on, 0.5), 1)
    out["pass"] = out["diff_off_pct"] <= 15 and out["diff_on_pct_best_reading"] <= 15
    return out


# ------------------------------------------------------------------ S2: MuJoCo picks replayed (open loop)


def s2_replay():
    picks = json.loads((args.bundle / "tasks" / "picks.json").read_text())
    picks = picks[: max(6, int(len(picks) * min(args.scale * 2, 1.0)))]
    rows = []
    for p in picks:
        if minutes_left() < 5:
            break
        sim = IsaacSim(("cups", p["cups"], p["box"]), p["seed"])
        put(np.array(p["start"][:5]), p["start"][5])
        for q in p["targets"]:
            sim._tick(np.array(q[:5]), q[5])
        pos, tilt = sim.cup_pose(0)
        lift = pos[2] - p["cups"][0]["h"] / 2
        ok = lift >= 0.05 and tilt < 20
        rows.append({"seed": p["seed"], "isaac": "success" if ok else "fail", "lift_mm": round(float(lift) * 1000, 1),
                     "tilt_deg": round(float(tilt), 1), "mujoco": p["mujoco"]["result"], "mujoco_reason": p["mujoco"].get("reason")})
        save("S2_partial", rows)
    n = len(rows)
    iso = sum(r["isaac"] == "success" for r in rows)
    mjs = sum(r["mujoco"] == "success" for r in rows)
    knocked = sum(r["isaac"] == "fail" and r["tilt_deg"] >= 60 for r in rows)
    return {"n": n, "isaac_success": iso, "mujoco_success": mjs,
            "agree": sum((r["isaac"] == "success") == (r["mujoco"] == "success") for r in rows),
            "isaac_knocked_over": knocked, "rows": rows,
            "pass": n > 0 and abs(iso - mjs) / n <= 0.15 and knocked / n <= 0.05}


# ------------------------------------------------------------------ closed loop: the bench's Sim, in Isaac

import mujoco  # noqa: E402  (kinematics only: camera pose for a joint pose, same numbers as the MuJoCo bench)

from robotonic_sim import kitchen as kt  # noqa: E402
from robotonic_sim import model  # noqa: E402
from robotonic_sim import pickbench as pb  # noqa: E402

pb.use_cad(args.cad)
CAM_XML = pb.camera_xml()
KM = mujoco.MjModel.from_xml_string(model.to_mjcf(scene=False, hand_extra=CAM_XML))
KD = mujoco.MjData(KM)
K_ARM = [KM.joint(j.name).qposadr[0] for j in model.JOINTS]
K_CAM = KM.camera("wrist").id
log("bench loaded: camera", pb.W, "x", pb.H, "fovy", round(pb.FOVY, 1))


def material(path, rgb, rough=0.5, texture=None):
    mat = UsdShade.Material.Define(stage, path)
    sh = UsdShade.Shader.Define(stage, path + "/s")
    sh.CreateIdAttr("UsdPreviewSurface")
    sh.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(rough)
    if texture:
        st = UsdShade.Shader.Define(stage, path + "/st")
        st.CreateIdAttr("UsdPrimvarReader_float2")
        st.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
        st.CreateOutput("result", Sdf.ValueTypeNames.Float2)
        tx = UsdShade.Shader.Define(stage, path + "/tex")
        tx.CreateIdAttr("UsdUVTexture")
        tx.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(str(texture))
        tx.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(st.ConnectableAPI(), "result")
        tx.CreateOutput("rgb", Sdf.ValueTypeNames.Float3)
        sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).ConnectToSource(tx.ConnectableAPI(), "rgb")
    else:
        sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb))
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), "surface")
    return mat


def bind(prim, mat):
    UsdShade.MaterialBindingAPI.Apply(prim).Bind(mat)


_HULL_FACES: dict = {}


def hull_faces(kind, j, v):
    key = (kind, j)
    if key not in _HULL_FACES:
        from scipy.spatial import ConvexHull

        _HULL_FACES[key] = ConvexHull(v).simplices.astype(np.int32)
    return _HULL_FACES[key]


def lights(light):
    for p in ("/World/key", "/World/dome"):
        if stage.GetPrimAtPath(p):
            stage.RemovePrim(p)
    d = UsdLux.DistantLight.Define(stage, "/World/key")
    d.CreateIntensityAttr(900 * light[0])
    d.CreateAngleAttr(1.0)
    ang = Gf.Rotation(Gf.Vec3d(0, 0, -1), Gf.Vec3d(-light[1], -light[2], -1.5).GetNormalized())
    UsdGeom.XformCommonAPI(d).SetRotate(Gf.Vec3f(*ang.Decompose(Gf.Vec3d.XAxis(), Gf.Vec3d.YAxis(), Gf.Vec3d.ZAxis())))
    UsdLux.DomeLight.Define(stage, "/World/dome").CreateIntensityAttr(60 + 140 * light[0])


def build_scene(objs, box, light, wood):
    """Table, objects (rigid bodies, same convex pieces as MuJoCo), box, lights. Prims /World/scene/obj{i}."""
    sp = "/World/scene"
    if stage.GetPrimAtPath(sp):
        world.stop()  # removing bodies while running invalidates every physics view
        stage.RemovePrim(sp)
    UsdGeom.Xform.Define(stage, sp)
    top = UsdGeom.Cube.Define(stage, sp + "/table")
    top.CreateSizeAttr(1.0)
    xf = UsdGeom.XformCommonAPI(top)
    xf.SetTranslate(Gf.Vec3d(0.25, 0, -0.02))
    xf.SetScale(Gf.Vec3f(1.2, 1.2, 0.04))
    bind(top.GetPrim(), material(sp + "/m_table", wood, 0.7))
    UsdPhysics.CollisionAPI.Apply(top.GetPrim())
    UsdShade.MaterialBindingAPI.Apply(top.GetPrim()).Bind(physics_material(sp + "/table_phys", 0.8), UsdShade.Tokens.weakerThanDescendants, "physics")
    objm = physics_material(sp + "/obj_phys", 1.0)
    paths = []
    for i, o in enumerate(objs):
        p = f"{sp}/obj{i}"
        if o.kind == "cup":
            cyl = UsdGeom.Cylinder.Define(stage, p)
            cyl.CreateRadiusAttr(o.r)
            cyl.CreateHeightAttr(o.h)
            cyl.CreateAxisAttr("Z")
            UsdGeom.XformCommonAPI(cyl).SetTranslate(Gf.Vec3d(o.xy[0], o.xy[1], o.h / 2 + 0.0005))
            bind(cyl.GetPrim(), material(p + "_m", pb.COLOURS.get(o.colour, (0.8, 0.8, 0.8)), 0.35))
            prim = cyl.GetPrim()
            UsdPhysics.CollisionAPI.Apply(prim)
            UsdShade.MaterialBindingAPI.Apply(prim).Bind(objm, UsdShade.Tokens.weakerThanDescendants, "physics")
        else:
            m = kt.mesh(o.kind)
            x = UsdGeom.Xform.Define(stage, p)
            c = UsdGeom.XformCommonAPI(x)
            c.SetTranslate(Gf.Vec3d(o.xy[0], o.xy[1], 0.001))
            c.SetRotate(Gf.Vec3f(0, 0, math.degrees(o.yaw)))
            prim = x.GetPrim()
            vis = UsdGeom.Mesh.Define(stage, p + "/vis")
            vis.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(m["v"].astype(np.float32)))
            vis.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(m["f"]), 3, np.int32)))
            vis.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(m["f"].ravel().astype(np.int32)))
            vis.CreateSubdivisionSchemeAttr("none")
            UsdGeom.PrimvarsAPI(vis).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex).Set(
                Vt.Vec2fArray.FromNumpy(m["uv"].astype(np.float32)))
            bind(vis.GetPrim(), material(p + "/m", (0.8, 0.8, 0.8), 0.45, texture=kt.ASSETS / f"{o.kind}.png"))
            for j, hv in enumerate(m["hulls"]):
                cm = UsdGeom.Mesh.Define(stage, f"{p}/c{j}")
                cm.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(hv.astype(np.float32)))
                fcs = hull_faces(o.kind, j, hv)
                cm.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(fcs), 3, np.int32)))
                cm.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(fcs.ravel()))
                cm.CreatePurposeAttr("guide")  # not drawn
                UsdPhysics.CollisionAPI.Apply(cm.GetPrim())
                UsdPhysics.MeshCollisionAPI.Apply(cm.GetPrim()).CreateApproximationAttr("convexHull")
                UsdShade.MaterialBindingAPI.Apply(cm.GetPrim()).Bind(objm, UsdShade.Tokens.weakerThanDescendants, "physics")
        UsdPhysics.RigidBodyAPI.Apply(prim)
        UsdPhysics.MassAPI.Apply(prim).CreateMassAttr(o.mass)
        paths.append(p)
    if box is not None:
        b = UsdGeom.Cube.Define(stage, sp + "/box")
        b.CreateSizeAttr(1.0)
        x = UsdGeom.XformCommonAPI(b)
        x.SetTranslate(Gf.Vec3d(box[0], box[1], 0.04))
        x.SetScale(Gf.Vec3f(0.10, 0.07, 0.08))
        bind(b.GetPrim(), material(sp + "/m_box", (0.55, 0.40, 0.25), 0.8))
        UsdPhysics.CollisionAPI.Apply(b.GetPrim())
        UsdPhysics.RigidBodyAPI.Apply(b.GetPrim())
        UsdPhysics.MassAPI.Apply(b.GetPrim()).CreateMassAttr(0.2)
    lights(light)
    return paths


_cam: dict = {}


class IsaacSim:
    """Same methods as pickbench.Sim, backed by Isaac Sim (PhysX contact, RTX camera)."""

    def __init__(self, scene, seed: int):
        if scene[0] == "cups":  # S2: replayed picks (cup dicts from the bundle)
            objs = [kt.Obj("white", tuple(c["xy"]), c["r"], c["h"], c["mass"], kind="cup") for c in scene[1]]
            box, light, wood = scene[2], (0.8, 0.3, 0.3), (0.78, 0.66, 0.52)
        else:
            objs, box, light, wood = scene
            objs = [o if isinstance(o, kt.Obj) else kt.Obj(o.colour, o.xy, o.r, o.h, o.mass, kind="cup") for o in objs]
        self.cups = objs
        set_payload(0.0)
        self.paths = build_scene(objs, box, light, wood)
        reset()
        self.views = [world.physics_sim_view.create_rigid_body_view(p) for p in self.paths]
        self.ik = pb._ik()
        self.rng = np.random.default_rng(seed + 7)
        self.q = np.zeros(5)
        self.grip = pb.GRIP_OPEN
        self._teleport(self.q)
        self.settle(0.3)

    # motion
    def _tick(self, q, grip):
        if not world.is_playing():
            world.play()
        full = art.get_joint_positions().copy()
        full[idx] = q[:5]
        full[grip_idx] = grip
        ctrl.apply_action(ArticulationAction(joint_positions=full))
        for _ in range(SUB):
            step_spring()

    def _teleport(self, q):
        put(np.asarray(q, float), self.grip)
        self.q = np.array(q, float)

    _teleport_keep_cups = _teleport

    def settle(self, s: float):
        for _ in range(max(int(s * HZ), 1)):
            self._tick(self.q, self.grip)

    def move(self, q1, speed_scale: float = 1.0):
        q1 = np.asarray(q1, float)
        d = np.abs(q1 - self.q)
        vmax = np.radians([j.speed_deg_s for j in model.JOINTS]) * speed_scale
        T = max(float(np.max(1.875 * d / vmax)), 0.2)
        n = int(math.ceil(T * HZ))
        q0 = self.q.copy()
        for k in range(1, n + 1):
            s = k / n
            s = 10 * s**3 - 15 * s**4 + 6 * s**5
            self._tick(q0 + s * (q1 - q0), self.grip)
        self.q = q1

    def line(self, p0, p1, pitch, roll, v=0.05):
        n = max(int(math.ceil(np.linalg.norm(np.subtract(p1, p0)) / v * HZ)), 1)
        for k in range(1, n + 1):
            p = np.asarray(p0) + (np.asarray(p1) - p0) * k / n
            self.q = np.array(self.ik.solve(*p, pitch, roll, q_prev=list(self.q)))
            self._tick(self.q, self.grip)

    def set_grip(self, g, s=1.0):
        self.grip = g
        self.settle(s)

    # camera (pose from the same kinematic model as the MuJoCo bench)
    def _kin(self):
        for a, v in zip(K_ARM, self.q):
            KD.qpos[a] = v
        mujoco.mj_forward(KM, KD)

    def base_to_cam(self) -> np.ndarray:
        self._kin()
        t = np.eye(4)
        t[:3, :3] = KD.cam_xmat[K_CAM].reshape(3, 3) @ np.diag([1.0, -1.0, -1.0])
        t[:3, 3] = KD.cam_xpos[K_CAM]
        return t

    def intrinsics(self):
        from types import SimpleNamespace

        f = (pb.H / 2) / math.tan(math.radians(pb.FOVY) / 2)
        return SimpleNamespace(matrix=np.array([[f, 0, pb.W / 2], [0, f, pb.H / 2], [0, 0, 1.0]]), dist=np.zeros(5))

    def picture(self):
        import omni.replicator.core as rep

        W, H = pb.W, pb.H
        if _cam.get("wh") != (W, H):
            cam = UsdGeom.Camera.Define(stage, "/World/wrist_cam")
            _cam["cam"] = cam
            _cam["rp"] = rep.create.render_product(str(cam.GetPath()), (W, H))
            _cam["rgb"] = rep.AnnotatorRegistry.get_annotator("rgb")
            _cam["rgb"].attach(_cam["rp"])
            _cam["depth"] = rep.AnnotatorRegistry.get_annotator("distance_to_image_plane")
            _cam["depth"].attach(_cam["rp"])
            _cam["wh"] = (W, H)
        cam = _cam["cam"]
        f = (H / 2) / math.tan(math.radians(pb.FOVY) / 2)
        ha = 20.955
        cam.CreateHorizontalApertureAttr(ha)
        cam.CreateVerticalApertureAttr(ha * H / W)
        cam.CreateFocalLengthAttr(float(f) * ha / W)
        cam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 10.0))
        T = self.base_to_cam() @ np.diag([1.0, -1.0, -1.0, 1.0])
        UsdGeom.Xformable(cam).ClearXformOpOrder()
        UsdGeom.Xformable(cam).AddTransformOp().Set(Gf.Matrix4d(T.T.tolist()))
        for _ in range(2):
            self._tick(self.q, self.grip)
        world.step(render=True)
        try:  # by default a capture pauses the timeline, and then physics stops for the rest of the pick
            rep.orchestrator.step(rt_subframes=args.subframes, pause_timeline=False)
        except TypeError:
            rep.orchestrator.step(rt_subframes=args.subframes)
        if not world.is_playing():
            world.play()
        img = np.asarray(_cam["rgb"].get_data())[:, :, :3]
        self._depth = np.asarray(_cam["depth"].get_data(), dtype=np.float32).reshape(H, W)
        return img[:, :, ::-1].copy()

    def depth(self):
        """Depth (m along the camera axis) from the last picture: the depth runs right after picture()."""
        return np.nan_to_num(self._depth, nan=0.0, posinf=0.0)

    def look_from(self, xy, jitter_mm: float = 0.0, jitter_deg: float = 0.0):
        hand = np.array([xy[0], xy[1], pb.LOOK_Z])
        q = self.q
        for _ in range(3):
            q = self.ik.solve(*hand, pb.LOOK_PITCH, 0.0, q_prev=list(self.q))
            self.q = np.array(q, float)
            self._kin()
            hand[:2] += np.asarray(xy) - KD.cam_xpos[K_CAM][:2]
        if jitter_mm or jitter_deg:
            q = np.array(q) + np.radians(self.rng.normal(0, jitter_deg, 5))
            q[0] += self.rng.normal(0, jitter_mm / 1000) / max(np.hypot(*hand[:2]), 0.1)
        self._teleport(q)
        return q

    def cup_pose(self, i: int):
        tf = self.views[i].get_transforms()[0]
        x, y, z, w = tf[3:]
        up_z = 1 - 2 * (x * x + y * y)
        return np.array(tf[:3], float), math.degrees(math.acos(max(-1.0, min(1.0, up_z))))


pb.Sim = IsaacSim  # pickbench.trial builds the simulator by this name
DET = None


def detector():
    global DET
    if DET is None:
        DET = pb.make_detector("omdet")
        log("detector on", getattr(DET, "device", "?"))
    return DET


def loop(key, budget_min, one, seeds):
    """Run trials until the budget or the global deadline; results rows saved as they come."""
    rows = results.get(key, {}).get("rows", [])
    done = {r["seed"] for r in rows}
    t_end = time.time() + budget_min * args.scale * 60
    for s in seeds:
        if s in done:
            continue
        if time.time() > t_end or minutes_left() < 3:
            break
        try:
            r = one(s)
        except Exception as e:
            r = {"seed": s, "result": "error", "reason": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1200:]}
            log(key, s, "error", r["reason"])
        rows.append(r)
        save(key, {"done": False, "rows": rows})
        if len(rows) == 15 and not any(x.get("lift_mm") for x in rows):
            log(key, "WARNING: no object moved in 15 trials (physics not running?)")
        if len(rows) >= 3 and all(x["result"] == "error" for x in rows[-3:]):
            log(key, "3 errors in a row: stopping this test")
            break
        if len(rows) <= 3 or len(rows) % 10 == 0:
            log(key, len(rows), "trials, last:", r.get("ask"), r["result"], r.get("reason", ""))
    ok = sum(r["result"] == "success" for r in rows)
    out = {"n": len(rows), "lifted": ok, "rows": rows}
    if rows and "kind" in rows[0]:
        out["summary"] = kt.summary([r for r in rows if r["result"] != "error"])
    else:
        out["summary"] = pb.summary([r for r in rows if r["result"] != "error"])
    return out


def snapshot(name, sim):
    from PIL import Image

    Image.fromarray(sim.picture()[:, :, ::-1]).save(args.out / "pictures" / f"{name}.png")


def s3_cups():
    """Closed loop on cups, v2 behaviour (start-up scan, look again, flatter grips), same seeds as MuJoCo."""
    pb.SCAN_MODE, pb.RELOOK = "startup", True
    pb.PLANNER.update(pb.V2_PLANNER)
    pb.LOOK_POLICY = json.loads((SIM_DIR / "robotonic_sim" / "look_policy_v72.json").read_text())
    det = detector()
    return loop("S3_cups", 25, lambda s: pb.trial(s, det), range(0, 400))


def s4_objects():
    pb.LOOK_POLICY = json.loads((SIM_DIR / "robotonic_sim" / "look_policy_v72.json").read_text())
    det = detector()
    first = {}

    def one(s):
        r = kt.trial(s, det, scene="normal", sim_cls=IsaacSim)
        if r["kind"] not in first:  # one picture per kind for the report
            first[r["kind"]] = True
        return r
    return loop("S4_objects", 40, one, range(1000, 1600))


def s6_camera():
    """Same scenes, today's camera vs the Gemini 305 colour view (94 x 68 deg), both with the plain look."""
    pb.LOOK_POLICY = None
    det = detector()
    out = {}
    base = dict(model.CAMERA)
    # v7.4 camera block (CAD thread, 24 Dec): Gemini 305 colour 94 x 68 deg, tilted 45 deg down, pod further back
    gem = {"pos": (0.04647, 0.0, 0.08621), "right": (0.0, -1.0, 0.0), "up": (0.7071, 0.0, 0.7071), "fovy_deg": 68.0,
           "aspect": 1.5899}
    pitch0 = pb.LOOK_PITCH
    for label, over, pitch in (("today_v73", {}, pitch0), ("gemini305_v74", gem, -math.radians(45))):
        model.CAMERA = {**base, **over}
        pb.LOOK_PITCH = pitch  # hand pitch that points this camera straight down
        cam_xml = pb.camera_xml()
        global KM, KD, K_CAM
        KM = mujoco.MjModel.from_xml_string(model.to_mjcf(scene=False, hand_extra=cam_xml))
        KD = mujoco.MjData(KM)
        K_CAM = KM.camera("wrist").id
        out[label] = loop(f"S6_{label}", 10, lambda s: kt.trial(s, det, scene="normal", sim_cls=IsaacSim), range(2000, 2300))
        save(f"S6_{label}", out[label])
    model.CAMERA = base
    pb.LOOK_PITCH = pitch0
    pb.camera_xml()
    return {k: {kk: v[kk] for kk in ("n", "lifted", "summary")} for k, v in out.items()}


GEMINI_V74 = {"pos": (0.04647, 0.0, 0.08621), "right": (0.0, -1.0, 0.0), "up": (0.7071, 0.0, 0.7071), "fovy_deg": 68.0,
              "aspect": 1.5899}


def use_camera(over, pitch):
    """Switch the wrist camera (MuJoCo kinematic model that places the Isaac camera, and the bench's camera)."""
    global KM, KD, K_CAM
    model.CAMERA = {**BASE_CAMERA, **over}
    pb.LOOK_PITCH = pitch
    cam_xml = pb.camera_xml()
    KM = mujoco.MjModel.from_xml_string(model.to_mjcf(scene=False, hand_extra=cam_xml))
    KD = mujoco.MjData(KM)
    K_CAM = KM.camera("wrist").id


def r3_fixes():
    """Round 3: Gemini 305 camera (v7.4), same object scenes, without and with the round 3 fixes
    (shape check + ask when unsure, depth for height, slower lift, learned look)."""
    det = detector()
    out = {}
    pol = SIM_DIR / "robotonic_sim" / args.r3_look
    use_camera(GEMINI_V74, -math.radians(45))
    for label, on, budget in (("base", False, 10), ("fixes", True, 16)):
        kt.SMART_PICK = on and "pick" in args.r3_fixes
        kt.USE_DEPTH = on and "depth" in args.r3_fixes
        kt.LIFT_V = 0.03 if on and "slow" in args.r3_fixes else 0.05
        pb.LOOK_POLICY = json.loads(pol.read_text()) if on and "look" in args.r3_fixes else None
        out[label] = loop(f"R3_{label}", budget, lambda s: kt.trial(s, det, scene="normal", sim_cls=IsaacSim),
                          range(1000, 1600))
        save(f"R3_rows_{label}", out[label])  # not "R3_fixes": run() saves the summary under that key
    return {k: {kk: v[kk] for kk in ("n", "lifted", "summary")} for k, v in out.items()}


def s7_hard():
    pb.LOOK_POLICY = json.loads((SIM_DIR / "robotonic_sim" / "look_policy_v72.json").read_text())
    det = detector()
    scenes = ("dim", "side", "clutter")
    return loop("S7_hard", 20, lambda s: kt.trial(s, det, scene=scenes[s % 3], sim_cls=IsaacSim), range(3000, 3600))


def s0_pictures():
    """A few camera pictures and checks before the long runs (catches a broken scene early)."""
    out = {}
    for k, kind in enumerate(kt.KINDS):
        sc = kt.make_scene(np.random.default_rng(k), kind, "normal")
        sim = IsaacSim(sc, k)
        sim.look_from(np.array(sc[0][0].xy))
        snapshot(f"S0_{kind}", sim)
        out[kind] = {"pose_after_settle": [round(float(v), 4) for v in sim.cup_pose(0)[0]], "tilt": round(sim.cup_pose(0)[1], 1)}
    return out


BASE_CAMERA = dict(model.CAMERA)
plan = [("R3_fixes", r3_fixes), ("S0_pictures", s0_pictures), ("S1_spring", s1_spring), ("S2_replay", s2_replay), ("S3_cups", s3_cups),
        ("S4_objects", s4_objects), ("S7_hard", s7_hard), ("S6_camera", s6_camera)]
for key, fn in plan:
    if want(key.split("_")[0]) and minutes_left() > 3:
        run(key, fn)
save("finished_s", round(time.time() - T_START, 1))
log("all done")
app.close()
