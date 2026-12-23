#!/usr/bin/env python3
"""Validate the shipped hero walk sheet (tools/build_hero_from_video.py).

The sheet is 8 frames x 96x112 cut from one H3-Max first/last-frame video of
the original explorer, so the checks are about two things:

* **Gait** -- the cycle still reads as a walk: feet on the ground line, legs
  open and close, both boots travel, the gloves swing, every frame is a full
  character (scarf, jacket, trousers, boots, gloves) and every frame differs.
* **Cross-frame consistency** -- the eight frames must read as *one* character:
  constant head size, a stable head silhouette, a torso that does not drift or
  resize, no jump and no freeze between neighbours (loop included), every
  colour on the idle/jump/hurt palette, and a head that still matches the idle
  sprite.

Usage:
    python tools/verify_walk.py [--dir assets/sprites] [--no-write]
"""
import argparse
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DIR = os.path.join(ROOT, "assets", "sprites")
METRICS_OUT = os.path.join(ROOT, "art", "captures", "walk_metrics.json")

W, H = 96, 112
IDLE_W = 64
FRAMES = 8

# body bands (rows) of the 112px tall explorer
JACKET_BAND = (30, 53)     # bright teal chest band
TROUSER_BAND = (70, 106)   # dark slate trousers below the belt
BOOT_BAND = (80, 112)
GLOVE_BAND = (45, 81)
LEG_BAND = (84, 112)
SCARF_ROW_PIXELS = 3       # a row with this many green px starts the scarf

# thresholds ---------------------------------------------------------------
MAX_BOB = 6                # px the head top may move between frames
MAX_HEAD_W_RANGE = 1       # px range of the head width across frames
MAX_HEAD_H_RANGE = 1       # px range of the head height across frames
MIN_HEAD_IOU = 0.85        # head silhouette agreement between any two frames
MIN_HEAD_IOU_IDLE = 0.85   # ... and against the idle sprite's head
MAX_JACKET_CX_RANGE = 1.5  # px range of the torso centre (old defect: ~7px)
MAX_JACKET_W_RANGE = 4.0   # px range of the chest width (sleeves swing in)
MAX_HEAD_OFFSET_RANGE = 4.0  # px range of head centre vs torso centre
MAX_AREA_CV = 0.08         # coefficient of variation of the alpha area
MIN_ADJ_IOU = 0.30         # adjacent frames must still be the same silhouette
MAX_ADJ_IOU = 0.97         # ... and must not be a freeze
MAX_STEP_DEV = 0.15        # no step (loop included) may stand out from the median
MIN_LEG_SPAN_RANGE = 10    # px the legs must open and close
MIN_BOOT_TRAVEL = 6        # px each boot edge must travel
MIN_GLOVE_SWING = 6        # px the glove centroid must swing
MIN_PART_PIXELS = {"scarf": 60, "jacket": 200, "trousers": 100, "boots": 150, "gloves": 60}


def load_rgba(path):
    return np.asarray(Image.open(path).convert("RGBA")).astype(np.int16)


def load_sheet(path):
    sheet = Image.open(path).convert("RGBA")
    if sheet.height != H or sheet.width != W * FRAMES:
        raise AssertionError(f"sheet must be {W * FRAMES}x{H}, got {sheet.size}")
    arr = np.asarray(sheet).astype(np.int16)
    return [arr[:, i * W:(i + 1) * W] for i in range(FRAMES)]


def hsv(a):
    r, g, b = a[..., 0] / 255.0, a[..., 1] / 255.0, a[..., 2] / 255.0
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    d = np.maximum(mx - mn, 1e-6)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    hue = np.zeros_like(mx)
    mr = (mx == r) & (mx != mn)
    mg = (mx == g) & (mx != mn)
    mb = (mx == b) & (mx != mn)
    hue[mr] = ((g - b)[mr] / d[mr]) % 6
    hue[mg] = ((b - r)[mg] / d[mg]) + 2
    hue[mb] = ((r - g)[mb] / d[mb]) + 4
    return hue * 60.0, sat, mx


