"""TTS provider adapters. Each provider is one class; add a new one and list it in PROVIDERS.

An adapter needs: env (variables it reads), model, max_chars, voices(language, gender)
and speak(text, voice, model, settings) which returns encoded audio bytes.
Keys come only from environment variables and are never printed or saved.
"""
import asyncio
import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape, quoteattr

from common import NO_CREDENTIALS, PROVIDER_ERROR, VoiceError, log

ALIASES = {"GEMINI_API_KEY": "GOOGLE_API_KEY"}  # other names that a key may be saved under


def lookup(name):
    return (os.environ.get(name) or os.environ.get(ALIASES.get(name, "")) or "").strip()


def key(name):
    if lookup(name):
        return lookup(name)
    raise VoiceError(f"{name} is not set, so this provider cannot be used.",
                     f"Set {name} (see README, 'API keys'), open a new terminal, and retry. "
                     "Or use --provider edge, which needs no key.", NO_CREDENTIALS)


def http(url, headers, body, provider):
    """Send a request, retrying short rate limits, and explain failures plainly."""
    data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=120) as reply:
                return reply.read()
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", "replace")[:400]
            wait = re.search(r"retry in ([\d.]+)s", detail)
            daily = "per day" in detail or re.search(r"retry in \d+h", detail)
            if err.code in (429, 500, 503) and attempt < 2 and not daily:
                time.sleep(min(60, float(wait[1]) + 1 if wait else 5 * (attempt + 1)))
                continue
            if err.code in (401, 403) and headers:
                raise VoiceError(f"{provider} rejected the API key (HTTP {err.code}). {detail}",
                                 "Check that the key is current and allowed to use text-to-speech.", NO_CREDENTIALS)
            fix = {402: "The account is out of credit.", 429: "Quota reached. Wait for it to reset, choose another --model, or upgrade the plan."}
            failure = VoiceError(f"{provider} returned HTTP {err.code}. {detail}",
                                 fix.get(err.code, "Check the voice ID, model and settings in the profile."),
                                 PROVIDER_ERROR)
            failure.out_of_quota = bool(daily)
            raise failure
        except (urllib.error.URLError, TimeoutError) as err:
            if attempt == 2:
                raise VoiceError(f"Could not reach {provider}: {err}", "Check your connection or proxy.",
                                 PROVIDER_ERROR)


def fitting(entries, language, gender):
    """Keep the voices in the wanted locales and gender. Edge and Azure list voices in the same format."""
    wanted = [code.lower() for code in (language or "").split(",") if code]
    return [v for v in entries
            if (not wanted or v["Locale"].lower() in wanted) and gender in (None, v["Gender"].lower())]


