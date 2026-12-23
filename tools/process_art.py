#!/usr/bin/env python3
"""Process ComfyUI raw art into exact-size game-ready RGBA sprites.

Pipeline: chroma-key magenta -> despill -> remove small components/shadows ->
trim -> aspect-preserving downscale (premultiplied LANCZOS) -> hard alpha ->
place bottom-center on the exact target canvas -> RGBA PNG.

Also builds the 128x128 terrain atlas, the coin popup, the sprite manifest,
and art/processed/contact_sheet.png for visual QA.

Run with the ComfyUI venv python:
  /Users/maxiongmiao/ComfyUI-Installs/ComfyUI/ComfyUI/.venv/bin/python tools/process_art.py
"""
import json
import os
import argparse
from datetime import datetime, timezone
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "art", "raw")
SPR = os.path.join(ROOT, "assets", "sprites")
TIL = os.path.join(ROOT, "assets", "tiles")
PROC = os.path.join(ROOT, "art", "processed")

LANCZOS = Image.Resampling.LANCZOS
NEAREST = Image.Resampling.NEAREST

FONT_PATH = os.path.join(ROOT, "assets", "fonts", "PressStart2P-Regular.ttf")

# id -> (output path, (w, h), mode, raw name, processing options)
# The hero sprites are NOT built here: tools/build_hero_from_video.py builds
# them from the original explorer anchor frame and one H3-Max walk video, so
# this script must never overwrite them. They stay listed in the manifest.
HERO_ASSETS = {
    "assets/sprites/player_walk.png": (768, 112),
    "assets/sprites/player_idle.png": (64, 112),
    "assets/sprites/player_jump.png": (64, 112),
    "assets/sprites/player_hurt.png": (64, 112),
}

# Same for the enemy walk sheets: tools/build_enemy_from_video.py builds them
# from the enemy anchor frames and one H3-Max walk video each, so this script
# must never overwrite them. They stay listed in the manifest.
ENEMY_ASSETS = {
    "assets/sprites/goomba_walk.png": (768, 101),
    "assets/sprites/koopa_walk.png": (768, 134),
}

# mode: "sprite" (trim/fit/bottom), "tile" (center-square/fill 64), "scene" (plain resize),
#       "strip" (multi-frame strip), "atlas"
TARGETS = [
    ("goomba", "assets/sprites/goomba.png", (96, 96), "sprite",
     "goomba_raw.png", {}),
    ("koopa", "assets/sprites/koopa.png", (96, 128), "sprite",
     "koopa_raw.png", {}),
    ("coin", "assets/sprites/coin.png", (48, 64), "sprite",
     "coin_raw.png", {}),
    ("mushroom", "assets/sprites/mushroom.png", (64, 64), "sprite",
     "mushroom_raw.png", {}),
    ("block_question", "assets/sprites/block_question.png", (64, 64), "sprite",
     "question_block_raw.png", {}),
    ("block_brick", "assets/sprites/block_brick.png", (64, 64), "sprite",
     "brick_block_raw.png", {}),
    ("block_used", "assets/sprites/block_used.png", (64, 64), "sprite",
     "used_block_raw.png", {}),
    ("pipe", "assets/sprites/pipe.png", (128, 192), "sprite",
     "pipe_raw.png", {}),
    ("flag", "assets/sprites/flag.png", (96, 72), "sprite",
     "flag_raw.png", {}),
    ("castle", "assets/sprites/castle.png", (384, 320), "sprite",
     "castle_raw.png", {}),
    ("cloud", "assets/sprites/cloud.png", (256, 128), "sprite",
     "cloud_raw.png", {}),
    ("hill", "assets/sprites/hill.png", (512, 256), "sprite",
     "hill_raw.png", {}),
    ("bush", "assets/sprites/bush.png", (256, 128), "sprite",
     "bush_raw.png", {}),
    ("atlas_terrain", "assets/tiles/atlas_terrain.png", (128, 128), "atlas",
     None, {"tiles": ["tile_grass_raw.png", "tile_dirt_raw.png",
                      "tile_brick_raw.png", "tile_stone_raw.png"]}),
    ("title_bg", "assets/sprites/title_bg.png", (1920, 1080), "scene",
     "title_bg_raw.png", {}),
    ("coin_popup", "assets/sprites/coin_popup.png", (32, 48), "sprite",
     "coin_raw.png", {}),
]


