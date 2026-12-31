# Voice reverse engineering

Give Claude a video with a voice you like. It measures the voice, finds the closest text-to-speech voice, and saves a
profile your whole team can use to make new voiceovers.

It finds **similar** voices. It does not clone people, and it will tell you when nothing is close.

## Team guide: the short version

Once installed, just talk to Claude in the Code tab.

| You want to | Say this |
|---|---|
| Copy a style | "Analyse the voice in `C:\Videos\reel.mp4` and find me a similar AI voice" |
| Make a voiceover | "Use `hinglish-tutor\voice-profile.json` to voice this script: ..." |
| Try more voices | "Those are not close enough. Try ElevenLabs too" |
| Choose a speaker | "Use the second person in that video" |
| Put it on a video | "Add `voiceover.wav` to `new-video.mp4`" |

Three habits that help:

1. **Listen before you publish.** The scores are a guide, and Claude cannot hear.
2. **Share the profile, not the clip.** `voice-profile.json` is all a teammate needs.
3. **Keep one profile per voice**, in a shared folder with a clear name.

## Install

### 1. Install Python

Get Python 3.12 or newer from https://www.python.org/downloads/. On Windows, tick **Add python.exe to PATH**.

### 2. Add the skill

Put the `voice-reverse-engineering` folder in one of these places:

| Who can use it | Folder |
|---|---|
| You, in every project | `%USERPROFILE%\.claude\skills\` on Windows, `~/.claude/skills/` on Mac or Linux |
| Everyone on a project | `.claude\skills\` inside the project folder, shared through Git |

From the `.skill` file on Windows, open PowerShell in the folder that holds it and run:

```powershell
Copy-Item voice-reverse-engineering.skill voice-reverse-engineering.zip; Expand-Archive voice-reverse-engineering.zip "$env:USERPROFILE\.claude\skills"
```

Then start a new Claude session. If your organisation allows it, you can also upload the `.skill` file where you manage
skills in Claude. This skill is built for Claude Code and the desktop Code tab. The claude.ai website was not tested, and
it may block the model downloads.

### 3. Set it up once

Claude does this for you the first time. To do it yourself:

```powershell
python "$env:USERPROFILE\.claude\skills\voice-reverse-engineering\scripts\setup_env.py"
```

It downloads Python packages, including a private copy of FFmpeg. Allow 5 minutes, or up to 20 on a slow or busy
computer. The first analysis downloads about 500 MB of speech
models. Everything goes into `.cache\voice-reverse-engineering` in your user folder. To use another drive, set
`VOICE_RE_CACHE` to a folder. To uninstall, delete the skill folder and that cache folder.

## API keys

Keys are optional. Without one you can still analyse voices and test with the free Edge voices.

| Provider | Variable | Where to get a key |
|---|---|---|
| Gemini | `GEMINI_API_KEY` | https://aistudio.google.com/apikey |
| ElevenLabs | `ELEVENLABS_API_KEY` | https://elevenlabs.io/app/settings/api-keys |
| Azure Speech | `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION` | https://portal.azure.com, under your Speech resource |
| Sarvam | `SARVAM_API_KEY` | https://dashboard.sarvam.ai |

**On Windows:** open Start, type "environment variables", choose **Edit environment variables for your account**, then
**New**. Enter the variable name and the key, press OK, and restart Claude.

**On Mac or Linux:** add `export GEMINI_API_KEY="your-key"` to `~/.zshrc` or `~/.bashrc`, and restart Claude.

Never paste a key into a chat, a profile or a script. The skill reads keys only from these variables, and never prints
or saves them. Give each person their own key where you can.

## Commands

Replace `PY` with the path that `setup_env.py` prints. Run these in the skill's `scripts` folder.

```powershell
# See which providers are ready
& PY generate_voice.py --check

# Analyse a video or audio file
& PY analyse_audio.py "C:\Videos\my reel.mp4" --out-dir "C:\Voices\hinglish-tutor" --name hinglish-tutor

# Audition voices and save the best
& PY match_voices.py --reference "C:\Voices\hinglish-tutor" --provider gemini --max 5 --save

# Make a voiceover from a saved profile
& PY generate_voice.py --profile "C:\Voices\hinglish-tutor\voice-profile.json" --text-file script.txt --out voiceover.wav

# Only extract the voice, without music
& PY extract_audio.py "C:\Videos\my reel.mp4" --out voice.wav --vocals-only

# List a provider's voices
& PY generate_voice.py --provider edge --list-voices --language hi-IN
```

Add `--help` to any script to see every option.

## What you get

| File | What it is | Share it |
|---|---|---|
| `voice-profile.json` | The reusable profile: description, measurements, voice ID, model and settings | Yes |
| `analysis.json` | All measurements, plus a voice fingerprint used for matching | No. Keep it with the clip |
| `speech.wav` | The voice with music removed | No |
| `auditions` | Recordings of the voices that were tried, so you can compare them by ear | Yes |
| `voiceover.wav` | Audio you generate | Yes |

The parts of `voice-profile.json` you may want to edit:

| Field | What it does |
|---|---|
| `tts.provider`, `tts.voice_id`, `tts.model` | Which voice speaks |
| `tts.tempo` | Speed. 1.0 is the voice's own speed. Stay between 0.85 and 1.2 |
| `tts.max_pause_s` | Longest silence allowed. Lower feels tighter |
| `tts.loudness_lufs` | Loudness. -16 suits most social video |
| `tts.settings` | Extra settings for that provider. See `references/tts-provider-comparison.md` |
| `delivery.pronunciation` | Rules for whoever writes the script |
| `alternatives` | Other voices that were tried, best first |

**Designed voices belong to one Google project.** A voice ID starting with `voice_` works only with a key from the
project that made it. If a teammate gets an error with one, use a voice from `alternatives`, or share the project.

## Troubleshooting

| Message or problem | Fix |
|---|---|
| `python` is not recognised | Install Python and tick "Add to PATH", or type `py` instead |
| A required Python package is missing | Run `setup_env.py`, then use the Python path it prints |
| The packages did not install | Check your connection or company proxy. Python 3.12 has the widest support |
| The file has no audio track | Ask for the original export. Some screen recordings have no sound |
| It is not a media file FFmpeg can read | Convert it to MP4, WAV, MP3 or M4A |
| `GEMINI_API_KEY` is not set | Follow "API keys", then restart Claude so it sees the new variable |
| Quota reached | Free Gemini keys have a small daily limit per model. Wait a day, add `--model gemini-3.8-flash-lite-tts`, or turn on billing |
| A voice skipped part of the script | It cannot read that language. Pick a voice made for it |
| No close match | Try another provider, or design a voice. See `references/voice-matching-guide.md` |
| The output already exists | Choose a new name, or add `--overwrite` |
| Hindi shows as `????` in the window | Only the display is affected. The saved files are correct |
| The first run is slow | It is downloading models. Later runs take 1 to 7 minutes, depending on how busy the computer is |

## Rules for using voices

- Do not clone or imitate a real person without their written consent.
- Do not say you found "the exact voice". The skill reports how similar a voice is, and nothing more.
- Check that your provider plan allows commercial use, and label AI audio where the platform requires it.
- The reference clip stays on your computer. Only your script text is sent to the voice provider.

## Check that it works

This runs every scenario with live, free voices and needs no key. It takes 5 to 15 minutes.

```powershell
& PY ..\tests\run_validation.py --report results.md
```

The latest results are in `tests/TEST-RESULTS.md`.
