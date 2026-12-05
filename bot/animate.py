"""Animate scene images into AI video clips on Kaggle's free GPU (30 h/week, no card).

Usage: python -m bot.animate <episode.json> <work_dir> --image-base-url <url prefix>
Needs KAGGLE_USERNAME and KAGGLE_KEY. If anything fails, the reel simply uses
the still images with slow zoom, so a bad day never blocks posting.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MOTION = ("gentle cinematic camera push-in, subtle natural motion, flowing cloth and hair, "
          "drifting golden light particles, rippling water, painterly Indian mythological art, smooth and stable")


def kaggle(*args, check=True):
    r = subprocess.run(["kaggle", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"kaggle {' '.join(args)}: {r.stderr or r.stdout}")
    return r.stdout


def main(ep_path, work, base_url, timeout_min=80, budget_min=70):
    user, key = os.environ.get("KAGGLE_USERNAME"), os.environ.get("KAGGLE_KEY", "")
    if not (user and key):
        print("Kaggle not configured; skipping AI animation (stills will be used)")
        return 0
    if key.startswith("KGAT_"):  # newer Kaggle API tokens
        os.environ["KAGGLE_API_TOKEN"] = key
    ep = json.loads(Path(ep_path).read_text(encoding="utf-8"))
    work = Path(work)
    jobs = []
    for i, seg in enumerate(ep["segments"]):
        if (work / f"img{i}.jpg").exists() and not (work / f"clip{i}.mp4").exists():
            jobs.append({"i": i, "url": f"{base_url}/img{i}.jpg",
                         "prompt": f"{seg.get('motion') or seg.get('image', '')}. {MOTION}"})
    if not jobs:
        print("nothing to animate")
        return 0
    slug = f"{user}/purana-reels-animate"
    src = (HERE / "kaggle_kernel.py").read_text()
    src = src.replace("__JOBS__", json.dumps(jobs)).replace("__BUDGET__", str(budget_min))
    with tempfile.TemporaryDirectory() as d:
        Path(d, "kernel.py").write_text(src)
        Path(d, "kernel-metadata.json").write_text(json.dumps({
            "id": slug, "title": "purana-reels-animate", "code_file": "kernel.py",
            "language": "python", "kernel_type": "script", "is_private": True,
            "enable_gpu": True, "enable_internet": True,
            "dataset_sources": [], "competition_sources": [], "kernel_sources": [],
        }))
        print(kaggle("kernels", "push", "-p", d))
    start = time.time()
    status = ""
    while time.time() - start < timeout_min * 60:
        time.sleep(60)
        status = kaggle("kernels", "status", slug, check=False).lower()
        print(f"  [{int((time.time() - start) / 60)} min] {status.strip()}")
        if any(w in status for w in ("complete", "error", "cancel")):
            break
    out = work / "kaggle_out"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    kaggle("kernels", "output", slug, "-p", str(out), check=False)
    n = 0
    for f in out.glob("clip*.mp4"):
        shutil.move(str(f), work / f.name)
        n += 1
    rep = out / "report.json"
    if rep.exists():
        print(rep.read_text())
    print(f"AI clips received: {n}/{len(jobs)}")
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("work")
    ap.add_argument("--image-base-url", required=True)
    a = ap.parse_args()
    main(a.episode, a.work, a.image_base_url)
