"""RA-1 gearbox, 120 mm version for the STS3215 servo (2026-12-13).

Ricardo's envelope: 120 mm outside diameter, ring gear tooth tips at 105 mm.
Module 1.5, sun 12 / planets 30 / ring 72 -> 1:7 (ring pitch 108, tip 105).
Only ~4 mm of wall is left outside the teeth, so the ring is ONE piece with
straight (spur) teeth: everything slides in axially, no split halves and no
bolts through the thin wall. End caps bolt into the thick zones above and
below the teeth. Servo geometry measured from STS3215_03a v1.step.

Run:  python ra1_120.py OUTDIR [SERVO_STEP]   (needs cadquery)
With SERVO_STEP the real servo is placed in the assembly and checked for
clashes with the cradle and sun hub."""
import math, sys, pathlib
import cadquery as cq
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import planetary as pg

P = pg.P
P.update(m=1.5, pa=25.0, zs=12, zp=30, zr=72, face=20.0, helix=0.0,
         backlash=0.15, clearance=0.25, input="servo")
OD = 120.0
BOLT_R = 50.0          # M3 screws into the solid zones above/below the teeth

# STS3215 measured from the STEP (shaft axis = origin, servo top face = 0)
S = dict(
    body_x=(-35.2, 10.2), body_y=12.4, body_h=35.3,   # body extent from top face
    horn_r=10.0, horn_top=2.8,                         # horn disc dia 20, top 2.8 above face
    horn_bc=13.86, horn_hole=3.2,                      # 4 holes (tapped 2.5) at +-4.9, +-4.9
    top_holes=[(-8.3, 10.2), (-8.3, -10.2), (-29.0, 10.2), (-29.0, -10.2)],  # M2 in top face
)

