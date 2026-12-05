"""Publish a rendered reel to Instagram.

Usage: python -m bot.publish <episode.json> --url <public mp4 url> [--url <fallback>] [--dry-run]

Instagram Login apps must give Meta a public video URL; Meta downloads it.
Several candidate URLs can be given; the next one is tried if Meta can't fetch one.
"""
import argparse
import datetime as dt
import json
import time
from pathlib import Path

from .ig import CFG, ROOT, IGError, call, user_id

POSTED = ROOT / "data" / "posted.json"


def build_caption(ep):
    tags = ep.get("hashtags", [])[:30]
    parts = [ep.get("caption", ep.get("title", "")).strip()]
    if CFG.get("ai_disclosure"):
        parts.append(CFG["ai_disclosure"])
    if tags:
        parts.append(" ".join(tags))
    return "\n\n".join(p for p in parts if p)[:2200]


def create_container(ig, url, caption):
    base = dict(media_type="REELS", video_url=url, caption=caption, share_to_feed="true", thumb_offset="1200")
    try:
        return call("POST", f"{ig}/media", is_ai_generated="true", **base)["id"]
    except IGError as e:
        if "is_ai_generated" in str(e):
            print("  is_ai_generated not accepted by this API version; retrying without it")
            return call("POST", f"{ig}/media", **base)["id"]
        raise


def wait_ready(cid, timeout=900):
    start = time.time()
    while time.time() - start < timeout:
        st = call("GET", cid, fields="status_code,status")
        code = st.get("status_code")
        print(f"  container {cid}: {code}")
        if code in ("FINISHED", "PUBLISHED"):
            return True
        if code in ("ERROR", "EXPIRED"):
            print(f"  status detail: {st.get('status')}")
            return False
        time.sleep(15)
    return False


def publish(ep_path, urls, dry_run=False):
    ep = json.loads(Path(ep_path).read_text(encoding="utf-8"))
    caption = build_caption(ep)
    posted = json.loads(POSTED.read_text()) if POSTED.exists() else []
    if any(p["id"] == ep["id"] for p in posted):
        print(f"{ep['id']} already posted; skipping")
        return None
    if dry_run:
        print("DRY RUN\n--- caption ---\n" + caption + "\n--- urls ---\n" + "\n".join(urls))
        return None
    ig = user_id()
    for url in urls:
        print(f"trying video url: {url[:90]}")
        try:
            cid = create_container(ig, url, caption)
        except IGError as e:
            print(f"  container creation failed: {e}")
            continue
        if not wait_ready(cid):
            continue
        media_id = call("POST", f"{ig}/media_publish", creation_id=cid)["id"]
        link = call("GET", media_id, fields="permalink").get("permalink")
        posted.append({"id": ep["id"], "title": ep.get("title"), "title_en": ep.get("title_en"),
                       "media_id": media_id, "permalink": link,
                       "posted_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
        POSTED.parent.mkdir(exist_ok=True)
        POSTED.write_text(json.dumps(posted, ensure_ascii=False, indent=2))
        print(f"PUBLISHED {link}")
        return link
    raise SystemExit("Could not publish with any of the video URLs")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--url", action="append", default=[])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    publish(a.episode, [u for u in a.url if u], a.dry_run)
