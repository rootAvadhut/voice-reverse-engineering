# Validation run

Date: 2026-12-31. Python 3.14.6 on win32.

| Scenario | Result | What happened | Time |
|---|---|---|---|
| 1. Valid MP4 video | PASS | Profile written: 152.7 Hz, 199 words/min, 1 speaker | 132 s |
| 2. Video with no audio | PASS | Exit 3 for a missing track and for a silent track | 8 s |
| 3. Audio file supplied directly | PASS | MP3 accepted: feminine, 275.2 Hz | 27 s |
| 4. Video with several speakers | PASS | 2 speakers found and profiled separately: 113.5 Hz and 275.1 Hz | 42 s |
| 5. Unsupported format | PASS | Exit 2 with a fix for a fake MP3, an empty file, a MIDI file and a missing file | 18 s |
| 6. Missing API keys | PASS | Exit 4 naming the missing variable, for all 4 paid providers | 16 s |
| 7. No close TTS match | PASS | Exit 5 with 'no close match' for a woman's voice against a man's | 35 s |
| 8. Known voice found, saved and reused | PASS | Right voice ranked first (94.4/100); profile reused; no overwrite | 42 s |

These scenarios use the free Edge voices. They do not generate audio with a paid provider.

## Checked by hand on 31 December 2026

These checks came before the final code tidy-up, which the table above covers. Of the Gemini checks, only the voice list was repeated after it.

| Check | Result |
|---|---|
| Install from nothing on Python 3.11, with an empty cache | Pass, in 20 minutes on a busy computer |
| Same clip analysed twice, on Python 3.11 and 3.14 | Pass, with identical pitch and pace |
| Four known voices hidden under real reel music, reading new words | Pass, each ranked first |
| Gemini voice list, voice design and speech, with a real key | Pass |
| Generated Hinglish sample transcribed back to text | Pass, no words skipped |
| Voice that skips Hindi words | Pass, rejected with exit code 5 |
| Voiceover added to a video with the bundled FFmpeg | Pass |
| Maker named from the Content Credentials in a Google speech file | Pass |
| A fresh Claude session followed `SKILL.md` on a new clip | Pass. No command needed changing. The unclear lines and defects it found were then fixed |

## Not tested

- Speech from ElevenLabs, Azure and Sarvam, because no key was available. Only the missing-key message was checked.
- Gemini's `settings.style` option.
- Mac, Linux and the claude.ai website.
- How the results sound to a person.
