"""Overhead camera (replaces the old top-level camera.py). Settings: config/camera.yaml."""

import io
import time
from pathlib import Path

from bittle import config


class Camera:
    def __init__(self):
        from libcamera import Transform  # imported here so tests run off-Pi
        from picamera2 import Picamera2

        cfg = config.camera()
        size = (int(cfg.get("width", 1024)), int(cfg.get("height", 576)))
        flip = Transform(hflip=bool(cfg.get("hflip", True)), vflip=bool(cfg.get("vflip", True)))
        self.cam = Picamera2()
        self.cam.configure(self.cam.create_still_configuration(main={"size": size}, transform=flip))
        self.cam.start()
        time.sleep(float(cfg.get("warmup_s", 1.5)))

    def jpeg(self):
        buf = io.BytesIO()
        self.cam.capture_file(buf, format="jpeg")
        return buf.getvalue()

    def close(self):
        self.cam.stop()
        self.cam.close()


class FakeCamera:
    """Returns the same saved photo every time. Used by --fake runs and tests."""

    def __init__(self, image_path="frame.jpg"):
        p = Path(image_path)
        if not p.is_absolute():
            p = config.path(image_path)
        if not p.exists():
            raise FileNotFoundError(
                f"--fake needs a photo to pretend with; {p} not found. "
                "Take one with `python -m bittle snapshot` or pass --image.")
        self.data = p.read_bytes()

    def jpeg(self):
        return self.data

    def close(self):
        pass
