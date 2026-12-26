"""Wrist distance sensor (VL53L5CX, 8 x 8 zones) next to the wrist camera.

The camera finds the object by name; the distance sensor says how far away it really is. That gives:
  - the object's HEIGHT (from above, the camera alone has to guess it: the biggest error left after "look twice");
  - the exact distance in the last few cm before the fingers close;
  - a safety check: something closer than expected in front of the hand (a face, a hand) -> stop.

The ESP32 reads the sensor over I2C and sends one text line per frame over USB serial
(hardware/esp32/wrist_tof/wrist_tof.ino):

    TOF <ms> <d0> <d1> ... <d63>     distances in mm, row by row, -1 = no valid reading in that zone
    NEAR <mm>                        the ESP32's own check: something closer than its limit
    STOP                             the stop button (repeated while it is held)
    ALIVE <ms>                       heartbeat, 20 a second, also in "button only" mode (no sensor connected)

Commands (from product/teach):
    python -m retarget.tof watch --port COM5                 live 8 x 8 map + nearest distance (wave a hand)
    python -m retarget.tof watch --port COM5 --stop-below 60 prints STOP when anything is closer than 60 mm
    python -m retarget.find look --webcam 1 --object "red cup" --wrist wrist_camera.json --port COM4 --tof COM5

Mount file (tof.json, optional): where the sensor sits next to the camera and how it is turned.
    {"xyz_mm": [0, -25, 0], "flip_rows": false, "flip_cols": false, "transpose": false, "depth": "perpendicular"}
xyz_mm is the sensor in the camera frame (x right, y down, z forward; -25 = 25 mm above the lens in the picture).
Use `watch` and move a hand from left to right and top to bottom in front of the camera: the map must move the same
way as the picture. If it doesn't, set the flips. `depth`: hold a flat board square in front of it; if the corner
zones read the same as the centre, it is "perpendicular" (default); if the corners read about 5 % more, "radial".
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

N = 8  # zones across and down
FOV_DEG = 45.0  # field of view across and down (VL53L5CX: 45 x 45, 65 diagonal)


# ---------------------------------------------------------------- frames and the serial protocol


@dataclass
class Frame:
    t_ms: int
    mm: np.ndarray  # N x N, nan where the zone has no valid reading (sensor order, before the mount's flips)

    def nearest_mm(self) -> float | None:
        v = self.mm[np.isfinite(self.mm)]
        return float(v.min()) if v.size else None

    def centre_mm(self) -> float | None:
        c = self.mm[N // 2 - 1 : N // 2 + 1, N // 2 - 1 : N // 2 + 1]
        v = c[np.isfinite(c)]
        return float(np.median(v)) if v.size else None


def parse_line(line: str):
    """One line from the ESP32 -> ("tof", Frame) / ("near", mm) / ("stop", None) / ("alive", ms) / None (anything else)."""
    parts = line.strip().split()
    if not parts:
        return None
    key = parts[0].upper()
    if key == "STOP":
        return ("stop", None)
    if key == "ALIVE" and len(parts) >= 2:
        try:
            return ("alive", int(parts[1]))
        except ValueError:
            return None
    if key == "NEAR" and len(parts) >= 2:
        try:
            return ("near", float(parts[1]))
        except ValueError:
            return None
    if key == "TOF" and len(parts) == 2 + N * N:
        try:
            t = int(parts[1])
            d = np.array([float(v) for v in parts[2:]], float)
        except ValueError:
            return None
        d[d < 0] = np.nan
        return ("tof", Frame(t, d.reshape(N, N)))
    return None


# ---------------------------------------------------------------- mount and geometry


@dataclass
class Mount:
    xyz_m: np.ndarray = field(default_factory=lambda: np.array([0.0, -0.025, 0.0]))  # sensor in the camera frame
    flip_rows: bool = False
    flip_cols: bool = False
    transpose: bool = False
    depth: str = "perpendicular"  # or "radial"

    @classmethod
    def load(cls, path: Path | None) -> "Mount":
        if path is None:
            return cls()
        d = json.loads(Path(path).read_text())
        return cls(np.array(d.get("xyz_mm", [0, -25, 0]), float) / 1000, bool(d.get("flip_rows")), bool(d.get("flip_cols")),
                   bool(d.get("transpose")), d.get("depth", "perpendicular"))  # fmt: skip

    def orient(self, mm: np.ndarray) -> np.ndarray:
        """Sensor order -> picture order (row 0 = top of the picture, column 0 = left)."""
        a = mm.T if self.transpose else mm
        if self.flip_rows:
            a = a[::-1]
        if self.flip_cols:
            a = a[:, ::-1]
        return a


def zone_ray(row: int, col: int) -> np.ndarray:
    """Direction of a zone's centre in the sensor frame (x right, y down, z forward), not normalised: z = 1."""
    step = np.radians(FOV_DEG) / N
    return np.array([np.tan((col - (N - 1) / 2) * step), np.tan((row - (N - 1) / 2) * step), 1.0])


