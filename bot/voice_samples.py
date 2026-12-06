"""Render the same Telugu lines with every candidate voice so they can be compared by ear.

python -m bot.voice_samples <episode.json> <out_dir>
"""
import json
import subprocess
import sys
from pathlib import Path

from . import tts

CANDIDATES = [
    ("edge_mohan_male", "te-IN-MohanNeural"),
    ("edge_shruti_female", "te-IN-ShrutiNeural"),
]
for spk in ("venkatesh", "maya", "padmavathi"):
    for q in ("medium", "high", "low", "x_low"):
        CANDIDATES.append((f"piper_{spk}_{q}", f"piper:te_IN-{spk}-{q}"))

ep = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
text = " ".join(s["say"] for s in ep["segments"][:2])
done_speakers, report = set(), {}
for label, voice in CANDIDATES:
    spk = label.rsplit("_", 1)[0] if label.startswith("piper") else label
    if spk in done_speakers:
        continue  # one quality level per Piper speaker is enough
    f, secs, ok = tts.synth(text, voice, out / f"{label}.mp3")
    report[label] = ok
    if ok:
        done_speakers.add(spk)
        mp3 = out / f"{label}.mp3"
        if not str(f).endswith(".mp3"):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(f), "-b:a", "128k", str(mp3)], check=True)
            Path(f).unlink()
    else:
        Path(f).unlink(missing_ok=True)
print(json.dumps(report, indent=2))
(out / "report.json").write_text(json.dumps(report, indent=2))
