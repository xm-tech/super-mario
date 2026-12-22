#!/usr/bin/env python3
"""Extract a walk sprite sheet from the Wan-generated reference video.

Pipeline stage 3: video -> 8 clean 64x112 frames -> 512x112 sheet.

Usage:
  python3 tools/build_walk_from_ai_video.py \
      --video art/captures/video/wan_walk.mp4 \
      --indices 4,7,10,13,16,19,22,25

The video is expected to show the character roughly centred in the frame with
the same layout as art/raw/wan_start_idle.png (704x704, character at x=160..544,
y=16..688). The script crops that region, removes the white background, quantises
to a small palette, aligns feet to the bottom, and writes the sheet.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import av
import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FRAME_W, FRAME_H = 64, 112
COUNT = 8
DEFAULT_CROP = (160, 16, 544, 688)


def decode(video: str) -> list[np.ndarray]:
    frames = []
    with av.open(video) as container:
        stream = container.streams.video[0]
        for frame in container.decode(stream):
            frames.append(frame.to_ndarray(format="rgb24"))
    return frames


def remove_background(rgb: np.ndarray) -> np.ndarray:
    """Alpha 0 for near-neutral white connected to the frame border."""
    h, w, _ = rgb.shape
    lo = rgb.min(axis=2).astype(np.int16)
    hi = rgb.max(axis=2).astype(np.int16)
    near = ((lo >= 200) & ((hi - lo) <= 28)).astype(np.uint8)
    filled = near.copy()
    mask = np.zeros((h + 2, w + 2), np.uint8)
    seeds = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
             (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]
    for x, y in seeds:
        if filled[y, x]:
            cv2.floodFill(filled, mask, (x, y), 0, flags=8)
    alpha = np.where(filled > 0, 0, 255).astype(np.uint8)
    return alpha


def clean_frame(rgb: np.ndarray) -> Image.Image:
    img = Image.fromarray(rgb).resize((FRAME_W, FRAME_H), Image.NEAREST)
    arr = np.asarray(img.convert("RGB"))
    alpha = remove_background(arr)
    q = img.quantize(colors=32, method=Image.MEDIANCUT).convert("RGB")
    qa = np.asarray(q).copy()
    out = np.dstack([qa, alpha])
    return Image.fromarray(out, "RGBA")


def align(frame: Image.Image) -> Image.Image:
    """Put the lowest opaque row on the bottom and the bbox centre at x=32."""
    a = np.asarray(frame)
    ys, xs = np.where(a[:, :, 3] > 0)
    if len(xs) == 0:
        return frame
    dx = int(round(32 - (int(xs.min()) + int(xs.max())) / 2))
    dy = 111 - int(ys.max())
    out = Image.new("RGBA", (FRAME_W, FRAME_H), (0, 0, 0, 0))
    out.paste(frame, (dx, dy), frame)
    return out


def build(args) -> None:
    frames = decode(args.video)
    n = len(frames)
    if n == 0:
        raise SystemExit(f"no frames decoded from {args.video}")
    if args.indices:
        idx = [int(x) for x in args.indices.split(",")]
    else:
        start = int(round(n * args.start))
        end = int(round(n * args.end))
        idx = [int(round(v)) for v in np.linspace(start, end, COUNT)]
    idx = [min(max(0, i), n - 1) for i in idx]
    print(f"decoded {n} frames; picking {idx}", flush=True)

    crop = tuple(args.crop)
    cleaned = []
    for i in idx:
        rgb = frames[i]
        c = rgb[crop[1]:crop[3], crop[0]:crop[2]]
        cleaned.append(align(clean_frame(c)))
    sheet = Image.new("RGBA", (FRAME_W * len(cleaned), FRAME_H), (0, 0, 0, 0))
    for k, f in enumerate(cleaned):
        sheet.alpha_composite(f, (k * FRAME_W, 0))
    sheet.save(args.out)
    print(f"wrote {args.out} ({sheet.width}x{sheet.height})", flush=True)

    # previews
    preview_dir = Path(args.preview)
    preview_dir.mkdir(parents=True, exist_ok=True)
    scale = 6
    cells = []
    for i, f in zip(idx, cleaned):
        big = f.resize((FRAME_W * scale, FRAME_H * scale), Image.NEAREST)
        bg = Image.new("RGBA", big.size, (246, 246, 246, 255))
        bg.alpha_composite(big)
        cells.append((i, bg))
    pw, ph = cells[0][1].size
    sheet_prev = Image.new("RGB", (pw * len(cells), ph + 24), (232, 232, 232))
    from PIL import ImageDraw
    d = ImageDraw.Draw(sheet_prev)
    for k, (i, bg) in enumerate(cells):
        sheet_prev.paste(bg.convert("RGB"), (k * pw, 24))
        d.text((k * pw + 6, 6), f"f{i}", fill=(0, 0, 0))
    sheet_prev.save(preview_dir / "walk_8f_contact_sheet.png")
    gif_frames = [f.resize((FRAME_W * scale, FRAME_H * scale), Image.NEAREST).convert("RGBA")
                  for f in cleaned]
    gif_frames[0].save(preview_dir / "walk_8f_preview.gif", save_all=True,
                       append_images=gif_frames[1:], duration=125, loop=0, disposal=2)
    alpha_counts = [int((np.asarray(f)[:, :, 3] > 0).sum()) for f in cleaned]
    metrics = {
        "video": args.video,
        "decoded_frames": n,
        "selected": idx,
        "frames": len(cleaned),
        "size": [sheet.width, sheet.height],
        "alpha_pixels": alpha_counts,
        "crop": list(crop),
    }
    (preview_dir / "walk_8f_metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="art/captures/video/wan_walk.mp4")
    ap.add_argument("--out", default="assets/sprites/player_walk.png")
    ap.add_argument("--preview", default="art/captures/walk_rig")
    ap.add_argument("--indices", default="")
    ap.add_argument("--start", type=float, default=0.15)
    ap.add_argument("--end", type=float, default=0.9)
    ap.add_argument("--crop", nargs=4, type=int, default=list(DEFAULT_CROP))
    args = ap.parse_args()
    os.chdir(ROOT)
    build(args)


if __name__ == "__main__":
    main()
