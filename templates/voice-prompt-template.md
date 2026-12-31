# Voice prompt template

Three prompts, each for a different job. Fill in the brackets from `voice-profile.json`.

## 1. Voice description (creates a voice)

Use it with `match_voices.py --design`. Two or three sentences work best. Describe qualities, never a real person.

```
A [confident / warm / calm] [young / middle-aged] [nationality] [content creator / teacher / narrator] with a
[neutral North Indian] accent. [Punchy, animated and friendly] delivery, [lower / medium / higher] [male / female]
pitch, [clear articulation] and [firm downward / level / rising] phrase endings.
```

How the profile maps to the words:

| Profile field | Words to use |
|---|---|
| `pitch.label` | lower, medium or higher pitch |
| `pitch.variation_semitones` | flat: "even". Natural: "conversational". Lively: "animated, punchy" |
| `phrase_endings` | falling: "firm downward phrase endings". Rising: "inviting, upward phrase endings" |
| `pace.label` | slow: "unhurried". Fast: "quick, energetic" |
| `texture` | smooth, natural, or "slightly husky" |

**Example, made for a Hinglish tutorial reel:**

```
A confident young Indian content creator in his late 20s with a neutral North Indian accent. Punchy, animated and
friendly delivery, higher male pitch, clear articulation and firm downward phrase endings.
```

## 2. Style direction (guides an existing voice)

Put it in the profile under `tts.settings.style`. Gemini only. Keep it under 15 words, and leave out accent, age and
gender, which belong to the voice itself.

```
[upbeat] [tutorial], [quick pace], [short pauses], [smiling]
```

## 3. Script brief (writes text that suits the voice)

Give this to Claude or a writer, together with the topic.

```
Write a [40] second voiceover script about [topic] for [audience].

Length: about [words per minute x seconds / 60] words.
Language: [Hinglish. Hindi words in Devanagari, English and tech words in Latin script].
Sentences: short, about [mean phrase seconds x words per minute / 60] words each, one idea per sentence.
Structure: a hook in the first line, numbered steps, then one call to action.
Punctuation: commas for quick breaths and full stops for firm endings. No brackets, emojis or bullet points.
Numbers and symbols: write them as they should be spoken.
Do not mention or imitate a real person.
```

**Example output:**

```
दोस्तों, अगर आपका काम रोज़ late होता है, तो ये video आपके लिए है। Step one, अपने phone में calendar app open करो।
Step two, हर task के लिए एक reminder set करो। और step three, सुबह सिर्फ पाँच minute में पूरा दिन plan कर लो।
Try करके comment में बताना, कैसा लगा!
```