def build():
    m, face, cl, gap, plate = P["m"], P["face"], P["clearance"], P["gap"], P["plate"]
    a = pg.rp(P["zs"]) + pg.rp(P["zp"])
    n = P["n_planets"]
    r_car = a + pg.rp(P["zp"]) * 0.45
    bore = r_car + cl + 1                       # free space for the carrier plates
    z_rb = -gap - plate - 1                     # ring housing bottom
    deck = 3.8
    servo_top = z_rb - deck
    horn_top = servo_top + S["horn_top"]
    parts = {}

    # sun: spur gear + hub down to the horn
    sun = pg.external_gear(P["zs"], +1)
    hub_r = 12.0
    hub = cq.Workplane("XY").workplane(offset=horn_top).circle(hub_r).extrude(-gap - horn_top)
    hub = hub.cut(cq.Workplane("XY").workplane(offset=horn_top).circle(S["horn_r"] + 0.15).extrude(1.0))
    hub = hub.cut(cq.Workplane("XY").workplane(offset=horn_top).circle(3.2).extrude(2.5))  # horn centre screw
    sun = sun.union(hub)
    sun = sun.cut(cq.Workplane("XY").workplane(offset=horn_top - 1)
                  .pushPoints([(4.9 * sx, 4.9 * sy) for sx in (1, -1) for sy in (1, -1)])
                  .circle(S["horn_hole"] / 2).extrude(-horn_top + 1 - gap + 0.01))
    # counterbores from above for the M3 heads (reached before the planets go in)
    sun = sun.cut(cq.Workplane("XY").workplane(offset=-gap - 2.2)
                  .pushPoints([(4.9 * sx, 4.9 * sy) for sx in (1, -1) for sy in (1, -1)])
                  .circle(2.9).extrude(face + 5))
    parts["sun"] = sun

    d, D, B = P["planet_brg"]
    parts["planet"] = pg.external_gear(P["zp"], -1).cut(cq.Workplane("XY").circle(D / 2).extrude(face))

    # carrier (two halves joined by 3 bridges, M3 screws)
    lower = cq.Workplane("XY").workplane(offset=-gap - plate).circle(r_car).extrude(plate)
    upper = cq.Workplane("XY").workplane(offset=face + gap).circle(r_car).extrude(plate)
    car = lower.union(upper)
    bridge_r = a * 0.9
    for i in range(n):
        ang = math.radians(360 / n * (i + 0.5))
        car = car.union(cq.Workplane("XY").workplane(offset=-gap)
                        .center(bridge_r * math.cos(ang), bridge_r * math.sin(ang)).circle(4.5).extrude(face + 2 * gap))
    od, oD, oB = P["out_brg"]
    hub_top = face + gap + plate + oB + 3
    car = car.union(cq.Workplane("XY").workplane(offset=face + gap + plate).circle(od / 2).extrude(oB + 3))
    car = car.cut(cq.Workplane("XY").workplane(offset=-gap - plate - 1).circle(hub_r + cl + 0.5).extrude(plate + gap + 1))
    # sun screw access: holes in the upper carrier over the sun counterbores
    car = car.cut(cq.Workplane("XY").workplane(offset=face).circle(9.5).extrude(hub_top))
    for i in range(n):
        ang = math.radians(360 / n * i)
        car = car.cut(cq.Workplane("XY").workplane(offset=-gap - plate - 1)
                      .center(a * math.cos(ang), a * math.sin(ang)).circle(P["pin_d"] / 2 - 0.05)
                      .extrude(face + 2 * gap + 2 * plate + 2))
        ang2 = math.radians(360 / n * (i + 0.5))
        x, y = bridge_r * math.cos(ang2), bridge_r * math.sin(ang2)
        car = car.cut(cq.Workplane("XY").workplane(offset=-gap - plate - 1).center(x, y).circle(1.25)
                      .extrude(face + 2 * gap + plate + 1))
        car = car.cut(cq.Workplane("XY").workplane(offset=face + gap).center(x, y).circle(1.7).extrude(oB + plate + 3.1))
    car = car.cut(cq.Workplane("XY").workplane(offset=hub_top - 8).polarArray(16, 30, 360, 6).circle(1.25).extrude(8))
    parts["carrier_lower"] = car.intersect(cq.Workplane("XY").workplane(offset=-50).circle(200).extrude(50 + face + gap))
    parts["carrier_upper"] = car.intersect(cq.Workplane("XY").workplane(offset=face + gap).circle(200).extrude(60))

    # one-piece ring housing: teeth z 0..face, solid zones below and above
    z_top = face + gap + plate + 1
    ring = cq.Workplane("XY").workplane(offset=z_rb).circle(OD / 2).extrude(z_top - z_rb)
    ring = ring.cut(cq.Workplane("XY").workplane(offset=z_rb - 1).circle(bore).extrude(z_top - z_rb + 2))
    ring = ring.cut(cq.Workplane("XY").circle(pg.rp(P["zr"]) - m).extrude(face))
    ring = ring.cut(pg.ring_cutter(P["zr"], -1))
    for z0, h in ((z_rb - 0.01, -z_rb - 0.5), (face + 0.5, z_top - face - 0.5 + 0.01)):
        ring = ring.cut(cq.Workplane("XY").workplane(offset=z0).polarArray(BOLT_R, 0, 360, 6).circle(1.25).extrude(h))
    parts["ring_housing"] = ring

    # top cap with the 6810 output bearing
    cap_h = oB + 2
    cap = cq.Workplane("XY").workplane(offset=z_top).circle(OD / 2).extrude(cap_h)
    cap = cap.cut(cq.Workplane("XY").workplane(offset=z_top - 0.01).circle(oD / 2).extrude(oB + 0.01))
    cap = cap.cut(cq.Workplane("XY").workplane(offset=z_top).circle(oD / 2 - 3).extrude(cap_h + 1))
    cap = cap.cut(cq.Workplane("XY").workplane(offset=z_top - 1).polarArray(BOLT_R, 0, 360, 6).circle(1.7).extrude(cap_h + 2))
    cap = cap.cut(cq.Workplane("XY").workplane(offset=z_top + cap_h - 2).polarArray(BOLT_R, 0, 360, 6).circle(3.0).extrude(3))
    parts["top_cap"] = cap

    # servo cradle: deck the servo hangs from (4 x M2 into its top face) + pocket
    floor = 3.0
    z0 = servo_top - S["body_h"] - floor
    c = cq.Workplane("XY").workplane(offset=z0).circle(OD / 2).extrude(z_rb - z0)
    x0, x1 = S["body_x"]; y = S["body_y"]
    c = c.cut(cq.Workplane("XY").workplane(offset=servo_top - S["body_h"])
              .center((x0 + x1) / 2, 0).rect(x1 - x0 + 0.5, 2 * y + 0.5).extrude(S["body_h"]))
    c = c.cut(cq.Workplane("XY").workplane(offset=servo_top - 0.01).circle(hub_r + 0.75).extrude(deck + 0.02))
    # raised label area on the servo top face (measured: x -34.8..-10.7 from the shaft, y +-7, 1.1 mm high)
    c = c.cut(cq.Workplane("XY").workplane(offset=servo_top - 0.01).center(-22.7, 0).rect(25.6, 14.8).extrude(1.5))
    c = c.cut(cq.Workplane("XY").workplane(offset=servo_top - 0.01).pushPoints(S["top_holes"]).circle(1.2).extrude(deck + 0.02))
    c = c.cut(cq.Workplane("XY").workplane(offset=z_rb - 2.0).pushPoints(S["top_holes"]).circle(2.0).extrude(2.01))
    c = c.cut(cq.Workplane("XY").workplane(offset=z0 - 1).center(x0 + 6, 0).rect(10, 16).extrude(floor + 2))   # cable
    # bolts up into the ring housing, heads counterbored in the bottom
    c = c.cut(cq.Workplane("XY").workplane(offset=z0 - 1).polarArray(BOLT_R, 0, 360, 6).circle(1.7).extrude(z_rb - z0 + 2))
    c = c.cut(cq.Workplane("XY").workplane(offset=z0 - 1).polarArray(BOLT_R, 0, 360, 6).circle(3.0).extrude(z_rb - z0 - 6 + 1))
    # lighten: two side pockets beside the servo, away from the bolts
    for sy in (1, -1):
        c = c.cut(cq.Workplane("XY").workplane(offset=z0 + floor).center(-8, sy * (y + 4 + 11))
                  .rect(60, 22).extrude(servo_top - z0 - floor - 2))
    parts["servo_cradle"] = c
    return parts, a, servo_top

