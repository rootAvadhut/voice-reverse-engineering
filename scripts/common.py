"""Shared helpers: friendly errors, cache folder, FFmpeg, audio loading, model downloads."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import wave
from pathlib import Path

CACHE = Path(os.environ.get("VOICE_RE_CACHE") or Path.home() / ".cache" / "voice-reverse-engineering")
THREADS = min(4, os.cpu_count() or 2)  # leaves an ordinary laptop usable while a model runs

# Exit codes, so Claude (or a script) can tell failures apart.
BAD_INPUT, NO_AUDIO, NO_CREDENTIALS, NO_MATCH, PROVIDER_ERROR, MISSING_DEPENDENCY = 2, 3, 4, 5, 6, 7

K2 = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
MODELS = {  # name: (url, sha256 of the download, file or folder it produces)
    "separation": (f"{K2}/source-separation-models/sherpa-onnx-spleeter-2stems-fp16.tar.bz2",
                   "d54561979bd2e08a51e7dbd99ac36bb47564e089eefd403636dbca93e811bba2",
                   "sherpa-onnx-spleeter-2stems-fp16"),
    # "recongition" is the spelling used in the real release tag.
    "embedding": (f"{K2}/speaker-recongition-models/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx",
                  "98daf9bcf1c8abf3db374fec4c27a5eda7c58705bb3f180d057b085a72a88bb5",
                  "3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx"),
}


class VoiceError(Exception):
    """An expected failure, with a plain-English fix."""
    out_of_quota = False  # True when a provider says to come back in hours, so retrying is pointless

    def __init__(self, message, fix="", code=BAD_INPUT):
        super().__init__(message)
        self.fix, self.code = fix, code


def run_cli(main):
    """Run a script's main(), turning expected failures into short messages."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except VoiceError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        if err.fix:
            print(f"FIX: {err.fix}", file=sys.stderr)
        sys.exit(err.code)
    except ImportError as err:
        print(f"ERROR: A required Python package is missing: {err.name}", file=sys.stderr)
        print("FIX: Run setup_env.py once, then use the Python path it prints.", file=sys.stderr)
        sys.exit(MISSING_DEPENDENCY)
    except KeyboardInterrupt:
        sys.exit(130)


def log(message):
    print(message, file=sys.stderr, flush=True)


def new_file(path, overwrite=False):
    """Return an output path, refusing to replace an existing file unless told to."""
    path = Path(path)
    if path.exists() and not overwrite:
        raise VoiceError(f"{path} already exists.", "Choose another name, or add --overwrite to replace it.")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def ffmpeg_exe():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        raise VoiceError("FFmpeg was not found.",
                         "Run setup_env.py, which installs a private copy.", MISSING_DEPENDENCY)


def ffmpeg(*args):
    """Run FFmpeg and return (exit code, stdout bytes, stderr text)."""
    result = subprocess.run([ffmpeg_exe(), "-hide_banner", *map(str, args)], capture_output=True,
                            stdin=subprocess.DEVNULL)
    return result.returncode, result.stdout, result.stderr.decode("utf-8", "replace")


def probe(path):
    """Describe a media file. Raises VoiceError if it is missing, unreadable or has no audio."""
    path = Path(path)
    if not path.is_file():
        raise VoiceError(f"File not found: {path}", "Check the path. Put it in quotes if it contains spaces.")
    if path.stat().st_size == 0:
        raise VoiceError(f"{path.name} is empty (0 bytes).", "Export or download the file again.")
    _, _, text = ffmpeg("-i", path)
    if "Input #0" not in text:
        reason = text.strip().splitlines()[-1] if text.strip() else "unknown format"
        raise VoiceError(f"{path.name} is not a media file FFmpeg can read ({reason}).",
                         "Convert it to MP4, MOV, WAV, MP3 or M4A. Copy-protected files cannot be read.")
    audio = re.findall(r"Stream #\S+.*?: Audio: (\w+).*?, (\d+) Hz, ([^,\n]+)(?:.*?(\d+) kb/s)?", text)
    if not audio:
        raise VoiceError(f"{path.name} has no audio track.",
                         "Use the original export with sound, or supply the voice as an audio file.", NO_AUDIO)
    clock = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    seconds = int(clock[1]) * 3600 + int(clock[2]) * 60 + float(clock[3]) if clock else None
    codec, rate, layout, kbps = audio[0]
    return {"file": path.name, "duration_s": seconds, "codec": codec, "sample_rate_hz": int(rate),
            "channels": layout.strip(), "bitrate_kbps": int(kbps) if kbps else None,
            "audio_tracks": len(audio), "has_video": "Video:" in text}


def load_audio(path, rate, channels=1, start=0, duration=None):
    """Decode any media file to a float32 array shaped (channels, samples)."""
    import numpy as np
    limit = ["-t", duration] if duration else []
    code, raw, text = ffmpeg("-ss", start, *limit, "-i", path, "-map", "0:a:0", "-vn",
                             "-ac", channels, "-ar", rate, "-f", "s16le", "-")
    if code or not raw:
        raise VoiceError(f"Could not decode the audio in {Path(path).name}.",
                         "The file may be damaged, or --start may be past the end. Last FFmpeg line: "
                         + (text.strip().splitlines() or ["none"])[-1])
    samples = np.ascontiguousarray(np.frombuffer(raw, np.int16).reshape(-1, channels).T.astype("float32") / 32768)
    if np.abs(samples).max() < 0.003:
        raise VoiceError(f"The audio track in {Path(path).name} is silent.",
                         "Check that the video was exported with sound, or pick a louder section with --start.",
                         NO_AUDIO)
    return samples


def save_wav(path, samples, rate):
    import numpy as np
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(data.tobytes())


def model_path(name):
    """Download a model once, check its hash, and return its path in the cache."""
    url, sha256, produces = MODELS[name]
    folder = CACHE / "models"
    target = folder / produces
    if target.exists():
        return target
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / (url.rsplit("/", 1)[1] + f".{os.getpid()}.part")
    log(f"Downloading the {name} model (first run only)...")
    try:
        with urllib.request.urlopen(url, timeout=60) as src, open(part, "wb") as dst:
            shutil.copyfileobj(src, dst)
        if hashlib.sha256(part.read_bytes()).hexdigest() != sha256:
            raise VoiceError(f"The {name} model download is damaged or has changed.",
                             "Try again. If it repeats, tell the skill's maintainer.", MISSING_DEPENDENCY)
        if url.endswith(".tar.bz2"):
            with tarfile.open(part) as archive:
                archive.extractall(folder, filter="data")
        else:
            part.replace(target)
    except OSError as err:
        raise VoiceError(f"Could not download the {name} model: {err}",
                         "Check your internet connection or proxy, then run it again.", MISSING_DEPENDENCY)
    finally:
        part.unlink(missing_ok=True)
    return target
