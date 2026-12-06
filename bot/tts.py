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


PIPER_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


def piper_model(name):
    """name like 'te_IN-venkatesh-medium'; downloads once into ~/.cache/piper."""
    import urllib.request
    from pathlib import Path
    lang, speaker, quality = name.split("-")
    d = Path.home() / ".cache" / "piper"
    d.mkdir(parents=True, exist_ok=True)
    onnx = d / f"{name}.onnx"
    for ext in (".onnx", ".onnx.json"):
        f = d / f"{name}{ext}"
        if not f.exists():
            url = f"{PIPER_BASE}/{lang.split('_')[0]}/{lang}/{speaker}/{quality}/{name}{ext}"
            urllib.request.urlretrieve(url, f)
    return onnx


def piper_synth(text, name, wav_path, length_scale=1.0):
    import wave
    from piper import PiperVoice
    voice = PiperVoice.load(str(piper_model(name)))
    with wave.open(str(wav_path), "wb") as w:
        if hasattr(voice, "synthesize_wav"):  # piper-tts >= 1.3
            from piper import SynthesisConfig
            voice.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=length_scale))
        else:
            voice.synthesize(text, w, length_scale=length_scale)
    return wav_path


def synth(text, voice, path, rate="+0%", pitch="+0Hz", retries=3, length_scale=1.0):
    """Return (path, seconds, real_voice: bool). voice = Edge name or 'piper:<model>'."""
    if voice.startswith("piper:"):
        wav = str(path).rsplit(".", 1)[0] + ".wav"
        try:
            piper_synth(text, voice.split(":", 1)[1], wav, length_scale=length_scale)
            return wav, duration(wav), True
        except Exception as e:
            print(f"  piper failed: {e}")
            return wav, silent(estimate(text), wav), False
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
