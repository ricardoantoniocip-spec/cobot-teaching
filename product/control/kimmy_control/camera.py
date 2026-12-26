"""Optional USB webcam (e.g. the planned Seeed wrist camera, or the laptop camera) shown as an extra camera.

With the simulator it is only a picture: the arm's positions still come from the simulator. Pictures stay in
memory; nothing is saved. Needs opencv-python.
"""

from __future__ import annotations

import threading
import time


class Webcam:
    def __init__(self, index: int = 0, width: int = 640, height: int = 480, fps: float = 8.0):
        import cv2

        self._cv2 = cv2
        self.cap = cv2.VideoCapture(index)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if not self.cap.isOpened():
            raise RuntimeError(f"webcam {index} didn't open")
        self.fps = fps
        self.jpg: bytes | None = None
        threading.Thread(target=self._loop, name="webcam", daemon=True).start()

    def _loop(self) -> None:
        while True:
            ok, frame = self.cap.read()
            if ok:
                ok, buf = self._cv2.imencode(".jpg", frame, [self._cv2.IMWRITE_JPEG_QUALITY, 80])
                if ok:
                    self.jpg = buf.tobytes()
            time.sleep(1.0 / self.fps)


def add_webcam(arm, cam: Webcam, name: str = "webcam") -> None:
    """Make the arm report one more camera (so the screen and the Opus pilot see it)."""
    old_cams, old_jpeg = arm.cameras, arm.jpeg
    arm.cameras = lambda: [*old_cams(), name]
    arm.jpeg = lambda c: cam.jpg if c == name else old_jpeg(c)
