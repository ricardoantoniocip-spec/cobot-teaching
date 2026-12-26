"""The v6 arm as the start-up software sees it: which servo drives which joint, through what gear, within what limits.

Sources (23 Dec 2026): CAD v6 export arm-sim.json (axes, limits, drives), wiring diagram v4 (servo ids, voltages,
2 x AS5600 on shoulder and elbow), memory notes arm-full-cad / arm-sim-isaac (shoulder cap 25 deg/s, still to be
proven on the bench). Every number here is a planning number until the bench says otherwise.

Joint angle sign follows the CAD axes (right hand rule), zero = the CAD model pose:
  yaw      + = turns left (anticlockwise seen from above)
  shoulder + = upper arm tilts forward      (zero: upper arm straight up)
  elbow    + = forearm tips down            (zero: forearm level)
  wrist    + = hand tips down               (zero: hand in line with the forearm)
  roll     + = hand turns clockwise seen from behind the arm
  grip     + = fingers open                 (zero: fingers just touching; joint deg at the thumb)
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

ARM_DIR = Path(__file__).resolve().parents[1]
CALIBRATION_FILE = ARM_DIR / "robotonic_arm_calibration.json"
LOG_DIR = ARM_DIR / "logs"

STALL_NM = {"sts3215": 1.9, "sts3250": 4.9}  # at 7.4 V / 12 V (Feetech listings, see hardware/servo-upgrade.md)
RATED_NM = {"sts3215": 0.9, "sts3250": 1.57}
NO_LOAD_DEG_S = {"sts3215": 270.0, "sts3250": 450.0}  # servo shaft: 0.222 s / 60 deg at 7.4 V, 0.133 s / 60 deg at 12 V
VOLTS = {"sts3215": (6.5, 8.4), "sts3250": (10.8, 12.9)}  # what we accept on Present_Voltage before torque on


@dataclass
class JointSpec:
    name: str
    servo_id: int
    model: str  # "sts3215" / "sts3250"
    ratio: float  # servo degrees per joint degree (gear reduction)
    lower_deg: float
    upper_deg: float
    max_speed_deg_s: float  # joint speed cap in normal use
    first_speed_deg_s: float  # joint speed for start-up and bench moves
    torque_limit_pct: float  # Torque_Limit written at every power up (servo % of full torque)
    encoder: str | None = None  # name of the AS5600 channel on the safety box that reads this joint's OUTPUT
    rest_deg: float = 0.0  # where the arm is parked when powered off (start-up assumes it is near here)
    word_plus: str = "turns +"  # what the person sees for a + move

    @property
    def ticks_per_deg(self) -> float:
        return 4096.0 / 360.0 * self.ratio

    @property
    def turn_window_deg(self) -> float:
        """Half a servo turn in joint degrees: how close a guess of the joint angle must be to find the right servo turn."""
        return 180.0 / self.ratio


# Torque caps: STS3250 at ~its rated torque (1.57 of 4.9 N m = 32 %) protects the printed PETG gears;
# build book asked for this default. STS3215 on yaw/roll 30 % (as on the SO-101), gripper 16 % (~0.5 N m at the
# thumb through the 12T/20T gears: 1.9 x 0.16 x 1.667 = 0.51 N m; bench check with `bench grip-force`).
# All joints run in multi-turn position mode (angle limits 0): no seam at servo 0/4095, and the geared joints need it.
V6_JOINTS = [
    JointSpec("yaw", 1, "sts3215", 6.0, -170, 170, 45, 10, 30, None, 0.0, "turns left (anticlockwise seen from above)"),
    JointSpec("shoulder", 2, "sts3250", 14.0, -35, 100, 25, 5, 32, "shoulder", -20.0, "tilts the upper arm forward"),
    JointSpec("elbow", 3, "sts3250", 7.0, -140, 38, 60, 10, 32, "elbow", -125.0, "tips the forearm down"),
    JointSpec("wrist", 4, "sts3250", 3.0, -100, 100, 60, 15, 32, None, 90.0, "tips the hand down"),
    JointSpec("roll", 5, "sts3215", 1.0, -170, 170, 180, 30, 30, None, 0.0, "turns the hand clockwise (seen from behind)"),
    JointSpec("grip", 6, "sts3215", 1.667, 0, 61, 108, 30, 16, None, 0.0, "opens the fingers"),
]  # fmt: skip

READY_POSE = {"yaw": 0.0, "shoulder": 10.0, "elbow": -60.0, "wrist": 40.0, "roll": 0.0, "grip": 20.0}


def joints(names: list[str] | None = None, ratio: float | None = None, specs: list[JointSpec] | None = None) -> list[JointSpec]:
    """The joints to work on, in arm order. `ratio` overrides the gear ratio (only with one joint, e.g. 7 for RA-1 alone)."""
    specs = specs or V6_JOINTS
    by = {j.name: j for j in specs}
    if names:
        bad = [n for n in names if n not in by]
        if bad:
            raise ValueError(f"unknown joint {bad}; joints are {list(by)}")
        out = [by[n] for n in by if n in names]
    else:
        out = list(specs)
    if ratio is not None:
        if len(out) != 1:
            raise ValueError("--ratio only works with one joint (--joints shoulder)")
        out = [replace(out[0], ratio=float(ratio))]
    return out


@dataclass
class JointCal:
    sign: float = 1.0  # -1 when the servo turns the joint the other way
    zero_ticks: int | None = None  # servo position (mod 4096) when the joint is on its zero mark
    encoder_zero_deg: float | None = None  # AS5600 reading at the zero mark
    encoder_sign: float = 1.0
    ratio_measured: float | None = None
    calibrated: str | None = None  # date
    ratio_used: float | None = None  # the ratio the zero was taken with (a ratio change means calibrate again)


@dataclass
class Calibration:
    joints: dict[str, JointCal] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> "Calibration":
        path = Path(path) if path else CALIBRATION_FILE
        if not path.exists():
            return cls()
        d = json.loads(path.read_text())
        return cls({k: JointCal(**v) for k, v in d.get("joints", {}).items()})

    def save(self, path: Path | None = None) -> Path:
        path = Path(path) if path else CALIBRATION_FILE
        path.write_text(json.dumps({"joints": {k: asdict(v) for k, v in self.joints.items()}}, indent=2))
        return path

    def get(self, name: str) -> JointCal:
        return self.joints.setdefault(name, JointCal())
