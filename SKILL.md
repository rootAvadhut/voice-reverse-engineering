---
name: voice-reverse-engineering
description: >-
  Analyse the voice in any video or audio file and recreate a similar one with text-to-speech. Measures pitch, pace,
  pauses, tone, texture and audio quality, transcribes the speech, auditions real TTS voices (Gemini, ElevenLabs,
  Azure, Sarvam, Edge), ranks them against the reference, and saves a reusable JSON voice profile that generates new
  voiceovers. Use this skill whenever someone shares a reel, ad, video or clip and asks "what voice is this", "which AI
  voice did they use", "find me a voice like this", "make my voiceover sound like this", "copy this narration style",
  or wants a consistent brand voice across videos. Also use it when someone supplies an existing voice-profile.json and
  a script and wants audio, even if they never say "text-to-speech" or "voice profile".
license: MIT
compatibility: >-
  Built for Claude Code and the Claude desktop Code tab, on Windows. Needs Python 3.10.12, 3.11.4 or any 3.12+, internet
  access, and about 1 GB of disk. FFmpeg is installed automatically. API keys are optional.
---

# Voice reverse engineering

Turn a reference clip into a measured voice profile, find the closest text-to-speech voice, and generate new audio in it.

In the commands below, `SKILL` is the folder holding this file and `PY` is the Python path printed by step 0.
Quote every path, because video names often contain spaces.

## Which steps to run

| The person has | Do this |
|---|---|
| A video or audio file | Steps 0 to 6 |
| An existing `voice-profile.json` and a script | Step 0, then step 5 only. Never repeat the analysis |
| An `analysis.json` folder, and wants a better voice | Step 0, then steps 3 to 6 |
| Nothing yet | Ask for the file, or for the path to it |

## Ground rules

These protect the team, so keep to them even when asked to hurry.

- **Never claim to have found the exact voice.** Report the verdict the matcher prints. Look for the original
  provider in `provenance` in the analysis. If `credentials` or `provider_markers` names one, say "the file's credentials
  name Google", because the signature is not checked. They name a company, never a voice. Social apps strip them, so an
  empty list means "unknown", not "human" or "not AI".
- **Never clone a real person.** This skill matches stock voices and designs new ones from a written description. If
  someone asks for a clone of an identifiable person, ask for that person's written consent first and point them to the
  provider's own consent process. This skill has no cloning step.
- **Keep the reference audio on this computer.** Every measurement runs locally. Only the script text is sent to a TTS
  provider. Do not upload the clip to another service unless the person agrees.
- **You cannot hear.** Perceived age, accent and tone are for a person to judge. Label yours as estimates.
- **Never print, save or ask for an API key in chat.** Keys live in environment variables. See `README.md`.

## Step 0: Prepare (once per computer)

```
python "SKILL/scripts/setup_env.py"
```

It creates a private environment and prints the Python path to use as `PY`. The first run can take 5 to 20 minutes, so
run it in the background and tell the person. A repeat run takes a few seconds, so run it whenever `PY` is unknown. If `python` is missing on Windows, try `py`.

Then see which providers are ready:

```
"PY" "SKILL/scripts/generate_voice.py" --check
```

## Step 1: Analyse the reference

Create one folder per voice. Use a short name such as `hinglish-tutor`.

```
"PY" "SKILL/scripts/analyse_audio.py" "VIDEO" --out-dir "hinglish-tutor" --name hinglish-tutor
```

It takes 1 to 7 minutes, depending on how busy the computer is, plus a download of about 500 MB on the first run. Run it
in the background, and do not run two analyses at once. It accepts video or audio files, removes
background music when it finds any, separates speakers, transcribes, and writes three files:

- `voice-profile.json`: the reusable profile.
- `analysis.json`: every measurement, plus the timbre vector the matcher needs. Keep it private with the clip.
- `speech.wav`: the voice alone.

Useful options: `--start 30` skips an intro, `--speaker 1` profiles the second person, `--no-transcript` is faster, and
`--music yes` forces music removal.

Read the `warnings` in the output and pass them on. If several speakers are found, tell the person how long each one
speaks and ask which voice they want, unless one clearly dominates.

To extract audio without analysing it, use `extract_audio.py "VIDEO" --out voice.wav --vocals-only`.

## Step 2: Complete the profile

The script leaves four fields for judgement, listed in `needs_listening_check`. Edit `voice-profile.json` directly, using
the transcript and what the person tells you:

- `voice.accent`: what the transcript supports, such as "Indian, mixing Hindi and English".
- `voice.perceived_age`: write "Adult, not measured" unless a person tells you more. Pitch does not show age.
- `voice.tone`: check the measured labels against the content.
- `delivery.pronunciation`: rules a script writer can follow, such as "Hindi words in Devanagari, tech words in English".

