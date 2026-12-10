#!/usr/bin/env python3
"""Waist-anchored walk builder (stable torso, animated legs).

Four AI poses have different torso widths, so replacing whole frames makes the
head/torso look detached. Instead:
  - two upper bodies (contact A, opposite contact B) keep their own attached
    arms, cropped at the waist and given the same idle head band;
  - legs come from all four poses, pelvis-aligned to x=32 and cropped at the
    crotch so they emerge from a common waist instead of a flat seam;
  - upper A/B alternate: A B A B, while legs run A B C D.
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_walk_puppet as b

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 64, 112
UPPER_H = 90
LEG_TOP = 84
SOURCES = [
    "art/raw/walk_nearback_ref.png",
    "art/raw/walkpose_b_raw.png",
    "art/raw/walkpose_f_raw.png",
    "art/raw/walkpose_h_raw.png",
]


def fit_legs(rel_path: str) -> Image.Image:
    frame = b.fit(os.path.join(ROOT, rel_path))
    legs = frame.crop((0, LEG_TOP, W, H))
    a = np.asarray(legs).astype(int)
    blue = (a[..., 2] > 100) & (a[..., 3] > 128) & (a[..., 0] < 130)
    ys, xs = np.where(blue)
    center = float(xs.mean()) if len(xs) else W / 2
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(legs, (int(round(W / 2 - center)), LEG_TOP))
    return out


def upper_body(rel_path: str, head: Image.Image) -> Image.Image:
    frame = b.fit(os.path.join(ROOT, rel_path)).crop((0, 0, W, UPPER_H))
    frame.paste((0, 0, 0, 0), (0, 0, W, 44))
    frame.alpha_composite(head, (0, 0))
    return frame


def main() -> None:
    idle = Image.open(os.path.join(ROOT, "assets/sprites/player_idle.png")).convert("RGBA")
    head = idle.crop((0, 0, W, 44))
    uppers = [upper_body(SOURCES[0], head), upper_body(SOURCES[2], head)]

    frames: list[Image.Image] = []
    for i, rel in enumerate(SOURCES):
        frame = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        frame.alpha_composite(fit_legs(rel), (0, 0))
        frame.alpha_composite(uppers[i % 2], (0, 0))
        frames.append(frame)

    sheet = Image.new("RGBA", (W * 4, H), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.alpha_composite(f, (i * W, 0))
    out = os.path.join(ROOT, "assets/sprites/player_walk.png")
    sheet.save(out)
    sheet.resize((W * 4 * 8, H * 8), Image.Resampling.NEAREST).save(
        os.path.join(ROOT, "art/captures/walk_rig/rig_preview_8x.png")
    )
    print("wrote", out)


if __name__ == "__main__":
    main()
