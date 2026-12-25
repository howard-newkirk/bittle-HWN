"""
Low-level link to the dog (replaces the old top-level bittle.py).

This class only knows how to send tokens. It does NOT decide what is safe:
the tool registry (bittle/tools/registry.py) checks every token against
config/commands.yaml before it gets here. Scripts that need raw access
(gait_test, measure_turns) can use Dog directly.
"""

import glob
import time

from bittle import config


def find_port(setting="auto"):
    if setting and setting != "auto":
        return setting
    usb = sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"))
    if usb:
        return usb[0]
    bt = sorted(glob.glob("/dev/rfcomm*"))
    if bt:
        return bt[0]
    raise RuntimeError(
        "No dog port found. Plug in USB, or check Bluetooth: ls /dev/rfcomm0 "
        "(sudo systemctl restart bittle-rfcomm)")


class Dog:
    def __init__(self, port=None):
        import serial  # imported here so tests can run without pyserial

        cfg = config.robot()
        self.port = port or find_port(cfg.get("port", "auto"))
        self.skill_wait = float(cfg.get("skill_wait_s", 2.0))
        self.ser = serial.Serial(self.port, cfg.get("baud", 115200), timeout=0.5)
        time.sleep(float(cfg.get("connect_wait_s", 2.0)))
        self.ser.reset_input_buffer()

    def send(self, token):
        self.ser.write((token + "\n").encode())
        self.ser.flush()

    def read_reply(self):
        return self.ser.read_all().decode(errors="ignore").strip()

    def run_gait(self, token, seconds, stop_token="kbalance", settle=1.0):
        self.send(token)
        time.sleep(seconds)
        self.send(stop_token)
        time.sleep(settle)

    def skill(self, token, wait=None):
        self.send(token)
        time.sleep(self.skill_wait if wait is None else wait)

    def rest(self):
        try:
            self.send("d")
            time.sleep(1)
        except Exception:
            pass

    def close(self):
        self.rest()
        self.ser.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class FakeDog:
    """Records tokens instead of sending them. Used by tests and --fake runs."""

    def __init__(self, *a, **k):
        self.port = "fake"
        self.sent = []

    def send(self, token):
        self.sent.append(token)
        print(f"   [fake dog] {token}")

    def read_reply(self):
        return ""

    def run_gait(self, token, seconds, stop_token="kbalance", settle=1.0):
        self.send(token)
        self.send(stop_token)

    def skill(self, token, wait=None):
        self.send(token)

    def rest(self):
        self.send("d")

    def close(self):
        self.rest()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