Ask the person to play the clip and confirm these. Remove a field from `needs_listening_check` only after they do.

Read `references/voice-analysis-guide.md` when you need to explain a number or judge how far to trust it.

## Step 3: Audition voices

```
"PY" "SKILL/scripts/match_voices.py" --reference "hinglish-tutor" --provider gemini --save
```

It shortlists catalogue voices by language, gender and style, records each one reading the same script, and scores them
from 0 to 100. `--save` writes the winner into the profile and keeps earlier results, so run it again with another
provider to widen the search. It also copies the recordings into an `auditions` folder. Ask the person to play them,
because their ear decides.

- **Choose providers** with `references/tts-provider-comparison.md`. Prices and models change, so check the linked pages
  before quoting a price.
- **Mind the quota.** Each audition is one request. Gemini's free tier allowed only 10 a day per model when tested. Keep
  `--max` at 5 or below on a free key. Repeats are cached and cost nothing.
- **No key?** `--provider edge` is free for tests. It is an unofficial service, so do not use it for published work. It
  has only one or two voices for many languages, so a poor result there means "get a key", not "no voice exists".
- **A provider without an adapter?** Score any recording with `--samples sample1.mp3 sample2.wav`.

## Step 4: Judge the result

| Verdict | What to tell the person |
|---|---|
| very close | Most listeners would accept it as the same voice. Still ask them to listen |
| similar voice | Clearly related, but not the same |
| similar style, different voice | The energy and pitch fit. The voice itself is different |
| no close match (exit code 5) | Say so plainly. Do not present the top score as a match |

`--save` stores the top voice even when nothing is close, so that work can continue. If the person asked for a voiceover
as well, still make it, name the file `TEST`, and say it is not a match.

If nothing is close, design a new voice from a description. This needs a Gemini key:

```
"PY" "SKILL/scripts/match_voices.py" --reference "hinglish-tutor" --provider gemini --save --design "A confident young Indian creator with a neutral North Indian accent. Punchy, friendly delivery, higher male pitch, clear articulation."
```

Tell the person first that this stores a voice in the Google project that owns the key. Teammates using another
project's key cannot use it, so keep the best stock voice in `alternatives` as a fallback. Write the description with
`templates/voice-prompt-template.md`. Describe qualities, never a named person.

Read `references/voice-matching-guide.md` for how scoring works and what to try next.

## Step 5: Generate audio

Write the script to a UTF-8 text file, then:

```
"PY" "SKILL/scripts/generate_voice.py" --profile "hinglish-tutor/voice-profile.json" --text-file "script.txt" --out "voiceover.wav"
```

Play it in full once, or transcribe it, to be sure no words were skipped. Output can be `.wav`, `.mp3` or `.m4a`. The profile's `tempo`, `max_pause_s` and `loudness_lufs` are applied for you. To
try another voice once, add `--provider` and `--voice`. Existing files are never replaced unless you add `--overwrite`.

Write scripts the way the profile says. In Hinglish, Hindi words in Devanagari and English words in Latin script give the
most reliable pronunciation. A voice built only for English can silently skip Devanagari words.

To compare the result with the reference:

```
"PY" "SKILL/scripts/match_voices.py" --reference "hinglish-tutor" --samples "voiceover.wav" --text "the script it reads"
```

To put it on a new video, use the person's editor, or FFmpeg. Get its path with
`"PY" -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"`:

```
"FFMPEG" -n -i "new-video.mp4" -i "voiceover.wav" -map 0:v -map 1:a -c:v copy -c:a aac "final.mp4"
```

## Step 6: Report

Keep it short, and in this order:

1. The recommended voice, its verdict and score, and what still differs from the reference.
2. A voice summary: gender presentation, pitch, pace, delivery, language, audio quality.
3. The files created, and the one command that makes the next voiceover.
4. What needs a human ear, what it costs per voiceover, and anything that failed.

## When something fails

Scripts print `ERROR:` and `FIX:` lines, and use these exit codes:

| Code | Meaning | What to do |
|---|---|---|
| 2 | Bad input, or the output file already exists | Follow the `FIX:` line |
| 3 | No audio track, silence, or no speech | Ask for the original export, or pick another section with `--start` |
| 4 | API key missing or rejected | Point to "API keys" in `README.md`, or use `--provider edge` for a test |
| 5 | No close match | Go to step 4. This is a finding, not a crash |
| 6 | Provider error or quota reached | Wait for the reset, or choose another provider or `--model` |
| 7 | Missing package or failed download | Run step 0 again |

To add a provider, add one class to `scripts/tts_providers.py` and list it in `PROVIDERS`. No other file needs to change.
