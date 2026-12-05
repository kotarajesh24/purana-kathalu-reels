"""Extend the long-lived Instagram token (valid 60 days) before it expires.

Prints the new token to stdout; the workflow masks it and stores it as a secret.
"""
import requests

from .ig import token

r = requests.get("https://graph.instagram.com/refresh_access_token",
                 params={"grant_type": "ig_refresh_token", "access_token": token()}, timeout=60)
body = r.json()
if "access_token" not in body:
    raise SystemExit(f"refresh failed: {body}")
print(body["access_token"])