class Gemini:
    env, model, max_chars = ["GEMINI_API_KEY"], "gemini-3.8-flash-tts", 3000
    base = "https://generativelanguage.googleapis.com/v1beta"

    def headers(self):
        return {"x-goog-api-key": key("GEMINI_API_KEY"), "Content-Type": "application/json"}

    def voices(self, language=None, gender=None):
        query = [("page_size", "1000"), ("type", "prebuilt")]
        query += [("language_code", code) for code in (language or "").split(",") if code]
        query += [("gender", gender)] if gender else []
        reply = json.loads(http(f"{self.base}/voices?{urllib.parse.urlencode(query)}", self.headers(), None, "Gemini"))
        return [{"id": v["id"], "name": v.get("display_name"), "language": v.get("language_code"),
                 "gender": v.get("gender"), "description": v.get("description")} for v in reply.get("voices", [])]

    def design(self, description, gender, language):
        """Create a voice from a written description. No recording is sent, so nobody is cloned.

        The voice is stored in the Google project that owns the API key. Other projects cannot use it.
        """
        made = json.loads(http(f"{self.base}/voices", self.headers(), {"store": True, "voice": {
            "type": "prompted", "display_name": description[:40], "gender": gender, "language_code": language,
            "prompted": {"input": description}}}, "Gemini"))
        log(f"Created {made['id']} in your Google project.")
        return {"id": made["id"], "name": made.get("display_name"), "language": language, "gender": gender,
                "description": description}

    def speak(self, text, voice, model, settings):
        content = {"type": "text", "text": text}
        if settings.get("style"):
            content["annotations"] = [{"type": "speech_metadata", "style": settings["style"]}]
        reply = json.loads(http(f"{self.base}/interactions", self.headers(), {
            "model": model, "input": [{"type": "user_input", "content": [content]}],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": [{"voice": voice}]}}, "Gemini"))
        audio = [part["data"] for step in reply.get("steps", []) if step.get("type") == "model_output"
                 for part in step.get("content", []) if part.get("type") == "audio"]
        if not audio:
            raise VoiceError("Gemini returned no audio, which usually means the text was declined.",
                             "Reword the script and try again.", PROVIDER_ERROR)
        return base64.b64decode(audio[-1])


class Edge:
    """Free voices behind Microsoft Edge's Read Aloud. Unofficial: use Azure for commercial work."""
    env, model, max_chars = [], "edge-read-aloud", 3000

    def voices(self, language=None, gender=None):
        import edge_tts
        return [{"id": v["ShortName"], "name": v["FriendlyName"], "language": v["Locale"],
                 "gender": v["Gender"].lower(), "description": ", ".join(v["VoiceTag"]["VoicePersonalities"])}
                for v in fitting(asyncio.run(edge_tts.list_voices()), language, gender)]

    def speak(self, text, voice, model, settings):
        import edge_tts

        async def collect():
            stream = edge_tts.Communicate(text, voice, rate=settings.get("rate", "+0%"),
                                          pitch=settings.get("pitch", "+0Hz")).stream()
            return b"".join([part["data"] async for part in stream if part["type"] == "audio"])
        for attempt in range(3):
            try:
                return asyncio.run(collect())
            except (edge_tts.exceptions.EdgeTTSException, ValueError, OSError) as err:
                if attempt == 2 or isinstance(err, ValueError):  # ValueError means a bad voice ID or setting
                    raise VoiceError(f"The Edge voice service failed: {err}",
                                     "Check the voice ID and your connection, then try again.", PROVIDER_ERROR)
                time.sleep(3 * (attempt + 1))


class ElevenLabs:
    env, model, max_chars = ["ELEVENLABS_API_KEY"], "eleven_v4", 5000
    base = "https://api.elevenlabs.io/v1"

    def headers(self):
        return {"xi-api-key": key("ELEVENLABS_API_KEY"), "Content-Type": "application/json"}

    def voices(self, language=None, gender=None):
        query = {"page_size": 100, "sort": "usage_character_count_1y"}
        if language:
            query["language"] = language.split(",")[0].split("-")[0]
        if gender:
            query["gender"] = gender
        reply = json.loads(http(f"{self.base}/shared-voices?{urllib.parse.urlencode(query)}", self.headers(),
                                None, "ElevenLabs"))
        return [{"id": v["voice_id"], "name": v["name"], "language": v.get("locale") or v.get("language"),
                 "gender": v["gender"], "description": f"{v['age']}, {v['accent']}, {v['descriptive']}",
                 "preview_url": v.get("preview_url")} for v in reply["voices"]]

    def speak(self, text, voice, model, settings):
        body = {"text": text, "model_id": model}
        tuning = {k: settings[k] for k in ("stability", "similarity_boost", "style", "speed", "use_speaker_boost")
                  if isinstance(settings.get(k), (int, float))}
        if tuning:
            body["voice_settings"] = tuning
        return http(f"{self.base}/text-to-speech/{urllib.parse.quote(voice)}?output_format=mp3_44100_128",
                    self.headers(), body, "ElevenLabs")


class Azure:
    env, model, max_chars = ["AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"], "neural", 3000

    def request(self, path, body=None, **headers):
        host = f"https://{key('AZURE_SPEECH_REGION')}.tts.speech.microsoft.com/cognitiveservices"
        return http(host + path, {"Ocp-Apim-Subscription-Key": key("AZURE_SPEECH_KEY"),
                                  "User-Agent": "voice-tool", **headers}, body, "Azure")

    def voices(self, language=None, gender=None):
        return [{"id": v["ShortName"], "name": v["DisplayName"], "language": v["Locale"],
                 "gender": v["Gender"].lower(), "description": v.get("VoiceType")}
                for v in fitting(json.loads(self.request("/voices/list")), language, gender)]

    def speak(self, text, voice, model, settings):
        spoken = (f"<prosody rate={quoteattr(settings.get('rate', '+0%'))} "
                  f"pitch={quoteattr(settings.get('pitch', '+0%'))}>{escape(text)}</prosody>")
        ssml = (f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang={quoteattr(voice[:5])}>"
                f"<voice name={quoteattr(voice)}>{spoken}</voice></speak>")
        return self.request("/v1", ssml.encode(), **{"Content-Type": "application/ssml+xml",
                                                      "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm"})


class Sarvam:
    env, model, max_chars = ["SARVAM_API_KEY"], "bulbul:v3", 2500
    v3_voices = ("shubh aditya ritu priya neha rahul pooja rohan simran kavya amit dev ishita shreya ratan varun "
                 "manan sumit roopa kabir aayan ashutosh advait anand tanya tarun sunny mani gokul vijay shruti "
                 "suhani mohit kavitha rehan soham rupali").split()

    def voices(self, language=None, gender=None):
        # Sarvam has no voice-list endpoint. These are the documented v3 speakers, with no gender given.
        return [{"id": v, "name": v.title(), "language": language or "hi-IN", "gender": None,
                 "description": "bulbul:v3 speaker"} for v in self.v3_voices]

    def speak(self, text, voice, model, settings):
        body = {"text": text, "model": model, "speaker": voice, "language_code": settings.get("language", "hi-IN")}
        body |= {k: settings[k] for k in ("pace", "pitch", "loudness", "temperature")
                 if isinstance(settings.get(k), (int, float))}
        reply = http("https://api.sarvam.ai/text-to-speech",
                     {"api-subscription-key": key("SARVAM_API_KEY"), "Content-Type": "application/json"}, body, "Sarvam")
        return base64.b64decode(json.loads(reply)["audios"][0])


PROVIDERS = {"gemini": Gemini(), "edge": Edge(), "elevenlabs": ElevenLabs(), "azure": Azure(), "sarvam": Sarvam()}


def get(name):
    if name not in PROVIDERS:
        raise VoiceError(f"Unknown provider: {name}", f"Choose one of: {', '.join(PROVIDERS)}.")
    return PROVIDERS[name]


def is_ready(name):
    return all(lookup(var) for var in get(name).env)
