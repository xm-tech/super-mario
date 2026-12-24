#!/usr/bin/env python3
"""Build the hero run sheet from one H3-Max first/last-frame run video.

Same deterministic pipeline as tools/build_hero_from_video.py (the walk
builder): key magenta, scale EVERY frame by FACE WIDTH (largest skin blob) so
the head-to-body ratio is identical in every frame, centre the torso, drop the
feet on the bottom row, snap every opaque colour onto the idle/jump/hurt
32-colour palette, paint the outermost 1px alpha ring with the palette's
darkest colour, then pick one closed cycle and sample 8 evenly spaced phases.

Differences from the walk sheet (deliberate, see ART_SPEC.md "Hero run"):

* frame canvas is 128x112 instead of 96x112.  A run stride is much wider than
  a walk step: around the torso the widest run frame needs 125px at the same
  face-width scale.  On a 96px canvas the wide-stride frames would have to
  shrink 8-29% to fit (the character would visibly pump) or be clipped, so the
  run frame is 128px wide and 112px tall - identical height, identical face
  width (12.513px, the idle/walk scale), identical feet-on-bottom-row rule.
* the cycle picker rejects a "double period": on the run clip pick_cycle's
  raw score prefers a 32-frame window (two identical 16-frame strides) whose
  8 samples are only 4 poses repeated twice.  The run picker passes
  max_half_dup=0.74 so the sampled half-cycles have to differ (legs swap /
  silhouette changes) and the 8 frames are 8 distinct poses.
* horizontal placement is on the SILHOUETTE CENTROID (mass centre), not on the
  teal jacket mask that normalize() uses.  The teal classifier also catches the
  pumping sleeves (and some trousers), so on a run it swings ~14px per cycle
  and drags the whole figure - head included - left and right.  Mass-centring
  pins the body on the canvas centre; the head then moves ~1px sideways across
  the cycle (the source clip's own in-place head travel is ~7px).
* the cycle picker is asked to keep the head steady: pick_cycle's optional
  extra_penalty adds the per-frame idle-head template travel (x, y above a
  HEAD_BAND_PX band, low IoU) to the score, so windows that keep the head calm win.
* vertical safety net: the clip's own run cycle bounces the head top 8px and
  the largest single-frame jump is 8px (12fps = 83ms), which read as an
  abrupt vertical jolt; no other closed window in the clip is calmer (the ten
  windows whose start pose matches their end pose all bounce 8-12px). So the
  picked frames are rescaled vertically (bottom row fixed, 2% at most, outline
  repainted) until the head top stays inside a HEAD_BAND_PX = 4px band: the
  bob and the worst single-frame jump are both halved.

Usage (ComfyUI venv python, it has numpy / PIL / scipy / cv2):
    tools/build_hero_run_from_video.py
    tools/build_hero_run_from_video.py --video art/raw/hero_run_video/h3_run_20261224.mp4
    tools/build_hero_run_from_video.py --staging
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
from build_hero_from_video import (  # noqa: E402
    FRAMES,
    SH,
    SOURCES,
    FitError,
    build_palette,
    darkest,
    face_bbox,
    key_crop,
    normalize,
    pick_cycle,
    read_video_frames,
    unify_outline,
)
from verify_run import head_match, masks as run_masks  # noqa: E402
from verify_walk import head_crop, load_rgba, masks as walk_masks  # noqa: E402

RUN_W, RUN_H = 128, 112          # run frame canvas (same height as the walk frame)
RUN_SPEED = 520.0                # scripts/player/player.gd RUN_SPEED
RUN_ANIM_FPS = 12.0              # scripts/player/player.gd RUN_ANIM_FPS
MAX_HALF_DUP = 0.74              # reject a period whose two halves are the same poses
HEAD_BAND_PX = 4                 # head-top travel budget after vertical stabilization
HEAD_IOU_FLOOR = 0.90            # head template IoU below which the picker pays a penalty
HEAD_PENALTY_DX = 0.10           # score cost per px of head sideways travel
HEAD_PENALTY_DY = 0.03           # score cost per px of head-top travel beyond HEAD_BAND_PX
HEAD_PENALTY_IOU = 2.0           # score cost per unit of head IoU below HEAD_IOU_FLOOR
VIDEO = "art/raw/hero_run_video/h3_run_20261224.mp4"
SHEET = "assets/sprites/player_run.png"
# GIF preview only; the playback rate itself is wired in scripts/player/player.gd
# (RUN_ANIM_FPS) and measured by tools/verify_run.py.
PREVIEW_FPS = int(RUN_ANIM_FPS)


def shift_x(frame, dx):
    """Translate a frame horizontally by dx px (zero fill), limbs untouched."""
    if dx == 0:
        return frame
    out = np.zeros_like(frame)
    if dx > 0:
        out[:, dx:] = frame[:, :-dx]
    else:
        out[:, :dx] = frame[:, -dx:]
    return out


def mass_center_x(frame):
    """Place the silhouette centroid on the canvas centre (no clipping)."""
    _, xs = np.where(frame[..., 3] > 128)
    x0, x1 = int(xs.min()), int(xs.max())
    dx = int(round(frame.shape[1] / 2.0 - float(xs.mean())))
    dx = max(dx, -x0)
    dx = min(dx, frame.shape[1] - 1 - x1)
    return shift_x(frame, dx), dx


def head_metrics(frame, template):
    """Head position/silhouette with the same idle-head template as verify_run."""
    m = run_masks(frame.astype(np.int16))
    score, (mx, my) = head_match(m["alpha"], template)
    return {
        "x": round(mx + template.shape[1] / 2.0, 2),
        "y": int(my),
        "iou": round(score, 4),
        "top": m["top"],
    }


def head_stability_penalty(head, picks):
    """Score penalty for a candidate window: head sideways travel, head-top
    travel beyond HEAD_BAND_PX, and a weak head silhouette."""
    hx = [head[i]["x"] for i in picks]
    hy = [head[i]["y"] for i in picks]
    iou = min(head[i]["iou"] for i in picks)
    dx = max(hx) - min(hx)
    dy = max(hy) - min(hy)
    return (HEAD_PENALTY_DX * dx
            + HEAD_PENALTY_DY * max(0.0, dy - HEAD_BAND_PX)
            + HEAD_PENALTY_IOU * max(0.0, HEAD_IOU_FLOOR - iou))


def stabilize_vertical(frame, target_top, outline_rgb):
    """Move the head top to target_top while keeping the bottom row on the
    canvas bottom: nearest-row rescale of the figure's height, then repaint the
    1px outline.  Returns (frame, changed)."""
    ys = np.where(frame[..., 3] > 128)[0]
    top = int(ys.min())
    h = RUN_H - top
    h2 = RUN_H - target_top
    if h2 == h or h2 < 1:
        return frame, False
    j = np.arange(h2)
    src = np.clip(np.floor((j + 0.5) * h / h2).astype(int), 0, h - 1)
    out = np.zeros_like(frame)
    out[RUN_H - h2:RUN_H] = frame[RUN_H - h:RUN_H][src]
    return unify_outline(out, outline_rgb), True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=VIDEO, help="H3 run video (first/last frame = anchor)")
    ap.add_argument("--out", help="override the sheet path")
    ap.add_argument("--staging", action="store_true",
                    help="write into art/processed/hero instead of assets/sprites")
    args = ap.parse_args()

    video_rel = args.video
    if args.out:
        sheet_rel = args.out
    elif args.staging:
        sheet_rel = "art/processed/hero/player_run.png"
    else:
        sheet_rel = SHEET

    stills = {name: key_crop(os.path.join(ROOT, rel)) for name, rel in SOURCES.items()}
    palette = build_palette(list(stills.values()))
    tree = cKDTree(palette.astype(np.float64))
    outline = darkest(palette)

    anchor = np.asarray(stills["idle"]).astype(np.int32)
    fb = face_bbox(anchor)
    target_face_w = (fb[2] - fb[0]) * (SH / float(stills["idle"].size[1]))
    # The head template is the shipped idle sprite's head silhouette - the exact
    # template tools/verify_run.py and tests/run_anim_test.gd match every frame
    # against.
    idle_sprite = load_rgba(os.path.join(ROOT, "assets/sprites/player_idle.png"))
    head_tpl = head_crop(walk_masks(idle_sprite))[0]

    raw = read_video_frames(os.path.join(ROOT, video_rel))
    norm, infos, orig, skipped = [], [], [], []
    for i, im in enumerate(raw):
        try:
            arr, info = normalize(im, (RUN_W, RUN_H), target_face_w, tree, palette, outline, "frame%d" % i)
        except FitError as exc:
            skipped.append({"frame": i, "reason": str(exc)})
            continue
        norm.append(arr)
        infos.append(info)
        orig.append(i)
    frames = {orig[k]: norm[k] for k in range(len(norm))}
    info_by_orig = {orig[k]: infos[k] for k in range(len(norm))}
    shrink_by_orig = {orig[k]: infos[k]["shrink_to_fit"] for k in range(len(norm))}
    if len(frames) < FRAMES * 2:
        raise SystemExit("only %d usable frames; regenerate the video" % len(frames))

    # 1. horizontal placement on the silhouette centroid (see module docstring).
    for i in list(frames):
        frames[i], shift = mass_center_x(frames[i])
        info_by_orig[i]["mass_center_shift_px"] = shift

    # 2. head stability per frame + window score.
    head_by_orig = {i: head_metrics(frames[i], head_tpl) for i in frames}
    picks, cycle = pick_cycle(
        frames, list(frames.keys()), shrink_by_orig,
        max_half_dup=MAX_HALF_DUP,
        extra_penalty=lambda p: head_stability_penalty(head_by_orig, p),
    )

    # 3. vertical safety net: keep the head top inside a HEAD_BAND_PX band (the
    #    clip's own cycle bounces 8px, which read as an abrupt jolt).
    tops = [head_by_orig[i]["top"] for i in picks]
    if max(tops) - min(tops) > HEAD_BAND_PX:
        band_lo = int(round((min(tops) + max(tops)) / 2.0 - HEAD_BAND_PX / 2.0))
        band_lo = max(0, min(band_lo, RUN_H - 1 - HEAD_BAND_PX))
    else:
        band_lo = min(tops)
    targets = [min(max(t, band_lo), band_lo + HEAD_BAND_PX) for t in tops]
    picked, vertical_moves = [], []
    for k, i in enumerate(picks):
        f, moved = stabilize_vertical(frames[i], targets[k], outline)
        if moved:
            f, shift = mass_center_x(f)
            info_by_orig[i]["mass_center_shift_px"] = info_by_orig[i]["mass_center_shift_px"] + shift
            vertical_moves.append({"frame": i, "top": tops[k], "target_top": targets[k]})
        picked.append(f)

    sheet = np.zeros((RUN_H, RUN_W * FRAMES, 4), np.uint8)
    for k, f in enumerate(picked):
        sheet[:, k * RUN_W:(k + 1) * RUN_W] = f

    # Hard invariants of the delivered sheet (same contract as the walk sheet).
    for k, f in enumerate(picked):
        if not (f[-1, :, 3] > 0).any():
            raise SystemExit("frame %d: bottom row is not on the canvas bottom" % k)
    pal_set = {tuple(int(v) for v in c) for c in palette}
    for k, f in enumerate(picked):
        op = f[..., 3] > 0
        for c in np.unique(f[op][:, :3], axis=0):
            if tuple(int(v) for v in c) not in pal_set:
                raise SystemExit("frame %d: colour %s is not in the idle/jump/hurt palette" % (k, list(c)))

    sheet_path = os.path.join(ROOT, sheet_rel)
    os.makedirs(os.path.dirname(sheet_path), exist_ok=True)
    Image.fromarray(sheet).save(sheet_path, "PNG", optimize=True)

    final_head = [head_metrics(f, head_tpl) for f in picked]
    head_x = [h["x"] for h in final_head]
    head_y = [h["y"] for h in final_head]
    metrics = {
        "sheet": sheet_rel,
        "video": video_rel,
        "video_fps": round(float(cv2_fps(video_rel)), 3),
        "frames": FRAMES,
        "frame_size": [RUN_W, RUN_H],
        "sheet_size": [RUN_W * FRAMES, RUN_H],
        "palette_colors": int(len(palette)),
        "outline_rgb": [int(v) for v in outline],
        "target_face_w_px": round(target_face_w, 3),
        "frames_total": len(raw),
        "frames_usable": len(norm),
        "frames_skipped": skipped,
        "frames_used": picks,
        "cycle": cycle,
        "run_anim_fps": RUN_ANIM_FPS,
        "head_template_size": [int(head_tpl.shape[1]), int(head_tpl.shape[0])],
        "head_per_frame": final_head,
        "head_dx_range": round(max(head_x) - min(head_x), 2),
        "head_dy_range": max(head_y) - min(head_y),
        "head_iou_min": min(h["iou"] for h in final_head),
        "vertical_stabilization": {
            "head_band_px": HEAD_BAND_PX,
            "band": [band_lo, band_lo + HEAD_BAND_PX],
            "moved": vertical_moves,
        },
        "per_frame": [info_by_orig[i] for i in picks],
    }

    proc_dir = os.path.join(ROOT, "art/processed/hero")
    cap_dir = os.path.join(ROOT, "art/captures/hero")
    os.makedirs(proc_dir, exist_ok=True)
    os.makedirs(cap_dir, exist_ok=True)
    with open(os.path.join(proc_dir, "hero_run_metrics.json"), "w") as fh:
        json.dump(metrics, fh, indent=2)

    # 8x preview strip + looping gif for eyeballing the cycle.
    bg = Image.new("RGBA", (sheet.shape[1], RUN_H), (242, 242, 242, 255))
    bg.alpha_composite(Image.fromarray(sheet))
    bg.resize((bg.width * 8, bg.height * 8), Image.Resampling.NEAREST).save(
        os.path.join(cap_dir, "run_8f_preview_8x.png"))
    gif_tiles = []
    for f in picked:
        tile = Image.new("RGBA", (RUN_W, RUN_H), (242, 242, 242, 255))
        tile.alpha_composite(Image.fromarray(f))
        gif_tiles.append(tile.convert("RGB"))
    p0 = gif_tiles[0].convert("P", palette=Image.Palette.ADAPTIVE, colors=64)
    gif_frames = [p0] + [t.quantize(palette=p0, dither=Image.Dither.NONE) for t in gif_tiles[1:]]
    gif_frames[0].save(
        os.path.join(cap_dir, "run_8f.gif"),
        save_all=True, append_images=gif_frames[1:],
        duration=int(round(1000.0 / PREVIEW_FPS)), loop=0)

    print(json.dumps(metrics, indent=2))
    print("wrote", sheet_rel)


def cv2_fps(video_rel):
    import cv2

    cap = cv2.VideoCapture(os.path.join(ROOT, video_rel))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return fps


if __name__ == "__main__":
    main()
