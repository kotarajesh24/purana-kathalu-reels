"""Decide whether an already-prepared episode should be rebuilt. Prints 'redo: <reason>' or 'ok'.

python -m bot.needs_redo <episode.json> <meta.json>
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ep = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
meta = json.loads(Path(sys.argv[2]).read_text())
cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
manual = len(list((ROOT / "manual_clips").glob(f"{ep['id']}-scene*.*")))
reasons = []
if "procedural" in meta.get("images", []):
    reasons.append("placeholder art")
if meta.get("voice") != cfg.get("voice"):
    reasons.append("voice changed")
if meta.get("manual_clips", 0) != manual:
    reasons.append("new hand-made clips")
if os.environ.get("GEMINI_API_KEY") and "veo_clips" not in meta:
    reasons.append("Veo now available")
if os.environ.get("KAGGLE_USERNAME") and not os.environ.get("GEMINI_API_KEY") and meta.get("ai_clips", 0) == 0:
    reasons.append("no AI clips yet")
print("redo: " + ", ".join(reasons) if reasons else "ok")
