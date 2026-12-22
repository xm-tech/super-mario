#!/usr/bin/env python3
"""Build a 4-frame side-view walk sheet from the idle sprite's own pixels.

Fixed 2D character model:
  * head, torso, gloves and boots are taken from `assets/sprites/player_idle.png`;
  * legs and arms are redrawn as outlined capsules from fixed joints/lengths;
  * every frame shares the same head, torso, boots and palette.

The output is staged under art/captures/walk_rig_v2/ for visual review.
Pass --install to also replace assets/sprites/player_walk.png.

Usage:
  python tools/build_walk_rig.py
  python tools/build_walk_rig.py --install
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDLE = os.path.join(ROOT, "assets", "sprites", "player_idle.png")
SHEET = os.path.join(ROOT, "assets", "sprites", "player_walk.png")
OUT_DIR = os.path.join(ROOT, "art", "captures", "walk_rig_v2")

W, H = 64, 112
FRAMES = 4
FPS = 8

# ---- palette (sampled from player_idle.png) -------------------------------
WHITE = (255, 255, 255, 255)
WSH = (198, 224, 239, 255)
BLUE = (0, 161, 255, 255)
BSH = (0, 104, 198, 255)
SKIN = (255, 236, 150, 255)
BLACK = (0, 0, 0, 255)

# ---- frame keys ------------------------------------------------------------
# dy: torso/head vertical offset (contact is 2 px lower than passing)
# nx/fx: near/far ankle x; nl/fl: swing-foot lift in px
# na/fa: near/far arm (upper, fore) angles, positive = swings forward/right
# order: leg draw order (support/back first, moving/front last)
SPECS = [
    dict(dy=2, nx=22, nl=0, fx=42, fl=0, na=(-30, -22), fa=(30, 22), order=("N", "F")),
    dict(dy=0, nx=32, nl=7, fx=33, fl=0, na=(-4, -2), fa=(4, 2), order=("F", "N")),
    dict(dy=2, nx=42, nl=0, fx=22, fl=0, na=(26, 20), fa=(-30, -22), order=("F", "N")),
    dict(dy=0, nx=31, nl=0, fx=32, fl=7, na=(4, 2), fa=(-4, -2), order=("N", "F")),
]

YY, XX = np.mgrid[0:H, 0:W]
OUT = np.ones((3, 3), bool)


def trim(im: Image.Image) -> Image.Image:
    return im.crop(im.getbbox())


def dilate(mask: np.ndarray, n: int = 1) -> np.ndarray:
    for _ in range(n):
        mask = ndimage.binary_dilation(mask, structure=OUT)
    return mask


def extract_parts(idle: np.ndarray) -> dict:
    """Cut gloves and boots out of the idle sprite (keeps original pixels)."""
    r, g, b, al = [idle[..., i].astype(int) for i in range(4)]
    op = al > 0
    white = (r > 170) & (g > 170) & (b > 170) & op
    brown = (r > 70) & (g > 20) & (g < 170) & (b < 115) & (r > g + 10) & op

    def comp_at(mask, y0, x0):
        lab, _ = ndimage.label(mask)
        return lab == lab[y0, x0]

    def grow(comp, it=2):
        return ndimage.binary_dilation(comp, iterations=it) & op

    def crop_part(mask, rect, remove_blue=False, remove_skin=False):
        x0, y0, x1, y1 = rect
        c = idle[y0:y1, x0:x1].copy()
        c[~mask[y0:y1, x0:x1]] = 0
        rr, gg, bb = [c[..., i].astype(int) for i in range(3)]
        if remove_blue:
            c[(bb > 120) & (bb > rr + 50) & (gg > 20) & (rr < 110)] = 0
        if remove_skin:
            c[(rr > 130) & (gg > 80) & (rr > gg + 20) & (gg > bb + 5) & (bb < 190)] = 0
        lab, n = ndimage.label(c[..., 3] > 0)
        if n:
            sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
            keep = [i + 1 for i, s in enumerate(sizes) if s >= max(sizes) * 0.15]
            c[~np.isin(lab, keep)] = 0
        return trim(Image.fromarray(c))

    return {
        "glove_l": np.asarray(crop_part(grow(comp_at(white, 70, 17), 2), (7, 60, 23, 80), remove_skin=True)).copy(),
        "glove_r": np.asarray(crop_part(grow(comp_at(white, 68, 48), 2), (44, 59, 61, 80), remove_skin=True)).copy(),
        "boot_front": np.asarray(crop_part(grow(comp_at(brown, 103, 40), 3), (30, 97, 58, 111), remove_blue=True)).copy(),
        "boot_back": np.asarray(crop_part(grow(comp_at(brown, 104, 20), 3), (9, 98, 32, 112), remove_blue=True)).copy(),
    }


def build_torso(idle: np.ndarray) -> np.ndarray:
    """Clean torso block: original chest/bib, white shoulders, rounded bottom."""
    out = np.zeros((H, W, 4), np.uint8)
    bounds = {
        34: (24, 42), 35: (23, 43), 36: (22, 44), 37: (21, 45), 38: (20, 46), 39: (20, 46),
        40: (20, 46), 41: (20, 46), 42: (20, 46), 43: (21, 45), 44: (22, 44),
        **{y: (23, 44) for y in range(45, 55)},
        **{y: (23, 44) for y in range(55, 61)},
        **{y: (19, 44) for y in range(61, 75)},
        75: (18, 44), 76: (18, 44), 77: (18, 44),
        78: (20, 43), 79: (23, 40), 80: (25, 39),
    }
    safe = {}
    for y in range(34, 81):
        if y <= 44:
            safe[y] = (26, 42)
        elif y <= 54:
            safe[y] = (26, 43)
        elif y <= 60:
            safe[y] = (24, 43)
        elif y <= 72:
            safe[y] = (23, 44)
        elif y <= 77:
            safe[y] = (22, 44)
        else:
            safe[y] = (25, 39)
    for y in range(34, 81):
        L, R = bounds[y]
        sl, sr = safe[y]
        sl = max(L + 1, min(sl, sr))
        sr = max(sl, min(sr, R - 1))
        if y <= 67:
            out[y, sl:sr + 1] = idle[y, sl:sr + 1]
        elif y <= 77:
            out[y, sl:sr + 1] = BLUE
        else:
            out[y, L:R + 1] = BLUE
        if y <= 54:
            for x in range(L, sl):
                out[y, x] = WSH if x <= L + 1 else WHITE
            for x in range(sr + 1, R + 1):
                out[y, x] = WSH if x >= R - 1 else WHITE
        else:
            for x in range(L, sl):
                out[y, x] = BSH if x - L <= 2 else BLUE
            for x in range(sr + 1, R + 1):
                out[y, x] = BSH if R - x <= 1 else BLUE
        if y < 80:
            out[y, L] = BLACK
            out[y, R] = BLACK
    out[:34] = idle[:34]
    return out


def segdist(p0, p1):
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return np.hypot(XX - x0, YY - y0)
    t = np.clip(((XX - x0) * dx + (YY - y0) * dy) / l2, 0, 1)
    return np.hypot(XX - (x0 + t * dx), YY - (y0 + t * dy))


def capsule(p0, p1, r):
    return segdist(p0, p1) <= r


def paint(canvas, mask, color):
    canvas[dilate(mask, 1)] = BLACK
    canvas[mask] = color


def ik(hip, ankle, length):
    hx, hy = hip
    ax, ay = ankle
    dx, dy = ax - hx, ay - hy
    d = math.hypot(dx, dy)
    d = min(d, length * 0.999)
    ux, uy = dx / (d if d else 1), dy / (d if d else 1)
    ax, ay = hx + ux * d, hy + uy * d
    half = length / 2.0
    h = math.sqrt(max(0.0, half * half - (d / 2.0) ** 2))
    mx, my = (hx + ax) / 2, (hy + ay) / 2
    k1 = (mx - uy * h, my + ux * h)
    k2 = (mx + uy * h, my - ux * h)
    return (k1 if k1[0] >= k2[0] else k2), (ax, ay)


def vec(angle, length):
    a = math.radians(angle)
    return math.sin(a) * length, math.cos(a) * length


def top_pivot(arr):
    ys, xs = np.where(arr[..., 3] > 0)
    y0 = ys.min()
    row = np.where(arr[y0, :, 3] > 0)[0]
    return float(row.mean()) + 0.5, float(y0)


def composite(canvas, sprite, x0, y0):
    h, w = sprite.shape[:2]
    xs, ys = max(0, x0), max(0, y0)
    sub = sprite[max(0, -y0):, max(0, -x0):]
    sh, sw = sub.shape[:2]
    if xs + sw > W:
        sub = sub[:, : W - xs]
        sw = W - xs
    if ys + sh > H:
        sub = sub[: H - ys]
        sh = H - ys
    if sw <= 0 or sh <= 0:
        return
    reg = canvas[ys:ys + sh, xs:xs + sw]
    a = sub[..., 3] > 128
    reg[a] = sub[a]


def build(idle_path: str):
    idle = np.asarray(Image.open(idle_path).convert("RGBA")).copy()
    torso = build_torso(idle)
    parts = extract_parts(idle)
    frames = []
    for spec in SPECS:
        dy = spec["dy"]
        canvas = np.zeros((H, W, 4), np.uint8)
        legs = []
        for name, hipx, ax, lift, bootname in (
            ("N", 31, spec["nx"], spec["nl"], "boot_back"),
            ("F", 33, spec["fx"], spec["fl"], "boot_front"),
        ):
            boot = parts[bootname]
            bh, bw = boot.shape[:2]
            by = 111 - lift
            px, py = top_pivot(boot)
            bx = int(round(ax - px))
            btop = by - (bh - 1)
            attach = (ax, btop + py)
            hip = (hipx, 78 + dy)
            knee, ank = ik(hip, attach, 20.5 if name == "N" else 21.5)
            legs.append((name, hip, knee, ank, boot, bx, btop, ax))
        legmap = {t[0]: t for t in legs}
        for name in spec["order"]:
            _, hip, knee, ank, boot, bx, btop, ax = legmap[name]
            paint(canvas, capsule(hip, knee, 4.6) | capsule(knee, ank, 3.8), BLUE)
            paint(canvas, capsule((ank[0] - 3, ank[1] - 2), (ank[0] + 3, ank[1] - 2), 2.4), BLUE)
            composite(canvas, boot, bx, btop)

        def arm(shoulder, angles, glove):
            ua, fa = angles
            ex = shoulder[0] + vec(ua, 10)[0]
            ey = shoulder[1] + vec(ua, 10)[1]
            wx = ex + vec(fa, 9)[0]
            wy = ey + vec(fa, 9)[1]
            paint(canvas, capsule(shoulder, (ex, ey), 3.0), WHITE)
            paint(canvas, capsule((ex, ey), (wx, wy), 2.5), SKIN)
            g = parts[glove]
            px, py = top_pivot(g)
            composite(canvas, g, int(round(wx - px)), int(round(wy - py)))

        arm((42, 42 + dy), spec["fa"], "glove_r")
        y1 = min(H, dy + 81)
        src = torso[: y1 - dy]
        reg = canvas[dy:y1]
        mt = src[..., 3] > 0
        reg[mt] = src[mt]
        arm((23, 42 + dy), spec["na"], "glove_l")
        frames.append(Image.fromarray(canvas, "RGBA"))
    return frames, torso, parts


def sheet_of(frames):
    sheet = Image.new("RGBA", (W * len(frames), H), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.alpha_composite(f, (i * W, 0))
    return sheet


def on_bg(im, color=(235, 235, 235, 255)):
    bg = Image.new("RGBA", im.size, color)
    bg.alpha_composite(im)
    return bg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--idle", default=IDLE)
    ap.add_argument("--out", default=OUT_DIR)
    ap.add_argument("--install", action="store_true", help="also replace assets/sprites/player_walk.png")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    frames, torso, parts = build(args.idle)
    sheet = sheet_of(frames)
    sheet.save(os.path.join(args.out, "walk_sheet_1x.png"))

    # 4x contact sheet: idle first, then frame 0..3 (transparent background)
    idle = Image.open(args.idle).convert("RGBA")
    strip = Image.new("RGBA", (W * (len(frames) + 1), H), (0, 0, 0, 0))
    strip.alpha_composite(idle, (0, 0))
    for i, f in enumerate(frames):
        strip.alpha_composite(f, ((i + 1) * W, 0))
    on_bg(strip).resize((strip.width * 6, strip.height * 6), Image.Resampling.NEAREST).save(
        os.path.join(args.out, "walk_idle_compare_6x.png")
    )
    # loop GIFs (1x and 4x), 8 fps
    kwargs = dict(save_all=True, append_images=frames[1:], duration=int(1000 / FPS), loop=0, disposal=2)
    frames[0].save(os.path.join(args.out, "walk_loop_1x.gif"), **kwargs)
    big = [on_bg(f).resize((W * 4, H * 4), Image.Resampling.NEAREST) for f in frames]
    big[0].save(os.path.join(args.out, "walk_loop_4x.gif"), save_all=True, append_images=big[1:],
                duration=int(1000 / FPS), loop=0, disposal=2)
    # per-frame 8x pngs on grey
    for i, f in enumerate(frames):
        on_bg(f).resize((W * 8, H * 8), Image.Resampling.NEAREST).save(
            os.path.join(args.out, f"walk_f{i}_8x.png")
        )
    # quick numeric contract
    metrics = {
        "sheet": [sheet.width, sheet.height],
        "frames": len(frames),
        "fps": FPS,
        "frames_meta": [],
        "parts": {k: list(v.shape[1::-1]) for k, v in parts.items()},
    }
    for i, f in enumerate(frames):
        a = np.asarray(f)
        ys, xs = np.where(a[..., 3] > 128)
        metrics["frames_meta"].append({
            "i": i,
            "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
            "head_dy": SPECS[i]["dy"],
            "swing_lift": SPECS[i]["nl"] or SPECS[i]["fl"],
        })
    with open(os.path.join(args.out, "walk_metrics.json"), "w") as fh:
        json.dump(metrics, fh, indent=2)
    if args.install:
        sheet.save(SHEET)
    print(json.dumps(metrics, indent=2))
    print("staged:", args.out)


if __name__ == "__main__":
    main()