# ---------------------------------------------------------------- basic utils
def load_rgba(path):
    return Image.open(path).convert("RGBA")


def to_arr(im):
    return np.asarray(im).astype(np.int16)


def key_magenta(im):
    """Key pure + near magenta, then despill the magenta cast."""
    a = to_arr(im)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    bg = (R > 150) & (B > 150) & (G < 125) & (((R + B) // 2 - G) > 55)
    # despill: remove the magenta component where both R and B exceed G
    m = np.clip(np.minimum(R - G, B - G), 0, 255)
    a[..., 0] = R - m
    a[..., 2] = B - m
    a[..., 3] = np.where(bg, 0, a[..., 3])
    # fully transparent pixels carry no color (prevents magenta bleeding)
    a[bg] = 0
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def keep_main_components(im, min_frac=0.01, info=None):
    """Keep the largest alpha component plus components >= min_frac of it."""
    a = to_arr(im)
    mask = a[..., 3] > 0
    if not mask.any():
        if info is not None:
            info["components"] = 0
        return im
    try:
        from scipy import ndimage
        lab, n = ndimage.label(mask)
        sizes = ndimage.sum(mask, lab, index=np.arange(1, n + 1))
    except Exception:
        lab, n, sizes = _bfs_label(mask)
    if n == 0:
        return im
    largest = float(np.max(sizes))
    keep = np.zeros(n + 1, dtype=bool)
    kept = 0
    dropped = 0
    for i in range(1, n + 1):
        if sizes[i - 1] >= max(1.0, largest * min_frac):
            keep[i] = True
            kept += 1
        else:
            dropped += 1
    out = a.copy()
    kept_mask = keep[lab]
    out[..., 3] = np.where(kept_mask, out[..., 3], 0)
    out[~kept_mask] = 0
    if info is not None:
        info["components"] = int(n)
        info["components_kept"] = int(kept)
        info["components_dropped"] = int(dropped)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def _bfs_label(mask):
    """Fallback connected-component labeling (4-connectivity)."""
    h, w = mask.shape
    lab = np.zeros((h, w), dtype=np.int32)
    sizes = []
    cur = 0
    for y in range(h):
        for x in range(w):
            if mask[y, x] and lab[y, x] == 0:
                cur += 1
                q = deque([(y, x)])
                lab[y, x] = cur
                count = 0
                while q:
                    cy, cx = q.popleft()
                    count += 1
                    for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                        if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and lab[ny, nx] == 0:
                            lab[ny, nx] = cur
                            q.append((ny, nx))
                sizes.append(count)
    return lab, cur, sizes


def trim(im):
    bbox = im.getchannel("A").getbbox()
    if not bbox:
        return None
    return im.crop(bbox)


def resize_pm(im, size, resample=LANCZOS):
    """Resize RGBA in premultiplied-alpha space to avoid dark/colored halos."""
    if im.size == size:
        return im.copy()
    a = np.asarray(im).astype(np.float32)
    alpha = a[..., 3:4] / 255.0
    prem = np.concatenate([a[..., :3] * alpha, a[..., 3:4]], axis=2)
    out = np.empty((size[1], size[0], 4), dtype=np.float32)
    for c in range(4):
        ch = Image.fromarray(prem[..., c].astype(np.float32), mode="F")
        out[..., c] = np.asarray(ch.resize(size, resample)).astype(np.float32)
    af = out[..., 3:4] / 255.0
    rgb = np.where(af > 1.0 / 255.0, out[..., :3] / np.maximum(af, 1e-6), 0.0)
    res = np.concatenate([np.clip(rgb, 0, 255), np.clip(out[..., 3:4], 0, 255)], axis=2)
    return Image.fromarray(res.astype(np.uint8))


def despill_arr(a):
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    m = np.clip(np.minimum(R - G, B - G), 0, 255)
    a[..., 0] = R - m
    a[..., 2] = B - m
    return a


def polish(im, hard=True, unsharp=False, white_clear=40):
    """Hard alpha edges + despill, optional light unsharp on opaque interior."""
    a = to_arr(im)
    if hard:
        alpha = a[..., 3]
        a[..., 3] = np.where(alpha >= white_clear, 255, 0)
        a[alpha < white_clear] = 0
    a = despill_arr(a)
    transparent = a[..., 3] == 0
    a[transparent] = 0
    im2 = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if unsharp:
        rgb = im2.convert("RGB").filter(ImageFilter.UnsharpMask(radius=0.8, percent=70, threshold=1))
        rgb = rgb.convert("RGBA")
        rgb.putalpha(im2.getchannel("A"))
        im2 = rgb
    return im2


def place_fit(content, tw, th, anchor="bottom"):
    w, h = content.size
    s = min(tw / w, th / h)
    nw = max(1, min(tw, int(round(w * s))))
    nh = max(1, min(th, int(round(h * s))))
    r = polish(resize_pm(content, (nw, nh)))
    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    x = (tw - nw) // 2
    y = th - nh if anchor == "bottom" else (th - nh) // 2
    canvas.alpha_composite(r, (x, y))
    return canvas


# ---------------------------------------------------------------- asset modes
def make_sprite(raw_path, out_size, info):
    im = load_rgba(raw_path)
    info["raw_size"] = list(im.size)
    im = key_magenta(im)
    im = keep_main_components(im, 0.01, info)
    t = trim(im)
    if t is None:
        raise RuntimeError(f"empty alpha after keying: {raw_path}")
    info["trim_size"] = list(t.size)
    out = place_fit(t, out_size[0], out_size[1], anchor="bottom")
    info["scale"] = round(min(out_size[0] / t.width, out_size[1] / t.height), 4)
    return out


def make_scene(raw_path, out_size, info):
    im = load_rgba(raw_path)
    info["raw_size"] = list(im.size)
    if im.size != out_size:
        im = resize_pm(im, out_size)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.0, percent=45, threshold=2))
    return im.convert("RGBA")


