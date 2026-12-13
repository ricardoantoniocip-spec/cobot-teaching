"""Robotonic RA-1 actuator gearbox, v0.1: single-stage herringbone planetary, 1:7.
Sun 12T in, ring 72T fixed, 3 planets 30T, carrier = output.  Units: mm.

Run:  python planetary.py OUTDIR      -> mesh check + STL per part + STEP assembly
Needs: pip install cadquery
Change the numbers in P and re-run. input="servo" (default) drives the sun
from an STS3215 horn and makes a servo cradle; input="bldc" uses an 8108
motor. Measure your servo/motor (SERVO_*, MOTOR_*) before printing."""
import math, sys, pathlib
import cadquery as cq

P = dict(
    m=1.25,            # module (mm). 1.25 is a good size for a 0.4 mm nozzle
    pa=25.0,           # pressure angle (deg). 25 avoids undercut on a 12T sun
    zs=12, zp=30, zr=72,
    n_planets=3,
    face=20.0,         # total face width (two 10 mm helix halves)
    helix=25.0,        # helix angle (deg). 0 = plain spur gears
    backlash=0.15,     # tooth thinning per gear (mm on pitch circle), printer fit
    clearance=0.25,    # radial gap between printed parts that move
    # bearings
    planet_brg=(3, 7, 3),      # 683ZZ x2 per planet (d, D, B)
    out_brg=(50, 65, 7),       # 6810-2RS output bearing (d, D, B)
    pin_d=3.0,                 # steel dowel / M3 shoulder bolt for planets
    # housing
    wall=4.0, housing_bolts=6, bolt_d=3.4,
    plate=4.0,                 # carrier plate thickness
    gap=1.0,                   # axial gap gear <-> carrier plate
    # motor interface: Hobbywing M8108 datasheet values (87.1 x 26.9 mm,
    # stator 4 x M4 on D36, rotor 4 x M3 on D20). Measure your motor!
    MOTOR_rotor_d=87.1,        # outrunner rotor outside diameter
    MOTOR_h=27.0,              # motor height incl. rotor top
    MOTOR_stator_bc=36.0,      # stator mount bolt circle (4 x M4)
    MOTOR_stator_hole=4.4,
    MOTOR_rotor_bc=20.0,       # rotor top bolt circle for the sun hub (4 x M3)
    # input: "servo" = Feetech STS3215 (Ricardo's servos, 2026-12-13), "bldc" = 8108
    input="servo",
    # STS3215 interface. Body size from the arm concept model; horn numbers are
    # PLACEHOLDERS: measure your horn and servo ears before printing.
    SERVO_body=(45.2, 24.7, 35.0),   # length, width, height (mm)
    SERVO_shaft_off=11.3,            # shaft axis from body centre, along length
    SERVO_horn_d=22.0, SERVO_horn_h=3.5,
    SERVO_horn_bc=14.0,              # horn screw circle (4 x M2)
    SERVO_ear_below_top=9.0, SERVO_ear_t=2.5, SERVO_ear_len=59.2,
    SERVO_ear_holes=(26.5, 7.0),     # ear screw holes at (+-x, +-y) from body centre, M2
)

def rp(z): return P["m"] * z / 2

def inv(a): return math.tan(a) - a

