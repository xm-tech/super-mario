#!/usr/bin/env python3
"""Compose a 4-frame 64x112 walk strip from four single-pose ComfyUI renders.

Usage (ComfyUI venv python):
  python tools/build_walk_cycle.py --poses a,b,c,d --out art/processed/walk_v2.png
Optional --flip a,c  (mirror individual poses to face right).
Also writes an 8x preview contact sheet under art/captures/.
"""
import argparse, os, sys
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components  # noqa: E402

FRAME_W, FRAME_H = 64, 112


def fit_frame(im, flip=False):
    im = key_magenta(im.convert("RGBA"))
    im = keep_main_components(im)
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    if flip:
        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    # fit inside 60x110 keeping aspect, then bottom-center
    max_w, max_h = 60, 110
    scale = min(max_w / im.width, max_h / im.height)
    nw, nh = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    im = im.resize((nw, nh), Image.Resampling.NEAREST)
    frame = Image.new("RGBA", (FRAME_W, FRAME_H), (0, 0, 0, 0))
    frame.alpha_composite(im, ((FRAME_W - nw) // 2, FRAME_H - nh))
    return frame


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--poses", default="a,b,c,d")
    ap.add_argument("--flip", default="")
    ap.add_argument("--out", default="art/processed/walk_v2.png")
    ap.add_argument("--frames-dir", default="art/processed")
    args = ap.parse_args()
    flips = {x.strip() for x in args.flip.split(",") if x.strip()}
    keys = [x.strip() for x in args.poses.split(",") if x.strip()]
    assert len(keys) == 4
    frames = []
    for i, key in enumerate(keys):
        raw = Image.open(os.path.join(ROOT, "art/raw", f"walkpose_{key}_raw.png"))
        fr = fit_frame(raw, flip=key in flips)
        frames.append(fr)
        fr.resize((FRAME_W * 8, FRAME_H * 8), Image.Resampling.NEAREST).save(
            os.path.join(ROOT, args.frames_dir, f"walk_v2_{i+1}_8x.png"))
    sheet = Image.new("RGBA", (FRAME_W * 4, FRAME_H), (0, 0, 0, 0))
    for i, fr in enumerate(frames):
        sheet.alpha_composite(fr, (i * FRAME_W, 0))
    out = os.path.join(ROOT, args.out)
    sheet.save(out)
    prev = sheet.resize((FRAME_W * 4 * 8, FRAME_H * 8), Image.Resampling.NEAREST)
    prev.save(os.path.join(ROOT, "art/captures/walk_v2_sheet_8x.png"))
    print("wrote", out)


if __name__ == "__main__":
    main()