def make_tile(raw_path, out_size, info):
    im = load_rgba(raw_path)
    info["raw_size"] = list(im.size)
    im = key_magenta(im)
    im = keep_main_components(im, 0.01, info)
    t = trim(im)
    if t is None:
        raise RuntimeError(f"empty alpha after keying: {raw_path}")
    # center-square crop so the texture is not distorted
    s = min(t.size)
    left = (t.width - s) // 2
    top = (t.height - s) // 2
    t = t.crop((left, top, left + s, top + s))
    info["trim_size"] = list(t.size)
    r = resize_pm(t, out_size, LANCZOS)
    a = np.asarray(r).astype(np.int16).copy()
    a = despill_arr(a)
    if (a[..., 3] > 0).any():
        opaque = a[..., 3] > 0
        med = np.median(a[opaque][:, :3], axis=0) if opaque.any() else np.array([128, 128, 128])
        holes = ~opaque
        a[holes, :3] = med
    a[..., 3] = 255  # tiles are fully opaque
    r = polish(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), hard=False)
    return r


def frame_runs(alpha_strip, min_gap=3):
    """Find 4 frame column-runs from a keyed multi-frame strip."""
    proj = (np.asarray(alpha_strip) > 0).sum(axis=0)
    cols = np.where(proj > 0)[0]
    if len(cols) == 0:
        return None
    runs = []
    start = prev = cols[0]
    for c in cols[1:]:
        if c - prev > min_gap:
            runs.append((start, prev + 1))
            start = c
        prev = c
    runs.append((start, prev + 1))
    return runs