def tooth_outline(z, *, add, ded, thick_adj, steps=8):
    """Closed 2D outline of an external involute gear (list of (x, y)).
    add/ded = addendum/dedendum in mm; thick_adj = change of tooth thickness
    on the pitch circle (mm, negative = thinner)."""
    m, pa = P["m"], math.radians(P["pa"])
    r = rp(z); rb = r * math.cos(pa); ra = r + add; rf = max(r - ded, 0.5)
    half = (math.pi * m / 2 + thick_adj) / (2 * r)      # half tooth angle at pitch
    def flank_angle(rr):
        if rr <= rb: return half + inv(pa)
        return half + inv(pa) - inv(math.acos(rb / rr))
    r_start = max(rf, rb)
    radii = [r_start + (ra - r_start) * i / steps for i in range(steps + 1)]
    pts = []
    pitch = 2 * math.pi / z
    for k in range(z):
        c = k * pitch
        right = []
        if rf < rb: right.append((rf, flank_angle(rb)))
        right += [(rr, flank_angle(rr)) for rr in radii]
        tip_a = flank_angle(ra)
        # right flank (c - angle), tip, left flank (c + angle)
        for rr, a in right: pts.append((rr * math.cos(c - a), rr * math.sin(c - a)))
        for t in (-0.5, 0.0, 0.5):
            a = c + t * tip_a
            pts.append((ra * math.cos(a), ra * math.sin(a)))
        for rr, a in reversed(right): pts.append((rr * math.cos(c + a), rr * math.sin(c + a)))
        # root arc to next tooth
        a0 = c + flank_angle(rf if rf > rb else rb)
        a1 = c + pitch - flank_angle(rf if rf > rb else rb)
        for t in (0.25, 0.5, 0.75):
            a = a0 + (a1 - a0) * t
            pts.append((rf * math.cos(a), rf * math.sin(a)))
    return pts

def gear_solid(pts, r_pitch, hand, face, helix):
    """Herringbone extrusion of a 2D outline, centred on z=0 .. face."""
    h = face / 2
    if helix == 0:  # plain spur gear
        return cq.Workplane("XY").polyline(pts).close().extrude(face)
    twist = 0.0 if helix == 0 else math.degrees(h * math.tan(math.radians(helix)) / r_pitch) * hand
    lower = cq.Workplane("XY").polyline(pts).close().twistExtrude(h, twist)
    upper = (cq.Workplane("XY").workplane(offset=h).transformed(rotate=(0, 0, twist))
             .polyline(pts).close().twistExtrude(h, -twist))
    return lower.union(upper)

def external_gear(z, hand):
    m = P["m"]
    pts = tooth_outline(z, add=m, ded=1.25 * m, thick_adj=-P["backlash"])
    return gear_solid(pts, rp(z), hand, P["face"], P["helix"])

def ring_cutter(z, hand):
    """Solid whose teeth are the ring's tooth SPACES (internal gear)."""
    m = P["m"]
    pts = tooth_outline(z, add=1.25 * m, ded=m + 0.5, thick_adj=+P["backlash"])
    # half a ring pitch so planet teeth face ring gaps (checked by mesh_check)
    off = math.radians(180 / z)
    pts = [(x * math.cos(off) - y * math.sin(off), x * math.sin(off) + y * math.cos(off)) for x, y in pts]
    return gear_solid(pts, rp(z), hand, P["face"], P["helix"])

def planet_phase(i):
    """Rotation (deg) of planet i so that it meshes with sun and ring."""
    zs, zp, n = P["zs"], P["zp"], P["n_planets"]
    phi = 2 * math.pi * i / n
    sun_phase = (phi * zs / (2 * math.pi)) % 1.0
    psi = phi + math.pi - (sun_phase + 0.5) * 2 * math.pi / zp
    return math.degrees(psi)

