#!/usr/bin/env python3
"""Build the original explorer hero sprites from one anchor frame.

Static poses (idle / jump / hurt) come from the anchor frame and two
reference-generated poses.  The walk sheet comes from an H3-Max
first/last-frame video whose first and last frame are the anchor.

Every frame goes through the same deterministic pipeline:

1. key the magenta background, keep the main alpha components, crop to bbox
2. scale by FACE WIDTH (largest skin blob), never by bounding-box height, so
   the head-to-body ratio is identical in every frame
3. align the jacket (torso) centre on the canvas centre, feet on the bottom row
4. snap every opaque colour onto one canonical palette built from the static
   poses, so colours cannot drift between frames
5. paint the outermost 1px alpha ring with the palette's darkest colour so the
   outline weight is identical in every frame

Usage (ComfyUI venv python, it has numpy / PIL / scipy / cv2):
    tools/build_hero_from_video.py --staging
    tools/build_hero_from_video.py --video art/raw/hero_video/h3_walk.mp4 --staging
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.cluster.vq import kmeans2
from scipy.spatial import cKDTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components, resize_pm  # noqa: E402

class FitError(Exception):
    """A frame cannot be normalised without breaking the size contract."""


SW, SH = 64, 112          # static pose canvas
W, H = 96, 112            # walk frame canvas
FRAMES = 8                # walk frames per cycle
PALETTE_SIZE = 32
MAX_SHRINK = 0.05         # refuse to shrink a pose more than this to fit
MAX_STATIC_STEP_IOU = 0.85  # a cycle whose smallest step is above this is not moving
MAX_HALF_CYCLE_IOU = 0.85   # start vs half period must differ: the legs have to swap

SOURCES = {
    "idle": "art/raw/hero_anchor/anchor_1.png",
    "jump": "art/raw/hero_anchor/jump_2.png",
    "hurt": "art/raw/hero_anchor/hurt_2.png",
}
OUT_NAMES = {
    "idle": "player_idle.png",
    "jump": "player_jump.png",
    "hurt": "player_hurt.png",
    "walk": "player_walk.png",
}


# --------------------------------------------------------------------- colour
def hsv_parts(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0)
    d = np.maximum(mx - mn, 1)
    hue = np.zeros_like(mx, dtype=np.float64)
    mr = (mx == r) & (mx != mn)
    mg = (mx == g) & (mx != mn)
    mb = (mx == b) & (mx != mn)
    hue[mr] = ((g - b)[mr] / d[mr]) % 6
    hue[mg] = ((b - r)[mg] / d[mg]) + 2
    hue[mb] = ((r - g)[mb] / d[mb]) + 4
    return hue * 60.0, sat, mx


def largest_component(mask):
    lab, n = ndimage.label(mask)
    if n == 0:
        return None
    sizes = ndimage.sum(mask, lab, index=np.arange(1, n + 1))
    k = int(np.argmax(sizes)) + 1
    ys, xs = np.where(lab == k)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def face_bbox(a):
    """Largest skin blob: stable across poses, so it is the scale reference."""
    op = a[..., 3] > 128
    hue, sat, mx = hsv_parts(a)
    skin = op & (hue >= 12) & (hue < 42) & (sat >= 0.18) & (sat < 0.55) & (mx >= 170)
    return largest_component(skin)


def jacket_center_x(a):
    """Mean x of the teal jacket: the torso centre used for alignment."""
    op = a[..., 3] > 128
    hue, sat, mx = hsv_parts(a)
    teal = op & (hue >= 160) & (hue < 200) & (sat >= 0.45)
    if not teal.any():
        return a.shape[1] / 2.0
    _, xs = np.where(teal)
    return float(xs.mean())


def build_palette(images, k=PALETTE_SIZE, seed=0):
    px = []
    for im in images:
        arr = np.asarray(im)
        px.append(arr[arr[..., 3] > 200][:, :3])
    data = np.concatenate(px).astype(np.float64)
    rng = np.random.default_rng(seed)
    if len(data) > 300000:
        data = data[rng.choice(len(data), 300000, replace=False)]
    centroids, _ = kmeans2(data, k, minit="++", seed=seed)
    palette = np.clip(np.round(centroids), 0, 255).astype(np.uint8)
    return np.unique(palette, axis=0)


def darkest(palette):
    lum = palette.astype(np.float64) @ np.array([0.299, 0.587, 0.114])
    return palette[int(np.argmin(lum))]


def snap(arr, tree, palette):
    out = arr.copy()
    op = out[..., 3] > 0
    if op.any():
        _, idx = tree.query(out[..., :3][op].astype(np.float64))
        out[..., :3][op] = palette[idx]
    return out


def unify_outline(arr, outline_rgb):
    mask = arr[..., 3] > 0
    edge = mask & ~ndimage.binary_erosion(mask)
    out = arr.copy()
    out[edge, 0] = outline_rgb[0]
    out[edge, 1] = outline_rgb[1]
    out[edge, 2] = outline_rgb[2]
    return out


# ------------------------------------------------------------------ geometry
def key_crop(path):
    im = Image.open(path).convert("RGBA")
    im = keep_main_components(key_magenta(im))
    bb = im.getbbox()
    if bb is None:
        raise SystemExit("%s: nothing left after keying" % path)
    return im.crop(bb)


def normalize(im, canvas, target_face_w, tree, palette, outline_rgb, label, max_offset=0):
    """Scale by face width, centre the torso, drop the feet on the bottom row.

    max_offset > 0 lets a static pose slide sideways by that many pixels so the
    head size stays identical instead of shrinking the whole figure; walk
    frames pass 0 and must stay exactly torso-centred.
    """
    a = np.asarray(im).astype(np.int32)
    fb = face_bbox(a)
    if fb is None:
        raise FitError("%s: no face blob found" % label)
    face_w = fb[2] - fb[0]
    scale = target_face_w / float(face_w)
    src_w, src_h = im.size
    sw, sh = max(1, int(round(src_w * scale))), max(1, int(round(src_h * scale)))

    def rasterise(w, h):
        resized = resize_pm(im, (w, h), Image.Resampling.BOX)
        arr = np.asarray(resized).copy()
        arr[arr[..., 3] <= 128] = 0
        arr[..., 3] = np.where(arr[..., 3] > 128, 255, 0)
        return arr

    arr = rasterise(sw, sh)
    tcx = jacket_center_x(arr)
    need_w = 2.0 * max(tcx, sw - tcx)

    shift = 0.0
    if need_w > canvas[0] and sw <= canvas[0] and max_offset > 0:
        shift = min((need_w - canvas[0]) / 2.0, float(max_offset))

    shrink = 1.0
    if sw > canvas[0] or sh > canvas[1] or (need_w - 2.0 * shift) > canvas[0]:
        shrink = min(1.0, canvas[0] / float(sw), canvas[1] / float(sh))
        if (need_w - 2.0 * shift) > canvas[0]:
            shrink = min(shrink, canvas[0] / (need_w - 2.0 * shift))
    if shrink < 1.0 - MAX_SHRINK:
        raise FitError(
            "%s: needs %.0f%% shrink to fit %dx%d; regenerate a more compact "
            "pose or widen the canvas" % (label, (1.0 - shrink) * 100, canvas[0], canvas[1])
        )
    if shrink < 1.0:
        sw = max(1, int(round(sw * shrink)))
        sh = max(1, int(round(sh * shrink)))
        arr = rasterise(sw, sh)
        tcx = jacket_center_x(arr)

    arr = snap(arr, tree, palette)
    arr = unify_outline(arr, outline_rgb)

    out = np.zeros((canvas[1], canvas[0], 4), np.uint8)
    x0 = int(round(canvas[0] / 2.0 - tcx))
    if max_offset > 0:
        x0 = max(0, min(x0, canvas[0] - sw))
    y0 = canvas[1] - sh
    sx0 = max(0, -x0)
    sy0 = max(0, -y0)
    dx0 = max(0, x0)
    dy0 = max(0, y0)
    cw = min(sw - sx0, canvas[0] - dx0)
    ch = min(sh - sy0, canvas[1] - dy0)
    out[dy0:dy0 + ch, dx0:dx0 + cw] = arr[sy0:sy0 + ch, sx0:sx0 + cw]

    info = {
        "source_size": [src_w, src_h],
        "face_w_src": face_w,
        "scale": round(scale * shrink, 5),
        "shrink_to_fit": round(1.0 - shrink, 4),
        "placed_size": [sw, sh],
        "torso_center_src_x": round(tcx, 2),
        "torso_offset_px": round(dx0 + tcx - canvas[0] / 2.0, 2),
    }
    return out, info


# --------------------------------------------------------------------- static
def build_static(out_dir, tree, palette, outline_rgb, target_face_w):
    results, infos = {}, {}
    for name, rel in SOURCES.items():
        im = key_crop(os.path.join(ROOT, rel))
        try:
            arr, info = normalize(im, (SW, SH), target_face_w, tree, palette, outline_rgb, name, max_offset=4)
        except FitError as exc:
            raise SystemExit(str(exc))
        results[name] = arr
        info["source"] = rel
        infos[name] = info
        Image.fromarray(arr).save(os.path.join(out_dir, OUT_NAMES[name]), "PNG", optimize=True)
    return results, infos


# ----------------------------------------------------------------------- walk
def read_video_frames(path):
    import cv2

    cap = cv2.VideoCapture(path)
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
        frames.append(im.crop(bb))
    cap.release()
    return frames


def frame_iou(a, b):
    ma, mb = a[..., 3] > 0, b[..., 3] > 0
    union = np.logical_or(ma, mb).sum()
    return float(np.logical_and(ma, mb).sum()) / union if union else 1.0


def pick_cycle(frames, usable, shrink=None, max_half_dup=None, extra_penalty=None):
    """Pick one full walk cycle in ORIGINAL frame numbers.

    The window must be contiguous (no skipped frames) so the eight samples are
    evenly spaced in time, its end pose must match its start pose, and the
    cycle has to actually move: a standing-still segment scores a near-perfect
    loop and would otherwise win over the real walk.

    max_half_dup: optional guard for cycles whose two halves are the same
    motion (the picked period is really two identical sub-cycles, so the eight
    samples repeat four poses twice).  A candidate is rejected when the pose
    at phase k matches the pose half a sheet later (k + FRAMES/2) better than
    this IoU.  Default None keeps the walk / enemy picks unchanged.

    extra_penalty: optional callable(frames_dict, picks) -> float (>= 0)
    subtracted from a candidate's score.  The run builder uses it to prefer
    windows whose sampled frames keep the head steady.  Default None keeps the
    walk / enemy picks unchanged.
    """
    usable = sorted(usable)
    shrink = shrink or {}
    if len(usable) < FRAMES * 2:
        raise SystemExit("only %d usable frames; regenerate the video" % len(usable))
    last = usable[-1]
    best = None
    for period in range(FRAMES, last // 2 + 1):
        for start in usable:
            if start + period > last:
                continue
            if not all(i in frames for i in range(start, start + period + 1)):
                continue
            close = frame_iou(frames[start], frames[start + period])
            half = frame_iou(frames[start], frames[start + period // 2])
            if half > MAX_HALF_CYCLE_IOU:
                continue
            step = []
            for k in range(FRAMES):
                i0 = start + int(round(k * period / FRAMES))
                i1 = start + int(round(((k + 1) % FRAMES) * period / FRAMES))
                if i1 < i0:
                    i1 += period
                step.append(frame_iou(frames[i0], frames[min(i1, start + period)]))
            if min(step) > MAX_STATIC_STEP_IOU:
                continue
            spread = float(np.std(step))
            picks = [start + int(round(k * period / FRAMES)) for k in range(FRAMES)]
            if max_half_dup is not None:
                half_n = FRAMES // 2
                dup = max(frame_iou(frames[picks[k]], frames[picks[k + half_n]])
                          for k in range(half_n))
                if dup > max_half_dup:
                    continue
            worst_shrink = max(shrink.get(i, 0.0) for i in picks)
            penalty = float(extra_penalty(picks)) if extra_penalty is not None else 0.0
            score = close - spread - 2.0 * worst_shrink - penalty
            if best is None or score > best[0]:
                best = (score, start, period, close, spread, half, worst_shrink, penalty)
    if best is None:
        raise SystemExit("no contiguous usable walk cycle; regenerate the video or widen the frame canvas")
    score, start, period, close, spread, half, worst_shrink, penalty = best
    picks = [start + int(round(k * period / FRAMES)) for k in range(FRAMES)]
    info = {"start": start, "period": period, "loop_iou": round(close, 4),
            "step_iou_std": round(spread, 4), "half_cycle_iou": round(half, 4),
            "score": round(score, 4), "worst_pick_shrink": round(worst_shrink, 4)}
    if extra_penalty is not None:
        info["extra_penalty"] = round(penalty, 4)
    return picks, info


def build_walk(video_path, out_dir, tree, palette, outline_rgb, target_face_w):
    raw = read_video_frames(video_path)
    norm, infos, orig, skipped = [], [], [], []
    for i, im in enumerate(raw):
        try:
            arr, info = normalize(im, (W, H), target_face_w, tree, palette, outline_rgb, "frame%d" % i)
        except FitError as exc:
            skipped.append({"frame": i, "reason": str(exc)})
            continue
        norm.append(arr)
        infos.append(info)
        orig.append(i)
    frames = {orig[i]: norm[i] for i in range(len(norm))}
    info_by_orig = {orig[i]: infos[i] for i in range(len(norm))}
    shrink_by_orig = {orig[i]: infos[i]["shrink_to_fit"] for i in range(len(norm))}
    picks, cycle = pick_cycle(frames, list(frames.keys()), shrink_by_orig)
    sheet = np.zeros((H, W * FRAMES, 4), np.uint8)
    for k, idx in enumerate(picks):
        sheet[:, k * W:(k + 1) * W] = frames[idx]
    Image.fromarray(sheet).save(os.path.join(out_dir, OUT_NAMES["walk"]), "PNG", optimize=True)
    return sheet, {"frames_used": picks, "cycle": cycle,
                   "frames_total": len(raw), "frames_usable": len(norm),
                   "frames_skipped": skipped, "per_frame": [info_by_orig[i] for i in picks]}


# ---------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", help="H3 walk video (first/last frame = anchor)")
    ap.add_argument("--out", default="art/processed/hero", help="output directory")
    ap.add_argument("--staging", action="store_true",
                    help="write into the staging directory instead of assets/sprites")
    args = ap.parse_args()

    out_dir = os.path.join(ROOT, args.out if args.staging else "assets/sprites")
    os.makedirs(out_dir, exist_ok=True)

    stills = {name: key_crop(os.path.join(ROOT, rel)) for name, rel in SOURCES.items()}
    palette = build_palette(list(stills.values()))
    tree = cKDTree(palette.astype(np.float64))
    outline = darkest(palette)

    anchor = np.asarray(stills["idle"]).astype(np.int32)
    fb = face_bbox(anchor)
    face_w = fb[2] - fb[0]
    body_h = stills["idle"].size[1]
    target_face_w = face_w * (SH / float(body_h))

    static, static_info = build_static(out_dir, tree, palette, outline, target_face_w)
    metrics = {
        "out_dir": os.path.relpath(out_dir, ROOT),
        "palette_colors": int(len(palette)),
        "outline_rgb": [int(v) for v in outline],
        "target_face_w_px": round(target_face_w, 3),
        "static": static_info,
    }
    if args.video:
        sheet, walk_info = build_walk(os.path.join(ROOT, args.video), out_dir, tree, palette, outline, target_face_w)
        metrics["walk"] = walk_info

    with open(os.path.join(out_dir, "hero_metrics.json"), "w") as fh:
        json.dump(metrics, fh, indent=2)

    # 4x preview of everything that was written
    tiles = [static["idle"], static["jump"], static["hurt"]]
    if args.video:
        tiles += [sheet[:, k * W:(k + 1) * W] for k in range(FRAMES)]
    widths = [t.shape[1] for t in tiles]
    prev = np.zeros((SH, sum(widths) + 8 * (len(tiles) - 1), 4), np.uint8)
    x = 0
    for t in tiles:
        prev[:, x:x + t.shape[1]] = t
        x += t.shape[1] + 8
    bg = Image.new("RGBA", (prev.shape[1], SH), (242, 242, 242, 255))
    bg.alpha_composite(Image.fromarray(prev))
    bg.resize((bg.width * 4, bg.height * 4), Image.Resampling.NEAREST).save(
        os.path.join(out_dir, "hero_preview_4x.png"))
    print(json.dumps(metrics, indent=2))
    print("wrote", out_dir)


if __name__ == "__main__":
    main()
