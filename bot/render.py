"""Render one episode JSON into a 1080x1920 Instagram reel.

Usage:  python -m bot.render episodes/2026-12-07.json [--offline]
Output: out/<id>.mp4 (+ out/<id>.meta.json)
"""
import argparse
import json
import re
import shutil
import zlib
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import images, music, tts

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
W, H, FPS = 1080, 1920, 30
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")


def _check_shaping():
    from PIL import features
    if not features.check("raqm"):
        raise SystemExit("Pillow lacks libraqm: Telugu text would render broken. Install libraqm0.")


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size, layout_engine=ImageFont.Layout.RAQM)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(" ".join(map(str, cmd)))
        print(r.stderr[-3000:])
        raise SystemExit("ffmpeg failed")


WORD_GAP = 0.32  # extra space between words, as a fraction of font size


def line_width(draw, words, fnt):
    gap = fnt.size * WORD_GAP
    return sum(draw.textlength(w, font=fnt) for w in words) + gap * (len(words) - 1)


def wrap(draw, text, fnt, max_w):
    lines, cur = [], []
    for w in text.split():
        if cur and line_width(draw, cur + [w], fnt) > max_w:
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def chunks(text, max_chars=24, max_words=4):
    """Split narration into short caption chunks, keeping sentence breaks."""
    out = []
    for sent in re.split(r"(?<=[.!?।])\s+", text.strip()):
        cur = []
        for w in sent.split():
            if cur and (len(" ".join(cur + [w])) > max_chars or len(cur) >= max_words):
                out.append(" ".join(cur))
                cur = []
            cur.append(w)
        if cur:
            out.append(" ".join(cur))
    return out or [text]


def text_block(draw, lines, fnt, cy, fill, stroke=7, gap=18):
    """Draw word-lists centred around cy, each word separately for clean spacing."""
    asc, desc = fnt.getmetrics()
    lh = asc + desc + stroke * 2
    total = lh * len(lines) + gap * (len(lines) - 1)
    y = cy - total / 2
    for words in lines:
        x = (W - line_width(draw, words, fnt)) / 2
        for w in words:
            draw.text((x, y), w, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=(10, 5, 0))
            x += draw.textlength(w, font=fnt) + fnt.size * WORD_GAP
        y += lh + gap
    return y


