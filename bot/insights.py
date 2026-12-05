"""Pull performance numbers for recent reels so the daily Claude run can learn from them.

Writes data/insights.json (per-reel metrics) and appends to data/followers.json.
"""
import datetime as dt
import json

from .ig import ROOT, IGError, call, user_id

METRICS = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions",
           "ig_reels_avg_watch_time", "ig_reels_video_view_total_time"]


def media_metrics(media_id):
    out = {}
    try:
        data = call("GET", f"{media_id}/insights", metric=",".join(METRICS))["data"]
        return {m["name"]: m["values"][0]["value"] for m in data}
    except IGError:
        pass  # one metric unsupported: fall back to one-by-one
    for m in METRICS:
        try:
            d = call("GET", f"{media_id}/insights", metric=m)["data"]
            out[m] = d[0]["values"][0]["value"]
        except (IGError, KeyError, IndexError):
            pass
    return out


def main():
    posted_f = ROOT / "data" / "posted.json"
    posted = json.loads(posted_f.read_text()) if posted_f.exists() else []
    now = dt.datetime.now(dt.timezone.utc)
    rows = []
    for p in posted[-45:]:
        age_h = (now - dt.datetime.fromisoformat(p["posted_at"])).total_seconds() / 3600
        m = media_metrics(p["media_id"])
        if "ig_reels_avg_watch_time" in m:
            m["avg_watch_sec"] = round(m.pop("ig_reels_avg_watch_time") / 1000, 1)
        m.pop("ig_reels_video_view_total_time", None)
        rows.append({"id": p["id"], "title": p.get("title"), "title_en": p.get("title_en"),
                     "age_hours": round(age_h), **m})
    (ROOT / "data" / "insights.json").write_text(json.dumps(
        {"updated": now.isoformat(timespec="seconds"), "reels": rows}, ensure_ascii=False, indent=2))
    try:
        acct = call("GET", user_id(), fields="username,followers_count,media_count")
        ff = ROOT / "data" / "followers.json"
        hist = json.loads(ff.read_text()) if ff.exists() else []
        hist.append({"date": now.date().isoformat(), "followers": acct.get("followers_count"),
                     "media": acct.get("media_count")})
        ff.write_text(json.dumps(hist[-120:], indent=2))
        print(f"@{acct.get('username')}: {acct.get('followers_count')} followers")
    except IGError as e:
        print(f"account fields unavailable: {e}")
    print(f"insights updated for {len(rows)} reels")


if __name__ == "__main__":
    main()
