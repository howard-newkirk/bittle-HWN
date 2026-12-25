"""
Text-to-speech through the Pi's speaker.

Uses Piper if installed (natural voice), else espeak-ng (robotic, instant),
else just prints. Turn speaking on with voice_enabled: true in config/settings.yaml.

Setup (once a speaker is plugged in):
    sudo apt install -y espeak-ng          # quick test: espeak-ng "hello"
    pip install piper-tts                  # nicer voice
    # download a voice, e.g. en_US-lessac-medium.onnx (+ .json), into voices/
"""

import shutil
import subprocess
from pathlib import Path

from bittle import config

PIPER_MODEL = config.path("voices/en_US-lessac-medium.onnx")


class Speaker:
    def __init__(self, enabled=None):
        if enabled is None:
            enabled = bool(config.settings().get("voice_enabled", False))
        self.enabled = enabled

    def say(self, text):
        print(f"   [say] {text}")
        if not self.enabled:
            return "printed (voice disabled)"
        if shutil.which("piper") and Path(PIPER_MODEL).exists():
            p = subprocess.Popen(
                ["piper", "--model", str(PIPER_MODEL), "--output_raw"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            p.stdin.write(text.encode())
            p.stdin.close()                 # piper starts producing audio
            subprocess.run(["aplay", "-q", "-r", "22050", "-f", "S16_LE", "-t", "raw", "-"],
                           stdin=p.stdout)
            p.wait()
            return "spoken (piper)"
        if shutil.which("espeak-ng"):
            subprocess.run(["espeak-ng", text])
            return "spoken (espeak-ng)"
        return "printed (no speech engine installed)"