def static_frame(cfg, title=None, part=None):
    """Brand pill on top, legibility gradient at bottom, optional big title."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # bottom & top gradients
    for y in range(H):
        a = 0
        if y > H * 0.52:
            a = int(215 * ((y - H * 0.52) / (H * 0.48)) ** 1.3)
        elif y < 260:
            a = int(140 * (1 - y / 260))
        if a:
            d.line([(0, y), (W, y)], fill=(0, 0, 0, a))
    # brand pill
    bf = font("Ramabhadra-Regular.ttf", 44)
    brand = cfg.get("brand_te", "")
    if brand:
        tw = d.textlength(brand, font=bf)
        x0 = (W - tw) / 2 - 34
        d.rounded_rectangle([x0, 92, x0 + tw + 68, 172], radius=40, fill=(120, 30, 10, 200), outline=(255, 200, 90, 255), width=3)
        d.text(((W - tw) / 2, 100), brand, font=bf, fill=(255, 232, 170))
    if title:
        tf = font("Ramabhadra-Regular.ttf", 118)
        bottom = text_block(d, wrap(d, title, tf, 940), tf, H * 0.30, (255, 214, 102), stroke=10)
        if part:
            pf = font("Ramabhadra-Regular.ttf", 58)
            text_block(d, [part.split()], pf, bottom + 40, (255, 255, 255), stroke=6)
    return im


def caption_png(text, path):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = font("Ramabhadra-Regular.ttf", 86)
    lines = wrap(d, EMOJI.sub("", text).strip(), f, 940)
    text_block(d, lines, f, H * 0.74, (255, 246, 222))
    im.save(path)


def render_scene(i, seg, cfg, work, dur, audio, zoom_in):
    img = work / f"img{i}.jpg"
    static = work / f"static{i}.png"
    static_frame(cfg, seg.get("_title"), seg.get("_part")).save(static)
    parts = chunks(seg["show"])
    weights = [max(4, len(p)) for p in parts]
    s0, s1 = seg.get("speech_start"), seg.get("speech_end")
    if s0 is not None and s1 is not None and 0 <= s0 < s1 <= dur:
        speech, t0 = s1 - s0, s0          # captions follow the line as Flow speaks it
    else:
        speech, t0 = max(0.5, dur - 0.45), 0.15
    t, cmd_in, filt = t0, [], []
    pngs = []
    for k, (p, wgt) in enumerate(zip(parts, weights)):
        span = speech * wgt / sum(weights)
        png = work / f"cap{i}_{k}.png"
        caption_png(p, png)
        end = dur if k == len(parts) - 1 else t + span
        pngs.append((png, t, end))
        t += span
    n = int(round(dur * FPS))
    z = f"1.0+0.12*on/{n}" if zoom_in else f"1.12-0.12*on/{n}"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(img), "-i", str(static)]
    for png, _, _ in pngs:
        cmd += ["-i", str(png)]
    cmd += ["-i", str(audio)]
    a_idx = 2 + len(pngs)
    clip = work / f"clip{i}.mp4"
    if clip.exists() and clip.stat().st_size > 10000:
        clen = tts.duration(clip)
        slow = max(1.0, min(1.6, dur / clen))  # stretch short clips a little, then hold the last frame
        cmd[cmd.index(str(img))] = str(clip)
        filt.append(f"[0:v]setpts=PTS*{slow:.3f},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={W}:{H},unsharp=5:5:0.5,fps={FPS},tpad=stop_mode=clone:stop_duration={dur:.3f},trim=0:{dur:.3f},setpts=PTS-STARTPTS[bg]")
    else:
        filt.append(f"[0:v]scale=1620:2880,zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS}[bg]")
    filt.append("[bg][1:v]overlay=0:0[s0]")
    last = "s0"
    for k, (_, a, b) in enumerate(pngs):
        filt.append(f"[{last}][{k + 2}:v]overlay=0:0:enable='gte(t,{a:.3f})*lt(t,{b:.3f})'[s{k + 1}]")
        last = f"s{k + 1}"
    filt.append(f"[{last}]format=yuv420p[v]")
    filt.append(f"[{a_idx}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.3f}[a]")
    out = work / f"scene{i:02d}.mp4"
    cmd += ["-filter_complex", ";".join(filt), "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(out)]
    run(cmd)
    return out


XF = 0.35  # crossfade seconds between scenes
MANUAL = ROOT / "manual_clips"


def manual_clip(eid, i):
    """Clips made by hand (e.g. Google Flow) are uploaded as manual_clips/<id>-scene<N>.mp4 (N from 1)."""
    for ext in ("mp4", "MP4", "mov", "MOV"):
        f = MANUAL / f"{eid}-scene{i + 1}.{ext}"
        if f.exists():
            return f
    return None


def import_manual_clips(eid, work, n):
    used = []
    for i in range(n):
        f = manual_clip(eid, i)
        if f:
            shutil.copy(f, work / f"clip{i}.mp4")
            used.append(i + 1)
    if used:
        print(f"using hand-made clips for scenes {used}")
    return used


def crossfade_join(files, durs, out):
    """Dissolve between scenes (video xfade + audio acrossfade), fade in/out at the ends,
    and a light cinematic grade."""
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for f in files:
        cmd += ["-i", str(f)]
    fl, v, a, t = [], "0:v", "0:a", durs[0]
    for k in range(1, len(files)):
        off = t - XF
        fl.append(f"[{v}][{k}:v]xfade=transition=fade:duration={XF}:offset={off:.3f}[v{k}]")
        fl.append(f"[{a}][{k}:a]acrossfade=d={XF}:c1=tri:c2=tri[a{k}]")
        v, a = f"v{k}", f"a{k}"
        t = off + durs[k]
    fl.append(f"[{v}]eq=contrast=1.05:saturation=1.10:gamma=0.98,vignette=angle=PI/6,"
              f"fade=t=in:st=0:d=0.3,fade=t=out:st={t - 0.4:.3f}:d=0.4,format=yuv420p[vout]")
    cmd += ["-filter_complex", ";".join(fl), "-map", "[vout]", "-map", f"[{a}]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(out)]
    run(cmd)


def segments(ep, cfg):
    segs = [dict(s) for s in ep["segments"]]
    segs[0]["_title"] = ep.get("title")
    segs[0]["_part"] = ep.get("subtitle")
    if cfg.get("audio_source", "tts") != "flow":
        segs.append({"say": cfg["cta_te"], "image": None, "seed": 999})
    for s in segs:
        s.setdefault("show", s["say"])
    return segs


def prepare_assets(ep, cfg, work, offline):
    """Images + voice for every segment. Cached: existing files are reused."""
    eid = ep["id"]
    voice = ep.get("voice") or cfg.get("voice", "te-IN-MohanNeural")
    mf = work / "assets.json"
    assets = json.loads(mf.read_text()) if mf.exists() else {}
    segs = segments(ep, cfg)
    for i, s in enumerate(segs):
        key = str(i)
        a = assets.get(key, {})
        img = work / f"img{i}.jpg"
        # regenerate when it was placeholder art, or the prompt / style / model changed
        ikey = images.image_key(s["image"]) if s.get("image") else None
        # regenerate only when it was placeholder art with online images allowed, or the prompt changed
        online = cfg.get("image_source", "auto") != "manual"
        retry_art = not offline and ((online and a.get("image_src") == "procedural")
                                     or (ikey and a.get("image_key") != ikey))
        if retry_art:
            (work / f"clip{i}.mp4").unlink(missing_ok=True)
        if not img.exists() or retry_art or not s.get("image"):
            if s.get("image"):
                seed = int(s.get("seed", zlib.crc32(eid.encode()) % 10000 + i))
                images.ERRORS.clear()
                a["image_src"] = images.get_image(s["image"], img, seed=seed,
                                                     allow_online=not offline and online)
                a["image_errors"] = sorted(set(images.ERRORS))[:3]
                a["image_key"] = ikey
            else:
                # outro: reuse the first scene's art so the ending matches the hook
                shutil.copy(work / "img0.jpg", img)  # refreshed each run below
                a["image_src"] = "reuse"
        flow_clip = manual_clip(eid, i) if cfg.get("audio_source", "tts") == "flow" else None
        if flow_clip:
            wav = work / f"voice{i}.wav"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(flow_clip), "-vn", "-ac", "2",
                            "-ar", "48000", str(wav)], check=False)
            if wav.exists() and wav.stat().st_size > 1000:
                a.update(audio=wav.name, seconds=max(0.5, tts.duration(flow_clip) - 0.45),
                         voice_ok=True, voice="flow")
                assets[str(i)] = a
                print(f"segment {i + 1}/{len(segs)}: Flow clip audio used")
                mf.write_text(json.dumps(assets, indent=2))
                continue
            print(f"  segment {i + 1}: clip has no audio track; using the narration voice instead")
        audio = Path(a["audio"]) if a.get("audio") else None
        if not (audio and (work / audio.name).exists() and a.get("voice_ok") and a.get("voice") == voice):
            text = EMOJI.sub("", s["say"])
            if offline:
                f = work / f"voice{i}.wav"
                a["seconds"], a["voice_ok"] = tts.silent(tts.estimate(text), f), False
            else:
                f, a["seconds"], a["voice_ok"] = tts.synth(text, voice, work / f"voice{i}.mp3",
                                                         rate=cfg.get("voice_rate", "+0%"),
                                                         length_scale=cfg.get("piper_length_scale", 1.0))
            a["audio"] = Path(f).name
            a["voice"] = voice
        assets[str(i)] = a
        print(f"segment {i + 1}/{len(segs)}: image={a.get('image_src')} voice_ok={a['voice_ok']}")
        mf.write_text(json.dumps(assets, indent=2))
    return segs, assets


def render(ep_path, offline=False, out_dir=None, stage="all", require_voice=False):
    _check_shaping()
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    ep = json.loads(Path(ep_path).read_text(encoding="utf-8"))
    eid = ep["id"]
    out_dir = Path(out_dir or ROOT / "out")
    work = out_dir / f"work_{eid}"
    work.mkdir(parents=True, exist_ok=True)

    segs, assets = prepare_assets(ep, cfg, work, offline)
    voice_ok = all(assets[str(i)]["voice_ok"] for i in range(len(segs)))
    if stage == "assets":
        return work
    if require_voice and not voice_ok:
        raise SystemExit("Voiceover failed for at least one segment; refusing to make a silent reel.")

    manual = import_manual_clips(eid, work, len(segs))
    last = len(segs) - 1
    if (work / "clip0.mp4").exists() and not (work / f"clip{last}.mp4").exists():
        shutil.copy(work / "clip0.mp4", work / f"clip{last}.mp4")  # outro echoes the opening shot
    files, durs = [], []
    for i, s in enumerate(segs):
        a = assets[str(i)]
        dur = a["seconds"] + 0.45
        clip = work / f"clip{i}.mp4"
        if clip.exists() and clip.stat().st_size > 10000 and i < len(segs) - 1:
            dur = max(dur, min(tts.duration(clip), 9.0))  # let a hand-made clip play out in full
        durs.append(dur)
        files.append(render_scene(i, s, cfg, work, dur, work / a["audio"], zoom_in=(i % 2 == 0)))

    joined = work / "joined.mp4"
    crossfade_join(files, durs, joined)
    total = tts.duration(joined)
    bgm = music.tanpura(total, work / "music.wav", seed=zlib.crc32(eid.encode()) % 100)
    final = out_dir / f"{eid}.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(joined), "-i", str(bgm), "-filter_complex",
         f"[0:a]loudnorm=I=-15:TP=-1.5:LRA=11[v];[1:a]volume={0.10 if cfg.get('audio_source') == 'flow' else 0.20}[m];[v][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", str(final)])
    meta = {"id": eid, "duration": round(total, 2), "voice_ok": voice_ok,
            "images": [assets[str(i)].get("image_src") for i in range(len(segs))],
            "ai_clips": sum((work / f"clip{i}.mp4").exists() for i in range(len(segs))),
            "voice": cfg.get("voice"),
            "manual_clips": len(manual),
            "image_keys": [assets[str(i)].get("image_key") for i in range(len(segs))],
            "veo_clips": len(json.loads((work / "veo.json").read_text()).get("clips", {})) if (work / "veo.json").exists() else 0,
            "image_errors": sorted({e for i in range(len(segs)) for e in assets[str(i)].get("image_errors", [])})[:6]}
    ks = work / "kaggle_status.json"
    if ks.exists():
        meta["kaggle"] = json.loads(ks.read_text())
    (out_dir / f"{eid}.meta.json").write_text(json.dumps(meta, indent=2))
    print(f"done: {final} {meta}")
    return final


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--offline", action="store_true", help="no network: procedural art, silent voice")
    ap.add_argument("--out", default=None)
    ap.add_argument("--stage", choices=["assets", "all"], default="all")
    ap.add_argument("--require-voice", action="store_true")
    a = ap.parse_args()
    render(a.episode, offline=a.offline, out_dir=a.out, stage=a.stage, require_voice=a.require_voice)
