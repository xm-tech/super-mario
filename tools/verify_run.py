#!/usr/bin/env python3
"""Validate the shipped hero run sheet (tools/build_hero_run_from_video.py).

The sheet is 8 frames x 128x112 cut from one H3-Max first/last-frame video of
the original explorer (art/raw/hero_run_video/), so the checks are the walk
contract (tools/verify_walk.py) adapted to a run:

* **Structure** -- 1024x112 sheet, 128x112 frames, feet on the ground line,
  a bob range that allows the run's bounce, every body part present in every
  frame, no magenta, every opaque pixel on the idle/jump/hurt palette.
* **Gait** -- the legs open and close with a wide stride (boot span), both
  boots travel, the fists pump, the 8 poses are distinct, and the half-cycle
  differs from the first half (the sheet is one 8-pose loop, not a 4-pose loop
  played twice).
* **Cross-frame consistency** -- the head is still the idle head: the idle
  head silhouette is template-matched in every frame (IoU >= 0.85) and it must
  stay still: the template centre may travel <= 8px sideways and <= 8px up and
  down across the 8 frames (feedback: running "flickered" - the frames used to
  jump 14px sideways and 12px vertically).  The torso (full teal mask, sleeves
  included - the builder's own classifier) must not drift either; alpha-area
  CV, adjacent-frame IoU (loop included) and step deviation as in the walk.
* **Stride / foot slide** -- tracks the grounded boot across the 8 frames,
  reports the drawn ground travel per cycle and prints the slide table for
  candidate playback rates at RUN_SPEED (520 px/s from scripts/player/player.gd)
  together with the ground-matched fps.  12fps is the recommended rate: it
  replays the source clip's own cadence (16 source frames @24fps = 0.667s per
  cycle, evenly sampled to 8 frames) and readability beats the larger foot
  slide (see ART_SPEC "Hero run").

Run frames differ from walk frames in ways the run checks allow for:
a wider canvas (128 vs 96), a larger vertical bob (the run has a real bounce),
legs that lift high (trouser/glove masks are not row-banded like the walk's),
and a scarf that streams up to chin height (so the walk's "head = rows above
the first green row" rule is replaced by the idle-head template match).

Usage:
    python tools/verify_run.py [--dir assets/sprites] [--no-write]
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from verify_walk import band, head_crop, hsv, iou, load_rgba, masks as walk_masks  # noqa: E402

DEFAULT_DIR = os.path.join(ROOT, "assets", "sprites")
METRICS_OUT = os.path.join(ROOT, "art", "captures", "run_metrics.json")

W, H = 128, 112
IDLE_W = 64
FRAMES = 8
RUN_SPEED = 520.0           # scripts/player/player.gd RUN_SPEED

# body bands (rows) of the 112px tall explorer in a run pose
TROUSER_BAND = (50, 110)    # knees lift, so trousers start higher than the walk band
BOOT_BAND = (55, 112)       # the back boot kicks up to mid-body

# thresholds ---------------------------------------------------------------
MAX_BOB = 14                # px the head top may move between frames (run bounce)
MIN_LEG_SPAN_RANGE = 30     # px the legs must open and close (wide run stride)
MIN_BOOT_EXTENT = 60        # px the widest boot-to-boot span must reach
MIN_BOOT_TRAVEL = 15        # px each boot edge must travel
MIN_GLOVE_SWING = 12        # px the glove centroid must swing (both fists in the mask)
MIN_GLOVE_TRAVEL = 20       # px the rear-most glove edge must travel (the fists pump)
MIN_HEAD_IOU_IDLE = 0.85    # idle head silhouette template match, every frame
MAX_HEAD_DX_RANGE = 8.0     # px the idle-head template centre may move sideways
MAX_HEAD_DY_RANGE = 8.0     # px the head top may move up/down across the cycle
MAX_HEAD_OFFSET_RANGE = 14.0  # px head centre vs torso centre (the run leans)
MAX_JACKET_CX_RANGE = 6.0   # px range of the visible jacket centre (arms pump in front)
MAX_AREA_CV = 0.10          # coefficient of variation of the alpha area
MIN_ADJ_IOU = 0.30          # adjacent frames must still be the same silhouette
MAX_ADJ_IOU = 0.97          # ... and must not be a freeze
MAX_STEP_DEV = 0.15         # no step (loop included) may stand out from the median
MAX_HALF_CYCLE_IOU = 0.75   # frame k vs k+4 must differ (not a 4-pose loop twice)
MIN_PART_PIXELS = {"scarf": 60, "jacket": 200, "trousers": 100, "boots": 150, "gloves": 60}
# stride / slide
MIN_STRIDE_PX = 70          # drawn ground travel per cycle (px)
MIN_RETREAT_FRAMES = 3      # frames where the grounded boot moves backward >= 5px
RETREAT_EPS = 5.0
FPS_CANDIDATES = (12, 14, 16, 18, 20, 24, 30, 36, 45)
RECOMMENDED_FPS = 12        # see ART_SPEC "Hero run": readability first, 0.667s/cycle


def load_sheet(path):
    sheet = Image.open(path).convert("RGBA")
    if sheet.height != H or sheet.width != W * FRAMES:
        raise AssertionError(f"sheet must be {W * FRAMES}x{H}, got {sheet.size}")
    arr = np.asarray(sheet).astype(np.int16)
    return [arr[:, i * W:(i + 1) * W] for i in range(FRAMES)]


def masks(f):
    hue, sat, val = hsv(f)
    alpha = f[:, :, 3] > 128
    rows = np.where(alpha.any(axis=1))[0]
    top, bottom = int(rows.min()), int(rows.max())
    green = alpha & (hue >= 100) & (hue <= 160) & (sat >= 0.60)
    return {
        "alpha": alpha,
        "top": top,
        "bottom": bottom,
        "scarf": green,
        # Full teal (shaded + lit), the same classifier the builder places
        # frames with.  Bright-only teal (sat >= 0.75) is whichever sleeve is
        # lit: it swings ~9-11px with the pumping arms even on a centred frame.
        "jacket": alpha & (hue >= 160) & (hue <= 200) & (sat >= 0.45),
        "trousers": alpha & band(alpha, *TROUSER_BAND)
        & (hue >= 185) & (hue <= 215) & (sat >= 0.40) & (sat <= 0.72) & (val <= 0.50),
        "boots": alpha & band(alpha, *BOOT_BAND) & (hue >= 10) & (hue <= 40) & (sat >= 0.50),
        "gloves": alpha & (hue >= 45) & (hue <= 65) & (sat >= 0.20) & (val >= 0.60),
        "magenta": alpha & (hue >= 280) & (hue <= 330) & (sat >= 0.50),
    }


def jacket_cx(m):
    xs = np.where(m["jacket"])[1]
    return float(xs.mean()) if len(xs) else float("nan")


def head_match(alpha, tpl, yhi=24):
    """Best placement of the idle head silhouette in a frame's alpha.

    Slides the template over the top of the frame (a run frame's head sits in
    the top ~36 rows) and returns the best silhouette IoU and its (x, y).
    """
    th, tw = tpl.shape
    best = (-1.0, (0, 0))
    for y in range(0, min(yhi, alpha.shape[0] - th) + 1):
        for x in range(0, alpha.shape[1] - tw + 1):
            win = alpha[y:y + th, x:x + tw]
            union = int(np.logical_or(tpl, win).sum())
            if union == 0:
                continue
            score = float(np.logical_and(tpl, win).sum()) / union
            if score > best[0]:
                best = (score, (x, y))
    return best


def boot_objects(frame, boots_mask, min_px=25):
    """Boot-coloured blobs with wrapped pieces merged, left to right."""
    lab, n = ndimage.label(boots_mask)
    objs = []
    for k in range(1, n + 1):
        ys, xs = np.where(lab == k)
        if len(xs) < min_px:
            continue
        objs.append({
            "n": int(len(xs)), "cx": float(xs.mean()),
            "x0": int(xs.min()), "x1": int(xs.max()) + 1,
            "y0": int(ys.min()), "y1": int(ys.max()) + 1,
        })
    objs.sort(key=lambda o: o["cx"])
    merged = []
    for o in objs:
        prev = merged[-1] if merged else None
        if prev is not None and o["x0"] < prev["x1"] + 4 and abs(o["y0"] - prev["y1"]) <= 3:
            tot = prev["n"] + o["n"]
            prev["cx"] = (prev["cx"] * prev["n"] + o["cx"] * o["n"]) / tot
            prev["n"] = tot
            prev["x0"] = min(prev["x0"], o["x0"])
            prev["x1"] = max(prev["x1"], o["x1"])
            prev["y0"] = min(prev["y0"], o["y0"])
            prev["y1"] = max(prev["y1"], o["y1"])
        else:
            merged.append(dict(o))
    return merged


def measure_stride(frames, m):
    """Grounded-boot tracking: how far the foot on the ground line retreats."""
    grounded, objects = [], []
    for k in range(FRAMES):
        objs = boot_objects(frames[k], m[k]["boots"])
        objects.append([(round(o["cx"], 1), o["y0"], o["y1"]) for o in objs])
        if not objs:
            grounded.append(None)
            continue
        g = max(objs, key=lambda o: (o["y1"], o["n"]))
        grounded.append(round(g["cx"], 1))
    deltas = []
    for k in range(FRAMES):
        a, b = grounded[k], grounded[(k + 1) % FRAMES]
        deltas.append(round(a - b, 1) if a is not None and b is not None else 0.0)
    retreats = [d for d in deltas if d > 0]
    travel = [d for d in retreats if d >= RETREAT_EPS]
    drawn = float(sum(retreats))
    per_frame = drawn / FRAMES if drawn > 0 else 0.0
    out = {
        "boot_objects": objects,
        "grounded_boot_x": grounded,
        "grounded_step_px": deltas,
        "backward_retreats_px": retreats,
        "retreat_frames": len(travel),
        "drawn_stride_px_per_cycle": round(drawn, 1),
        "drawn_stride_px_per_frame": round(per_frame, 2),
    }
    if per_frame > 0:
        match_fps = RUN_SPEED / per_frame
        out["ground_match_fps"] = round(match_fps, 1)
        out["slide_by_fps"] = {
            str(f): round(1.0 - drawn * f / (RUN_SPEED * FRAMES), 4) for f in FPS_CANDIDATES
        }
        out["run_speed_px_s"] = RUN_SPEED
        out["recommended_fps"] = RECOMMENDED_FPS
        out["recommended_slide"] = round(1.0 - drawn * RECOMMENDED_FPS / (RUN_SPEED * FRAMES), 4)
        out["recommended_cycle_seconds"] = round(FRAMES / float(RECOMMENDED_FPS), 4)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR, help="directory holding the sprites")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()

    frames = load_sheet(os.path.join(args.dir, "player_run.png"))
    idle = load_rgba(os.path.join(args.dir, "player_idle.png"))
    palette = set()
    for name in ("player_idle", "player_jump", "player_hurt"):
        arr = load_rgba(os.path.join(args.dir, name + ".png"))
        palette |= {tuple(int(v) for v in c) for c in arr[arr[:, :, 3] > 128][:, :3]}

    metrics = {
        "dir": os.path.relpath(args.dir, ROOT),
        "frames": FRAMES,
        "frame_size": [W, H],
        "sheet_size": [W * FRAMES, H],
        "palette_colors": len(palette),
    }
    failures = []

    def check(cond, msg):
        if not cond:
            failures.append(msg)
            print("FAIL", msg)

    m = [masks(f) for f in frames]
    mi = walk_masks(idle)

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
    legs, boot_lo, boot_hi, boot_ext, glove_cx, glove_lo = [], [], [], [], [], []
    for x in m:
        xs = np.where(x["alpha"][84:112])[1]
        legs.append(int(xs.max() - xs.min() + 1) if len(xs) else 0)
        bx = np.where(x["boots"])[1]
        boot_lo.append(int(bx.min()))
        boot_hi.append(int(bx.max()) + 1)
        boot_ext.append(int(bx.max() - bx.min() + 1))
        gx = np.where(x["gloves"])[1]
        glove_cx.append(round(float(gx.mean()), 1) if len(gx) else -1.0)
        glove_lo.append(int(gx.min()) if len(gx) else -1)
    metrics["leg_span"] = legs
    metrics["boot_left"] = boot_lo
    metrics["boot_right"] = boot_hi
    metrics["boot_extent"] = boot_ext
    metrics["glove_centroid_x"] = glove_cx
    metrics["glove_left_x"] = glove_lo
    check(max(legs) - min(legs) >= MIN_LEG_SPAN_RANGE,
          "the legs must open and close across the cycle (wide run stride)")
    check(max(boot_ext) >= MIN_BOOT_EXTENT,
          f"the widest boot-to-boot span must reach {MIN_BOOT_EXTENT}px, got {max(boot_ext)}")
    check(max(boot_lo) - min(boot_lo) >= MIN_BOOT_TRAVEL, "the back boot must travel forward")
    check(max(boot_hi) - min(boot_hi) >= MIN_BOOT_TRAVEL, "the front boot must travel back")
    check(min(glove_cx) > 0, "the gloves must stay visible in every frame")
    check(max(glove_cx) - min(glove_cx) >= MIN_GLOVE_SWING, "the arms must pump across the cycle")
    check(max(glove_lo) - min(glove_lo) >= MIN_GLOVE_TRAVEL, "the fists must pump front to back")

    # ------------------------------------------------ cross-frame consistency
    idle_tpl, idle_box = head_crop(mi)
    metrics["idle_head_size"] = [int(idle_tpl.shape[1]), int(idle_tpl.shape[0])]
    head_iou, head_x, head_y = [], [], []
    jc = [jacket_cx(x) for x in m]
    for k in range(FRAMES):
        score, (mx, my) = head_match(m[k]["alpha"], idle_tpl)
        head_iou.append(round(score, 4))
        head_x.append(round(mx + idle_tpl.shape[1] / 2.0, 2))
        head_y.append(int(my))
    metrics["head_iou_vs_idle"] = head_iou
    metrics["head_match_x"] = head_x
    metrics["head_match_y"] = head_y
    metrics["head_iou_min"] = min(head_iou)
    head_dx_range = round(max(head_x) - min(head_x), 2)
    head_dy_range = max(head_y) - min(head_y)
    metrics["head_dx_range"] = head_dx_range
    metrics["head_dy_range"] = head_dy_range
    check(min(head_iou) >= MIN_HEAD_IOU_IDLE,
          f"head silhouette vs idle {min(head_iou)} < {MIN_HEAD_IOU_IDLE}")
    check(head_dx_range <= MAX_HEAD_DX_RANGE,
          f"head horizontal travel {head_dx_range}px > {MAX_HEAD_DX_RANGE}px")
    check(head_dy_range <= MAX_HEAD_DY_RANGE,
          f"head vertical travel {head_dy_range}px > {MAX_HEAD_DY_RANGE}px")
    check(head_dy_range <= bob + 1,
          f"head match y range {min(head_y)}..{max(head_y)} does not follow the bob {bob}")

    head_off = [round(hx - j, 2) for hx, j in zip(head_x, jc)]
    metrics["jacket_center_x"] = [round(v, 2) for v in jc]
    metrics["jacket_center_range"] = round(max(jc) - min(jc), 2)
    metrics["head_offset_x"] = head_off
    metrics["head_offset_range"] = round(max(head_off) - min(head_off), 2)
    check(metrics["jacket_center_range"] <= MAX_JACKET_CX_RANGE,
          f"torso centre range {metrics['jacket_center_range']}px > {MAX_JACKET_CX_RANGE}px")
    check(metrics["head_offset_range"] <= MAX_HEAD_OFFSET_RANGE,
          f"head offset range {metrics['head_offset_range']}px > {MAX_HEAD_OFFSET_RANGE}px")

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
    half_iou = [round(iou(m[k]["alpha"], m[(k + FRAMES // 2) % FRAMES]["alpha"]), 4)
                for k in range(FRAMES // 2)]
    metrics["half_cycle_iou"] = half_iou
    check(max(half_iou) <= MAX_HALF_CYCLE_IOU,
          f"half-cycle IoU {max(half_iou)} > {MAX_HALF_CYCLE_IOU}: the sheet repeats a shorter loop")

    for i in range(FRAMES):
        for j in range(i + 1, FRAMES):
            check(int(np.abs(frames[i] - frames[j]).max()) > 0, f"frames {i}/{j} must differ")

    # ---------------------------------------------------------- stride / slide
    stride = measure_stride(frames, m)
    metrics["stride"] = stride
    check(stride["drawn_stride_px_per_cycle"] >= MIN_STRIDE_PX,
          f"drawn ground travel {stride['drawn_stride_px_per_cycle']}px < {MIN_STRIDE_PX}px")
    check(stride["retreat_frames"] >= MIN_RETREAT_FRAMES,
          f"only {stride['retreat_frames']} frames move the grounded boot backward")

    if not args.no_write:
        os.makedirs(os.path.dirname(METRICS_OUT), exist_ok=True)
        with open(METRICS_OUT, "w") as fh:
            json.dump(metrics, fh, indent=2)
    print(json.dumps(metrics, indent=2))
    if "ground_match_fps" in stride:
        print("stride: drawn %.1fpx/cycle -> ground-matched fps %.1f at %.0fpx/s; slide %s"
              % (stride["drawn_stride_px_per_cycle"], stride["ground_match_fps"], RUN_SPEED,
                 stride["slide_by_fps"]))
    if failures:
        print(f"VERIFY RUN FAIL ({len(failures)})")
        raise SystemExit(1)
    print("VERIFY RUN OK")


if __name__ == "__main__":
    main()
