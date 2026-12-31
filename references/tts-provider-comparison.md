# TTS provider comparison

Checked on 31 December 2026 against each provider's own pages, unless a line says otherwise. Prices, models and voices
change often, so open the link before quoting a price or choosing a model.

## Which one to use

| Need | Use | Why |
|---|---|---|
| Hinglish or Indian English reels | Gemini | Many Indian voices, described as speaking Hinglish. Can design a voice from a description |
| Hindi with documented commercial terms | Azure | Named `hi-IN` and `en-IN` voices, and a monthly free allowance |
| Hinglish, second opinion | Sarvam | Built for Indian languages, with ad and Hinglish personas |
| Largest library, or an authorised clone | ElevenLabs | Very large shared library, with previews that cost nothing to audition |
| Free test with no key | Edge | Works at once. Unofficial, so not for published work |

## Comparison

| Provider | Default model here | Indian male voices | Cost | Free allowance | Key variables | Tested live |
|---|---|---|---|---|---|---|
| Gemini | `gemini-3.8-flash-tts` | 53 Indian English male voices that speak Hinglish, plus 30 studio voices | About $0.00225 per 10 s of audio, **doubling on 1 January 2027** | Yes. The test key allowed 3 requests a minute and 10 a day per model | `GEMINI_API_KEY` | Yes |
| Gemini Lite | `gemini-3.8-flash-lite-tts` | Same | About $0.0015 per 10 s, doubling on the same date | Yes, counted separately | `GEMINI_API_KEY` | Yes |
| Edge | none | `hi-IN-MadhurNeural`, `en-IN-PrabhatNeural` | Free | No published limit | none | Yes |
| Azure | set by the voice ID | `hi-IN`: Aarav, Arjun, Kunal, Madhur, Rehaan. `en-IN`: Aarav, Arjun, Kunal, Prabhat, Rehaan | $15 per 1M characters. HD voices $22 | 0.5M characters a month | `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | No |
| ElevenLabs | `eleven_v4` | Search the shared library by language | $0.08 per 1,000 characters. Flash and Turbo $0.04 | Small. Reported to exclude commercial use, so check the plan | `ELEVENLABS_API_KEY` | Missing-key check only |
| Sarvam | `bulbul:v3` | 37 speakers of both genders | ₹3 per 1,000 characters. `bulbul:v4-flash` ₹2 | ₹100 of credit | `SARVAM_API_KEY` | Missing-key check only |

"Tested live: No" means the adapter follows the provider's documentation but has never produced audio, because no key was
available. Run one short sentence through it before relying on it.

A 60 second reel is about 1,000 characters. That is roughly $0.014 on Gemini at December 2026 prices, $0.015 on Azure,
$0.08 on ElevenLabs and ₹3 on Sarvam.

## Notes on each provider

**Gemini.** The voice list comes from `GET /v1beta/voices`. A designed voice is stored in the Google project that owns
the key, cannot be used from another project, and expires after a year without use. A project holds up to 200. Delivery
can be guided with `"settings": {"style": "upbeat, quick tutorial"}` and with tags such as `<short pause>` in the script.
Keep the style short, and put accent and age in the voice description instead. The `style` setting follows the
documentation and was not tested here. Read the free-tier data terms before sending confidential scripts.
Docs: https://ai.google.dev/gemini-api/docs/speech-generation and https://ai.google.dev/gemini-api/docs/pricing

**ElevenLabs.** Voice search needs a key. Previews are public recordings, so auditioning uses no credit. Settings:
`stability`, `similarity_boost`, `style`, `speed`.
Docs: https://elevenlabs.io/docs and https://elevenlabs.io/pricing/api

**Azure.** The region must match the key, for example `centralindia`. HD voices look like
`en-IN-Arjun:DragonHDLatestNeural` and are offered only in some regions. Settings: `rate` such as `+10%`, and `pitch`.
Docs: https://learn.microsoft.com/azure/ai-services/speech-service/language-support

**Sarvam.** Write Indian words in their own script. A request holds up to 2,500 characters, and longer scripts are split
for you. To use the newer model, pass `--model bulbul:v4-flash` with one of its own voice names, such as
`--voice shubh_enhi_ads`. Settings: `pace`, `language`.
Docs: https://docs.sarvam.ai

**Edge.** Uses the Read Aloud service in Microsoft Edge through the `edge-tts` package. Microsoft does not offer it as a
public API, and it can stop working without notice. The same voices are sold through Azure. Settings: `rate`, `pitch`.

**OpenAI has no adapter, on purpose.** `tts-1`, `tts-1-hd` and `gpt-4o-mini-tts` are deprecated and shut down on
6 January 2027. The replacement is a live conversation API rather than a simple text-to-speech request, and its 13 voices
are tuned for English. To compare one, record a sample and use `match_voices.py --samples`.
Docs: https://platform.openai.com/docs/deprecations

## Before publishing

- Check that your plan allows commercial use.
- Follow the disclosure rules of the provider and of the platform you publish on. Several require AI audio to be labelled.
- Never design or label a voice as a real person.
