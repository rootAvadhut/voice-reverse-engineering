"""Extract the audio from a video, or convert an audio file, to WAV.

Example: python extract_audio.py "my video.mp4" --out voice.wav --vocals-only
"""
import argparse
import json
import mmap
import re

from common import ffmpeg, load_audio, new_file, probe, run_cli, save_wav

# Text that AI-video tools and Content Credentials leave inside files. Long strings only, so that
# random bytes in a large video cannot match by chance.
MARKERS = ["c2pa.claim", "c2pa.assertions", "contentauth", "elevenlabs", "synthesia", "heygen.com", "HeyGen",
           "openai.com", "gemini-", "speech.microsoft", "sarvam.ai", "murf.ai", "play.ht", "wellsaid", "resemble.ai"]


def credentials(data):
    """Read who made the file from its Content Credentials (C2PA). The signature itself is not checked."""
    start = data.find(b"c2pa")
    block, found = data[start:start + 500_000] if start >= 0 else b"", []
    # Values are CBOR text: a length byte, or 0x78 and then a length byte, before the characters.
    for hit in re.finditer(rb"(?:dname|kdescription|msoftwareAgent|qdigitalSourceType)([\x64-\x77]|\x78.)", block, re.S):
        size = hit[1][-1] if len(hit[1]) == 2 else hit[1][0] - 0x60
        text = block[hit.end():hit.end() + size].decode("utf-8", "replace")
        if text.isprintable() and text not in found:
            found.append(text)
    return found


def provenance(path):
    """Look for tags or markers naming the tool that made the file. An empty result proves nothing."""
    _, _, header = ffmpeg("-i", path)
    tags = {k: v.strip() for k, v in re.findall(r"^ {4,}([\w.-]+) *: (.+)$", header, re.M)}
    with open(path, "rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        found = [marker for marker in MARKERS if data.find(marker.encode()) >= 0]
        return {"tags": tags, "provider_markers": found, "credentials": credentials(data)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", help="video or audio file")
    parser.add_argument("--out", default="voice.wav", help="WAV file to create (default: voice.wav)")
    parser.add_argument("--start", type=float, default=0, help="start time in seconds")
    parser.add_argument("--duration", type=float, help="length in seconds (default: to the end)")
    parser.add_argument("--vocals-only", action="store_true", help="remove background music")
    parser.add_argument("--overwrite", action="store_true", help="replace the output if it exists")
    args = parser.parse_args()

    info = probe(args.input)
    out = new_file(args.out, args.overwrite)
    audio = load_audio(args.input, 44100, 2, args.start, args.duration)
    if args.vocals_only:
        from voice_features import separate_vocals
        mono, _ = separate_vocals(audio, 44100)
    else:
        mono = audio.mean(axis=0)
    save_wav(out, mono, 44100)
    print(json.dumps({**info, "provenance": provenance(args.input), "saved": str(out),
                      "saved_seconds": round(len(mono) / 44100, 1)}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    run_cli(main)
