"""Animate each scene's AI painting with Google Veo 3.1 (Gemini API, paid per second).

Usage: python -m bot.veo <episode.json> <work_dir>
Needs GEMINI_API_KEY (billing enabled). Writes clip<i>.mp4 per scene and records
spend in work/veo.json. A per-reel cap in config.json limits cost.
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
VCFG = CFG.get("veo", {})
MODEL = VCFG.get("model", "veo-3.1-lite-generate-preview")
RES = VCFG.get("resolution", "1080p")
CAP = float(VCFG.get("max_seconds_per_reel", 60))
STYLE = ("cinematic motion, smooth camera movement, painterly classical Indian mythological art, "
         "divine glowing light, rich colour, stable faces and anatomy")
NEG = "text, watermark, subtitles, logo, distorted face, extra limbs, flicker, cartoonish, low quality"


def pick_duration(needed):
    for d in (4, 6, 8):
        if d >= needed:
            return d
    return 8  # longer scenes hold the last frame briefly


def main(ep_path, work):
    key = os.environ.get("GEMINI_API_KEY")
    work = Path(work)
    log = {"model": MODEL, "resolution": RES, "clips": {}, "errors": [], "seconds": 0}
    lf = work / "veo.json"
    if lf.exists():
        log = {**log, **json.loads(lf.read_text())}
    if not key:
        print("GEMINI_API_KEY not set; skipping Veo")
        return 0
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key)
    ep = json.loads(Path(ep_path).read_text(encoding="utf-8"))
    assets = json.loads((work / "assets.json").read_text())
    ops = {}
    spent = log["seconds"]
    for i, seg in enumerate(ep["segments"]):
        img = work / f"img{i}.jpg"
        if str(i) in log["clips"] and (work / f"clip{i}.mp4").exists():
            continue  # already a Veo clip
        if not img.exists():
            continue
        if (ROOT / "manual_clips" / f"{ep['id']}-scene{i + 1}.mp4").exists():
            continue  # hand-made Flow clip already covers this scene
        dur = pick_duration(assets[str(i)]["seconds"] + 0.45)
        if spent + dur > CAP:
            log["errors"].append(f"scene {i}: skipped, per-reel cap of {CAP:.0f}s reached")
            continue
        prompt = f"{seg.get('motion') or seg.get('image', '')}. {STYLE}"
        for attempt in range(4):
            try:
                op = client.models.generate_videos(
                    model=MODEL,
                    prompt=prompt,
                    image=types.Image(image_bytes=img.read_bytes(), mime_type="image/jpeg"),
                    config=types.GenerateVideosConfig(
                        aspect_ratio="9:16", resolution=RES, duration_seconds=dur,
                        negative_prompt=NEG, person_generation="allow_adult", number_of_videos=1),
                )
                ops[i] = (op, dur)
                spent += dur
                print(f"scene {i}: submitted {dur}s")
                break
            except Exception as e:
                msg = str(e)
                print(f"scene {i}: submit failed ({attempt + 1}): {msg[:300]}")
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    time.sleep(35 * (attempt + 1))
                    continue
                log["errors"].append(f"scene {i}: {msg[:200]}")
                break
        time.sleep(3)
    deadline = time.time() + 30 * 60
    while ops and time.time() < deadline:
        time.sleep(15)
        for i, (op, dur) in list(ops.items()):
            try:
                op = client.operations.get(op)
            except Exception as e:
                print(f"scene {i}: poll error {str(e)[:150]}")
                continue
            ops[i] = (op, dur)
            if not op.done:
                continue
            del ops[i]
            vids = getattr(op.response, "generated_videos", None) if op.response else None
            if op.error or not vids:
                reason = op.error or getattr(op.response, "rai_media_filtered_reasons", None) or "no video returned"
                log["errors"].append(f"scene {i}: {str(reason)[:200]}")
                print(f"scene {i}: failed: {reason}")
                continue
            try:
                client.files.download(file=vids[0].video)
                tmp = work / f"veo{i}.mp4"
                vids[0].video.save(str(tmp))
                shutil.move(str(tmp), work / f"clip{i}.mp4")
                log["clips"][str(i)] = dur
                log["seconds"] += dur
                print(f"scene {i}: Veo clip saved ({dur}s)")
            except Exception as e:
                log["errors"].append(f"scene {i}: download {str(e)[:150]}")
    for i in ops:
        log["errors"].append(f"scene {i}: timed out")
    log["cost_usd_est"] = round(log["seconds"] * float(VCFG.get("usd_per_second", 0.05)), 2)
    lf.write_text(json.dumps(log, indent=2))
    print(json.dumps(log, indent=2))
    return len(log["clips"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