def make_strip(raw_path, out_size, info, frame_w=64, frame_h=112):
    im = load_rgba(raw_path)
    info["raw_size"] = list(im.size)
    im = key_magenta(im)
    im = keep_main_components(im, 0.01, info)
    bbox = im.getchannel("A").getbbox()
    if not bbox:
        raise RuntimeError(f"empty alpha after keying: {raw_path}")
    im = im.crop(bbox)

    runs = frame_runs(im)
    n = len(runs)
    if n == 4:
        boxes = runs
        info["frame_split"] = "gaps"
    else:
        boxes = []
        cell = im.width / 4.0
        for i in range(4):
            boxes.append((int(round(i * cell)), int(round((i + 1) * cell))))
        info["frame_split"] = f"equal-quarters (found {n} runs)"
    info["frame_runs_px"] = [[int(a), int(b)] for a, b in boxes]

    frames = []
    for (x0, x1) in boxes:
        cell = im.crop((max(0, x0), 0, min(im.width, x1), im.height))
        t = trim(cell)
        if t is None:
            raise RuntimeError(f"empty frame in {raw_path}")
        frames.append(t)
    max_w = max(f.width for f in frames)
    max_h = max(f.height for f in frames)
    # Normalize by content height so the walking hero is exactly as tall as the
    # idle hero (no size popping when the walk animation starts). Frames whose
    # stride is wider than one cell are squeezed horizontally only.
    s = frame_h / max_h
    info["frame_scale"] = round(s, 4)
    info["frame_scale_mode"] = "height"
    info["frame_content"] = [[f.width, f.height] for f in frames]

    canvas = Image.new("RGBA", out_size, (0, 0, 0, 0))
    for i, f in enumerate(frames):
        nw = max(1, int(round(f.width * s)))
        nh = max(1, int(round(f.height * s)))
        if nw > frame_w:
            nw_target = frame_w
            info.setdefault("frame_x_squeeze", []).append(round(frame_w / nw, 3))
        else:
            nw_target = nw
        r = polish(resize_pm(f, (nw_target, nh)))
        nw = nw_target
        x = i * frame_w + (frame_w - nw) // 2
        y = frame_h - nh
        canvas.alpha_composite(r, (x, y))
    return canvas


