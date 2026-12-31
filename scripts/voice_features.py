"""Acoustic measurements on speech, plus the reference-versus-candidate score.

Everything here is computed from the signal. Nothing is guessed from a file name or a caption.
"""
import functools
import math
import re

import numpy as np

from common import THREADS, ffmpeg, model_path

HOP = 0.01  # seconds per analysis frame


def frame_db(x, rate):
    n = int(rate * HOP)
    frames = x[:len(x) // n * n].reshape(-1, n)
    return 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-7)


def runs(mask):
    """Yield (start, end, value) for each run of equal values in a boolean array."""
    if not len(mask):
        return
    edges = np.flatnonzero(np.diff(mask.astype(int))) + 1
    for a, b in zip([0, *edges], [*edges, len(mask)]):
        yield int(a), int(b), bool(mask[a])


def speech_mask(x, rate, min_pause=0.15):
    """Mark frames that hold speech, ignoring gaps shorter than min_pause."""
    level = frame_db(x, rate)
    mask = level > np.percentile(level, 95) - 28
    for a, b, on in list(runs(mask)):
        if not on and (b - a) * HOP < min_pause:
            mask[a:b] = True
    for a, b, on in list(runs(mask)):
        if on and (b - a) * HOP < 0.08:
            mask[a:b] = False
    return mask


def separate_vocals(stereo, rate):
    """Split speech from background music. Returns (vocals, background), both mono."""
    import sherpa_onnx as so
    folder = model_path("separation")
    model = so.OfflineSourceSeparationModelConfig(
        spleeter=so.OfflineSourceSeparationSpleeterModelConfig(
            vocals=str(folder / "vocals.fp16.onnx"), accompaniment=str(folder / "accompaniment.fp16.onnx")),
        num_threads=THREADS)
    # The separator emits huge values at the very edges, so pad with silence and trim it off again.
    pad, length = 8192, stereo.shape[1]
    padded = np.ascontiguousarray(np.pad(stereo, ((0, 0), (pad, pad))))
    result = so.OfflineSourceSeparation(so.OfflineSourceSeparationConfig(model=model)).process(
        sample_rate=rate, samples=padded)
    vocals, background = (
        np.clip(np.asarray(stem.data, dtype="float32").mean(axis=0)[pad:pad + length], -1, 1) for stem in result.stems)
    return vocals, background


@functools.lru_cache(1)
def timbre_model():
    """Load the speaker model once, however many voices are compared."""
    import sherpa_onnx as so
    return so.SpeakerEmbeddingExtractor(
        so.SpeakerEmbeddingExtractorConfig(model=str(model_path("embedding")), num_threads=THREADS))


def voiceprints(x16):
    """Cut speech into windows of up to 3 s and return [(start_s, end_s)] with a timbre vector for each."""
    extractor = timbre_model()
    windows, vectors = [], []
    for a, b, on in runs(speech_mask(x16, 16000)):
        edges = np.linspace(a, b, max(1, round((b - a) * HOP / 3)) + 1) * HOP
        for start, end in zip(edges[:-1], edges[1:]):
            if not on or end - start < 0.8:
                continue
            stream = extractor.create_stream()
            stream.accept_waveform(16000, x16[int(start * 16000):int(end * 16000)])
            stream.input_finished()
            vector = np.array(extractor.compute(stream))
            windows.append((start, end))
            vectors.append(vector / np.linalg.norm(vector))
    return windows, np.array(vectors)


SAME_SPEAKER = 0.36  # average similarity above which two groups of windows are one person


def group_speakers(vectors):
    """Average-linkage clustering. Returns one speaker number per window, most frequent speaker first."""
    similarity = vectors @ vectors.T
    groups = [[i] for i in range(len(vectors))]
    while len(groups) > 1:
        score, i, j = max((similarity[np.ix_(g, h)].mean(), i, j)
                          for i, g in enumerate(groups) for j, h in enumerate(groups) if i < j)
        if score < SAME_SPEAKER:
            break
        groups[i] += groups.pop(j)
    labels = np.zeros(len(vectors), int)
    for number, group in enumerate(sorted(groups, key=len, reverse=True)):
        labels[group] = number
    return labels


def unit_mean(vectors):
    mean = vectors.mean(axis=0)
    return mean / np.linalg.norm(mean)


