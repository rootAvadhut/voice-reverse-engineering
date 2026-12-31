"""Run the skill against real files and the live, free Edge voices, and write a results table.

Example: python tests/run_validation.py --report tests/TEST-RESULTS.md --video "my reference.mp4"

It builds its own test clips, runs each scenario as a separate process, and needs no API key.
Exit code 0 means every scenario passed.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import tts_providers  # noqa: E402
from common import ffmpeg, run_cli  # noqa: E402
from voice_features import loudness  # noqa: E402

HINDI = ("आप सब कैसे हैं? इस video में हम office का काम जल्दी करना सीखेंगे। मेरे पास तीन आसान तरीके हैं, "
         "और हर तरीका बिल्कुल free है। पहला तरीका calendar से शुरू होता है, दूसरा email से, और तीसरा notes से।")
PAID = [name for name, provider in tts_providers.PROVIDERS.items() if provider.env]
KEYS = {var for name in PAID for var in tts_providers.PROVIDERS[name].env} | set(tts_providers.ALIASES.values())


def run(script, *args, env=None):
    """Run one skill script the way a user would. Returns (exit code, all output)."""
    done = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})})
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")


def build_clips(folder):
    """Make every test file from live speech and FFmpeg test patterns."""
    def speak(name, voice):
        (folder / name).write_bytes(tts_providers.get("edge").speak(HINDI, voice, "", {}))
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(speak, ("man.mp3", "woman.mp3"), ("hi-IN-MadhurNeural", "hi-IN-SwaraNeural")))
    picture = ["-f", "lavfi", "-i", "color=c=navy:s=320x240:r=10"]
    video = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    commands = [
        [*picture, "-i", folder / "man.mp3", "-shortest", *video, "-c:a", "aac", folder / "one person.mp4"],
        [*picture, "-t", 3, *video, folder / "no-audio.mp4"],
        [*picture, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", 5, *video, "-c:a", "aac",
         folder / "silent.mp4"],
        [*picture, "-i", folder / "man.mp3", "-i", folder / "woman.mp3", "-filter_complex",
         "[1:a][2:a]concat=n=2:v=0:a=1[a]", "-map", "0:v", "-map", "[a]", "-shortest", *video, "-c:a", "aac",
         folder / "two people.mp4"],
    ]
    for command in commands:
        code, _, text = ffmpeg("-y", *command)
        if code:
            raise SystemExit(f"Could not build {command[-1]}: {text[-400:]}")
    (folder / "notes.mp3").write_text("This is a text file with the wrong extension.", encoding="utf-8")
    (folder / "empty.wav").write_bytes(b"")
    (folder / "song.mid").write_bytes(b"MThd\0\0\0\6\0\0\0\1\0\x60MTrk\0\0\0\4\0\xff\x2f\0")


def scenarios(folder, video):
    def analyse(name, out, *extra):
        return run("analyse_audio.py", folder / name if isinstance(name, str) else name,
                   "--out-dir", folder / out, *extra)

    def loaded(out, name="analysis.json"):
        return json.loads((folder / out / name).read_text(encoding="utf-8"))

    def valid_mp4():
        code, text = analyse(Path(video) if video else "one person.mp4", "valid")
        assert code == 0, text
        a, p = loaded("valid"), loaded("valid", "voice-profile.json")
        assert len(a["speakers"]) == 1 and a["transcript"]["language"] == "hi" and "embedding" not in p, text
        return (f"Profile written: {p['voice']['pitch']['median_hz']} Hz, "
                f"{p['voice']['pace']['words_per_minute']} words/min, 1 speaker")

    def no_audio():
        code, text = analyse("no-audio.mp4", "x1")
        assert code == 3 and "no audio track" in text and "Traceback" not in text, text
        silent, text = analyse("silent.mp4", "x2")
        assert silent == 3 and "silent" in text and "Traceback" not in text, text
        return "Exit 3 for a missing track and for a silent track"

    def audio_file():
        code, text = analyse("woman.mp3", "audio", "--no-transcript")
        assert code == 0 and loaded("audio")["labels"]["presentation"] == "feminine", text
        return f"MP3 accepted: feminine, {loaded('audio')['features']['pitch']['median_hz']} Hz"

    def two_speakers():
        code, text = analyse("two people.mp4", "two", "--no-transcript")
        assert code == 0 and len(loaded("two")["speakers"]) == 2 and "2 speakers found" in text, text
        first = loaded("two")["features"]["pitch"]["median_hz"]
        code, text = analyse("two people.mp4", "two-b", "--no-transcript", "--speaker", 1)
        assert code == 0, text
        second = loaded("two-b")["features"]["pitch"]["median_hz"]
        assert abs(first - second) > 40, (first, second)
        return f"2 speakers found and profiled separately: {first} Hz and {second} Hz"

    def unsupported():
        for name in ("notes.mp3", "empty.wav", "song.mid", "missing.mp4"):
            code, text = analyse(name, "x3")
            assert code == 2 and "FIX:" in text and "Traceback" not in text, (name, code, text)
        return "Exit 2 with a fix for a fake MP3, an empty file, a MIDI file and a missing file"

    def missing_keys():
        clean = {name: "" for name in KEYS}
        for provider in PAID:
            code, text = run("generate_voice.py", "--provider", provider, "--voice", "x", "--text", "Hello",
                             "--out", folder / "never.wav", env=clean)
            assert code == 4 and "is not set" in text and "Traceback" not in text, (provider, code, text)
        assert not (folder / "never.wav").exists()
        code, text = run("generate_voice.py", "--check", env=clean)
        assert code == 0 and text.count("NOT SET UP") == len(PAID), text
        return f"Exit 4 naming the missing variable, for all {len(PAID)} paid providers"

    def no_match():
        code, text = analyse("woman.mp3", "nomatch", "--no-transcript")
        assert code == 0, text
        code, text = run("match_voices.py", "--reference", folder / "nomatch", "--provider", "edge",
                         "--language", "hi-IN", "--voices", "en-AU-WilliamMultilingualNeural")
        assert code == 5 and "no close match" in text, text
        return "Exit 5 with 'no close match' for a woman's voice against a man's"

    def finds_known_voice():
        code, text = analyse("man.mp3", "known", "--no-transcript")
        assert code == 0, text
        code, text = run("match_voices.py", "--reference", folder / "known", "--provider", "edge", "--language", "hi-IN",
                         "--voices", "en-US-BrianMultilingualNeural,hi-IN-MadhurNeural", "--save")
        best = loaded("known", "voice-profile.json")
        assert code == 0 and best["tts"]["voice_id"] == "hi-IN-MadhurNeural", text
        assert best["match"]["verdict"] == "very close", best["match"]
        out = folder / "reused.mp3"
        code, text = run("generate_voice.py", "--profile", folder / "known" / "voice-profile.json",
                         "--text", "नमस्ते, यह एक नया video है।", "--out", out)
        assert code == 0 and out.stat().st_size > 5000, text
        level = loudness(out)["integrated_lufs"]
        assert abs(level + 16) < 1.5, f"loudness is {level}, not -16"
        assert len(list((folder / "known" / "auditions").iterdir())) == 2, "auditions were not kept"
        code, text = run("generate_voice.py", "--profile", folder / "known" / "voice-profile.json",
                         "--text", "x", "--out", out)
        assert code == 2 and "already exists" in text, text
        return f"Right voice ranked first ({best['match']['score']}/100); profile reused; no overwrite"

    return [("1. Valid MP4 video", valid_mp4), ("2. Video with no audio", no_audio),
            ("3. Audio file supplied directly", audio_file), ("4. Video with several speakers", two_speakers),
            ("5. Unsupported format", unsupported), ("6. Missing API keys", missing_keys),
            ("7. No close TTS match", no_match), ("8. Known voice found, saved and reused", finds_known_voice)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--video", help="a real Hindi or Hinglish video for scenario 1 (default: a generated clip)")
    parser.add_argument("--report", help="write the results table to this Markdown file")
    parser.add_argument("--only", help="run only the scenarios with these numbers, such as 2,5,6")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        folder = Path(temp)
        build_clips(folder)

        def attempt(item):
            started = time.time()
            try:
                result = ("PASS", item[1]())
            except AssertionError as err:
                result = ("FAIL", str(err)[-600:])
            print(f"{result[0]}  {item[0]}: {result[1]}", flush=True)
            return item[0], *result, round(time.time() - started)
        chosen = [s for s in scenarios(folder, args.video) if not args.only or s[0].split(".")[0] in args.only.split(",")]
        with ThreadPoolExecutor(2) as pool:
            rows = list(pool.map(attempt, chosen))

    if args.report:
        table = "\n".join(f"| {name} | {status} | {' '.join(detail.split())} | {seconds} s |"
                          for name, status, detail, seconds in rows)
        Path(args.report).write_text(
            f"# Validation run\n\nDate: {date.today()}. Python {sys.version.split()[0]} on {sys.platform}.\n\n"
            f"| Scenario | Result | What happened | Time |\n|---|---|---|---|\n{table}\n\n"
            "These scenarios use the free Edge voices. They do not generate audio with a paid provider.\n", encoding="utf-8")
    sys.exit(any(status == "FAIL" for _, status, _, _ in rows))


if __name__ == "__main__":
    run_cli(main)
