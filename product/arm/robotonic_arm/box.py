"""The ESP32 safety box (sketch hardware/esp32/arm_safety): stop chain, servo power relay, AS5600 joint encoders, wrist ToF.

Lines from the box (460800 baud, one per line):
    HELLO arm_safety <version>
    SELFTEST PASS | SELFTEST FAIL <reason>   relay read-back self-test, at boot and at every ARM
    FB <0|1>                                relay read-back: 1 = the mirror contacts say servo power is switched on
    CLAMP <0|1>                             clamp switch (only if fitted): 1 = clamped
    EVENT <seq> <boot> <ms> <code>          the box's persistent event log (also on request: EVENTS)
    ENC <ms> shoulder=<deg> elbow=<deg>     AS5600 angle of the joint OUTPUT, 0..360, "nan" = no magnet / not wired (50 Hz)
    ESTOP <0|1>                             1 = stop chain open (e-stop pressed or hand stop pulled); on change and 5 Hz
    RELAY <0|1>                             servo power relay; on change and 5 Hz
    RAIL <v24> <v12> <v7>                   rail volts from the dividers, 0 = not wired (5 Hz)
    MAINS <0|1>                             1 = the main 24 V supply is up (PSU side of the ideal diode); on change and 5 Hz
    BANK <volts>                            backup supercap bank voltage (5 Hz), only if fitted
    BRAKE <0|1>                             1 = brakes released (coils powered), only if fitted
    STOP / NEAR <mm> / TOF <ms> <64 x mm>   same as hardware/esp32/wrist_tof (retarget.tof reads them too)
Lines to the box:
    ARM      self-test, then relays on (refused while the chain or clamp is open or a contact is welded); heartbeat needed
    EVENTS   dump the last 32 events
    HB       heartbeat: without one for 200 ms the box drops the relay by itself
    OFF      relay off
    BRAKE ON / BRAKE OFF   close / release the brakes while armed (they close by themselves whenever the relays drop)
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, field


@dataclass
class BoxState:
    hello: str | None = None
    estop: bool | None = None
    relay: bool | None = None
    rails: tuple[float, float, float] | None = None
    enc: dict[str, float] = field(default_factory=dict)
    enc_t: float | None = None  # host time of the last ENC line
    tof_t: float | None = None
    tof_nearest_mm: float | None = None
    stop_lines: int = 0
    selftest: tuple[bool, str] | None = None
    fb: bool | None = None
    clamp: bool | None = None
    events: list = field(default_factory=list)
    mains: bool | None = None
    bank_v: float | None = None
    brake_released: bool | None = None


def parse(line: str, st: BoxState, now: float, record: list | None = None) -> None:
    parts = line.strip().split()
    if not parts:
        return
    key = parts[0].upper()
    try:
        if key == "HELLO":
            st.hello = " ".join(parts[1:])
        elif key == "ESTOP" and len(parts) >= 2:
            st.estop = parts[1] == "1"
        elif key == "RELAY" and len(parts) >= 2:
            st.relay = parts[1] == "1"
        elif key == "RAIL" and len(parts) >= 4:
            st.rails = tuple(float(v) for v in parts[1:4])
        elif key == "ENC" and len(parts) >= 2:
            for kv in parts[2:]:
                k, _, v = kv.partition("=")
                st.enc[k] = float(v)
            st.enc_t = now
            if record is not None:
                record.append((now, dict(st.enc), st.estop, st.relay))
        elif key == "TOF" and len(parts) >= 3:
            vals = [float(v) for v in parts[2:]]
            good = [v for v in vals if v >= 0]
            st.tof_t = now
            st.tof_nearest_mm = min(good) if good else None
        elif key == "SELFTEST" and len(parts) >= 2:
            st.selftest = (parts[1] == "PASS", " ".join(parts[2:]))
        elif key == "FB" and len(parts) >= 2:
            st.fb = parts[1] == "1"
        elif key == "CLAMP" and len(parts) >= 2:
            st.clamp = parts[1] == "1"
        elif key == "MAINS" and len(parts) >= 2:
            st.mains = parts[1] == "1"
        elif key == "BANK" and len(parts) >= 2:
            st.bank_v = float(parts[1])
        elif key == "BRAKE" and len(parts) >= 2:
            st.brake_released = parts[1] == "1"
        elif key == "EVENT":
            st.events.append(" ".join(parts[1:]))
        elif key == "STOP":
            st.stop_lines += 1
            st.estop = True
    except ValueError:
        pass


class SafetyBox:
    """Talks to the ESP32 over USB serial. Reads in a thread; sends heartbeats while the relay is armed."""

    def __init__(self, port, clock=None):
        self.port = port  # pyserial-like: readline(), write()
        self.st = BoxState()
        self.record: list | None = None
        self._lock = threading.Lock()
        self._armed = False
        self._stop = threading.Event()
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._hb = threading.Thread(target=self._hb_loop, daemon=True)
        self._reader.start()
        self._hb.start()

    @classmethod
    def open(cls, device: str) -> "SafetyBox":
        import serial

        return cls(serial.Serial(device, 460800, timeout=0.05))

    def _read_loop(self):
        while not self._stop.is_set():
            try:
                raw = self.port.readline()
            except Exception:
                time.sleep(0.05)
                continue
            if raw:
                with self._lock:
                    parse(raw.decode("ascii", "replace"), self.st, time.monotonic(), self.record)

    def _hb_loop(self):
        while not self._stop.is_set():
            if self._armed:
                self._send("HB")
            time.sleep(0.05)

    def _send(self, text: str) -> None:
        try:
            self.port.write((text + "\n").encode())
        except Exception:
            pass

    # ------------------------------------------------------------ the API the start-up code uses
    def arm(self) -> None:
        self.st.selftest = None
        self._armed = True
        self._send("ARM")

    def selftest(self):
        """(passed, reason) from the last self-test, None while waiting."""
        return self.st.selftest

    def feedback(self) -> bool | None:
        return self.st.fb

    def clamp(self) -> bool | None:
        return self.st.clamp

    def off(self) -> None:
        self._armed = False
        self._send("OFF")

    def stop_heartbeat(self) -> None:
        """For the watchdog test: stop the heartbeat but leave the relay to the box."""
        self._armed = False

    def estop(self) -> bool | None:
        return self.st.estop

    def relay(self) -> bool | None:
        return self.st.relay

    def rails(self):
        return self.st.rails

    def mains(self) -> bool | None:
        """True = main supply up, False = running on the backup bank, None = box can't tell (not wired)."""
        return self.st.mains

    def bank_volts(self) -> float | None:
        return self.st.bank_v

    def brake(self, closed: bool) -> None:
        self._send("BRAKE ON" if closed else "BRAKE OFF")

    def encoder(self, name: str, max_age_s: float = 0.3) -> float | None:
        with self._lock:
            v = self.st.enc.get(name)
            t = self.st.enc_t
        if v is None or t is None or math.isnan(v) or time.monotonic() - t > max_age_s:
            return None
        return v

    def tof_age_s(self) -> float | None:
        t = self.st.tof_t
        return None if t is None else time.monotonic() - t

    def tof_nearest_mm(self) -> float | None:
        return self.st.tof_nearest_mm

    def hello(self) -> str | None:
        return self.st.hello

    def start_recording(self) -> None:
        with self._lock:
            self.record = []

    def stop_recording(self) -> list:
        with self._lock:
            rec, self.record = self.record or [], None
        return rec

    def close(self) -> None:
        self.off()
        self._stop.set()
        try:
            self.port.close()
        except Exception:
            pass