# ------------------------------------------------------------------ parts
def make_parts():
    m, face, cl = P["m"], P["face"], P["clearance"]
    a = rp(P["zs"]) + rp(P["zp"])                      # centre distance sun-planet
    n = P["n_planets"]
    zr_root = rp(P["zr"]) + 1.25 * m
    ring_od = 2 * (zr_root + P["wall"]) + 2 * (P["bolt_d"] + 2 * P["wall"])
    bolt_r = zr_root + P["wall"] + P["bolt_d"] / 2 + 1.5
    plate, gap = P["plate"], P["gap"]
    parts = {}

    # sun: gear + hub flange that bolts to the rotor top
    sun = external_gear(P["zs"], +1).translate((0, 0, 0))
    servo = P["input"] == "servo"
    hub_bc = P["SERVO_horn_bc"] if servo else P["MOTOR_rotor_bc"]
    hub_r = max(hub_bc / 2 + 5, P["SERVO_horn_d"] / 2 + 1 if servo else 0)
    hub = (cq.Workplane("XY").workplane(offset=-plate - gap).circle(hub_r)
           .extrude(plate))
    hub = hub.union(cq.Workplane("XY").workplane(offset=-gap).circle(rp(P["zs"]) - 1.25 * m)
                    .extrude(gap))
    hub = hub.faces("<Z").workplane().polarArray(hub_bc / 2, 45, 360, 4).hole(2.2 if servo else 3.2)
    if servo:  # shallow pocket that centres the horn
        hub = hub.cut(cq.Workplane("XY").workplane(offset=-plate - gap).circle(P["SERVO_horn_d"] / 2 + 0.15).extrude(1.0))
    # herringbone gears cannot slide together axially, so the sun is split at
    # the mid-plane like the ring. The upper half sits on a 5 mm hex post
    # (60 deg steps = whole teeth, so the halves always line up) and is
    # clamped by a central low-head M3x12 screw.
    h = face / 2
    upper_zone = cq.Workplane("XY").workplane(offset=h).circle(50).extrude(h + 1)
    sun_low = sun.cut(upper_zone).union(hub)
    post = cq.Workplane("XY").workplane(offset=h).polygon(6, 5.0 / math.cos(math.radians(30))).extrude(6)
    sun_low = sun_low.union(post).cut(cq.Workplane("XY").workplane(offset=-plate - gap - 1).circle(1.25)
                                     .extrude(face + plate + gap + 2))
    sun_up = sun.intersect(upper_zone)
    sun_up = sun_up.cut(cq.Workplane("XY").workplane(offset=h).polygon(6, 5.3 / math.cos(math.radians(30))).extrude(6.3))
    sun_up = sun_up.cut(cq.Workplane("XY").workplane(offset=h).circle(1.7).extrude(h + 1))
    sun_up = sun_up.cut(cq.Workplane("XY").workplane(offset=face - 2.5).circle(3.0).extrude(3))  # low-head M3x12 (DIN 7984)
    parts["sun_lower"] = sun_low
    parts["sun_upper"] = sun_up

    # planet: gear with bearing bore (2 x 683ZZ pressed from both ends)
    d, D, B = P["planet_brg"]
    planet = external_gear(P["zp"], -1)
    planet = planet.cut(cq.Workplane("XY").circle(D / 2).extrude(face))
    parts["planet"] = planet

    # carrier: two plates + 3 bridges between the planets, pins at radius a
    r_car = a + rp(P["zp"]) * 0.45
    bridge_r = a * 0.9
    def carrier_plate(z0):
        w = cq.Workplane("XY").workplane(offset=z0).circle(r_car).extrude(plate)
        return w
    lower = carrier_plate(-gap - plate)
    upper = carrier_plate(face + gap)
    bridges = None
    for i in range(n):
        ang = 360 / n * (i + 0.5)
        b = (cq.Workplane("XY").workplane(offset=-gap).center(bridge_r * math.cos(math.radians(ang)),
             bridge_r * math.sin(math.radians(ang))).circle(5).extrude(face + 2 * gap))
        bridges = b if bridges is None else bridges.union(b)
    carrier = lower.union(upper).union(bridges)
    # hollow centre so the sun passes; output hub on top that sits in the 6810
    od, oD, oB = P["out_brg"]
    out_hub = cq.Workplane("XY").workplane(offset=face + gap + plate).circle(od / 2).extrude(oB + 3)
    carrier = carrier.union(out_hub)
    carrier = carrier.cut(cq.Workplane("XY").workplane(offset=-gap - plate - 1)
                          .circle(hub_r + cl).extrude(plate + 1))
    carrier = carrier.cut(cq.Workplane("XY").workplane(offset=-gap - 1)
                          .circle(rp(P["zs"]) + m + 1.5).extrude(gap + 1))
    for i in range(n):
        ang = math.radians(360 / n * i)
        pin = (cq.Workplane("XY").workplane(offset=-gap - plate - 1)
               .center(a * math.cos(ang), a * math.sin(ang)).circle(P["pin_d"] / 2 - 0.05)
               .extrude(face + 2 * gap + 2 * plate + 2))
        carrier = carrier.cut(pin)
    # M3 screws through the bridges join the two carrier halves (tap 2.5 mm,
    # clearance 3.4 mm in the upper plate)
    for i in range(n):
        ang = math.radians(360 / n * (i + 0.5))
        x, y = bridge_r * math.cos(ang), bridge_r * math.sin(ang)
        carrier = carrier.cut(cq.Workplane("XY").workplane(offset=-gap - plate - 1).center(x, y)
                              .circle(1.25).extrude(face + 2 * gap + plate + 1))
        carrier = carrier.cut(cq.Workplane("XY").workplane(offset=face + gap).center(x, y)
                              .circle(1.7).extrude(plate + P["out_brg"][2] + 3.01))
    # output bolt pattern (6 x M3 on r=16, between the bridge screws) + 6x2.5 encoder magnet pocket
    top = face + gap + plate + oB + 3
    carrier = carrier.cut(cq.Workplane("XY").workplane(offset=top - 8).polarArray(16, 30, 360, 6)
                          .circle(1.4).extrude(8))
    carrier = carrier.cut(cq.Workplane("XY").workplane(offset=top - 2.6).circle(3.05).extrude(2.6))
    # split into two printable halves at the bridge mid-plane is left to CAD;
    # v0.1 prints as two parts: plate+bridges (lower) and plate+hub (upper)
    parts["carrier_lower"] = carrier.intersect(cq.Workplane("XY").workplane(offset=-50).circle(200).extrude(50 + face + gap))
    parts["carrier_upper"] = carrier.intersect(cq.Workplane("XY").workplane(offset=face + gap).circle(200).extrude(50))

    # ring halves: fixed internal gear inside the housing ring
    def ring_half(z0, z1, extra_below=0.0, extra_above=0.0):
        body = (cq.Workplane("XY").workplane(offset=z0 - extra_below).circle(ring_od / 2)
                .extrude(z1 - z0 + extra_below + extra_above))
        bore = cq.Workplane("XY").workplane(offset=z0).circle(rp(P["zr"]) - m).extrude(z1 - z0)
        cutter = ring_cutter(P["zr"], -1).intersect(
            cq.Workplane("XY").workplane(offset=z0).circle(200).extrude(z1 - z0))
        body = body.cut(bore).cut(cutter)
        body = body.cut(cq.Workplane("XY").workplane(offset=z0 - extra_below - 1)
                        .polarArray(bolt_r, 0, 360, P["housing_bolts"]).circle(P["bolt_d"] / 2)
                        .extrude(z1 - z0 + extra_below + extra_above + 2))
        return body
    low = ring_half(0, face / 2, extra_below=gap + plate + 1)
    low = low.cut(cq.Workplane("XY").workplane(offset=-gap - plate - 1.01)
                  .circle(r_car + cl + 1).extrude(gap + plate + 1.01))
    parts["ring_lower"] = low
    high = ring_half(face / 2, face, extra_above=gap + plate + oB + 3)
    high = high.cut(cq.Workplane("XY").workplane(offset=face).circle(r_car + cl + 1).extrude(gap + plate + 0.5))
    seat_z = face + gap + plate + 0.5
    high = high.cut(cq.Workplane("XY").workplane(offset=seat_z).circle(oD / 2).extrude(oB))
    high = high.cut(cq.Workplane("XY").workplane(offset=seat_z).circle(oD / 2 - 3).extrude(oB + 10))
    parts["ring_upper"] = high

    if servo:
        parts["servo_cradle"] = servo_cradle(ring_od, bolt_r)
        return parts, a
    # motor can: tube from back plate to the ring, around the outrunner rotor
    can_z0 = -gap - plate - 1 - P["MOTOR_h"] - 3
    can = (cq.Workplane("XY").workplane(offset=can_z0).circle(ring_od / 2)
           .circle(P["MOTOR_rotor_d"] / 2 + 1.5).extrude(P["MOTOR_h"] + 3))
    can = can.cut(cq.Workplane("XY").workplane(offset=can_z0 - 1)
                  .polarArray(bolt_r, 0, 360, P["housing_bolts"]).circle(P["bolt_d"] / 2)
                  .extrude(P["MOTOR_h"] + 5))
    parts["motor_can"] = can
    back = (cq.Workplane("XY").workplane(offset=can_z0 - 4).circle(ring_od / 2).extrude(4))
    back = back.faces("<Z").workplane().hole(14)  # cable / encoder window
    back = back.cut(cq.Workplane("XY").workplane(offset=can_z0 - 5)
                    .polarArray(P["MOTOR_stator_bc"] / 2, 45, 360, 4).circle(P["MOTOR_stator_hole"] / 2).extrude(6))
    back = back.cut(cq.Workplane("XY").workplane(offset=can_z0 - 5)
                    .polarArray(bolt_r, 0, 360, P["housing_bolts"]).circle(P["bolt_d"] / 2).extrude(6))
    parts["back_plate"] = back
    return parts, a