def band(a, y0, y1):
    m = np.zeros_like(a)
    m[y0:y1] = True
    return m


def masks(f):
    hue, sat, val = hsv(f)
    alpha = f[:, :, 3] > 128
    rows = np.where(alpha.any(axis=1))[0]
    top, bottom = int(rows.min()), int(rows.max())
    green = alpha & (hue >= 100) & (hue <= 160) & (sat >= 0.60)
    scarf_rows = np.where(green.sum(axis=1) >= SCARF_ROW_PIXELS)[0]
    scarf_top = int(scarf_rows.min()) if len(scarf_rows) else top + 25
    return {
        "alpha": alpha,
        "top": top,
        "bottom": bottom,
        "scarf_top": scarf_top,
        "scarf": green,
        "jacket": alpha & (hue >= 160) & (hue <= 200) & (sat >= 0.75) & (val >= 0.45),
        "trousers": alpha & band(alpha, *TROUSER_BAND)
        & (hue >= 185) & (hue <= 215) & (sat >= 0.40) & (sat <= 0.72) & (val <= 0.50),
        "boots": alpha & band(alpha, *BOOT_BAND) & (hue >= 10) & (hue <= 40) & (sat >= 0.50),
        "gloves": alpha & band(alpha, *GLOVE_BAND)
        & (hue >= 45) & (hue <= 65) & (sat >= 0.20) & (val >= 0.60),
        "magenta": alpha & (hue >= 280) & (hue <= 330) & (sat >= 0.50),
    }


def head_crop(m):
    """Alpha of everything above the scarf: hat, hair and face."""
    rows = m["alpha"][m["top"]:m["scarf_top"]]
    xs = np.where(rows.any(axis=0))[0]
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    return rows[:, x0:x1], (x0, m["top"], x1, m["scarf_top"])


def aligned(crops):
    """Pad crops to a common size, anchored at their top-left corner."""
    w = max(c.shape[1] for c in crops)
    h = max(c.shape[0] for c in crops)
    out = []
    for c in crops:
        o = np.zeros((h, w), bool)
        o[:c.shape[0], :c.shape[1]] = c
        out.append(o)
    return out


def iou(a, b):
    union = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum()) / union if union else 0.0