def zone_points(frame: Frame, mount: Mount) -> list[tuple[int, int, np.ndarray]]:
    """Every valid zone as a 3D point in the CAMERA frame (m): (row, col, point). Sensor assumed parallel to the camera."""
    out = []
    mm = mount.orient(frame.mm)
    for r in range(N):
        for c in range(N):
            d = mm[r, c]
            if not np.isfinite(d):
                continue
            ray = zone_ray(r, c)
            if mount.depth == "radial":
                p = ray / np.linalg.norm(ray) * d / 1000
            else:
                p = ray * d / 1000  # z = d
            out.append((r, c, mount.xyz_m + p))
    return out


@dataclass
class BoxDepth:
    depth_m: float  # camera-frame z of the object's nearest surface inside the box
    zones: int  # how many zones landed inside the box


def depth_in_box(frame: Frame, mount: Mount, cam, box, near_fraction: float = 0.3) -> BoxDepth | None:
    """How far the object in `box` (picture pixels) is from the camera, from the zones that see it.

    Each zone's point is put into the picture; the zones inside the box are the object. The object's top (seen
    from above) is the nearest part, so this takes the middle of the nearest `near_fraction` of those zones,
    which ignores a zone or two that look past the edge at the table.
    """
    x0, y0, x1, y1 = box
    zs = []
    for _, _, p in zone_points(frame, mount):
        if p[2] <= 0:
            continue
        uv = cam.matrix @ (p / p[2])
        if x0 <= uv[0] <= x1 and y0 <= uv[1] <= y1:
            zs.append(p[2])
    if not zs:
        return None
    zs = np.sort(zs)
    k = max(1, int(round(len(zs) * near_fraction)))
    return BoxDepth(float(np.median(zs[:k])), len(zs))


def height_from_depth(depth_m: float, box, cam, base_to_cam: np.ndarray, table_z_m: float = 0.0) -> float:
    """Object height above the table from the camera-frame depth of its top, along the box centre's line of sight."""
    from .table import _ray

    xc, yc = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    p_cam = _ray((xc, yc), cam) * depth_m  # _ray has z = 1
    p = base_to_cam @ np.append(p_cam, 1.0)
    return float(p[2] - table_z_m)


def final_gap_mm(frame: Frame, mount: Mount, grasp_mm: float) -> float | None:
    """Last centimetres: how much further the hand must go along the camera axis so the object sits at `grasp_mm`.

    grasp_mm = the centre reading when the object is right between the open fingers (measure it once by hand).
    Positive = move closer, negative = too close.
    """
    c = Frame(frame.t_ms, mount.orient(frame.mm)).centre_mm()
    return None if c is None else c - grasp_mm


# ---------------------------------------------------------------- safety


def guard(frame: Frame, stop_below_mm: float = 60.0, slow_below_mm: float = 150.0, expect_mm: float | None = None,
          expect_tol_mm: float = 40.0) -> str:  # fmt: skip
    """"ok" / "slow" / "stop" from one frame.

    Without `expect_mm` (the arm is moving, nothing should be close): anything nearer than stop_below_mm -> "stop",
    nearer than slow_below_mm -> "slow". With `expect_mm` (approaching the object the camera found): readings within
    expect_tol_mm of the expected distance are the object and are allowed; anything clearly NEARER than the object is
    not the object (a hand, a face) -> "stop".
    """
    v = frame.mm[np.isfinite(frame.mm)]
    if not v.size:
        # No zone can see anything: something may be pressed against the sensor (too close to measure). Fail safe.
        return "slow"
    if expect_mm is not None:
        return "stop" if float(v.min()) < expect_mm - expect_tol_mm else "ok"
    m = float(v.min())
    return "stop" if m < stop_below_mm else "slow" if m < slow_below_mm else "ok"


# ---------------------------------------------------------------- serial reader


