"""Free Telugu voiceover using Microsoft Edge's online neural voices (edge-tts).

No API key or payment needed. If the service is unreachable, a silent track of
estimated length is produced so the video still renders.
"""
import asyncio
import json
import subprocess


def duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


def estimate(text):
    # Telugu narration runs roughly 12-13 characters per second
    return max(2.5, len(text) / 12.5)


def silent(seconds, path):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
         "-t", f"{seconds:.3f}", "-c:a", "pcm_s16le", str(path)],
        check=True,
    )
    return seconds


def synth(text, voice, path, rate="+0%", pitch="+0Hz", retries=3):
    """Return (path, seconds, real_voice: bool)."""
    try:
        import edge_tts
    except ImportError:
        edge_tts = None
    if edge_tts:
        for attempt in range(retries):
            try:
                async def run():
                    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(path))
                asyncio.run(run())
                return path, duration(path), True
            except Exception as e:  # network hiccup, rate limit, etc.
                print(f"  tts attempt {attempt + 1} failed: {e}")
    wav = str(path).rsplit(".", 1)[0] + ".wav"
    secs = silent(estimate(text), wav)
    return wav, secs, False