def servo_cradle(ring_od, bolt_r):
    """Block under the gearbox that holds the STS3215 with its shaft on the
    gearbox axis. Servo sits in a pocket, ears rest on a ledge (M2 screws)."""
    L, W, H = P["SERVO_body"]; off = P["SERVO_shaft_off"]
    top = -P["gap"] - P["plate"] - P["SERVO_horn_h"]      # servo top face
    z_ring = -P["gap"] - P["plate"] - 1                     # ring_lower bottom
    floor = 3.0
    z0 = top - H - floor
    c = cq.Workplane("XY").workplane(offset=z0).circle(ring_od / 2).extrude(z_ring - z0)
    cx = -off                                               # body centre (shaft at 0)
    c = c.cut(cq.Workplane("XY").workplane(offset=top - H).center(cx, 0).rect(L + 0.4, W + 0.4).extrude(H + 20))
    ear_z = top - P["SERVO_ear_below_top"] - P["SERVO_ear_t"] / 2
    c = c.cut(cq.Workplane("XY").workplane(offset=ear_z).center(cx, 0)
              .rect(P["SERVO_ear_len"] + 0.6, W + 0.4).extrude(top - ear_z + 20))
    hx, hy = P["SERVO_ear_holes"]
    c = c.cut(cq.Workplane("XY").workplane(offset=ear_z - 8).pushPoints(
        [(cx + sx * hx, sy * hy) for sx in (1, -1) for sy in (1, -1)]).circle(0.8).extrude(8.1))
    c = c.cut(cq.Workplane("XY").workplane(offset=top).circle(P["SERVO_horn_d"] / 2 + 1.5).extrude(z_ring - top + 0.1))
    c = c.cut(cq.Workplane("XY").workplane(offset=z0 - 1).center(cx - L / 2 + 6, 0).rect(10, 14).extrude(floor + 2))  # cable
    # lighten the sides
    for sy in (1, -1):
        c = c.cut(cq.Workplane("XY").workplane(offset=z0 + floor).center(0, sy * (W / 2 + 4 + 14))
                  .rect(70, 28).extrude(top - P["SERVO_ear_below_top"] - 4 - z0 - floor))
    c = c.cut(cq.Workplane("XY").workplane(offset=z0 - 1).polarArray(bolt_r, 0, 360, P["housing_bolts"])
              .circle(P["bolt_d"] / 2).extrude(z_ring - z0 + 2))
    return c

