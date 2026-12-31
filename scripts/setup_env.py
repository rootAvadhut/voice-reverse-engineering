"""One-time setup: makes a private Python environment, then prints the Python to use.

Run it with Python 3.10.12, 3.11.4, or any 3.12 or newer. It changes nothing outside the cache folder.
Example: python setup_env.py
"""
import os
import subprocess
import sys
import tarfile
import venv
from pathlib import Path

from common import CACHE, MISSING_DEPENDENCY, VoiceError, log, run_cli

ENV = CACHE / "venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = Path(__file__).resolve().parent.parent / "requirements.txt"
CHECK = "import numpy, parselmouth, faster_whisper, sherpa_onnx, edge_tts, imageio_ffmpeg"


def main():
    # Safe archive unpacking arrived in Python 3.10.12 and 3.11.4.
    if sys.version_info < (3, 10) or not hasattr(tarfile, "data_filter"):
        raise VoiceError(f"Python {sys.version.split()[0]} is too old.", "Install Python 3.12 or newer from python.org.",
                         MISSING_DEPENDENCY)
    if not PYTHON.exists():
        log("Creating a private Python environment...")
        venv.create(ENV, with_pip=True)
    if subprocess.run([PYTHON, "-c", CHECK], capture_output=True).returncode:
        log("Installing packages. Allow 5 minutes, or up to 20 on a slow or busy computer. Leave it running...")
        done = subprocess.run([PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary",
                               ":all:", "-r", REQUIREMENTS], stdout=sys.stderr)
        if done.returncode or subprocess.run([PYTHON, "-c", CHECK]).returncode:
            raise VoiceError("The packages did not install.",
                             "Check your internet connection or proxy and run this again. If it repeats, "
                             "try Python 3.12.", MISSING_DEPENDENCY)
    log("Ready. Use this Python for every script in the skill:")
    print(PYTHON)


if __name__ == "__main__":
    run_cli(main)
