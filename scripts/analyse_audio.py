"""Measure the voice in a video or audio file and write a reusable voice profile.

Example: python analyse_audio.py "my video.mp4" --out-dir my-voice

Creates analysis.json (every measurement, plus a timbre vector used for matching), voice-profile.json
(the reusable profile, with no timbre vector) and speech.wav (the voice with music removed).
"""
import argparse
import json
import os
import re
from datetime import date
from pathlib import Path

import numpy as np

import voice_features as vf
from common import CACHE, NO_AUDIO, THREADS, VoiceError, load_audio, log, new_file, probe, run_cli, save_wav
from extract_audio import provenance

RATE = 44100
# Whisper loops when it writes Hindi in Devanagari. Showing it Roman-script Hinglish prevents that.
HINGLISH = "Namaste dosto, aaj main aapko batata hoon ki yeh kaise kaam karta hai. Pehle app open karo, phir file save karo."
SCRIPT_HINT = {"hi": HINGLISH, "ur": HINGLISH}


def transcribe(x16, model_name, language):
    """Return language, confidence, text and words per minute for a short 16 kHz clip."""
    # These hide download notices that look like errors but are harmless.
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    os.environ.setdefault("HF_HUB_VERBOSITY", "error")
    from faster_whisper import WhisperModel
    try:
        model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=THREADS,
                             download_root=str(CACHE / "models" / "whisper"))
    except (OSError, ValueError, RuntimeError) as err:
        raise VoiceError(f"Could not load the Whisper model '{model_name}': {err}",
                         "Check your internet connection, or add --no-transcript to skip this step.")
    confidence = 1.0
    if not language:
        language, confidence, _ = model.detect_language(x16)
    # hotwords is repeated for every 30 s window; initial_prompt would only affect the first one.
    segments, _ = model.transcribe(x16, language=language, beam_size=1, temperature=0.0, word_timestamps=True,
                                   condition_on_previous_text=False, no_repeat_ngram_size=4,
                                   hotwords=SCRIPT_HINT.get(language))
    segments = list(segments)
    words = [word for segment in segments for word in segment.words]
    span = words[-1].end - words[0].start if len(words) > 1 else 0
    return {"language": language, "language_confidence": round(confidence, 3),
            "text": " ".join(segment.text.strip() for segment in segments), "words": len(words),
            "words_per_minute": round(60 * len(words) / span) if span > 3 else None,
            "word_confidence": round(float(np.mean([word.probability for word in words])), 2) if words else None}


def pick(value, *steps, last):
    """pick(5, (3, 'low'), (6, 'medium'), last='high') returns 'medium'."""
    return next((label for limit, label in steps if value < limit), last)


def describe(f, wpm, music_removed):
    """Turn measurements into labels. The cut-offs are documented in references/voice-analysis-guide.md."""
    hz, spacing = f["pitch"]["median_hz"], f["texture"]["formant_spacing_hz"]
    if hz < 145 or (hz < 185 and spacing < 1120):
        presentation = "masculine"
        pitch = pick(hz, (105, "low"), (140, "medium"), last="high")
    elif hz > 185 or spacing > 1160:
        presentation = "feminine"
        pitch = pick(hz, (180, "low"), (220, "medium"), last="high")
    else:
        presentation, pitch = "unclear", "medium"
    texture, variation = f["texture"], f["pitch"]["variation_semitones"]
    if wpm:
        pace = pick(wpm, (130, "slow"), (165, "medium"), last="fast")
    else:
        pace = pick(f["pace"]["syllables_per_s"], (3.3, "slow"), (4.5, "medium"), last="fast")
    return {
        "presentation": presentation, "pitch": pitch, "pace": pace,
        "expressiveness": pick(variation, (2.5, "flat"), (4.0, "natural"), last="lively"),
        # Removing music leaves residue that sounds like breathiness, so do not judge texture after it.
        "clarity": "texture unclear because of background music" if music_removed else
                   pick(texture["harmonics_to_noise_db"], (8, "rough or breathy"), (13, "natural"), last="smooth"),
        "brightness": pick(texture["presence_db"], (-13, "dark and warm"), (-9, "balanced"), last="bright and crisp"),
        "phrase_endings": pick(f["pitch"]["phrase_ending_semitones"] or 0, (-1.5, "falling, confident"),
                               (1.0, "level"), last="rising, inviting"),
        "pausing": pick(f["pauses"]["share_of_time_pct"], (8, "few, short pauses"), (18, "natural pauses"),
                        last="frequent or long pauses"),
    }


