"""Joint torque and actuator sizing for the Robotonic assistive arm.
Run: python joint_torque.py   (no dependencies)
Change the numbers in ARM, CASES and MOTORS, then re-run.
Worst case = arm stretched out horizontally, holding the payload."""
G = 9.81

# Arm geometry (m) from arm-redesign-concept/source/model.py
ARM = dict(upper=0.120, fore=0.135, wrist_to_grip=0.118)

# Masses (kg). Actuator mass = motor + printed gearbox + driver.
MASS = dict(
    upper_link=0.10, fore_link=0.09,
    elbow_act=0.30,      # BLDC + gearbox at the elbow, sits on the upper arm tip
    wrist_act=0.12,      # wrist pitch + roll (small BLDC or servo)
    hand=0.30,           # 3-finger hand, grip servo, wrist camera (vision)
)
ELBOW_MOTOR_AT_SHOULDER = True  # elbow motor sits in the shoulder turret, belt to elbow

CASES = {
    "C chosen 2026-12-12 (0.50 m, 1.0 kg)": dict(scale=0.50 / 0.373, payload=1.00),
    "A old concept (0.37 m, 0.5 kg)": dict(scale=1.00, payload=0.50),
}

# Candidate motors: Kt (Nm/A) ~ 8.27/KV; peak and continuous current are
# what a cheap FOC driver and a passive motor can live with (estimates).
MOTORS = {
    "GM4108 gimbal": dict(peak=0.15, cont=0.10, rotor_J=3.0e-5, mass=0.125),
    "5010 360KV":    dict(peak=0.45, cont=0.20, rotor_J=2.5e-5, mass=0.085),
    "8108 100KV":    dict(peak=1.20, cont=0.50, rotor_J=1.6e-4, mass=0.250),
    # Ricardo's servos. Waveshare/Feetech data at 7.4 V: stall 19.5 kg.cm,
    # rated 5 kg.cm, 52 rpm. "hold" = ~50% of stall, OK for minutes, gets warm.
    "STS3215 7.4V":  dict(peak=1.91, cont=0.49, hold=0.95, rpm=52, rotor_J=0.0, mass=0.055),
    # Upgrade chosen 2026-12-13 (hardware/servo-upgrade.md): 12 V, stall 50 kg.cm, rated 16 kg.cm, 0.133 s/60 deg.
    # https://openelab.io/products/feetech-sts3250-c001-ttl-servo
    "STS3250 12V":   dict(peak=4.90, cont=1.57, hold=2.45, rpm=75, rotor_J=0.0, mass=0.075),
}

# Chosen drive per joint: motor, gearbox ratio, extra belt ratio
PLAN = {
    "base_yaw": ("8108 100KV", 7, 1.0),
    "shoulder": ("8108 100KV", 7, 2.0),
    "elbow":    ("8108 100KV", 7, 2.0),
    "wrist":    ("5010 360KV", 7, 1.0),
}
BELT_EFF = 0.95

# Servo plan (2026-12-13): STS3250 on shoulder, elbow, wrist pitch; his STS3215 on base (and roll, hand)
PLAN_SERVO = {
    "base_yaw": ("STS3215 7.4V", 7, 1.0),
    "shoulder": ("STS3250 12V", 7, 2.0),
    "elbow":    ("STS3250 12V", 7, 1.0),
    "wrist":    ("STS3250 12V", 1, 3.0),   # printed 1:3 belt, no planetary
}

ACC = 3.0     # rad/s^2 joint accel (slow assistive motion)
MARGIN = 1.5  # safety factor on peak torque
EFF = 0.85    # forward efficiency, printed single stage