def pitch_track(x, rate):
    """Two-pass Praat pitch, which removes most octave errors."""
    import parselmouth
    sound = parselmouth.Sound(x.astype("float64"), rate)
    first = sound.to_pitch_ac(HOP, 60, pitch_ceiling=500).selected_array["frequency"]
    voiced = first[first > 0]
    if len(voiced) < 20:
        return sound, first
    low, high = np.percentile(voiced, [25, 75])
    second = sound.to_pitch_ac(HOP, max(50, 0.75 * low), pitch_ceiling=min(600, 1.75 * high))
    return sound, second.selected_array["frequency"]


def syllable_count(sound, f0):
    """Count loud, voiced intensity peaks (de Jong and Wempe's method). Works in any language."""
    intensity = sound.to_intensity(50, HOP).values[0]
    floor = np.percentile(intensity, 95) - 25
    count, valley, last_peak = 0, -np.inf, None
    for i in range(1, len(intensity) - 1):
        here = intensity[i]
        if last_peak is not None:
            valley = min(valley, here)
        if here > floor and here >= intensity[i - 1] and here > intensity[i + 1]:
            j = min(len(f0) - 1, i * len(f0) // len(intensity))
            if f0[max(0, j - 2):j + 3].any() and (last_peak is None or min(here, last_peak) - valley > 1.5):
                count, last_peak, valley = count + 1, here, here
    return count


def loudness(path, start=0, seconds=None):
    """Measure the file itself. A mono mixdown of a stereo file would read about 3 dB too quiet."""
    limit = ["-t", seconds] if seconds else []
    _, _, text = ffmpeg("-ss", start, *limit, "-i", path, "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-")
    summary = text[text.rfind("Summary:"):]

    def value(pattern):
        found = re.search(pattern, summary)
        return float(found[1]) if found else None
    return {"integrated_lufs": value(r"I:\s+(-?[\d.]+) LUFS"), "loudness_range_lu": value(r"LRA:\s+(-?[\d.]+) LU"),
            "true_peak_dbfs": value(r"Peak:\s+(-?[\d.]+) dBFS")}


def r(value, digits=2):
    return None if value is None or not math.isfinite(value) else round(float(value), digits)


def measure(x, rate):
    """Measure one speaker's voice from clean or music-separated speech."""
    from parselmouth.praat import call
    mask = speech_mask(x, rate)
    speech_s = mask.sum() * HOP
    first, last = np.flatnonzero(mask)[[0, -1]] if mask.any() else (0, 0)
    span_s = (last - first + 1) * HOP
    sound, f0 = pitch_track(x, rate)
    voiced = f0[f0 > 0]
    if speech_s < 1 or len(voiced) < 50:
        return None
    median = float(np.median(voiced))
    semitones = 12 * np.log2(voiced / median)

    pauses = [(b - a) * HOP for a, b, on in runs(mask[first:last + 1]) if not on]
    phrases = [(a, b) for a, b, on in runs(mask) if on and (b - a) * HOP >= 0.6]
    endings = []
    for a, b in phrases:
        part = f0[a:min(b, len(f0))]
        part = part[part > 0]
        if len(part) > 40:
            endings.append(12 * math.log2(np.median(part[-15:]) / np.median(part)))

    low, high = max(50, float(voiced.min()) * 0.9), float(voiced.max()) * 1.1
    points = call(sound, "To PointProcess (periodic, cc)", low, high)
    jitter = call(points, "Get jitter (local)", 0, 0, 0.0001, 0.02, 1.3) * 100
    shimmer = call([sound, points], "Get shimmer (local)", 0, 0, 0.0001, 0.02, 1.3, 1.6) * 100
    hnr = call(sound.to_harmonicity_cc(HOP, low), "Get mean", 0, 0)
    formants = sound.to_formant_burg(HOP * 2, 5, 5500 if median > 175 else 5000)
    middle = [np.nanmedian([formants.get_value_at_time(k, i * HOP) for i in np.flatnonzero(f0)[::5]])
              for k in (1, 2, 3, 4)]
    spacing = float(np.mean([f / (k - 0.5) for k, f in enumerate(middle, 1)]))

    # Long-term spectrum over speech frames only.
    n = int(rate * HOP)
    kept = x[:len(mask) * n].reshape(-1, n)[mask[:len(x) // n]].ravel()
    size = 2048
    blocks = kept[:len(kept) // size * size].reshape(-1, size) * np.hanning(size)
    power = (np.abs(np.fft.rfft(blocks)) ** 2).mean(axis=0) + 1e-12
    freq = np.fft.rfftfreq(size, 1 / rate)

    def band(a, b):
        return power[(freq >= a) & (freq < b)].sum()
    audible = freq[10 * np.log10(power / power.max()) > -65]
    syllables = syllable_count(sound, f0)
    return {
        "speech_s": r(speech_s, 1),
        "pitch": {"median_hz": r(median, 1), "p10_hz": r(np.percentile(voiced, 10), 1),
                  "p90_hz": r(np.percentile(voiced, 90), 1), "variation_semitones": r(semitones.std()),
                  "phrase_ending_semitones": r(np.median(endings)) if endings else None,
                  "phrases_ending_higher_pct": r(100 * np.mean(np.array(endings) > 0.5), 0) if endings else None},
        "pace": {"syllables_per_s": r(syllables / speech_s), "phrases": len(phrases),
                 "mean_phrase_s": r(np.mean([(b - a) * HOP for a, b in phrases])) if phrases else None},
        "pauses": {"per_minute": r(60 * len(pauses) / span_s, 1), "median_s": r(np.median(pauses)) if pauses else 0,
                   "longest_s": r(max(pauses)) if pauses else 0, "share_of_time_pct": r(100 * sum(pauses) / span_s, 1)},
        "texture": {"harmonics_to_noise_db": r(hnr, 1), "jitter_pct": r(jitter), "shimmer_pct": r(shimmer),
                    "presence_db": r(10 * math.log10(band(1000, 5000) / band(50, 1000)), 1),
                    "sibilance_db": r(10 * math.log10(band(5000, 10000) / band(50, 5000)), 1),
                    "formant_spacing_hz": r(spacing, 0)},
        "bandwidth_hz": r(audible.max(), 0) if len(audible) else None,
    }


# --- Matching -------------------------------------------------------------------------------

WEIGHTS = {"timbre": 0.50, "pitch": 0.25, "expressiveness": 0.10, "brightness": 0.10, "pace": 0.05}
# Measured on known voices hidden under music (see references/voice-matching-guide.md): the same voice reading
# different words scored 0.78 to 0.92 for timbre, and unrelated voices scored up to 0.54.
SAME_TIMBRE, SIMILAR_TIMBRE, STYLE_SCORE = 0.75, 0.55, 45


def compare(ref, cand):
    """Score a candidate against a reference, 0 to 100. Both are {"features", "embedding"}.

    Timbre carries half the weight because it is what listeners call "the same voice".
    Pace has the least because it is easy to correct after generation.
    """
    a, b = ref["features"], cand["features"]
    cosine = float(np.dot(ref["embedding"], cand["embedding"]))
    # Words per minute is the better measure. Syllable counts read low when music was removed.
    unit = "words_per_minute" if all(f["pace"].get("words_per_minute") for f in (a, b)) else "syllables_per_s"
    gap = {
        "pitch_semitones": 12 * math.log2(b["pitch"]["median_hz"] / a["pitch"]["median_hz"]),
        "variation_semitones": b["pitch"]["variation_semitones"] - a["pitch"]["variation_semitones"],
        "presence_db": b["texture"]["presence_db"] - a["texture"]["presence_db"],
        "pace_pct": 100 * (b["pace"][unit] / a["pace"][unit] - 1),
        "pause_share_pct": b["pauses"]["share_of_time_pct"] - a["pauses"]["share_of_time_pct"],
    }
    parts = {"timbre": min(1, max(0, (cosine - 0.2) / 0.65)),
             "pitch": math.exp(-abs(gap["pitch_semitones"]) / 4),
             "expressiveness": math.exp(-abs(gap["variation_semitones"]) / 3),
             "brightness": math.exp(-abs(gap["presence_db"]) / 8),
             "pace": math.exp(-abs(gap["pace_pct"]) / 40)}
    score = 100 * sum(WEIGHTS[k] * v for k, v in parts.items())
    if cosine >= SAME_TIMBRE and score >= 75:
        verdict = "very close"
    elif cosine >= SIMILAR_TIMBRE and score >= STYLE_SCORE:
        verdict = "similar voice"
    elif score >= STYLE_SCORE:
        verdict = "similar style, different voice"
    else:
        verdict = "no close match"
    return {"score": r(score, 1), "verdict": verdict, "timbre_similarity": r(cosine, 2),
            "parts": {k: r(v) for k, v in parts.items()}, "difference": {k: r(v, 1) for k, v in gap.items()}}
