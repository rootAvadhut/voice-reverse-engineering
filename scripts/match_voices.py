"""Audition text-to-speech voices and rank them against a reference voice.

Examples:
  python match_voices.py --reference my-voice --provider gemini
  python match_voices.py --reference my-voice --provider edge --voices hi-IN-MadhurNeural,en-IN-PrabhatNeural
  python match_voices.py --reference my-voice --design "An energetic Indian man in his late 20s, bright and crisp"
  python match_voices.py --reference my-voice --samples sample1.wav sample2.mp3

--reference is the folder made by analyse_audio.py. Add --save to write the winner into its voice-profile.json.
Auditions are cached, so repeating one costs nothing.
"""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

import tts_providers
import voice_features as vf
from common import CACHE, NO_AUDIO, NO_MATCH, VoiceError, load_audio, log, run_cli

SCRIPTS = {
    "hi": "नमस्ते दोस्तों! आज मैं आपको एक simple trick दिखाऊँगा। सबसे पहले अपना laptop open करो, फिर एक नया folder बनाओ। "
          "अब उसमें अपनी photos और videos save कर लो। बस, हो गया! अगर ये tip पसंद आई, तो follow ज़रूर करना।",
    "en": "Hi everyone! Today I'm going to show you one simple trick. First, open your laptop and make a new folder. "
          "Now save all your photos and videos in it. That's it, you're done! If this tip helped, remember to follow.",
}
GENDERS = {"masculine": "male", "feminine": "female"}
MATCH_FIELDS = ("score", "verdict", "timbre_similarity", "difference")
LOCALES = {"hi": "en-IN,hi-IN", "en": "en-US,en-GB,en-IN"}
STYLE_WORDS = {
    "lively": "energetic enthusiastic fun fast hyped lively upbeat excitable bright eager confident influencer",
    "natural": "natural conversational friendly casual approachable engaging clear warm",
    "flat": "calm relaxed steady measured soothing even reflective unhurried",
}
# Nobody reads this fast. A voice that seems to has skipped the words it cannot pronounce.
SKIPPED_WORDS_WPM = 280


def features_of(path, text=None):
    """Measure one candidate recording. Give the script to get an exact words-per-minute figure."""
    x = load_audio(path, 44100)[0]
    features = vf.measure(x, 44100)
    windows, vectors = vf.voiceprints(load_audio(path, 16000)[0])
    if not features or not windows:
        raise VoiceError(f"{Path(path).name} has too little speech to compare.", "Use at least 5 seconds.", NO_AUDIO)
    if text:
        spoken = features["speech_s"] / (1 - features["pauses"]["share_of_time_pct"] / 100)
        features["pace"]["words_per_minute"] = round(60 * len(text.split()) / spoken)
    return {"features": features, "embedding": vf.unit_mean(vectors)}


def load_reference(path):
    path = Path(path)
    path = path / "analysis.json" if path.is_dir() else path
    if not path.is_file():
        raise VoiceError(f"No analysis found at {path}.", "Run analyse_audio.py on the reference first.")
    analysis = json.loads(path.read_text(encoding="utf-8"))
    if "embedding" not in analysis:
        raise VoiceError(f"{path.name} is not an analysis file.",
                         "Pass the folder made by analyse_audio.py, not voice-profile.json.")
    analysis["features"]["pace"]["words_per_minute"] = (analysis.get("transcript") or {}).get("words_per_minute")
    return analysis


def shortlist(provider, languages, reference, limit):
    """Pick the catalogue voices whose descriptions best suit the reference."""
    gender = GENDERS.get(reference["labels"]["presentation"])
    wanted = set(STYLE_WORDS[reference["labels"]["expressiveness"]].split())
    order = [code.lower() for code in languages.split(",")]

    def rank(voice):
        words = set(re.findall(r"[a-z]+", (voice["description"] or "").lower()))
        locale = (voice["language"] or "").lower()
        return -len(wanted & words), order.index(locale) if locale in order else len(order)
    voices = sorted(provider.voices(languages, gender), key=rank)
    if not voices:
        raise VoiceError("This provider has no voices for that language and gender.",
                         "Try another --provider, or set --language.", NO_MATCH)
    log(f"{len(voices)} voices fit the language and gender. Auditioning {min(limit, len(voices))}.")
    return voices[:limit]