def jacket_stats(m):
    sub = m["jacket"][JACKET_BAND[0]:JACKET_BAND[1]]
    xs = np.where(sub)[1]
    cx = float(xs.mean()) if len(xs) else float("nan")
    return cx, float(sub.sum(axis=1).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR, help="directory holding the sprites")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()

    frames = load_sheet(os.path.join(args.dir, "player_walk.png"))
    idle = load_rgba(os.path.join(args.dir, "player_idle.png"))
    palette = set()
    for name in ("player_idle", "player_jump", "player_hurt"):
        arr = load_rgba(os.path.join(args.dir, name + ".png"))
        palette |= {tuple(int(v) for v in c) for c in arr[arr[:, :, 3] > 128][:, :3]}

    metrics = {
        "dir": os.path.relpath(args.dir, ROOT),
        "frames": FRAMES,
        "frame_size": [W, H],
        "palette_colors": len(palette),
    }
    failures = []

    def check(cond, msg):
        if not cond:
            failures.append(msg)
            print("FAIL", msg)

    m = [masks(f) for f in frames]
    mi = masks(idle)

    # ------------------------------------------------------------- structure
    check(idle.shape[1] == IDLE_W and idle.shape[0] == H, "idle sprite must be 64x112")
    tops = [x["top"] for x in m]
    bottoms = [x["bottom"] for x in m]
    metrics["top_y"] = tops
    metrics["bottom_y"] = bottoms
    check(set(bottoms) == {H - 1}, "every frame must touch the ground line")
    bob = max(tops) - min(tops)
    metrics["bob_y"] = bob
    check(0 <= bob <= MAX_BOB, f"head top must stay within a {MAX_BOB}px bob range, got {bob}")

    counts = {}
    for part, need in MIN_PART_PIXELS.items():
        values = [int(x[part].sum()) for x in m]
        counts[part] = values
        check(min(values) >= need, f"{part} must be present in every frame (>= {need}px)")
    metrics["part_pixels"] = counts
    magenta = [int(x["magenta"].sum()) for x in m]
    metrics["magenta_pixels"] = magenta
    check(sum(magenta) == 0, "the magenta background must be fully keyed out")

    off_palette = 0
    for f in frames:
        px = f[f[:, :, 3] > 200][:, :3]
        off_palette += sum(1 for c in px if tuple(int(v) for v in c) not in palette)
    metrics["off_palette_pixels"] = off_palette
    check(off_palette == 0, f"{off_palette} opaque pixels are outside the idle/jump/hurt palette")

    # ------------------------------------------------------------------ gait
    legs, boot_lo, boot_hi, glove_cx = [], [], [], []
    for x in m:
        xs = np.where(x["alpha"][LEG_BAND[0]:LEG_BAND[1]])[1]
        legs.append(int(xs.max() - xs.min() + 1) if len(xs) else 0)
        bx = np.where(x["boots"])[1]
        boot_lo.append(int(bx.min()))
        boot_hi.append(int(bx.max()) + 1)
        gx = np.where(x["gloves"])[1]
        glove_cx.append(round(float(gx.mean()), 1) if len(gx) else -1.0)
    metrics["leg_span"] = legs
    metrics["boot_left"] = boot_lo
    metrics["boot_right"] = boot_hi
    metrics["glove_centroid_x"] = glove_cx
    check(max(legs) - min(legs) >= MIN_LEG_SPAN_RANGE, "the legs must open and close across the cycle")
    check(max(boot_lo) - min(boot_lo) >= MIN_BOOT_TRAVEL, "the back boot must travel forward")
    check(max(boot_hi) - min(boot_hi) >= MIN_BOOT_TRAVEL, "the front boot must travel back")
    check(min(glove_cx) > 0, "the gloves must stay visible in every frame")
    check(max(glove_cx) - min(glove_cx) >= MIN_GLOVE_SWING, "the arms must swing across the cycle")

    # ------------------------------------------------ cross-frame consistency
    crops = [head_crop(x) for x in m]
    head_w = [c[0].shape[1] for c in crops]
    head_h = [c[0].shape[0] for c in crops]
    metrics["head_width"] = head_w
    metrics["head_height"] = head_h
    metrics["head_width_range"] = max(head_w) - min(head_w)
    metrics["head_height_range"] = max(head_h) - min(head_h)
    check(metrics["head_width_range"] <= MAX_HEAD_W_RANGE,
          f"head width range {metrics['head_width_range']}px > {MAX_HEAD_W_RANGE}px")
    check(metrics["head_height_range"] <= MAX_HEAD_H_RANGE,
          f"head height range {metrics['head_height_range']}px > {MAX_HEAD_H_RANGE}px")

    al = aligned([c[0] for c in crops])
    pair_iou = [iou(al[i], al[j]) for i in range(FRAMES) for j in range(i + 1, FRAMES)]
    metrics["head_iou_min"] = round(min(pair_iou), 4)
    metrics["head_iou_mean"] = round(float(np.mean(pair_iou)), 4)
    check(metrics["head_iou_min"] >= MIN_HEAD_IOU,
          f"head silhouette IoU {metrics['head_iou_min']} < {MIN_HEAD_IOU}")

    idle_crop, idle_box = head_crop(mi)
    with_idle = aligned([idle_crop] + [c[0] for c in crops])
    head_vs_idle = [round(iou(with_idle[0], with_idle[k + 1]), 4) for k in range(FRAMES)]
    metrics["head_iou_vs_idle"] = head_vs_idle
    check(min(head_vs_idle) >= MIN_HEAD_IOU_IDLE,
          f"head silhouette vs idle {min(head_vs_idle)} < {MIN_HEAD_IOU_IDLE}")

    jc = [jacket_stats(x) for x in m]
    jacket_cx = [round(v[0], 2) for v in jc]
    jacket_w = [round(v[1], 2) for v in jc]
    metrics["jacket_center_x"] = jacket_cx
    metrics["jacket_width"] = jacket_w
    metrics["jacket_center_range"] = round(max(jacket_cx) - min(jacket_cx), 2)
    metrics["jacket_width_range"] = round(max(jacket_w) - min(jacket_w), 2)
    check(metrics["jacket_center_range"] <= MAX_JACKET_CX_RANGE,
          f"torso centre range {metrics['jacket_center_range']}px > {MAX_JACKET_CX_RANGE}px")
    check(metrics["jacket_width_range"] <= MAX_JACKET_W_RANGE,
          f"chest width range {metrics['jacket_width_range']}px > {MAX_JACKET_W_RANGE}px")

    head_cx = [(c[1][0] + c[1][2]) / 2.0 for c in crops]
    head_off = [round(h - j, 2) for h, j in zip(head_cx, jacket_cx)]
    metrics["head_center_x"] = head_cx
    metrics["head_offset_x"] = head_off
    metrics["head_offset_range"] = round(max(head_off) - min(head_off), 2)
    check(metrics["head_offset_range"] <= MAX_HEAD_OFFSET_RANGE,
          f"head offset range {metrics['head_offset_range']}px > {MAX_HEAD_OFFSET_RANGE}px")

    idle_jc = jacket_stats(mi)
    idle_head_cx = (idle_box[0] + idle_box[2]) / 2.0
    metrics["idle_head_offset_x"] = round(idle_head_cx - idle_jc[0], 2)
    metrics["idle_head_width"] = idle_crop.shape[1]

    areas = [int(x["alpha"].sum()) for x in m]
    metrics["alpha_area"] = areas
    area_cv = float(np.std(areas) / np.mean(areas))
    metrics["alpha_area_cv"] = round(area_cv, 4)
    check(area_cv <= MAX_AREA_CV, f"alpha area CV {area_cv:.4f} > {MAX_AREA_CV}")

    # ------------------------------------------------------------ continuity
    adj = [round(iou(m[i]["alpha"], m[(i + 1) % FRAMES]["alpha"]), 4) for i in range(FRAMES)]
    metrics["adjacent_iou"] = adj
    metrics["loop_iou"] = adj[-1]
    check(all(MIN_ADJ_IOU <= v <= MAX_ADJ_IOU for v in adj),
          f"adjacent IoU must stay in [{MIN_ADJ_IOU}, {MAX_ADJ_IOU}], got {adj}")
    median_step = float(np.median(adj))
    step_dev = [round(abs(v - median_step), 4) for v in adj]
    metrics["step_median"] = round(median_step, 4)
    metrics["step_deviation"] = step_dev
    check(max(step_dev) <= MAX_STEP_DEV,
          f"a step deviates {max(step_dev)} from the median step (max {MAX_STEP_DEV})")

    for i in range(FRAMES):
        for j in range(i + 1, FRAMES):
            check(int(np.abs(frames[i] - frames[j]).max()) > 0, f"frames {i}/{j} must differ")

    if not args.no_write:
        os.makedirs(os.path.dirname(METRICS_OUT), exist_ok=True)
        with open(METRICS_OUT, "w") as fh:
            json.dump(metrics, fh, indent=2)
    print(json.dumps(metrics, indent=2))
    if failures:
        print(f"VERIFY WALK FAIL ({len(failures)})")
        raise SystemExit(1)
    print("VERIFY WALK OK")


if __name__ == "__main__":
    main()