def build_profile(name, analysis):
    f, labels, speech = analysis["features"], analysis["labels"], analysis.get("transcript") or {}
    wpm = speech.get("words_per_minute")
    quality = analysis["audio_quality"]
    tone = {"flat": "steady and even", "natural": "conversational", "lively": "energetic and expressive"}
    return {
        "schema_version": "1.0", "name": name, "created": date.today().isoformat(),
        "description": f"A {labels['presentation']} voice with {labels['pitch']} pitch and {labels['pace']} pace. "
                       f"It sounds {tone[labels['expressiveness']]}, {labels['brightness']}, {labels['clarity']}.",
        "source": {"file": analysis["source"]["file"], "analysed_section_s": analysis["section_s"],
                   # What the file says about itself. "c2pa" alone names nobody.
                   "provider_identified": (analysis["provenance"]["credentials"] + [
                       m for m in analysis["provenance"]["provider_markers"] if "c2pa" not in m]) or None},
        "voice": {
            "presentation": labels["presentation"], "perceived_age": None,
            "language": speech.get("language"), "accent": None,
            "pitch": {"label": labels["pitch"], **f["pitch"]},
            "pace": {"label": labels["pace"], "words_per_minute": wpm, **f["pace"]},
            "tone": [tone[labels["expressiveness"]], labels["brightness"]],
            "texture": [labels["clarity"]],
            "emotional_delivery": tone[labels["expressiveness"]],
        },
        "delivery": {
            "pronunciation": [],
            "pauses": [f"{labels['pausing'].capitalize()}: about {f['pauses']['per_minute']} per minute, "
                       f"typically {f['pauses']['median_s']} s, longest {f['pauses']['longest_s']} s.",
                       f"Phrases average {f['pace']['mean_phrase_s']} s."],
            "phrase_endings": labels["phrase_endings"],
        },
        "audio_quality": quality,
        "tts": {"provider": None, "voice_id": None, "voice_name": None, "model": None, "settings": {},
                "tempo": 1.0, "loudness_lufs": -16},
        "alternatives": [], "match": None, "sample_script": "",
        "needs_listening_check": ["perceived_age", "accent", "tone", "pronunciation"],
        "rights": "Matches a stock voice by its characteristics. Do not clone the original speaker without "
                  "their written consent.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", help="video or audio file")
    parser.add_argument("--out-dir", default="voice-output", help="folder for the results")
    parser.add_argument("--name", help="profile name (default: the file name)")
    parser.add_argument("--start", type=float, default=0, help="start time in seconds")
    parser.add_argument("--seconds", type=float, default=60, help="how much to analyse (default: 60)")
    parser.add_argument("--music", choices=["auto", "yes", "no"], default="auto",
                        help="remove background music: auto detects it")
    parser.add_argument("--speaker", type=int, help="which speaker to profile, if there are several")
    parser.add_argument("--language", help="force a language code such as hi or en")
    parser.add_argument("--no-transcript", action="store_true", help="skip speech-to-text (faster)")
    parser.add_argument("--transcript-seconds", type=float, default=29, help="how much to transcribe (default: 29)")
    parser.add_argument("--whisper-model", default="small", help="tiny, base, small, medium or large-v3-turbo")
    parser.add_argument("--overwrite", action="store_true", help="replace earlier results in the folder")
    args = parser.parse_args()

    source = probe(args.input)
    folder = Path(args.out_dir)
    outputs = [new_file(folder / name, args.overwrite) for name in ("analysis.json", "voice-profile.json", "speech.wav")]
    analysis_path, profile_path, speech_path = outputs
    warnings = []

    stereo = load_audio(args.input, RATE, 2, args.start, args.seconds)
    mix = stereo.mean(axis=0)
    level = vf.frame_db(mix, RATE)
    spread = float(np.percentile(level, 95) - np.percentile(level, 5))
    # Clean speech drops far below its peaks between words. Music fills those gaps.
    remove_music = args.music == "yes" or (args.music == "auto" and spread < 28)
    voice, bed_gap = mix, None
    if remove_music:
        log("Background music or noise found. Isolating the voice...")
        voice, bed = vf.separate_vocals(stereo, RATE)
        bed_gap = float(20 * np.log10(np.sqrt((voice ** 2).mean()) / (np.sqrt((bed ** 2).mean()) + 1e-9)))
        warnings.append("Music was removed first. Pauses read shorter than they are, and texture figures are approximate.")

    save_wav(speech_path, voice, RATE)
    x16 = load_audio(speech_path, 16000)[0]
    log("Checking how many people speak...")
    windows, vectors = vf.voiceprints(x16)
    if not windows:
        raise VoiceError("No speech was found in this section.",
                         "Choose a section with talking, using --start and --seconds.", NO_AUDIO)
    who = vf.group_speakers(vectors)
    talk = [sum(e - s for (s, e), w in zip(windows, who) if w == k) for k in range(who.max() + 1)]
    # A single odd window (a laugh, a jingle) is not a second person.
    people = [k for k in range(len(talk)) if k == 0 or (talk[k] / sum(talk) >= 0.1 and (who == k).sum() >= 2)]
    chosen = args.speaker or 0
    if chosen not in people:
        raise VoiceError(f"There is no speaker {chosen}.", f"Speakers found: {people}.")
    speakers = [{"id": k, "seconds": round(talk[k], 1), "share_pct": round(100 * talk[k] / sum(talk)),
                 "first_heard_s": round(args.start + windows[int(np.argmax(who == k))][0], 1)} for k in people]
    if len(people) > 1:
        warnings.append(f"{len(people)} speakers found. Speaker {chosen} was profiled. Use --speaker to pick another.")
        keep = [window for window, w in zip(windows, who) if w == chosen]
        voice = np.concatenate([voice[int(s * RATE):int(e * RATE)] for s, e in keep])
        x16 = np.concatenate([x16[int(s * 16000):int(e * 16000)] for s, e in keep])
        save_wav(speech_path, voice, RATE)
    own = vectors[who == chosen]

    log("Measuring the voice...")
    features = vf.measure(voice, RATE)
    if not features:
        raise VoiceError("There is not enough clear speech to measure.",
                         "Supply at least 10 seconds of talking.", NO_AUDIO)
    if features["speech_s"] < 10:
        warnings.append("Under 10 seconds of speech. Treat every figure as rough.")
    half = len(own) // 2
    alike = float(vf.unit_mean(own[:half]) @ vf.unit_mean(own[half:])) if half else None

    speech = None
    if not args.no_transcript:
        log("Transcribing...")
        # Stop at the last window ending in time: a clip under 30 s needs one Whisper pass, not two.
        ends = [e for _, e in windows if e <= args.transcript_seconds] if len(people) == 1 else []
        clip = x16[:int((ends[-1] + 0.1 if ends else args.transcript_seconds) * 16000)]
        speech = transcribe(clip, args.whisper_model, args.language)
        if speech["word_confidence"] is not None and speech["word_confidence"] < 0.6:
            warnings.append("The transcript is low-confidence, so check the wording and the words per minute.")

    sound = vf.loudness(args.input, args.start, args.seconds)
    origin = provenance(args.input)
    bandwidth = features.pop("bandwidth_hz")
    analysis = {
        "source": source, "section_s": [args.start, round(args.start + len(mix) / RATE, 1)],
        "provenance": origin, "speakers": speakers, "profiled_speaker": chosen,
        "features": features, "transcript": speech,
        "audio_quality": {**sound, "background_music_or_noise": remove_music,
                          "voice_above_background_db": vf.r(bed_gap, 1), "bandwidth_hz": bandwidth,
                          "compression": pick(sound["loudness_range_lu"] or 0, (3, "heavy"), (7, "moderate"),
                                              last="light")},
        "labels": describe(features, speech and speech["words_per_minute"], remove_music),
        "self_similarity": vf.r(alike, 3), "warnings": warnings,
        "embedding": [round(float(v), 5) for v in vf.unit_mean(own)],
    }
    name = args.name or re.sub(r"\W+", "-", Path(args.input).stem).strip("-").lower()
    profile = build_profile(name, analysis)
    for path, data in ((analysis_path, analysis), (profile_path, profile)):
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps({k: v for k, v in analysis.items() if k != "embedding"}, indent=2, ensure_ascii=False))
    print(f"\nSaved: {', '.join(str(p) for p in outputs)}")


if __name__ == "__main__":
    run_cli(main)