def torques(scale, payload):
    u, f, w = (ARM[k] * scale for k in ("upper", "fore", "wrist_to_grip"))
    m = MASS
    # (mass, distance from shoulder, distance from elbow) on a horizontal arm
    items = [
        (m["upper_link"] * scale, u / 2, None),
        (0.05 if ELBOW_MOTOR_AT_SHOULDER else m["elbow_act"], u, None),  # pulley or motor
        (m["fore_link"] * scale, u + f / 2, f / 2),
        (m["wrist_act"], u + f, f),
        (m["hand"], u + f + w * 0.5, f + w * 0.5),
        (payload, u + f + w, f + w),
    ]
    sh = sum(mm * G * d for mm, d, _ in items)
    el = sum(mm * G * d for mm, _, d in items if d is not None)
    wr = (m["hand"] * w * 0.5 + payload * w) * G
    # inertia about each joint (point masses) for the accel term
    J_sh = sum(mm * d * d for mm, d, _ in items)
    J_el = sum(mm * d * d for mm, _, d in items if d is not None)
    return dict(
        # static = gravity only: an assistive arm holds a cup at the mouth for many seconds, so this
        # must stay under the drive's CONTINUOUS (rated) torque, not just under its stall torque
        static=dict(shoulder=sh, elbow=el, wrist=wr, base_yaw=0.0),
        shoulder=sh + J_sh * ACC,
        elbow=el + J_el * ACC,
        wrist=wr,
        base_yaw=J_sh * ACC * 2,  # no gravity, only accel (x2 for friction)
        reach=u + f + w,
        J_sh=J_sh,
    )


def verdict(peak_out, cont_out, load_peak, load_static):
    """OK only if the drive covers the peak (with MARGIN) AND holds the static load continuously."""
    if peak_out < load_peak * MARGIN:
        return "TOO WEAK"
    if cont_out < load_static:
        return f"HOT: holds {load_static:.1f} Nm static, above rated"
    return "OK"


def main():
    for name, c in CASES.items():
        t = torques(**c)
        print(f"\n== {name}: reach {t['reach']*1000:.0f} mm ==")
        for j in ("base_yaw", "shoulder", "elbow", "wrist"):
            need = t[j] * MARGIN
            print(f"  {j:9s} load {t[j]:5.2f} Nm  -> design peak {need:5.2f} Nm")
            for mn, mo in MOTORS.items():
                ratio = need / (mo["peak"] * EFF)
                print(f"      {mn:14s} needs ratio >= {ratio:5.1f}:1")
        # shoulder springs: balance the arm's own weight (not the payload)
        own = torques(c["scale"], 0.0)["shoulder"] - torques(c["scale"], 0.0)["J_sh"] * ACC
        print("  chosen drive (peak / continuous output torque):")
        for j, (mn, g, b) in PLAN.items():
            mo = MOTORS[mn]; k = g * b * EFF * (BELT_EFF if b > 1 else 1)
            ok = verdict(mo["peak"] * k, mo["cont"] * k, t[j], t["static"][j])
            print(f"      {j:9s} {mn} 1:{g}x{b:g} -> {mo['peak']*k:5.1f} / {mo['cont']*k:4.1f} Nm  {ok}")
        print("  servo plan (stall / hold ~50% / rated output torque, joint speed):")
        for j, (mn, g, b) in PLAN_SERVO.items():
            mn_short = mn.split()[0]
            mo = MOTORS[mn]; k = g * b * (EFF if g > 1 else 1) * (BELT_EFF if b > 1 else 1)
            ok = verdict(mo["peak"] * k, mo["cont"] * k, t[j], t["static"][j])
            spd = mo["rpm"] * 6 / (g * b)
            print(f"      {j:9s} {mn_short:7s} 1:{g}x{b:g} -> {mo['peak']*k:5.1f} / {mo['hold']*k:4.1f} / {mo['cont']*k:4.1f} Nm, "
                  f"{spd:3.0f} deg/s  {ok}")
        print(f"  shoulder spring can cancel ~{own:4.2f} Nm (own weight); motor then sees "
              f"{(t['shoulder'] - own) * MARGIN:4.2f} Nm peak, {t['static']['shoulder'] - own:4.2f} Nm static")


if __name__ == "__main__":
    main()
