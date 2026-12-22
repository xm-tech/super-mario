#!/usr/bin/env python3
"""Build the 4-frame side-view walk sheet from FLUX.2 reference frames.

Sources (all drawn from the same idle reference, so the art style, outline
weight, colours and proportions match player_idle/hurt/jump):

    art/raw/mref_a_501.png  contact  (front leg forward, opposite arm forward)
    art/raw/mref_b_501.png  passing  (support leg under body, other leg lifting)
    art/raw/mref_c_501.png  contact  (opposite leg forward)
    art/raw/mref_d_501.png  passing  (opposite passing)

Each raw image is keyed, trimmed, scaled to the idle sprite height, aligned
on the torso so the body stays silent across the cycle, and the exact idle
head is stamped back on top.  Finally every colour is snapped to the common
idle/hurt/jump palette, so the walk cycle cannot drift away from the idle
look (same cap, same overalls blue, same boots, same outline colour).

Output: assets/sprites/player_walk.png — 4 frames x 96x112 = 384x112.
Frame width is 96 (instead of idle's 64) so a full stride fits without
shrinking the character; both sheets are centred on the torso, so the
character stays aligned when the animation switches to walk.

Usage:
    /Users/maxiongmiao/ComfyUI-Installs/ComfyUI/ComfyUI/.venv/bin/python \
        tools/build_walk_from_flux.py
    ... tools/build_walk_from_flux.py --preview
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components  # noqa: E402

SOURCES = [
    ("contact_a", "art/raw/mref_a_501.png"),
    ("passing_b", "art/raw/mref_b_501.png"),
    ("contact_c", "art/raw/mref_c_501.png"),
    ("passing_d", "art/raw/mref_d_501.png"),
]
OUT = os.path.join(ROOT, "assets", "sprites", "player_walk.png")
CAPTURE = os.path.join(ROOT, "art", "captures", "walk_rig")

W, H = 96, 112
FRAMES = 4
HEAD_H = 34          # idle head band (cap + face + neck)
HEAD_TOP = 1         # idle cap starts at y=1
TORSO_TARGET = 48.4  # idle torso centre on the 96-wide canvas
BLUE_TONE = 0.80     # FLUX overalls render brighter/cyaner than idle; pull
                     # the blue G channel down before snapping to the palette
STYLE_SPRITES = ("player_idle", "player_hurt", "player_jump")
# A tiny remnant of the generated cap/collar outline that is not red (so it
# survives the red cleanup) and sits clear of the arm on the passing_b frame.
EXTRA_CLEAN = {"passing_b": (58, 35, 64, 40)}


def load_style_palette() -> np.ndarray:
    """Union colour palette of the three shipped idle/hurt/jump sprites."""
    cols = []
    for name in STYLE_SPRITES:
        path = os.path.join(ROOT, "assets", "sprites", f"{name}.png")
        arr = np.asarray(Image.open(path).convert("RGBA"))
        cols.append(arr[arr[..., 3] > 200][:, :3])
    return np.unique(np.concatenate(cols), axis=0)


def cap_bbox(arr: np.ndarray):
    """Bounding box of the red cap (largest red component in the head band)."""
    r, g, b = arr[..., 0].astype(int), arr[..., 1].astype(int), arr[..., 2].astype(int)
    alpha = arr[..., 3] > 128
    ys = np.where(alpha.any(axis=1))[0]
    top, bottom = int(ys.min()), int(ys.max())
    h = bottom - top + 1
    red = (r > 170) & (g < 80) & (b < 80) & alpha
    band = red[top:top + int(0.42 * h)]
    lab, n = ndimage.label(band)
    if n == 0:
        return None
    sizes = ndimage.sum(band, lab, range(1, n + 1))
    k = int(np.argmax(sizes)) + 1
    yy, xx = np.where(lab == k)
    return int(xx.min()), int(xx.max()), int(yy.min() + top), int(yy.max() + top)


def torso_center(arr: np.ndarray) -> float:
    """Mean x of the overalls in the torso band; ignores head, arms and legs."""
    r, g, b = arr[..., 0].astype(int), arr[..., 1].astype(int), arr[..., 2].astype(int)
    alpha = arr[..., 3] > 128
    blue = (b > 130) & (b > r + 60) & (g > 50) & alpha
    blue[:45] = False
    blue[73:] = False
    _, xs = np.where(blue)
    return float(xs.mean()) if len(xs) else W / 2.0


def clean_user_collar_red(arr: np.ndarray, head_dy: int):
    """Remove red cap/collar fragments FLUX occasionally leaves under the chin.

    The idle head is pasted back over the head band, so any strongly red
    component just below it and in front of the neck is a generation artifact
    (seen as a small red scarf on the passing frame).  Only that narrow window
    is touched, which keeps the red shading of the boots intact.
    """
    out = arr.copy()
    y0 = max(0, head_dy + HEAD_H - 1)
    y1 = min(H, y0 + 9)
    rgb = out[..., :3].astype(int)
    red = (
        (rgb[..., 0] > 115)
        & (rgb[..., 1] < 95)
        & (rgb[..., 2] < 95)
        & (out[..., 3] > 0)
    )
    window = np.zeros_like(red)
    window[y0:y1, 50:] = True
    red &= window
    removed = 0
    if red.any():
        lab, n = ndimage.label(red)
        for k in range(1, n + 1):
            comp = lab == k
            removed += int(comp.sum())
            near = ndimage.binary_dilation(comp, iterations=1)
            near[:y0 + 1] = False
            near[y0 + 6:] = False
            near[:, :50] = False
            out[near] = 0
    return out, removed


def normalize(raw_path: str, head: Image.Image, palette_tree: cKDTree, palette: np.ndarray):
    im = Image.open(raw_path).convert("RGBA")
    im = keep_main_components(key_magenta(im))
    im = im.crop(im.getbbox())
    info = {"source": os.path.relpath(raw_path, ROOT), "raw_size": list(im.size)}

    scale = H / im.height
    new_w = max(1, round(im.width * scale))
    im = im.resize((new_w, H), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.alpha_composite(im, ((W - new_w) // 2, 0))

    # Keep the torso fixed across frames instead of letting the stride width
    # shift the whole body left/right.
    arr = np.asarray(canvas).copy()
    tc = torso_center(arr)
    dx = int(round(TORSO_TARGET - tc))
    shifted = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shifted.alpha_composite(canvas, (dx, 0))
    arr = np.asarray(shifted).copy()
    info["torso_center_before"] = round(tc, 2)
    info["torso_shift"] = dx

    # Stamp the exact idle head so cap, face and moustache never change.
    cap = cap_bbox(arr)
    if cap is None:
        cap_center, cap_top = W / 2.0, HEAD_TOP
    else:
        cap_center = (cap[0] + cap[1]) / 2.0
        cap_top = cap[2]
    dy = max(0, cap_top - HEAD_TOP)
    arr[:min(H, dy + HEAD_H)] = 0
    out = Image.fromarray(arr)
    out.alpha_composite(head, (int(round(cap_center - 32.0)), dy))
    info["cap_center"] = round(cap_center, 2)
    info["head_dy"] = dy

    arr = np.asarray(out).copy()
    arr, removed = clean_user_collar_red(arr, dy)
    out = Image.fromarray(arr)
    info["collar_red_px_removed"] = removed

    # FLUX draws the overalls about 35 levels brighter in green than idle.
    # Tone the blue family down first so the palette snap picks idle's main
    # blue (0,160,255) instead of a rare highlight colour.
    arr = np.asarray(out).copy()
    opaque = arr[..., 3] > 128
    rgb_float = arr[..., :3].astype(np.float32)
    r, g, b = rgb_float[..., 0], rgb_float[..., 1], rgb_float[..., 2]
    blue = opaque & (b > 130) & (b > r + 60) & (g > 25)
    blue[:min(H, dy + HEAD_H)] = False  # keep the pasted idle head byte-exact
    rgb_float[..., 1][blue] *= BLUE_TONE
    arr[..., :3] = np.clip(rgb_float, 0, 255).astype(np.uint8)

    # Snap every opaque colour onto the idle/hurt/jump palette.
    rgb = arr[..., :3][opaque].astype(np.int32)
    _, idx = palette_tree.query(rgb)
    arr[..., :3][opaque] = palette[idx]
    return Image.fromarray(arr), info


def build(preview: bool = False):
    head = Image.open(os.path.join(ROOT, "assets/sprites/player_idle.png")).convert("RGBA").crop((0, 0, 64, HEAD_H))
    palette = load_style_palette()
    tree = cKDTree(palette.astype(np.float64))

    frames, infos = [], []
    for name, rel in SOURCES:
        raw_path = os.path.join(ROOT, rel)
        if not os.path.exists(raw_path):
            raise FileNotFoundError(raw_path)
        frame, info = normalize(raw_path, head, tree, palette)
        box = EXTRA_CLEAN.get(name)
        if box is not None:
            a = np.asarray(frame).copy()
            x0, y0, x1, y1 = box
            a[y0:y1, x0:x1] = 0
            frame = Image.fromarray(a)
        info["name"] = name
        frames.append(frame)
        infos.append(info)

    sheet = Image.new("RGBA", (W * FRAMES, H), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.alpha_composite(f, (i * W, 0))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    sheet.save(OUT, "PNG", optimize=True)
    metrics = {
        "sheet": os.path.relpath(OUT, ROOT),
        "frame_size": [W, H],
        "frames": FRAMES,
        "palette_colors": int(len(palette)),
        "sources": infos,
    }
    os.makedirs(CAPTURE, exist_ok=True)
    with open(os.path.join(CAPTURE, "flux_walk_metrics.json"), "w") as fh:
        json.dump(metrics, fh, indent=2)
    print(json.dumps(metrics, indent=2))
    print("wrote", OUT, sheet.size)

    if preview:
        bg = Image.new("RGBA", (W * FRAMES * 6, H * 6), (242, 242, 242, 255))
        bg.alpha_composite(sheet.resize((W * FRAMES * 6, H * 6), Image.Resampling.NEAREST))
        bg.save(os.path.join(CAPTURE, "flux_walk_preview_8x.png"))
        # idle next to the four walk frames, same scale, for style review
        idle = Image.open(os.path.join(ROOT, "assets/sprites/player_idle.png")).convert("RGBA")
        idle_canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        idle_canvas.alpha_composite(idle, ((W - 64) // 2, 0))
        compare = Image.new("RGBA", (W * 5, H), (0, 0, 0, 0))
        compare.alpha_composite(idle_canvas, (0, 0))
        for i, f in enumerate(frames):
            compare.alpha_composite(f, ((i + 1) * W, 0))
        cbg = Image.new("RGBA", (W * 5 * 4, H * 4), (242, 242, 242, 255))
        cbg.alpha_composite(compare.resize((W * 5 * 4, H * 4), Image.Resampling.NEAREST))
        cbg.save(os.path.join(CAPTURE, "idle_vs_walk_4f.png"))
        # simple looping GIF for quick review
        gif_frames = []
        for f in frames:
            gif = Image.new("RGBA", (W, H), (242, 242, 242, 255))
            gif.alpha_composite(f)
            gif_frames.append(gif.convert("P", palette=Image.Palette.ADAPTIVE))
        gif_frames[0].save(
            os.path.join(CAPTURE, "flux_walk_4f.gif"),
            save_all=True,
            append_images=gif_frames[1:],
            duration=125,
            loop=0,
        )
        print("wrote preview in", CAPTURE)
    return sheet


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true", help="write preview/compare/gif captures")
    args = ap.parse_args()
    build(preview=args.preview)


if __name__ == "__main__":
    main()
