"""Minimal client for the official Instagram API (Instagram Login). Free to use."""
import json
import os
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
BASE = f"https://graph.instagram.com/{CFG.get('graph_api_version', 'v25.0')}"


class IGError(RuntimeError):
    pass


def token():
    t = os.environ.get("IG_ACCESS_TOKEN")
    if not t:
        raise IGError("IG_ACCESS_TOKEN is not set (add it as a GitHub Actions secret)")
    return t


def call(method, path, **params):
    params["access_token"] = token()
    url = path if path.startswith("http") else f"{BASE}/{path.lstrip('/')}"
    for attempt in range(3):
        r = requests.request(method, url, params=params if method == "GET" else None,
                             data=params if method != "GET" else None, timeout=60)
        try:
            body = r.json()
        except ValueError:
            body = {"raw": r.text[:500]}
        if r.ok and "error" not in body:
            return body
        err = body.get("error", body)
        # transient errors: retry
        if r.status_code >= 500 or (isinstance(err, dict) and err.get("is_transient")):
            time.sleep(5 * (attempt + 1))
            continue
        raise IGError(json.dumps(err, ensure_ascii=False))
    raise IGError(f"{method} {path} failed after retries")


def user_id():
    return os.environ.get("IG_USER_ID") or str(call("GET", "me", fields="user_id,username")["user_id"])
