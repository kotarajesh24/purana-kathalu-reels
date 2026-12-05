# Runs on Kaggle's free GPU. Turns each scene's AI painting into a short moving clip
# with the open-source LTX-Video image-to-video model. bot/animate.py fills in JOBS.
import json, os, subprocess, sys, time, urllib.request

JOBS = __JOBS__
EPISODE = "__EPISODE__"
BUDGET_MIN = __BUDGET__
t0 = time.time()
report = {"episode": EPISODE, "jobs": len(JOBS), "done": [], "errors": []}
OUT = "/kaggle/working"


def save_report():
    json.dump(report, open(f"{OUT}/report.json", "w"), indent=2)


subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "diffusers", "transformers",
                "accelerate", "sentencepiece", "imageio", "imageio-ffmpeg"], check=False)

import numpy as np
import torch
from diffusers import LTXImageToVideoPipeline
from diffusers.utils import export_to_video, load_image

cap = torch.cuda.get_device_capability(0)
dtype = torch.bfloat16 if cap >= (8, 0) else torch.float16
report["gpu"] = torch.cuda.get_device_name(0)
report["dtype"] = str(dtype)
pipe = LTXImageToVideoPipeline.from_pretrained("Lightricks/LTX-Video", torch_dtype=dtype)
pipe.enable_model_cpu_offload()
pipe.vae.enable_tiling()
report["load_sec"] = round(time.time() - t0)
save_report()

NEG = "worst quality, inconsistent motion, blurry, jittery, distorted, deformed face, extra limbs, text, watermark"
for job in JOBS:
    if (time.time() - t0) / 60 > BUDGET_MIN:
        report["errors"].append({"i": job["i"], "error": "time budget reached"})
        break
    s = time.time()
    try:
        path = f"/tmp/img{job['i']}.jpg"
        urllib.request.urlretrieve(job["url"], path)
        image = load_image(path).resize((512, 768))
        frames = pipe(image=image, prompt=job["prompt"], negative_prompt=NEG, width=512, height=768,
                      num_frames=97, num_inference_steps=job.get("steps", 30),
                      generator=torch.Generator().manual_seed(job["i"] + 7)).frames[0]
        if float(np.asarray(frames[len(frames) // 2]).mean()) < 6:  # black frames = fp16 overflow
            raise RuntimeError("blank output")
        export_to_video(frames, f"{OUT}/clip{job['i']}.mp4", fps=24)
        report["done"].append({"i": job["i"], "sec": round(time.time() - s)})
    except Exception as e:
        report["errors"].append({"i": job["i"], "error": repr(e)[:300]})
    save_report()
    torch.cuda.empty_cache()
report["total_min"] = round((time.time() - t0) / 60, 1)
save_report()
print(json.dumps(report))