def place_planets(planet, a):
    out = []
    for i in range(P["n_planets"]):
        ang = 360 / P["n_planets"] * i
        out.append(planet.rotate((0, 0, 0), (0, 0, 1), planet_phase(i))
                   .translate((a * math.cos(math.radians(ang)), a * math.sin(math.radians(ang)), 0)))
    return out

def mesh_check():
    """2D overlap (mm^2) of sun/planet and ring/planet at the bottom, middle and
    top of one helix half. All values should be 0. Fast (seconds)."""
    m = P["m"]; a = rp(P["zs"]) + rp(P["zp"]); h = P["face"] / 2
    def face(pts): return cq.Workplane().polyline(pts).close().extrude(1).val()
    def tw(z): return math.degrees(h * math.tan(math.radians(P["helix"])) / rp(z))
    sun = tooth_outline(P["zs"], add=m, ded=1.25 * m, thick_adj=-P["backlash"])
    pl = tooth_outline(P["zp"], add=m, ded=1.25 * m, thick_adj=-P["backlash"])
    cut = tooth_outline(P["zr"], add=1.25 * m, ded=m + 0.5, thick_adj=P["backlash"])
    blank = cq.Workplane().circle(rp(P["zr"]) + 5).circle(rp(P["zr"]) - m).extrude(1).val()
    worst = 0.0
    for frac in (0.0, 0.5, 1.0):
        S = face(sun).rotate((0, 0, 0), (0, 0, 1), tw(P["zs"]) * frac)
        R = blank.cut(face(cut).rotate((0, 0, 0), (0, 0, 1), 180 / P["zr"] - tw(P["zr"]) * frac))
        for i in range(P["n_planets"]):
            ang = math.radians(360 / P["n_planets"] * i)
            Pl = (face(pl).rotate((0, 0, 0), (0, 0, 1), planet_phase(i) - tw(P["zp"]) * frac)
                  .translate(cq.Vector(a * math.cos(ang), a * math.sin(ang), 0)))
            worst = max(worst, S.intersect(Pl).Volume(), R.intersect(Pl).Volume())
    return worst