def audition(name, provider, voice, model, text):
    """Return a cached recording of one voice: its public preview, or the audition script."""
    preview = voice.get("preview_url")
    key = hashlib.sha256(json.dumps([name, model, voice["id"], preview or text]).encode()).hexdigest()[:20]
    path = CACHE / "auditions" / f"{name}-{key}.audio"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        if preview:
            audio = tts_providers.http(preview, {}, None, name)
        else:
            audio = provider.speak(text, voice["id"], model, {})
        path.write_bytes(audio)
    return path, None if preview else text


def keep_for_listening(folder, jobs):
    """Copy the auditions beside the profile, under names a person can open and compare."""
    folder.mkdir(exist_ok=True)
    for voice, path, _ in jobs:
        kind = "wav" if path.read_bytes()[:4] == b"RIFF" else "mp3"
        target = folder / f"{re.sub(r'[^A-Za-z0-9_-]', '_', voice['id'])}-{path.stem[-6:]}.{kind}"
        if not target.exists():
            shutil.copyfile(path, target)
    print(f"\nListen to the auditions in {folder}")


def tempo_for(reference, voice_id, jobs, tts):
    """Work out the speed change that brings the winner to the reference's words per minute."""
    from generate_voice import RATE, shorten_pauses
    target = reference["features"]["pace"]["words_per_minute"]
    recording = next(((path, script) for voice, path, script in jobs if voice["id"] == voice_id and script), None)
    if not target or not recording:
        return tts.get("tempo") or 1.0
    trimmed = shorten_pauses(load_audio(recording[0], RATE)[0], tts["max_pause_s"])
    natural = 60 * len(recording[1].split()) / (len(trimmed) / RATE)
    # Beyond this range the stretching becomes audible.
    return round(min(1.2, max(0.85, target / natural)), 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reference", required=True, help="folder made by analyse_audio.py")
    parser.add_argument("--provider", default="gemini", choices=list(tts_providers.PROVIDERS))
    parser.add_argument("--voices", help="voice IDs to audition, separated by commas (default: a shortlist)")
    parser.add_argument("--design", help="describe a new voice to create, if the provider can (gemini)")
    parser.add_argument("--samples", nargs="+", help="score these recordings instead of auditioning voices")
    parser.add_argument("--language", help="locales to search, such as en-IN,hi-IN")
    parser.add_argument("--model", help="provider model (default: the adapter's own)")
    parser.add_argument("--max", type=int, default=5, help="how many shortlisted voices to audition (default: 5)")
    parser.add_argument("--text", help="audition script (default: built-in Hinglish or English). With --samples, the words "
                                       "they say, which gives a fairer pace score")
    parser.add_argument("--save", action="store_true", help="write the best voice into voice-profile.json")
    args = parser.parse_args()

    reference = load_reference(args.reference)
    provider, results, failures = tts_providers.get(args.provider), [], []
    model = args.model or provider.model
    # Audition in the language the reference speaks, even when --language searches other locales.
    spoken = (reference.get("transcript") or {}).get("language")
    base = spoken or (args.language or "en").split(",")[0].split("-")[0]
    text = args.text or SCRIPTS.get(base)

    if args.samples:
        jobs = [({"id": path, "name": Path(path).name}, path, args.text) for path in args.samples]
    else:
        if not text:
            raise VoiceError(f"There is no built-in audition script for '{base}'.",
                             "Add --text with two or three sentences in that language.")
        locales = args.language or LOCALES.get(base, f"{base}-{base.upper()}")
        if args.design:
            if not hasattr(provider, "design"):
                able = [name for name, adapter in tts_providers.PROVIDERS.items() if hasattr(adapter, "design")]
                raise VoiceError(f"{args.provider} cannot design voices here.", f"Use --provider {' or '.join(able)}.")
            gender = GENDERS.get(reference["labels"]["presentation"], "neutral")
            voices = [provider.design(args.design, gender, locales.split(",")[-1])]
        elif args.voices:
            voices = [{"id": v.strip(), "name": v.strip()} for v in args.voices.split(",") if v.strip()]
        else:
            voices = shortlist(provider, locales, reference, args.max)
        jobs = []
        for voice in voices:
            try:
                jobs.append((voice, *audition(args.provider, provider, voice, model, text)))
            except VoiceError as err:
                failures.append(err)
                log(f"Skipped {voice['id']}: {err}")
                if err.out_of_quota or err.code != tts_providers.PROVIDER_ERROR:
                    break  # Every other voice would fail the same way.
        if not jobs:
            raise failures[0]

    for voice, path, script in jobs:
        candidate = features_of(path, script)
        speed = candidate["features"]["pace"].get("words_per_minute") or 0
        if speed > SKIPPED_WORDS_WPM:
            failures.append(VoiceError(f"{voice['id']} skipped part of the script ({speed} words per minute).",
                                       "Use a voice made for this language.", NO_MATCH))
            log(f"Rejected: {failures[-1]}")
            continue
        results.append({"voice_id": voice["id"], "voice_name": voice.get("name"),
                        **vf.compare(reference, candidate), "median_hz": candidate["features"]["pitch"]["median_hz"],
                        "words_per_minute": candidate["features"]["pace"].get("words_per_minute"),
                        "recording": str(path)})
    if not results:
        raise failures[-1]
    results.sort(key=lambda item: item["score"], reverse=True)
    best = results[0]
    print(json.dumps(results, indent=2, ensure_ascii=False))

    if args.save and not args.samples:
        path = Path(args.reference)
        path = (path if path.is_dir() else path.parent) / "voice-profile.json"
        profile = json.loads(path.read_text(encoding="utf-8"))
        found = [{"provider": args.provider, "model": model,
                  **{k: item[k] for k in ("voice_id", "voice_name", *MATCH_FIELDS)},
                  # Lets a teammate design a similar voice in their own Google project.
                  **({"design_prompt": args.design} if args.design else {})} for item in results]
        # Keep earlier auditions, so results from several providers build up into one ranking.
        seen = {(v["provider"], v["voice_id"]) for v in found}
        found += [v for v in profile["alternatives"] if (v["provider"], v["voice_id"]) not in seen]
        found.sort(key=lambda item: item["score"], reverse=True)
        profile["alternatives"] = found[:8]
        top = found[0]
        if (profile["tts"]["provider"], profile["tts"]["voice_id"]) != (top["provider"], top["voice_id"]):
            profile["tts"] |= {"provider": top["provider"], "voice_id": top["voice_id"],
                               "voice_name": top["voice_name"], "model": top["model"], "settings": {}}
        # Allow no pause longer than the reference's longest: stock voices usually pause far more.
        profile["tts"]["max_pause_s"] = min(0.8, max(0.25, reference["features"]["pauses"]["longest_s"] or 0.5))
        profile["tts"]["tempo"] = tempo_for(reference, top["voice_id"], jobs, profile["tts"])
        profile["match"] = {k: top[k] for k in MATCH_FIELDS}
        path.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")
        keep_for_listening(path.parent / "auditions", jobs)
        print(f"\nSaved the best voice so far, {top['voice_id']}, to {path}")

    print(f"\nBest here: {best['voice_name'] or best['voice_id']}: {best['score']}/100, {best['verdict']}.")
    if best["verdict"] == "no close match":
        raise VoiceError("None of these voices is a close match.",
                         "Try another --provider, more voices with --max, or --design with a description.", NO_MATCH)


if __name__ == "__main__":
    run_cli(main)