def place_servo(path, servo_top):
    """Real servo from the STEP: its shaft is at x=12.5, top face at z=15.9."""
    s = cq.importers.importStep(path)
    return s.translate((-12.5, 0, servo_top - 15.9))

def main(outdir, servo_step=None):
    out = pathlib.Path(outdir); out.mkdir(parents=True, exist_ok=True)
    print(f"ratio 1:{1 + P['zr'] / P['zs']:.0f}, ring pitch {P['m'] * P['zr']:.1f} mm, "
          f"tip {P['m'] * P['zr'] - 2 * P['m']:.1f} mm, root {P['m'] * P['zr'] + 2.5 * P['m']:.2f} mm, OD {OD}")
    print(f"gear mesh overlap (mm^2, want 0): {pg.mesh_check():.3f}")
    parts, a, servo_top = build()
    for name, p in parts.items():
        cq.exporters.export(p, str(out / f"{name}.stl"), tolerance=0.02, angularTolerance=0.1)
        bb = p.val().BoundingBox()
        print(f"  {name:14s} {p.val().Volume()/1000:6.1f} cm3  {bb.xlen:5.1f} x {bb.ylen:5.1f} x {bb.zlen:5.1f} mm")
    asm = cq.Assembly()
    for name, p in parts.items():
        if name == "planet":
            for i, pl in enumerate(pg.place_planets(p, a)):
                asm.add(pl, name=f"planet{i}", color=cq.Color("gold"))
        else:
            asm.add(p, name=name, color=cq.Color("gray50" if "ring" in name or "cap" in name or "cradle" in name
                                                 else "steelblue" if "carrier" in name else "orange"))
    if servo_step:
        sv = place_servo(servo_step, servo_top)
        asm.add(sv, name="STS3215", color=cq.Color("gray20"))
        for name in ("servo_cradle", "sun"):
            v = sum(parts[name].intersect(cq.Workplane().add(sol)).val().Volume() for sol in sv.solids().vals())
            print(f"clash servo x {name}: {v:.3f} mm3 (want 0)")
    asm.export(str(out / "ra1_120_servo_assembly.step"))
    print("wrote", out)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out", sys.argv[2] if len(sys.argv) > 2 else None)
