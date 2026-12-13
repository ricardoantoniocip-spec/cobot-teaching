"""Exploded view PNG of the RA-1 gearbox from the STL files.
Run: python render.py STLDIR OUT.png   (needs numpy-stl, matplotlib)"""
import sys, math, pathlib, numpy as np
from stl import mesh
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from planetary import P, rp, planet_phase
if (pathlib.Path(sys.argv[1]) / "ring_housing.stl").exists():
    import ra1_120  # noqa: F401  (switches P to the 120 mm gear set)

d = pathlib.Path(sys.argv[1]); out = sys.argv[2]
a = rp(P["zs"]) + rp(P["zp"])
# (file, colour, z lift for the exploded view, copies)
layout = [("back_plate", "#555555", -60), ("motor_can", "#888888", -40), ("servo_cradle", "#777777", -50), ("ring_lower", "#9aa5b1", 0),
          ("carrier_lower", "#3d7ab8", 25), ("sun_lower", "#e8892c", 50), ("sun_upper", "#e8892c", 70), ("planet", "#e8c22c", 50),
          ("ring_upper", "#c9d1d9", 85), ("carrier_upper", "#3d7ab8", 120),
          # 120 mm version (ra1_120.py)
          ("servo", "#333333", -110), ("sun", "#e8892c", 40), ("ring_housing", "#c9d1d9", 85),
          ("top_cap", "#9aa5b1", 150)]
fig = plt.figure(figsize=(8, 10)); ax = fig.add_subplot(111, projection="3d")
light = np.array([0.4, -0.5, 0.8]); light /= np.linalg.norm(light)
for name, col, dz in layout:
    if not (d / f"{name}.stl").exists():
        continue
    m = mesh.Mesh.from_file(str(d / f"{name}.stl"))
    copies = []
    if name == "planet":
        for i in range(P["n_planets"]):
            ang = 2 * math.pi * i / P["n_planets"]; ph = math.radians(planet_phase(i))
            R = np.array([[math.cos(ph), -math.sin(ph), 0], [math.sin(ph), math.cos(ph), 0], [0, 0, 1]])
            v = m.vectors @ R.T + np.array([a * math.cos(ang), a * math.sin(ang), 0])
            copies.append(v)
    else:
        copies.append(m.vectors.copy())
    for v in copies:
        v = v + np.array([0, 0, dz])
        n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
        shade = 0.45 + 0.55 * np.clip(n @ light, 0, 1)
        base = np.array(matplotlib.colors.to_rgb(col))
        pc = Poly3DCollection(v, facecolors=np.clip(base[None, :] * shade[:, None], 0, 1), linewidths=0)
        ax.add_collection3d(pc)
ax.set_xlim(-65, 65); ax.set_ylim(-65, 65); ax.set_zlim(-170, 190)
ax.set_box_aspect((130, 130, 360)); ax.view_init(elev=22, azim=-55); ax.set_axis_off()
ax.set_title(f"Robotonic RA-1 gearbox, exploded (1:7, module {P['m']}, helix {P['helix']:g}°, input: {P['input']})", fontsize=10)
plt.tight_layout(); plt.savefig(out, dpi=110)
print("wrote", out)
