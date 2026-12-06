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


def status(work, **kw):
    Path(work, "kaggle_status.json").write_text(json.dumps(kw, indent=2)[:4000])


def main(ep_path, work, base_url, timeout_min=75, budget_min=60, queue_limit_min=25):
    try:
        return _main(ep_path, work, base_url, timeout_min, budget_min, queue_limit_min)
    except Exception as e:
        status(work, stage="exception", error=str(e)[:1500])
        raise


def _main(ep_path, work, base_url, timeout_min, budget_min, queue_limit_min):
    user, key = os.environ.get("KAGGLE_USERNAME"), os.environ.get("KAGGLE_KEY", "")
    if not (user and key):
        print("Kaggle not configured; skipping AI animation (stills will be used)")
        status(work, stage="skipped", reason="KAGGLE_USERNAME or KAGGLE_KEY secret is empty")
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
    slug = f"{user}/purana-reels-video"  # fresh slug after phone verification
    current = kaggle("kernels", "status", slug, check=False).lower()
    print(f"existing kernel: {current.strip()[:200]}")
    if any(w in current for w in ("queued", "running")):
        # an earlier job is still waiting or working: don't stack another; collect it next run
        status(work, stage="busy", kaggle_status=current.strip()[:300])
        print("Kaggle job still in progress; using stills now, clips will be collected next run")
        return 0
    if "complete" in current and collect(slug, work, ep["id"]):
        jobs = [j for j in jobs if not (work / f"clip{j['i']}.mp4").exists()]
        if not jobs:
            return 1
    src = (HERE / "kaggle_kernel.py").read_text()
    src = (src.replace("__JOBS__", json.dumps(jobs)).replace("__BUDGET__", str(budget_min))
              .replace("__EPISODE__", ep["id"]))
    with tempfile.TemporaryDirectory() as d:
        Path(d, "kernel.py").write_text(src)
        Path(d, "kernel-metadata.json").write_text(json.dumps({
            "id": slug, "title": "purana-reels-video", "code_file": "kernel.py",
            "language": "python", "kernel_type": "script", "is_private": True,
            "enable_gpu": True, "enable_internet": True,
            "dataset_sources": [], "competition_sources": [], "kernel_sources": [],
        }))
        pushed = kaggle("kernels", "push", "-p", d)
        print(pushed)
        status(work, stage="pushed", push_output=pushed[-800:])
    start = time.time()
    status_line = ""
    while time.time() - start < timeout_min * 60:
        time.sleep(60)
        status_line = kaggle("kernels", "status", slug, check=False).lower().strip()
        mins = int((time.time() - start) / 60)
        print(f"  [{mins} min] {status_line}")
        if any(w in status_line for w in ("complete", "error", "cancel")):
            break
        if "queued" in status_line and mins >= queue_limit_min:
            status(work, stage="queued", kaggle_status=status_line,
                   hint="Kaggle has not started the job; check phone verification and the kernel page")
            print("Still queued; leaving it for the next run")
            return 0
    n = collect(slug, work, ep["id"])
    status(work, stage="finished", kaggle_status=status_line, clips=n, jobs=len(jobs),
           report=LAST_REPORT.get("report"), log_tail=LAST_REPORT.get("log", "") if not n else "")
    print(f"AI clips received: {n}/{len(jobs)}")
    return n


LAST_REPORT = {}


def collect(slug, work, episode_id):
    """Download the kernel's output; keep the clips only if they belong to this episode."""
    work = Path(work)
    out = work / "kaggle_out"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    kaggle("kernels", "output", slug, "-p", str(out), check=False)
    rep = out / "report.json"
    report = json.loads(rep.read_text()) if rep.exists() else None
    LAST_REPORT["report"] = report
    for f in out.glob("*.log"):
        LAST_REPORT["log"] = f.read_text(errors="ignore")[-1500:]
    if not report or report.get("episode") != episode_id:
        print("kernel output belongs to another episode; ignoring")
        return 0
    n = 0
    for f in out.glob("clip*.mp4"):
        if not (work / f.name).exists():
            shutil.move(str(f), work / f.name)
            n += 1
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("work")
    ap.add_argument("--image-base-url", required=True)
    a = ap.parse_args()
    main(a.episode, a.work, a.image_base_url)
