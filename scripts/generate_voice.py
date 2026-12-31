"""Turn a script into speech using a saved voice profile.

Examples:
  python generate_voice.py --check
  python generate_voice.py --profile my-voice/voice-profile.json --text-file script.txt --out voiceover.wav
  python generate_voice.py --provider edge --voice en-IN-PrabhatNeural --text "Hello" --out hello.mp3
  python generate_voice.py --provider edge --list-voices --language hi-IN
"""
import argparse
import json
import re
import tempfile
from pathlib import Path

import tts_providers
from common import VoiceError, ffmpeg, load_audio, new_file, run_cli, save_wav

RATE = 48000


def split_text(text, limit):
    """Split a long script at sentence ends so each piece fits one request."""
    pieces, current = [], ""
    for sentence in re.split(r"(?<=[.!?।])\s+|\n+", text.strip()):
        while len(sentence) > limit:  # one enormous sentence: break it at a space
            cut = sentence.rfind(" ", 1, limit)
            cut = cut if cut > 0 else limit
            pieces += [current] if current else []
            pieces, current, sentence = pieces + [sentence[:cut]], "", sentence[cut:].strip()
        if current and len(current) + len(sentence) + 1 > limit:
            pieces, current = pieces + [current], sentence
        else:
            current = f"{current} {sentence}".strip()
    return pieces + ([current] if current else [])


def shorten_pauses(x, longest):
    """Cap every silence at `longest` seconds, which gives the tight feel of an edited reel."""
    import numpy as np
    from voice_features import HOP, runs, speech_mask
    frame, keep = int(RATE * HOP), []
    limit = int(longest / HOP)
    mask = speech_mask(x, RATE)
    for a, b, on in runs(mask):
        piece = x[a * frame:b * frame]
        if not on and b - a > limit:
            half = limit * frame // 2
            piece = np.concatenate([piece[:half], piece[-half:]])
            # A 5 ms fade on each side of the cut avoids a click.
            fade = np.linspace(0, 1, RATE // 200)
            piece[half - len(fade):half] *= fade[::-1]
            piece[half:half + len(fade)] *= fade
        keep.append(piece)
    return np.concatenate(keep)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", help="voice-profile.json to use")
    script = parser.add_mutually_exclusive_group()
    script.add_argument("--text", help="what to say")
    script.add_argument("--text-file", help="UTF-8 text file with the script")
    parser.add_argument("--out", default="voiceover.wav", help=".wav, .mp3 or .m4a (default: voiceover.wav)")
    parser.add_argument("--provider", help="use this provider instead of the profile's")
    parser.add_argument("--voice", help="use this voice ID instead of the profile's")
    parser.add_argument("--model", help="use this model instead of the profile's")
    parser.add_argument("--list-voices", action="store_true", help="list a provider's voices and stop")
    parser.add_argument("--language", help="filter for --list-voices, such as hi-IN")
    parser.add_argument("--gender", choices=["male", "female"], help="filter for --list-voices")
    parser.add_argument("--check", action="store_true", help="show which providers are ready, and stop")
    parser.add_argument("--overwrite", action="store_true", help="replace the output if it exists")
    args = parser.parse_args()

    if args.check:
        for name, provider in tts_providers.PROVIDERS.items():
            needs = " and ".join(provider.env) or "no key"
            print(f"{name:11} {'ready' if tts_providers.is_ready(name) else 'NOT SET UP':11} needs {needs}")
        return

    tts = {}
    if args.profile:
        path = Path(args.profile)
        if not path.is_file():
            raise VoiceError(f"Profile not found: {path}", "Create one with analyse_audio.py, or check the path.")
        try:
            tts = json.loads(path.read_text(encoding="utf-8"))["tts"]
        except (ValueError, KeyError, TypeError):
            raise VoiceError(f"{path.name} is not a valid voice profile.",
                             "Compare it with templates/voice-profile.json.")
    if args.provider and args.provider != tts.get("provider"):
        # Another provider's voice, model and settings mean nothing here. Keep only the finishing steps.
        tts = {k: tts[k] for k in ("loudness_lufs", "max_pause_s") if k in tts}
    name = args.provider or tts.get("provider")
    if not name:
        raise VoiceError("No text-to-speech provider was chosen.",
                         "Run match_voices.py with --save to fill in the profile, or add --provider and --voice.")
    provider = tts_providers.get(name)

    if args.list_voices:
        for voice in provider.voices(args.language, args.gender):
            print(f"{voice['id']:38} {voice['language'] or '':7} {voice['gender'] or '':7} {voice['description'] or ''}")
        return

    voice, model = args.voice or tts.get("voice_id"), args.model or tts.get("model") or provider.model
    if voice != tts.get("voice_id"):
        tts.pop("tempo", None)  # Tuned to the saved voice's own speed, so wrong for any other.
    if not voice:
        raise VoiceError("No voice was chosen.", f"Add --voice. See --provider {name} --list-voices.")
    if args.text_file:
        try:
            text = Path(args.text_file).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as err:
            raise VoiceError(f"Could not read {args.text_file}: {err}", "Save the script as a UTF-8 .txt file.")
    else:
        text = args.text or ""
    if not text.strip():
        raise VoiceError("The script is empty.", "Add --text or --text-file.")
    out = new_file(args.out, args.overwrite)
    if out.suffix.lower() not in (".wav", ".mp3", ".m4a"):
        raise VoiceError(f"Cannot save as {out.suffix or 'a file with no extension'}.", "Use .wav, .mp3 or .m4a.")

    import numpy as np
    from voice_features import loudness
    pieces = split_text(text, provider.max_chars)
    with tempfile.TemporaryDirectory() as folder:
        spoken = []
        for number, piece in enumerate(pieces):
            part = Path(folder) / f"{number}.audio"
            part.write_bytes(provider.speak(piece, voice, model, tts.get("settings") or {}))
            spoken.append(load_audio(part, RATE)[0])
        audio = np.concatenate(spoken)
        if tts.get("max_pause_s"):
            audio = shorten_pauses(audio, tts["max_pause_s"])
        joined = Path(folder) / "joined.wav"
        save_wav(joined, audio, RATE)
        tempo = min(1.5, max(0.7, tts.get("tempo") or 1))
        level = loudness(joined)["integrated_lufs"] or -70
        # Under half a second there is nothing to measure, and FFmpeg reports -70.
        gain = (tts.get("loudness_lufs") or -16) - level if level > -60 else 0
        filters = f"atempo={tempo},volume={gain:.2f}dB,alimiter=limit=0.84:level=false"
        # Stereo, so that the file reads the same loudness in every editor and player.
        code, _, error = ffmpeg("-y", "-i", joined, "-af", filters, "-ar", RATE, "-ac", 2, out)
    if code:
        raise VoiceError(f"Could not save {out}: {error.strip().splitlines()[-1]}", "Check the folder is writable.")

    seconds = len(audio) / RATE / tempo
    print(json.dumps({"saved": str(out), "provider": name, "voice": voice, "model": model, "requests": len(pieces),
                      "seconds": round(seconds, 1), "words_per_minute": round(60 * len(text.split()) / seconds)},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    run_cli(main)
