"""Free AI image generation with graceful fallbacks.

Order: Cloudflare Workers AI (free daily allowance, needs free account)
       -> Pollinations (free, no key)
       -> procedural art drawn locally (always works)
"""
import base64
import io
import math
import os
import random
import time
import urllib.parse

from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920

STYLE = (
    "Highly detailed epic digital painting in classical Indian mythological art style, Raja Ravi Varma "
    "realism blended with modern cinematic concept art, dramatic volumetric lighting, rich jewel tones of "
    "saffron, gold, deep blue and crimson, intricate ornaments and textures, expressive faces, sharp focus, "
    "masterpiece quality, vertical 9:16 composition, reverent and respectful depiction, no text, no watermark"
)
# Bump when the style or model changes, so cached images get regenerated.
IMAGE_VERSION = "v2-klein9b"
CF_MODELS = ["@cf/black-forest-labs/flux-2-klein-9b", "@cf/black-forest-labs/flux-2-klein-4b",
             "@cf/black-forest-labs/flux-1-schnell"]


def image_key(prompt):
    import hashlib
    return hashlib.sha1(f"{IMAGE_VERSION}|{prompt}|{STYLE}".encode()).hexdigest()[:12]


def _cover(img, w=W, h=H):
    img = img.convert("RGB")
    s = max(w / img.width, h / img.height)
    img = img.resize((math.ceil(img.width * s), math.ceil(img.height * s)), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def _cloudflare(prompt, seed):
    """Try Cloudflare's best free-tier image models in order; returns (image, model) or None."""
    import requests
    acct, token = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not (acct and token):
        return None
    last = None
    for model in CF_MODELS:
        url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}"
        hdr = {"Authorization": f"Bearer {token}"}
        try:
            if "flux-2" in model:  # multipart form, supports vertical sizes
                r = requests.post(url, headers=hdr, timeout=180, files={
                    "prompt": (None, prompt[:2000]), "width": (None, "1088"),
                    "height": (None, "1920"), "seed": (None, str(seed))})
            else:  # flux-1-schnell: square only
                r = requests.post(url, headers=hdr, json={"prompt": prompt[:2000], "steps": 8, "seed": seed}, timeout=120)
            if r.headers.get("content-type", "").startswith("image"):
                return Image.open(io.BytesIO(r.content)), model
            body = r.json()
            img = (body.get("result") or {}).get("image") if isinstance(body, dict) else None
            if r.ok and img:
                return Image.open(io.BytesIO(base64.b64decode(img))), model
            last = f"{model}: {r.status_code} {str(body)[:200]}"
        except Exception as e:
            last = f"{model}: {e}"
        _note("cloudflare", last)
    return None


def _pollinations(prompt, seed):
    import requests
    q = urllib.parse.quote(prompt[:900])
    url = f"https://image.pollinations.ai/prompt/{q}?width=1080&height=1920&nologo=true&model=flux&seed={seed}"
    headers = {}
    if os.environ.get("POLLINATIONS_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["POLLINATIONS_TOKEN"]
    r = requests.get(url, headers=headers, timeout=180)
    r.raise_for_status()
    if not r.headers.get("content-type", "").startswith("image"):
        raise RuntimeError("non-image response")
    return Image.open(io.BytesIO(r.content))


PALETTES = [
    [(18, 10, 40), (120, 30, 60), (240, 140, 30), (255, 215, 120)],   # dusk saffron
    [(5, 15, 45), (20, 60, 120), (200, 150, 40), (255, 230, 160)],    # krishna blue
    [(30, 5, 5), (120, 20, 10), (230, 90, 20), (255, 200, 90)],       # fire / yajna
    [(5, 25, 25), (10, 80, 70), (190, 160, 60), (240, 230, 170)],     # forest ashram
]


def procedural(seed, palette=None):
    """Mandala-and-light-rays artwork drawn with Pillow."""
    rnd = random.Random(seed)
    pal = palette or PALETTES[seed % len(PALETTES)]
    img = Image.new("RGB", (W, H))
    px = img.load()
    cx, cy = W / 2, H * 0.42
    maxr = math.hypot(W, H) / 1.6
    for y in range(0, H, 2):
        for x in range(0, W, 2):
            d = min(1, math.hypot(x - cx, y - cy) / maxr)
            t = 1 - d
            if t < 0.5:
                a, b, k = pal[0], pal[1], t / 0.5
            elif t < 0.85:
                a, b, k = pal[1], pal[2], (t - 0.5) / 0.35
            else:
                a, b, k = pal[2], pal[3], (t - 0.85) / 0.15
            c = tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))
            px[x, y] = c
            if x + 1 < W: px[x + 1, y] = c
            if y + 1 < H:
                px[x, y + 1] = c
                if x + 1 < W: px[x + 1, y + 1] = c
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    gold = pal[3] + (0,)
    # light rays
    for i in range(36):
        ang = i * math.pi / 18 + rnd.uniform(-0.03, 0.03)
        x2, y2 = cx + math.cos(ang) * 2000, cy + math.sin(ang) * 2000
        d.polygon([(cx, cy), (x2 - 40, y2), (x2 + 40, y2)], fill=gold[:3] + (18,))
    # mandala rings
    for ring in range(1, 9):
        r = ring * 58
        petals = 8 + ring * 4
        alpha = max(30, 150 - ring * 14)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=gold[:3] + (alpha,), width=3)
        for p in range(petals):
            a = 2 * math.pi * p / petals
            px_, py_ = cx + math.cos(a) * r, cy + math.sin(a) * r
            s = 10 + ring * 2
            d.ellipse([px_ - s, py_ - s / 2.2, px_ + s, py_ + s / 2.2], outline=gold[:3] + (alpha,), width=2)
    # floating diyas / sparks
    for _ in range(140):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        s = rnd.uniform(1.5, 5)
        d.ellipse([x - s, y - s, x + s, y + s], fill=gold[:3] + (rnd.randint(60, 200),))
    over = over.filter(ImageFilter.GaussianBlur(1.2))
    img = Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")
    return img


_last_pollinations = [0.0]
ERRORS = []  # short, secret-free reasons, surfaced in the render meta for debugging


def _note(name, e):
    msg = str(e)
    for k in ("CF_API_TOKEN", "POLLINATIONS_TOKEN"):
        if os.environ.get(k):
            msg = msg.replace(os.environ[k], "***")
    ERRORS.append(f"{name}: {msg[:160]}")
    print(f"  {name} failed: {msg[:300]}")


def get_image(prompt, out_path, seed=0, allow_online=True):
    """Save a 1080x1920 JPEG to out_path. Returns the source used."""
    full = f"{prompt}. {STYLE}"
    if allow_online:
        got = _cloudflare(full, seed)
        if got is not None:
            _cover(got[0]).save(out_path, quality=94)
            return "cloudflare:" + got[1].rsplit("/", 1)[-1]
        for attempt in range(4):
            # anonymous Pollinations allows roughly one image every ~15 s
            wait = 18 - (time.time() - _last_pollinations[0])
            if wait > 0:
                time.sleep(wait)
            try:
                im = _pollinations(full, seed + attempt)
                _last_pollinations[0] = time.time()
                _cover(im).save(out_path, quality=93)
                return "pollinations"
            except Exception as e:
                _last_pollinations[0] = time.time()
                _note("pollinations", e)
                time.sleep(10 * (attempt + 1))
    procedural(seed).save(out_path, quality=93)
    return "procedural"