class ToFReader:
    """Reads the ESP32 in the background. `.latest` = newest frame, `.stopped` = STOP/NEAR seen since the last clear."""

    def __init__(self, port: str, baud: int = 115200):
        import serial  # pyserial (comes with lerobot[feetech])

        self._ser = serial.Serial(port, baud, timeout=0.2)
        self.latest: Frame | None = None
        self.latest_at: float | None = None  # time.monotonic() when `latest` arrived
        self.stopped = False
        self.near_mm: float | None = None
        self.alive_at: float | None = None  # time.monotonic() of the newest ALIVE line
        self.stop_at: float | None = None  # time.monotonic() of the newest STOP or NEAR line
        self._run = True
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    def _loop(self):
        while self._run:
            try:
                line = self._ser.readline().decode("ascii", "ignore")
            except Exception:  # noqa: BLE001 - unplugged: stop quietly
                self.stopped = True
                return
            msg = parse_line(line)
            if msg is None:
                continue
            kind, val = msg
            if kind == "tof":
                self.latest, self.latest_at = val, time.monotonic()
            elif kind == "near":
                self.near_mm, self.stopped, self.stop_at = val, True, time.monotonic()
            elif kind == "stop":
                self.stopped, self.stop_at = True, time.monotonic()
            elif kind == "alive":
                self.alive_at = time.monotonic()

    def age_s(self) -> float | None:
        """Seconds since the newest frame arrived (None = none yet)."""
        return None if self.latest_at is None else time.monotonic() - self.latest_at

    def wait_frame(self, timeout_s: float = 2.0, newer_than_ms: int | None = None, max_age_s: float | None = None) -> Frame | None:
        """Newest frame, waiting up to timeout_s. max_age_s: ignore a frame older than this (a stuck ESP32 keeps the last one)."""
        t0 = time.time()
        while time.time() - t0 < timeout_s:
            f, age = self.latest, self.age_s()
            if f is not None and (newer_than_ms is None or f.t_ms > newer_than_ms) and (max_age_s is None or age <= max_age_s):
                return f
            time.sleep(0.01)
        return None

    def state(self, max_age_s: float = 0.5, button_only: bool = False, **guard_args) -> str:
        """The safety state for a motion loop: "ok" / "slow" / "stop". Fails safe: a STOP or NEAR line from the
        ESP32 (latched until `clear_stop()`), no frame yet, or no new frame for max_age_s (unplugged, crashed,
        cable fault) all give "stop". The sensor sends 15 frames a second, so 0.5 s is about 7 missed frames.

        button_only: no distance sensor fitted yet (only the stop button). Then a fresh ALIVE heartbeat is enough
        for "ok", so the button and an unplugged cable still stop the arm, but nothing measures distance."""
        if self.stopped:
            return "stop"
        age = self.age_s()
        if self.latest is None or age is None or age > max_age_s:
            alive_at = getattr(self, "alive_at", None)
            if button_only and alive_at is not None and time.monotonic() - alive_at <= max_age_s:
                return "ok"
            return "stop"
        return guard(self.latest, **guard_args)

    def clear_stop(self, quiet_s: float = 0.3) -> bool:
        """Forget a STOP/NEAR line, on a person's say-so. Refused while the button is still held (a STOP line in the
        last quiet_s) or something is still too near."""
        stop_at = getattr(self, "stop_at", None)
        if stop_at is not None and time.monotonic() - stop_at < quiet_s:
            return False
        self.stopped = False
        return True

    def close(self):
        self._run = False
        self._ser.close()


# ---------------------------------------------------------------- command line


def ascii_map(mm: np.ndarray) -> str:
    rows = []
    for r in range(N):
        rows.append(" ".join("  -- " if not np.isfinite(v) else f"{int(v):4d} " if v < 10000 else " far " for v in mm[r]))
    return "\n".join(rows)


def cmd_watch(args) -> int:
    mount = Mount.load(args.mount)
    rd = ToFReader(args.port, args.baud)
    last = -1
    try:
        while True:
            f = rd.wait_frame(5.0, last)
            if f is None and rd.alive_at is not None and time.monotonic() - rd.alive_at < 1.0:
                # button only mode: no distance sensor, just the stop button and the heartbeat
                state = "STOP (button)" if rd.stopped else "ok (button only, no distance sensor)"
                rd.stopped = False
                print(f"heartbeat ok -> {state}")
                time.sleep(0.2)
                continue
            if f is None:
                print("no frames from the ESP32 (port, baud, sketch uploaded?)", file=sys.stderr)
                return 1
            last = f.t_ms
            state = "stop (ESP32)" if rd.stopped else rd.state(stop_below_mm=args.stop_below, slow_below_mm=args.slow_below)
            rd.stopped = False
            print("\033[2J\033[H" if args.clear else "", end="")
            print(ascii_map(mount.orient(f.mm)))
            print(f"t={f.t_ms} ms  nearest={f.nearest_mm()} mm  centre={f.centre_mm()} mm  -> {state.upper()}\n")
    except KeyboardInterrupt:
        return 0
    finally:
        rd.close()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m retarget.tof", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("watch", help="show the 8 x 8 distance map and the safety state")
    s.add_argument("--port", required=True, help="the ESP32's serial port, e.g. COM5")
    s.add_argument("--baud", type=int, default=115200)
    s.add_argument("--mount", type=Path, help="tof.json (flips, offset)")
    s.add_argument("--stop-below", type=float, default=60.0, help="mm")
    s.add_argument("--slow-below", type=float, default=150.0, help="mm")
    s.add_argument("--clear", action="store_true", help="redraw in place")
    args = p.parse_args(argv)
    return {"watch": cmd_watch}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
