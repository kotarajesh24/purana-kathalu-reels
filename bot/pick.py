"""Episode selection shared by the workflows.

python -m bot.pick next          -> today's episode if unposted, else the oldest unposted
python -m bot.pick upcoming N    -> up to N unposted episodes dated today or later (IST), oldest first
"""
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def unposted():
    pf = ROOT / "data" / "posted.json"
    posted = {p["id"] for p in json.loads(pf.read_text())} if pf.exists() else set()
    return [f for f in sorted((ROOT / "episodes").glob("*.json")) if f.stem not in posted]


def today():
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).date().isoformat()


if __name__ == "__main__":
    eps = unposted()
    rel = lambda f: str(f.relative_to(ROOT))
    if sys.argv[1] == "next":
        t = [f for f in eps if f.stem == today()]
        print(rel(t[0]) if t else (rel(eps[0]) if eps else ""))
    else:
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 3
        up = [f for f in eps if f.stem >= today()] or eps[:1]
        print(" ".join(rel(f) for f in up[:n]))
