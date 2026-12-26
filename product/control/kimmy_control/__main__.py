"""Kimmy control app.  Run from product/control:

  python -m kimmy_control                 simulator, screen at http://127.0.0.1:8765 (opens the browser)
  python -m kimmy_control --lan           also reachable from the iPhone on the same Wi-Fi (asks for a PIN)
  python -m kimmy_control --camera 0      add a USB webcam picture next to the simulator cameras
  python -m kimmy_control --real          the real arm (refused until the January bench tests pass)

Opus pilot: set ANTHROPIC_API_KEY (or run `ant auth login`) before starting, then pick "Opus" on the screen.
"""

from __future__ import annotations

import argparse
import secrets
import socket
import sys
import webbrowser

from . import server


def lan_ips() -> list[str]:
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))  # no packet is sent; this just picks the Wi-Fi address
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(ips)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m kimmy_control", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--lan", action="store_true", help="listen on the Wi-Fi too (PIN required)")
    ap.add_argument("--pin", help="PIN for --lan (default: a new random 6-digit PIN each start)")
    ap.add_argument("--camera", type=int, help="USB webcam index to show as an extra camera")
    ap.add_argument("--seed", type=int, help="shuffle the simulator's objects a little")
    ap.add_argument("--real", action="store_true", help="real Kimmy arm (not connected yet)")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)

    if a.real:
        from .real import RealArm

        try:
            arm = RealArm()
        except Exception as e:
            print(e)
            return 2
    else:
        from .sim import SimArm

        arm = SimArm(seed=a.seed)
    if a.camera is not None:
        from .camera import Webcam, add_webcam

        add_webcam(arm, Webcam(a.camera))

    host = "0.0.0.0" if a.lan else "127.0.0.1"
    pin = (a.pin or f"{secrets.randbelow(10**6):06d}") if a.lan else None
    app = server.App(arm, pin=pin)
    httpd = server.serve(app, host, a.port)
    url = f"http://127.0.0.1:{a.port}"
    print(f"Kimmy control app ({arm.backend}) on {url}")
    if a.lan:
        for ip in lan_ips():
            print(f"  iPhone (same Wi-Fi): http://{ip}:{a.port}   PIN {pin}")
        print("  STOP works from any device without the PIN.")
    print("Ctrl+C to quit.")
    if not a.no_browser:
        webbrowser.open(url + (f"/?pin={pin}" if pin else ""))
    server.wait_forever(httpd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
