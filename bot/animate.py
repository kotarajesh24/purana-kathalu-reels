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


def main(ep_path, work, base_url, timeout_min=75, budget_min=60, queue_limit_min=25, collect_only=False):
    try:
        return _main(ep_path, work, base_url, timeout_min, budget_min, queue_limit_min, collect_only)
    except Exception as e:
        status(work, stage="exception", error=str(e)[:1500])
        raise


def _main(ep_path, work, base_url, timeout_min, budget_min, queue_limit_min, collect_only=False):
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
    # the original notebook is the one Kaggle actually runs; the second one stayed a draft
    slug = f"{user}/purana-reels-animate"
    legacy = f"{user}/purana-reels-video"
    # Kaggle's CLI status can be stale, so trust finished output instead: a report.json
    # with "total_min" for this episode means the job is done.
    for sl in (slug, legacy):
        if collect(sl, work, ep["id"]):
            jobs = [j for j in jobs if not (work / f"clip{j['i']}.mp4").exists()]
    if not jobs:
        status(work, stage="collected", clips=sum(1 for _ in work.glob("clip*.mp4")))
        print("All clips collected from a finished Kaggle job")
        return 1
    if collect_only:
        return 0
    src = (HERE / "kaggle_kernel.py").read_text()
    src = (src.replace("__JOBS__", json.dumps(jobs)).replace("__BUDGET__", str(budget_min))
              .replace("__EPISODE__", ep["id"]))
    with tempfile.TemporaryDirectory() as d:
        Path(d, "kernel.py").write_text(src)
        Path(d, "kernel-metadata.json").write_text(json.dumps({
            "id": slug, "title": "purana-reels-animate", "code_file": "kernel.py",
            "language": "python", "kernel_type": "script", "is_private": True,
            "enable_gpu": True, "enable_internet": True,
            "dataset_sources": [], "competition_sources": [], "kernel_sources": [],
        }))
        pushed = kaggle("kernels", "push", "-p", d)
        print(pushed)
        status(work, stage="pushed", push_output=pushed[-800:])
    start = time.time()
    n = 0
    while time.time() - start < timeout_min * 60:
        time.sleep(120)
        mins = int((time.time() - start) / 60)
        line = kaggle("kernels", "status", slug, check=False).strip()
        n = collect(slug, work, ep["id"])
        print(f"  [{mins} min] cli says: {line[-80:]} | clips collected: {n}")
        if n or "error" in line.lower():
            break
    status(work, stage="finished" if n else "timeout", clips=n, jobs=len(jobs),
           report=LAST_REPORT.get("report"), log_tail=LAST_REPORT.get("log", "") if not n else "",
           hint="" if n else "Job not finished in time; next run will collect it if it completes")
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
    if not report or "total_min" not in report:
        return 0  # nothing finished yet
    # the very first job (before episodes were tagged) rendered 2026-12-07
    ep_of_report = report.get("episode", "2026-12-07")
    if ep_of_report != episode_id:
        print(f"{slug}: finished output is for {ep_of_report}, not {episode_id}")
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
    ap.add_argument("--collect-only", action="store_true", help="only pick up finished clips, never start a job")
    a = ap.parse_args()
    main(a.episode, a.work, a.image_base_url, collect_only=a.collect_only)