def main(outdir):
    out = pathlib.Path(outdir); out.mkdir(parents=True, exist_ok=True)
    print(f"gear mesh overlap (mm^2, want 0): {mesh_check():.3f}")
    parts, a = make_parts()
    ratio = 1 + P["zr"] / P["zs"]
    assert P["zs"] + 2 * P["zp"] == P["zr"], "zs + 2 zp must equal zr"
    assert (P["zs"] + P["zr"]) % P["n_planets"] == 0, "zs + zr must divide by planet count"
    print(f"ratio 1:{ratio:.2f}, centre distance {a:.3f} mm")
    for name, p in parts.items():
        cq.exporters.export(p, str(out / f"{name}.stl"), tolerance=0.02, angularTolerance=0.1)
        bb = p.val().BoundingBox()
        print(f"  {name:14s} {p.val().Volume()/1000:6.1f} cm3  {bb.xlen:5.1f} x {bb.ylen:5.1f} x {bb.zlen:5.1f} mm")
    asm = cq.Assembly()
    colors = dict(sun_lower="orange", sun_upper="orange", planet="gold", carrier_lower="steelblue", carrier_upper="steelblue",
                  ring_lower="gray50", ring_upper="gray70", motor_can="gray30", back_plate="gray20", servo_cradle="gray30")
    for name, p in parts.items():
        if name == "planet":
            for i, pl in enumerate(place_planets(p, a)):
                asm.add(pl, name=f"planet{i}", color=cq.Color(colors["planet"]))
        else:
            asm.add(p, name=name, color=cq.Color(colors[name]))
    asm.save(str(out / "ra1_gearbox_assembly.step"))
    print("wrote", out)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out")
