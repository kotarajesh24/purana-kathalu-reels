"""Write the 'Flow kit' (release notes) for an episode: each scene's image and a ready prompt.

python -m bot.flow_kit <episode.json> <repo> > notes.md
"""
import json
import sys
from pathlib import Path

ep = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
repo, eid = sys.argv[2], ep["id"]
base = f"https://github.com/{repo}/releases/download/work-{eid}"
print(f"## {ep.get('title_en', eid)} ({eid}): Google Flow kit\n")
print(f"Preview: [{f'preview-{eid}.mp4'}]({base}/preview-{eid}.mp4)\n")
print("In **Google Flow**: New project → **Frames to Video** → model **Veo 3.1 Lite**, **9:16**, **8s**. "
      "Upload the scene image, paste the prompt, generate, download. Rename each clip exactly as shown, then on "
      "**this release page** click the ✏️ **Edit** button, drag the clips into *Attach binaries*, and click "
      "**Update release**. The reel rebuilds by itself in ~5 minutes. 50 free credits = 5 clips a day.\n")
for i, seg in enumerate(ep["segments"]):
    motion = seg.get("motion") or seg.get("image", "")
    prompt = (f"{motion}. Cinematic smooth camera movement, classical Indian mythological painting style, "
              f"divine glowing light, rich colour. No text.")
    print(f"### Scene {i + 1} → upload as `{eid}-scene{i + 1}.mp4`")
    print(f"![scene {i + 1}]({base}/img{i}.jpg)\n")
    print(f"[Download image]({base}/img{i}.jpg)\n")
    print("```\n" + prompt + "\n```\n")
