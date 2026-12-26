"""Care home jobs for the redesigned arm in MuJoCo: which ones the current design (v6) can do, and why the rest fail.

Scene: the arm stands on a table (table top = z 0), the person sits on its right (-y) with the mouth marker at
(0.25, -0.40, 0.42) and a hand-over point above the table edge in front of them. Each job: approach from above,
grip (0.8 s), lift, carry to the person (slow last 10 cm; 2.5 cm/s slow zone for the mouth), hold 1.5 s for the
person to take it, back out, home. The held object's weight is on the hand for the whole run (worst case).

A job FAILS when a waypoint can't be reached within 3 mm at any of the tried hand angles, a joint goes past its
drive torque, or the hand goes into the table. Simulation of an unbuilt design: CAD-estimated masses, stiff ideal
servos, shoulder cap 25 deg/s (not yet proven on the bench), no grip physics (whether the fingers hold the object is
not simulated, only the arm's reach, timing and loads).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import model
from .speedtest import CTRL_HZ, GRIP_S, MOUTH, V_SLOW, _ik, _quintic, _run, use_cad, JOINT_ACCEL, V_FREE

HAND = np.array([0.32, -0.30, 0.10])  # person's hand, above the table edge in front of them
MAX_ERR_M = 0.003
V_HANDOVER = 0.05  # m/s over the last 10 cm towards the person's hand
DOWN, LEVEL, TILT = -math.pi / 2, 0.0, -math.pi / 4


@dataclass
class Job:
    key: str
    title: str
    obj: tuple  # where the grip point goes to pick it up
    mass_kg: float
    to: str  # "hand", "mouth" or "place"
    pitches: tuple  # hand angles to try for the pick, in order
    shape: str  # payload geom for the video
    place: tuple | None = None
    note: str = ""


JOBS = [
    Job("cup", "Cup of water to the mouth", (0.40, 0.20, 0.06), 0.35, "mouth", (LEVEL,),
        'type="cylinder" size="0.035 0.045"'),
    Job("phone", "Phone from the table to the hand", (0.38, 0.22, 0.02), 0.20, "hand", (DOWN, TILT),
        'type="box" size="0.038 0.005 0.075"', note="flat phone: fingertips must get under a 9 mm edge"),
    Job("remote", "TV remote from the far corner to the hand", (0.50, 0.15, 0.02), 0.15, "hand", (DOWN, TILT, LEVEL),
        'type="box" size="0.022 0.012 0.09"'),
    Job("glasses", "Glasses case at the edge of reach", (0.56, -0.02, 0.03), 0.10, "hand", (DOWN, TILT, LEVEL),
        'type="box" size="0.03 0.02 0.08"'),
    Job("bottle", "1 L water bottle to the hand", (0.40, 0.25, 0.11), 1.05, "hand", (LEVEL,),
        'type="cylinder" size="0.04 0.12"', note="just over the 1 kg design payload"),
    Job("behind", "Book from the shelf behind the arm", (-0.30, 0.25, 0.05), 0.40, "hand", (DOWN, TILT, LEVEL),
        'type="box" size="0.08 0.015 0.11"'),
    Job("shelf", "Tin from a shelf 55 cm above the table", (0.25, 0.25, 0.55), 0.40, "place", (LEVEL, TILT),
        'type="cylinder" size="0.04 0.06"', place=(0.35, 0.05, 0.08)),
    Job("floor", "Pick up a dropped remote from the floor", (0.30, -0.15, -0.70), 0.15, "hand", (DOWN, TILT),
        'type="box" size="0.022 0.012 0.09"', note="floor 75 cm below the table top (or ~50 cm below a wheelchair mount)"),
]


def _reach(ik, p, pitches, q_prev):
    """(q, pitch, err_m) of the first pitch that reaches p within 3 mm, else the closest try.

    The job's preferred hand angles go first; if none reaches, every angle from straight down to 30 deg up is tried
    (5 deg steps), so a FAIL means no hand angle reaches."""
    best = None
    for pitch in tuple(pitches) + tuple(math.radians(a) for a in range(-90, 35, 5)):
        roll = math.pi / 2 if pitch == LEVEL else 0.0  # level: fingers close sideways; from above: across the part
        q = ik.solve(*p, pitch, roll, q_prev=list(q_prev))
        err = float(np.linalg.norm(np.array(ik.fk(q)) - np.asarray(p)))
        if err <= MAX_ERR_M:
            return np.array(q), pitch, err
        if best is None or err < best[2]:
            best = (np.array(q), pitch, err)
    return best


def _jmove(q0, q1, hand_dist):
    d = np.abs(q1 - q0)
    vmax = np.radians([j.speed_deg_s for j in model.JOINTS])
    cands = {f"{model.JOINTS[i].name} speed": 1.875 * d[i] / vmax[i] for i in range(5)}
    cands |= {f"{model.JOINTS[i].name} accel": math.sqrt(5.774 * d[i] / JOINT_ACCEL) for i in range(5)}
    cands["hand 20 cm/s"] = 1.875 * hand_dist / V_FREE
    why = max(cands, key=cands.get)
    n = max(int(math.ceil(max(cands[why], 0.2) * CTRL_HZ)), 1)
    s = _quintic(np.arange(1, n + 1) / n)
    return [q0 + si * (q1 - q0) for si in s], why


def plan_job(ik, job: Job):
    """Segments for the job, plus a list of problems (empty = reachable)."""
    problems, segs = [], []
    q = np.zeros(5)
    pos = np.array(ik.fk(list(q)))
    pitch_used = None

    def go(label, p, pitches):
        nonlocal q, pos, pitch_used
        q1, pitch, err = _reach(ik, p, pitches, q)
        if err > MAX_ERR_M:
            problems.append(f"{label}: {err * 1000:.0f} mm out of reach at any hand angle")
        ticks, why = _jmove(q, q1, float(np.linalg.norm(np.asarray(p) - pos)))
        segs.append((label, ticks, why))
        q, pos, pitch_used = q1, np.array(ik.fk(list(q1))), pitch

    def line(label, p1, v):
        nonlocal q, pos
        L = float(np.linalg.norm(np.asarray(p1) - pos))
        n = max(int(math.ceil(L / v * CTRL_HZ)), 1)
        ticks, p0 = [], pos.copy()
        roll = math.pi / 2 if pitch_used == LEVEL else 0.0
        for k in range(1, n + 1):
            p = p0 + (np.asarray(p1) - p0) * k / n
            qq = ik.solve(*p, pitch_used, roll, q_prev=list(q))
            if np.linalg.norm(np.array(ik.fk(qq)) - p) > MAX_ERR_M and not any(label in x for x in problems):
                problems.append(f"{label}: out of reach")
            q = np.array(qq)
            ticks.append(q)
        segs.append((label, ticks, f"slow {v * 100:.1f} cm/s"))
        pos = np.array(ik.fk(list(q)))

    def hold(label, s):
        segs.append((label, [q.copy()] * int(s * CTRL_HZ), "wait"))

    obj = np.array(job.obj)
    go("to above object", obj + [0, 0, 0.08], job.pitches)
    pick_pitch = pitch_used
    go("down to object", obj, (pick_pitch,) + tuple(p for p in job.pitches if p != pick_pitch))
    hold("grip", GRIP_S)
    go("lift", obj + [0, 0, 0.08], (pitch_used,))
    if job.to == "mouth":
        u = np.array([-MOUTH[0], -MOUTH[1], 0.0])
        u /= np.linalg.norm(u)
        go("to slow-zone edge", MOUTH + 0.14 * u, (LEVEL,))
        line("slow approach to mouth", MOUTH + 0.06 * u, V_SLOW)
        hold("drink", 1.5)
        go("back out", MOUTH + 0.14 * u, (LEVEL,))
    elif job.to == "hand":
        carry = (LEVEL, TILT, DOWN)
        go("towards the hand", HAND + [0.0, 0.10, 0.04], carry)
        line("hand-over", HAND, V_HANDOVER)
        hold("person takes it", 1.5)
        go("back out", HAND + [0.0, 0.12, 0.08], (pitch_used,))
    else:
        place = np.array(job.place)
        go("to above place", place + [0, 0, 0.08], job.pitches)
        go("put down", place, (pitch_used,))
        hold("release", GRIP_S)
        go("up", place + [0, 0, 0.08], (pitch_used,))
    go("home", np.array(ik.fk([0, 0, 0, 0, 0])), (LEVEL,))
    return segs, problems


def _sites(job: Job, colour_ok: bool) -> list[str]:
    tgt = MOUTH if job.to == "mouth" else (np.array(job.place) if job.to == "place" else HAND)
    obj = "0.95 0.6 0.1 1" if colour_ok else "0.9 0.15 0.15 1"
    s = [
        # table, shelves and a simple seated person for context (no collisions)
        '<geom type="box" pos="0.25 0 -0.02" size="0.55 0.45 0.02" rgba="0.80 0.70 0.58 1" contype="0" conaffinity="0"/>',
        '<geom type="capsule" fromto="0.25 -0.62 -0.30 0.25 -0.62 0.25" size="0.15" rgba="0.55 0.62 0.75 1" contype="0" conaffinity="0"/>',
        '<geom type="sphere" pos="0.25 -0.52 0.44" size="0.10" rgba="0.93 0.80 0.70 1" contype="0" conaffinity="0"/>',
        '<geom type="capsule" fromto="0.25 -0.48 0.10 0.32 -0.33 0.08" size="0.03" rgba="0.93 0.80 0.70 1" contype="0" conaffinity="0"/>',
        f'<site name="target" pos="{tgt[0]} {tgt[1]} {tgt[2]}" size="0.018" rgba="0.2 0.8 0.3 0.9"/>',
        f'<site name="object" pos="{job.obj[0]} {job.obj[1]} {job.obj[2]}" size="0.02" rgba="{obj}"/>',
    ]
    if job.key == "shelf":
        s.append('<geom type="box" pos="0.25 0.32 0.48" size="0.2 0.12 0.01" rgba="0.6 0.5 0.4 1" contype="0" conaffinity="0"/>')
    if job.key == "behind":
        s.append('<geom type="box" pos="-0.30 0.30 -0.01" size="0.15 0.12 0.01" rgba="0.6 0.5 0.4 1" contype="0" conaffinity="0"/>')
    return s


def run_job(job: Job, frames: list | None = None) -> dict:
    ik = _ik()
    segs, problems = plan_job(ik, job)
    # into the table? (tool point below the table top while over it; the floor job is meant to go below)
    if job.key != "floor":
        low = min(ik.fk(list(q))[2] for _, ticks, _ in segs for q in ticks)
        if low < -0.005:
            problems.append(f"hand goes {abs(low) * 1000:.0f} mm into the table")
    mjcf = model.to_mjcf(payload_kg=job.mass_kg, sites=_sites(job, not problems), payload_geom=job.shape,
                         floor_z=-0.75)
    cam = ((0.15, -0.1, 0.0 if job.key == "floor" else 0.15), 1.9 if job.key == "floor" else 1.6, 140, -22)
    r = _run(job.mass_kg, None, segs=segs, mjcf=mjcf, frames=frames, cam_cfg=cam)
    for n, pk in r["peak_torque_nm"].items():
        if pk >= 0.999 * r["rated_torque_nm"][n]:
            problems.append(f"{n} at its torque limit ({pk:.1f} N·m)")
    timed = [m_ for m_ in r["moves"] if m_["move"] not in ("person takes it", "drink")]
    deliver = 0.0
    for m_ in timed:  # time until the object is at the person
        deliver += m_["seconds"]
        if m_["move"] in ("hand-over", "slow approach to mouth", "put down"):
            break
    errs = [int(x) for p_ in problems for x in __import__("re").findall(r"(\d+) mm out of reach", p_)]
    short = (f"out of reach by {max(errs) / 10:.1f} cm" if errs else (problems[0] if problems else ""))[:40]
    margin = {n: round(r["rated_torque_nm"][n] - pk, 1) for n, pk in r["peak_torque_nm"].items()}
    return {
        "job": job.title, "key": job.key, "works": not problems, "problems": problems, "short": short, "note": job.note,
        "mass_kg": job.mass_kg, "to_person_s": round(deliver, 1), "whole_job_s": round(sum(m_["seconds"] for m_ in timed), 1),
        "peak_torque_nm": r["peak_torque_nm"], "torque_margin_nm": margin, "hand_lag_mm": r["worst_hand_lag_mm"],
    }


def _overlay(fr, lines, big=None):
    import cv2

    out = fr.copy()
    h, w = out.shape[:2]
    cv2.rectangle(out, (0, h - 26), (w, h), (30, 30, 34), -1)
    cv2.putText(out, "SIMULATION of an unbuilt design (Robotonic arm v6) - not a real robot", (8, h - 9),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    for i, (txt, col) in enumerate(lines):
        cv2.putText(out, txt, (10, 24 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2, cv2.LINE_AA)
    if big:
        cv2.putText(out, big[0], (10, 24 + 22 * len(lines) + 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, big[1], 2, cv2.LINE_AA)
    return out


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m robotonic_sim jobs", description=__doc__)
    ap.add_argument("--only", nargs="*", help="job keys: " + " ".join(j.key for j in JOBS))
    ap.add_argument("--video", type=Path, help="write one video of all jobs (2x speed, labelled as simulation)")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--cad", type=Path)
    a = ap.parse_args(argv)
    use_cad(a.cad)
    jobs = [j for j in JOBS if not a.only or j.key in a.only]
    results, film = [], []
    for k, job in enumerate(jobs, 1):
        frames = [] if a.video else None
        res = run_job(job, frames)
        results.append(res)
        mark = "WORKS" if res["works"] else "FAILS"
        print(f"{mark:5s}  {job.title:45s} to person {res['to_person_s']:5.1f} s  " + "; ".join(res["problems"]))
        if a.video:
            green, red = (30, 140, 30), (200, 30, 30)  # RGB frames
            verdict = (f"WORKS - at the person in {res['to_person_s']:.0f} s", green) if res["works"] else \
                (f"FAILS - {res['short']}", red)
            head = [(f"Job {k}: {job.title}", (20, 20, 20)), (f"{job.mass_kg:g} kg   (2x speed)", (60, 60, 60))]
            for fr in frames[::2]:
                film.append(_overlay(fr, head, verdict))
            film += [_overlay(frames[-1], head, verdict)] * 25  # 1 s pause on the result
    if a.video and film:
        import cv2

        h, w = film[0].shape[:2]
        vw = cv2.VideoWriter(str(a.video), cv2.VideoWriter_fourcc(*"mp4v"), CTRL_HZ // 2, (w, h))
        for fr in film:
            vw.write(cv2.cvtColor(fr, cv2.COLOR_RGB2BGR))
        vw.release()
    if a.json:
        a.json.write_text(json.dumps(results, indent=2))
    return 0