def make_atlas(tile_paths, out_size, info):
    atlas = Image.new("RGBA", out_size, (0, 0, 0, 0))
    infos = []
    for i, p in enumerate(tile_paths):
        ti = {}
        tile = make_tile(p, (64, 64), ti)
        x = (i % 2) * 64
        y = (i // 2) * 64
        atlas.alpha_composite(tile, (x, y))
        infos.append(ti)
    info["tiles"] = infos
    return atlas


# ---------------------------------------------------------------- QA helpers
def magenta_count(im):
    a = np.asarray(im.convert("RGBA")).astype(np.int16)
    m = (a[..., 0] > 200) & (a[..., 2] > 200) & (a[..., 1] < 60)
    return int(m.sum())


def alpha_coverage(im):
    a = np.asarray(im.getchannel("A"))
    return round(float((a > 0).mean()), 4)


def frame_iou(im, frame_w, frame_h, n=4):
    """IoU of consecutive frame alpha masks; low values = distinct poses."""
    a = np.asarray(im.getchannel("A")) > 0
    masks = [a[:, i * frame_w:(i + 1) * frame_w] for i in range(n)]
    out = []
    for i in range(n - 1):
        inter = np.logical_and(masks[i], masks[i + 1]).sum()
        union = np.logical_or(masks[i], masks[i + 1]).sum()
        out.append(round(float(inter / union), 4) if union else 0.0)
    return out


# ---------------------------------------------------------------- contact sheet
def checkerboard(size, cell=16, c1=(26, 26, 30, 255), c2=(38, 38, 44, 255)):
    im = Image.new("RGBA", size, c1)
    d = ImageDraw.Draw(im)
    for y in range(0, size[1], cell):
        for x in range(0, size[0], cell):
            if ((x // cell) + (y // cell)) % 2:
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=c2)
    return im


def fit_for_sheet(im, box, allow_up=3.0):
    w, h = im.size
    s = min(box[0] / w, box[1] / h, allow_up)
    nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
    rs = NEAREST if s >= 1 else LANCZOS
    return im.resize((nw, nh), rs)


def build_contact_sheet(results):
    items = [(k, v) for k, v in results.items() if k != "title_bg"]
    title = results.get("title_bg")
    cols = 5
    cw, ch = 300, 300
    margin = 24
    header = 44
    rows = (len(items) + cols - 1) // cols
    title_h = 0
    if title:
        title_h = 512
    W = cols * cw + margin * 2
    H = header + rows * ch + title_h + margin
    sheet = checkerboard((W, H))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(FONT_PATH, 12)
        small = ImageFont.truetype(FONT_PATH, 9)
    except Exception:
        font = ImageFont.load_default()
        small = font
    d.text((margin, 14), "SUPER MARIO: PIXEL ADVENTURE  -  PROCESSED ASSET QA", font=font, fill=(255, 230, 120, 255))
    for idx, (key, rec) in enumerate(items):
        im = rec["image"]
        cx = margin + (idx % cols) * cw
        cy = header + (idx // cols) * ch
        thumb = fit_for_sheet(im, (cw - 40, ch - 60))
        px = cx + (cw - thumb.width) // 2
        py = cy + 34 + (ch - 60 - thumb.height) // 2
        # faint frame
        d.rectangle([px - 2, py - 2, px + thumb.width + 1, py + thumb.height + 1], outline=(90, 90, 100, 255))
        sheet.alpha_composite(thumb, (px, py))
        name = os.path.basename(rec["path"])
        d.text((cx + 10, cy + 8), name, font=font, fill=(240, 240, 240, 255))
        d.text((cx + 10, cy + ch - 22), f"{im.width}x{im.height}  {rec['info'].get('mode', '')}",
               font=small, fill=(170, 210, 255, 255))
    if title:
        im = fit_for_sheet(title["image"], (W - 2 * margin - 30, 470), allow_up=1.0)
        ty = header + rows * ch + 8
        d.text((margin, ty), os.path.basename(title["path"]), font=font, fill=(240, 240, 240, 255))
        sheet.alpha_composite(im, (margin + 10, ty + 26))
    return sheet


# ---------------------------------------------------------------- main
def rel(p):
    return os.path.relpath(p, ROOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None,
                    help="comma-separated asset ids to process (default: all)")
    ap.add_argument("--no-sheet", action="store_true")
    args = ap.parse_args()
    only = set(x.strip() for x in args.only.split(",")) if args.only else None

    os.makedirs(SPR, exist_ok=True)
    os.makedirs(TIL, exist_ok=True)
    os.makedirs(PROC, exist_ok=True)

    gen_log = {}
    gl_path = os.path.join(RAW, "generation_log.json")
    if os.path.exists(gl_path):
        with open(gl_path) as f:
            gen_log = json.load(f)

    report = {"generated_at": datetime.now(timezone.utc).isoformat(), "items": []}
    results = {}
    failures = []

    for key, rel_out, size, mode, raw_name, opts in TARGETS:
        if only is not None and key not in only:
            continue
        out_path = os.path.join(ROOT, rel_out)
        info = {"id": key, "mode": mode, "target_size": list(size)}
        raw_path = os.path.join(RAW, raw_name) if raw_name else None
        try:
            if mode == "sprite":
                out = make_sprite(raw_path, size, info)
            elif mode == "scene":
                out = make_scene(raw_path, size, info)
            elif mode == "strip":
                out = make_strip(raw_path, size, info, frame_w=64, frame_h=112)
            elif mode == "atlas":
                files = [os.path.join(RAW, n) for n in opts["tiles"]]
                out = make_atlas(files, size, info)
            else:
                raise ValueError(mode)
            assert out.size == size, f"{key}: {out.size} != {size}"
            out = out.convert("RGBA")
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            out.save(out_path, "PNG", optimize=True)
            mc = magenta_count(out)
            info["magenta_pixels"] = mc
            info["alpha_coverage"] = alpha_coverage(out)
            if mode == "strip":
                info["frame_iou"] = frame_iou(out, 96, 112, 4)
            rec = {"path": out_path, "image": out, "info": info,
                   "bytes": os.path.getsize(out_path)}
            results[key] = rec
            report["items"].append(rec["info"] | {"path": rel_out, "bytes": rec["bytes"]})
            print(f"[ok] {key:16s} {out.size[0]:4d}x{out.size[1]:<4d} "
                  f"{rec['bytes']:7d}B  magenta={mc}  alpha={info['alpha_coverage']}", flush=True)
        except Exception as e:
            failures.append((key, str(e)))
            print(f"[FAIL] {key}: {e}", flush=True)

    # manifest -------------------------------------------------------------
    if only is not None and os.path.exists(os.path.join(SPR, "manifest.json")):
        with open(os.path.join(SPR, "manifest.json")) as f:
            old_manifest = json.load(f)
        old_by_path = {it["path"]: it for it in old_manifest.get("items", [])}
    else:
        old_by_path = {}
    manifest = {"generated_at": report["generated_at"], "items": []}
    for key, rel_out, size, mode, raw_name, opts in TARGETS:
        if only is not None and key not in only:
            if rel_out in old_by_path:
                manifest["items"].append(old_by_path[rel_out])
            continue
        raw_p = os.path.join(RAW, raw_name) if raw_name else None
        gl = gen_log.get(key) or {}
        if key == "coin_popup":  # derived from the coin raw, no separate generation
            gl = gen_log.get("coin") or {}
        if mode == "atlas":
            gl = gen_log.get("tile_grass") or {}
        entry = {
            "path": rel_out,
            "size": list(size),
            "source_prompt": gl.get("prompt"),
            "seed": gl.get("seed"),
            "raw": rel(raw_p) if raw_p else None,
        }
        # the hero sprites come from tools/build_hero_from_video.py (HERO_ASSETS)
        if mode == "atlas":
            entry["raw"] = [rel(os.path.join(RAW, n)) for n in opts["tiles"]]
            entry["source_prompt"] = " || ".join(
                str(gen_log.get(k, {}).get("prompt")) for k in
                ("tile_grass", "tile_dirt", "tile_brick", "tile_stone"))
            entry["seed"] = 1234
        manifest["items"].append(entry)
    hero_path = os.path.join(SPR, "manifest.json")
    hero_entries = {}
    if os.path.exists(hero_path):
        with open(hero_path) as f:
            for it in json.load(f).get("items", []):
                if it.get("path") in HERO_ASSETS:
                    hero_entries[it["path"]] = it
    for path, size in HERO_ASSETS.items():
        manifest["items"].append(hero_entries.get(path) or {
            "path": path,
            "size": list(size),
            "source_prompt": "original 16-bit explorer hero (anchor frame + H3-Max walk video)",
            "builder": "tools/build_hero_from_video.py",
        })
    enemy_entries = {}
    if os.path.exists(hero_path):
        with open(hero_path) as f:
            for it in json.load(f).get("items", []):
                if it.get("path") in ENEMY_ASSETS:
                    enemy_entries[it["path"]] = it
    for path, size in ENEMY_ASSETS.items():
        manifest["items"].append(enemy_entries.get(path) or {
            "path": path,
            "size": list(size),
            "source_prompt": "enemy anchor frame + H3-Max first/last-frame walk video",
            "builder": "tools/build_enemy_from_video.py",
        })
    with open(os.path.join(SPR, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    # contact sheet --------------------------------------------------------
    if results and not args.no_sheet:
        sheet = build_contact_sheet(results)
        sheet_path = os.path.join(PROC, "contact_sheet.png")
        sheet.save(sheet_path, "PNG", optimize=True)
        print(f"[sheet] {sheet_path} {sheet.size}", flush=True)

    report["failures"] = failures
    with open(os.path.join(PROC, "report.json"), "w") as f:
        json.dump(report, f, indent=2)

    print("=" * 70)
    if failures:
        print(f"FAILURES: {len(failures)}")
        for k, e in failures:
            print(" -", k, e)
        raise SystemExit(1)
    print("All assets processed.")


if __name__ == "__main__":
    main()
