# Voice analysis guide

What each number means, how the labels are chosen, and how far to trust them.

## How the analysis works

1. FFmpeg decodes the first audio track.
2. The gap between loud and quiet moments is measured. Clean speech drops at least 28 dB between words. If it does not,
   music or noise is filling the gaps, and Spleeter isolates the voice.
3. Speech is cut into windows of up to 3 seconds. CAM++ turns each into a timbre vector, and similar windows are grouped
   into speakers.
4. Praat measures pitch, texture and resonance. Whisper transcribes up to 29 seconds.
5. Loudness is measured on the original file, in stereo if it is stereo, to the EBU R128 standard.

Everything runs on the local computer. Nothing is uploaded.

## Measurements and labels

| Field | Meaning | Label cut-offs |
|---|---|---|
| `pitch.median_hz` | Typical pitch | Masculine: under 105 low, 105 to 140 medium, above high. Feminine: under 180 low, 180 to 220 medium, above high |
| `pitch.variation_semitones` | How much the pitch moves | Under 2.5 flat, 2.5 to 4 natural, above lively |
| `pitch.phrase_ending_semitones` | Pitch at phrase ends against the phrase | Below -1.5 falling and confident, -1.5 to 1 level, above rising |
| `pace.words_per_minute` | Speed, from the transcript | Under 130 slow, 130 to 165 medium, above fast |
| `pace.syllables_per_s` | Speed with no transcript. Works in any language | Under 3.3 slow, 3.3 to 4.5 medium, above fast |
| `pauses.share_of_time_pct` | Silence as a share of the time | Under 8 few, 8 to 18 natural, above frequent |
| `texture.harmonics_to_noise_db` | Clear tone against breath or roughness | Under 8 rough or breathy, 8 to 13 natural, above smooth |
| `texture.presence_db` | Brightness: 1 to 5 kHz against below 1 kHz | Below -13 dark, -13 to -9 balanced, above bright |
| `texture.formant_spacing_hz` | Size of the vocal tract. Wider spacing means a smaller one | Helps decide gender presentation when pitch is between 145 and 185 Hz |
| `audio_quality.loudness_range_lu` | Dynamics | Under 3 heavy compression, 3 to 7 moderate, above light |
| `audio_quality.bandwidth_hz` | Highest frequency with real content | Under about 8,000 suggests a phone or a heavily compressed file |

The cut-offs are working rules for short-form narration. They are not clinical thresholds.

## What to trust

| Reading | Trust | Why |
|---|---|---|
| Pitch, pitch variation | High | Within about 7% and 0.5 semitones after music removal, in tests on known voices |
| Loudness, compression, bandwidth | High | Measured directly on the original file |
| Number of speakers | Good | Very similar voices can merge. A person who changes voice can split in two |
| Words per minute | Good | Depends on the transcript. Different sections of one clip can differ by 10% or more |
| Pauses, with music | Low | Leftover music hides them, so pauses read much shorter than they are |
| Texture, with music | Low | Music removal lowers harmonics-to-noise by 1 to 2 dB, which can look like breathiness |
| Gender presentation | Good | Describes how the voice sounds, not who the person is |
| Perceived age, accent, tone | Not measured | A person must listen. Record an estimate as an estimate |

## Better input gives better results

- Use the original export, not a screen recording or a re-upload.
- Give at least 10 seconds of talking. 30 seconds or more is better.
- Skip intros and song sections with `--start`.
- If music removal sounds poor in `speech.wav`, find a quieter section.

## Finding the original provider

The analysis reads file tags, markers left by AI tools, and Content Credentials (C2PA). Credentials can name the maker.
Google's speech files, for example, say "Created by Google Generative AI". They name a company, never a voice.

The script does not check the signature. A website such as https://contentcredentials.org/verify can, but that means
opening the clip on another service, so ask the person first.

No marker proves nothing, because Instagram, WhatsApp, YouTube and most editors remove them. Sound alone cannot prove
which provider made a voice, so report "not identifiable" when there is no marker.
