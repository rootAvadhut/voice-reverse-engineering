# Voice matching guide

How candidates are scored, how accurate that is, and what to do when nothing is close.

## The score

Each voice reads the same script. The recording is measured exactly like the reference, then compared.

| Part | Weight | Why |
|---|---|---|
| Timbre | 50% | The character of the voice. It is what people mean by "the same voice", and no setting can change it |
| Pitch | 25% | Very noticeable, and only partly adjustable |
| Expressiveness | 10% | How much the pitch moves |
| Brightness | 10% | Partly the microphone and mix, and fixable with EQ |
| Pace | 5% | Easy to correct afterwards |

| Verdict | Rule |
|---|---|
| very close | Timbre 0.75 or more, and score 75 or more |
| similar voice | Timbre 0.55 or more, and score 45 or more |
| similar style, different voice | Score 45 or more |
| no close match | Anything else |

## How accurate it is

The limits come from tests where the right answer was known. Speech from four different voices was buried under the
background music of a real reel and compressed to AAC. The matcher then had to find each voice again, using a different
script.

| Test | Result |
|---|---|
| Right voice ranked first | 4 of 4 |
| Timbre for the right voice | 0.78 to 0.92 |
| Timbre for unrelated voices | Up to 0.54 |
| Two voices from the same family | 0.78, so close relatives can be confused |

This is a small test on one kind of music. Treat a verdict as strong guidance and let a person make the final choice.

Two limits to remember:

- **Short clips score lower.** With a 5 second sample, the right voice had the best timbre but not the best total. Use
  10 seconds or more.
- **Speeding a voice up costs likeness.** Raising the tempo by 10 to 13% lowered timbre by 0.04 to 0.06. Prefer a voice
  that is naturally the right speed.

## Voices that skip words

A voice built for one language may silently leave out words in another script. One English voice read only the English
words of a Hinglish script. The matcher rejects any voice that appears to exceed 280 words per minute, because that
means words were skipped. Always play the first real voiceover in full.

## When nothing is close

Work down this list and stop when the person is happy with what they hear.

1. **Search wider.** Run again with another `--provider`, or raise `--max`. Results build up in the profile.
2. **Look elsewhere.** Try voices on a provider's website, download the samples, and score them with `--samples`.
3. **Design a voice.** Use `--design` with a description made from the profile. Change one trait at a time.
4. **Adjust the best one.** Edit `tempo` (0.85 to 1.2) and `max_pause_s` in the profile. Match the music and loudness of
   the reference, which often matters more to a viewer than timbre.
5. **Use the real speaker, with permission.** If they agree in writing, use the provider's own cloning process, which
   checks consent. Put the voice ID it gives you into the profile.

Do not lower the limits to get a better verdict. The person needs to know what they are getting.

## Differences to report

`difference` shows the candidate minus the reference:

| Field | Easy to notice above | Can it be fixed |
|---|---|---|
| `pitch_semitones` | 2 | Slightly, with provider settings. Large shifts sound artificial |
| `variation_semitones` | 1 | With a style instruction or a livelier script |
| `presence_db` | 3 | Yes, with EQ in the video editor |
| `pace_pct` | 10 | Yes, with `tempo` |
| `pause_share_pct` | 8 | Yes, with `max_pause_s`. It reads high when the reference has music |

`difference` describes the raw voice, before the profile's `tempo` and pause limit are applied. To measure the finished
result, score the generated file with `--samples`.
