#!/usr/bin/env python3
"""Build enemy walk sheets (goomba / koopa) from an H3-Max first/last-frame video.

Same deterministic pipeline as tools/build_hero_from_video.py:

1. key the magenta background, keep the main alpha components
2. scale every frame by ONE constant factor derived from the video's first
   frame (the anchor), so the character can never pump in size between frames
3. keep the horizontal mapping constant (the anchor frame's bbox centre is the
   canvas centre), so the body does not jitter sideways while the legs move
4. place every frame's lowest opaque row on the canvas bottom row, so the
   planted foot is always on the ground line and the body bob stays visible
5. snap every opaque colour onto one canonical palette built from the anchor
   image, then paint the outermost 1px alpha ring with the palette's darkest
   colour so the outline weight is identical in every frame
6. pick one contiguous, closed, actually-moving walk cycle with the hero's
   pick_cycle and sample 8 evenly spaced phases from it; the sampled loop is
   then rotated so sheet frame 0 is the phase closest to the anchor pose, so
   the walk starts on the same pose as the existing single-frame sprite

The hero builder scales per frame by face width and centres the torso; that
does not transfer to these enemies (the goomba turns between three-quarter and
profile, so blob widths change while the character size does not).  The enemy
video keeps the character size and position locked, so a constant transform is
both simpler and more faithful.

All placement geometry (canvas size, x/y offsets, clipping, bottom row) is
measured on the rasterised frames instead of being estimated from source bbox
coordinates times a scale factor, so rule 4 holds to the pixel.

Usage (ComfyUI venv python, it has numpy / PIL / scipy / cv2):
    tools/build_enemy_from_video.py --enemy goomba
    tools/build_enemy_from_video.py --enemy koopa
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components, magenta_count, resize_pm  # noqa: E402
from build_hero_from_video import (  # noqa: E402
    FRAMES,
    PALETTE_SIZE,
    build_palette,
    darkest,
    frame_iou,
    pick_cycle,
    snap,
    unify_outline,
)

ENEMIES = {
    "goomba": {
        "anchor": "art/raw/enemy_anchor/goomba_anchor_clean.png",
        "video": "videos/板栗仔行走循环.mp4",
        "sheet": "assets/sprites/goomba_walk.png",
        # Canvas of the existing single-frame sprite; its art height sets the
        # character size so collision / hurtbox stay matched to the art.
        "base_canvas": (96, 96),
    },
    "koopa": {
        "anchor": "art/raw/koopa_raw.png",
        "video": "videos/乌龟行走循环.mp4",
        "sheet": "assets/sprites/koopa_walk.png",
        "base_canvas": (96, 128),
    },
}


def key_full(path):
    """Keyed anchor image, uncropped (the palette source)."""
    im = Image.open(path).convert("RGBA")
    return keep_main_components(key_magenta(im))


def read_frames(path):
    """Every keyed video frame, uncropped, with its alpha bbox."""
    import cv2

    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = []
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        im = Image.fromarray(rgb).convert("RGBA")
        im = keep_main_components(key_magenta(im), min_frac=0.05)
        bb = im.getbbox()
        if bb is None:
            continue
        frames.append((im, bb))
    cap.release()
    return fps, frames


def rasterise(im, size):
    """Resize in premultiplied space, then hard-threshold the alpha."""
    arr = np.asarray(resize_pm(im, size, Image.Resampling.BOX)).copy()
    arr[arr[..., 3] <= 128] = 0
    arr[..., 3] = np.where(arr[..., 3] > 128, 255, 0)
    return arr


def opaque_bbox(arr):
    """[x0, y0, x1, y1) of the opaque pixels of a rasterised frame."""
    ys, xs = np.where(arr[..., 3] > 0)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--enemy", required=True, choices=sorted(ENEMIES))
    ap.add_argument("--video", help="override the video path")
    ap.add_argument("--out", help="override the sheet path")
    args = ap.parse_args()

    spec = ENEMIES[args.enemy]
    video_rel = args.video or spec["video"]
    sheet_rel = args.out or spec["sheet"]
    base_w, base_h = spec["base_canvas"]

    anchor = key_full(os.path.join(ROOT, spec["anchor"]))
    palette = build_palette([anchor], k=PALETTE_SIZE)
    tree = cKDTree(palette.astype(np.float64))
    outline = darkest(palette)

    fps, raw = read_frames(os.path.join(ROOT, video_rel))
    if len(raw) < FRAMES * 2:
        raise SystemExit("only %d usable frames; regenerate the video" % len(raw))

    # The video's first frame is the anchor: it fixes the character size for
    # every other frame (rule 2).
    src_w, src_h = raw[0][0].size
    ref_bb = raw[0][1]
    ref_h = ref_bb[3] - ref_bb[1]
    scale = base_h / float(ref_h)
    out_size = (max(1, int(round(src_w * scale))), max(1, int(round(src_h * scale))))
    eff = out_size[0] / float(src_w)

    # Rasterise + snap + outline every frame once; everything below is measured
    # on these pixels instead of estimated from source coordinates.
    scaled, rbs = [], []
    for im, _bb in raw:
        arr = unify_outline(snap(rasterise(im, out_size), tree, palette), outline)
        scaled.append(arr)
        rbs.append(opaque_bbox(arr))

    # Constant horizontal mapping (rule 3): the anchor frame's bbox centre is
    # the canvas centre for every frame.  Canvas is wide enough for the widest
    # frame, tall enough for the tallest frame, never smaller than the existing
    # single-frame sprite.
    anchor_cx = (rbs[0][0] + rbs[0][2]) / 2.0
    half_w = max(max(anchor_cx - rb[0], rb[2] - anchor_cx) for rb in rbs)
    canvas_w = max(base_w, int(np.ceil(2.0 * half_w)))
    canvas_h = max(base_h, max(rb[3] - rb[1] for rb in rbs))
    while True:  # rounding the centre to an integer pixel can cost one column
        x_off = int(round(canvas_w / 2.0 - anchor_cx))
        if all(x_off + rb[0] >= 0 and x_off + rb[2] <= canvas_w for rb in rbs):
            break
        canvas_w += 1

    norm, infos = {}, {}
    for i, (arr, rb) in enumerate(zip(scaled, rbs)):
        # Rule 4: this frame's lowest opaque row lands on the canvas bottom row.
        y_off = canvas_h - rb[3]
        dx0, dy0 = x_off + rb[0], y_off + rb[1]
        dx1, dy1 = x_off + rb[2], y_off + rb[3]
        clipped = dx0 < 0 or dy0 < 0 or dx1 > canvas_w or dy1 > canvas_h
        if clipped:
            raise SystemExit("frame %d does not fit the %dx%d canvas" % (i, canvas_w, canvas_h))
        canvas = np.zeros((canvas_h, canvas_w, 4), np.uint8)
        canvas[dy0:dy1, dx0:dx1] = arr[rb[1]:rb[3], rb[0]:rb[2]]
        placed = opaque_bbox(canvas)
        if placed[3] != canvas_h:
            raise SystemExit("frame %d is not bottom-aligned on the canvas" % i)
        norm[i] = canvas
        infos[i] = {
            "source_bbox": [int(v) for v in raw[i][1]],
            "placed_bbox": list(placed),
            "art_height_px": placed[3] - placed[1],
            "art_width_px": placed[2] - placed[0],
            "x_offset": x_off,
            "y_offset": y_off,
            "clipped": clipped,
        }

    picks, cycle = pick_cycle(norm, list(norm.keys()))

    # Rotate the sampled phases so sheet frame 0 is the sampled phase closest to
    # the anchor frame (the existing single-frame sprite): the walk then starts
    # on the sprite's own pose and frame 0's art height matches the sprite.  The
    # sampled set, the phase spacing and the loop are unchanged.
    anchor_ious = [frame_iou(norm[p], norm[0]) for p in picks]
    phase = int(np.argmax(anchor_ious))
    picks = picks[phase:] + picks[:phase]

    # Loop closure of the picked cycle (first phase vs one full period later).
    period = cycle["period"]
    closure_iou = None
    if picks[0] + period <= len(raw) - 1:
        closure_iou = round(frame_iou(norm[picks[0]], norm[picks[0] + period]), 4)

    sheet = np.zeros((canvas_h, canvas_w * FRAMES, 4), np.uint8)
    for k, idx in enumerate(picks):
        sheet[:, k * canvas_w:(k + 1) * canvas_w] = norm[idx]

    # Consistency of the sampled cycle, measured on the finished frames.
    picked = [norm[i] for i in picks]
    heights = [infos[i]["art_height_px"] for i in picks]
    widths = [infos[i]["art_width_px"] for i in picks]
    areas = [int((f[..., 3] > 0).sum()) for f in picked]
    steps = [round(frame_iou(picked[k], picked[(k + 1) % FRAMES]), 4) for k in range(FRAMES)]
    cycle_seconds = period / float(fps)

    # Hard invariants of the delivered sheet.
    for k, f in enumerate(picked):
        if not (f[-1, :, 3] > 0).any():
            raise SystemExit("frame %d: bottom row is not on the canvas bottom" % k)
    pal_set = {tuple(int(v) for v in c) for c in palette}
    for k, f in enumerate(picked):
        op = f[..., 3] > 0
        for c in np.unique(f[op][:, :3], axis=0):
            if tuple(int(v) for v in c) not in pal_set:
                raise SystemExit("frame %d: colour %s is not in the anchor palette" % (k, list(c)))
    magenta_px = magenta_count(Image.fromarray(sheet))
    if magenta_px:
        raise SystemExit("%d magenta pixels survive in the sheet" % magenta_px)

    metrics = {
        "enemy": args.enemy,
        "anchor": spec["anchor"],
        "video": video_rel,
        "sheet": sheet_rel,
        "video_fps": round(float(fps), 3),
        "frames_total": len(raw),
        "scale": round(scale, 5),
        "effective_scale": round(eff, 5),
        "scaled_frame_size": list(out_size),
        "canvas": [canvas_w, canvas_h],
        "sheet_size": [canvas_w * FRAMES, canvas_h],
        "palette_colors": int(len(palette)),
        "outline_rgb": [int(v) for v in outline],
        "anchor_frame_art_height_px": infos[0]["art_height_px"],
        "anchor_frame_art_width_px": infos[0]["art_width_px"],
        "cycle_window_start": cycle["start"],
        "cycle_phase_offset": phase,
        "frames_used": picks,
        "cycle": cycle,
        "cycle_seconds": round(cycle_seconds, 4),
        "suggested_anim_fps": round(FRAMES / cycle_seconds, 2),
        "picked_art_height_px": heights,
        "picked_art_width_px": widths,
        "picked_alpha_area": areas,
        "art_height_range": [min(heights), max(heights)],
        "art_width_range": [min(widths), max(widths)],
        "alpha_area_range": [min(areas), max(areas)],
        "alpha_area_rel_spread": round((max(areas) - min(areas)) / float(np.mean(areas)), 4),
        "picked_step_iou": steps,
        "picked_anchor_iou": [round(frame_iou(norm[p], norm[0]), 4) for p in picks],
        "loop_iou": closure_iou if closure_iou is not None else cycle["loop_iou"],
        "first_last_iou": round(frame_iou(picked[0], picked[-1]), 4),
        "magenta_pixels": int(magenta_px),
        "per_frame": [infos[i] for i in picks],
    }

    sheet_path = os.path.join(ROOT, sheet_rel)
    os.makedirs(os.path.dirname(sheet_path), exist_ok=True)
    Image.fromarray(sheet).save(sheet_path, "PNG", optimize=True)

    proc_dir = os.path.join(ROOT, "art/processed/enemy")
    cap_dir = os.path.join(ROOT, "art/captures/enemy")
    os.makedirs(proc_dir, exist_ok=True)
    os.makedirs(cap_dir, exist_ok=True)
    with open(os.path.join(proc_dir, "%s_metrics.json" % args.enemy), "w") as fh:
        json.dump(metrics, fh, indent=2, ensure_ascii=False)
    with open(os.path.join(cap_dir, "%s_metrics.json" % args.enemy), "w") as fh:
        json.dump(metrics, fh, indent=2, ensure_ascii=False)

    # 8x preview strip + looping gif for eyeballing the cycle.
    bg = Image.new("RGBA", (sheet.shape[1], canvas_h), (242, 242, 242, 255))
    bg.alpha_composite(Image.fromarray(sheet))
    bg.resize((bg.width * 8, bg.height * 8), Image.Resampling.NEAREST).save(
        os.path.join(cap_dir, "%s_walk_8f_preview_8x.png" % args.enemy))
    gif_tiles = []
    for f in picked:
        tile = Image.new("RGBA", (canvas_w, canvas_h), (242, 242, 242, 255))
        tile.alpha_composite(Image.fromarray(f))
        gif_tiles.append(tile.convert("RGB"))
    # One shared palette for the whole gif so colours do not flicker per frame.
    p0 = gif_tiles[0].convert("P", palette=Image.Palette.ADAPTIVE, colors=64)
    gif_frames = [p0] + [t.quantize(palette=p0, dither=Image.Dither.NONE) for t in gif_tiles[1:]]
    gif_frames[0].save(
        os.path.join(cap_dir, "%s_walk_8f.gif" % args.enemy),
        save_all=True, append_images=gif_frames[1:],
        duration=int(round(1000 * cycle_seconds / FRAMES)), loop=0)

    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    print("wrote", sheet_rel)


if __name__ == "__main__":
    main()
