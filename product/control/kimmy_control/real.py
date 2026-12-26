"""Real-arm backend: NOT CONNECTED YET, on purpose.

The Kimmy arm isn't built. When the first joints are on the bench (January 2027), this class will drive them
through product/arm (`robotonic_arm`, PR 70: own Feetech protocol, multi-turn joints, torque caps, start-up
checks) and read the ESP32 safety box state. Until those bench tests pass, every motion here is refused, so the
app can't move hardware by accident. What it can do now: show a USB webcam (see camera.py) next to the simulator.

Rules for when it is wired (from the safety plan, PR 68/70, and the Jetson plan):
- The ESP32 owns STOP and the power relays; this program only asks. Losing the laptop or the Wi-Fi must make the
  arm hold (200 ms heartbeat), never fall.
- The Opus pilot runs only in "ask me first" mode here (pilot.py enforces it for any backend but the simulator).
- No pictures leave the laptop unless the engineer starts an Opus test run; no people in the camera view.
"""

from __future__ import annotations

from .safety import Refused


class RealArm:
    backend = "real arm"

    def __init__(self, *_, **__):
        raise Refused(
            "The real Kimmy arm isn't connected to this app yet. It will be after the January bench tests "
            "(product/arm start-up checks). Use the simulator: python -m kimmy_control"
        )
