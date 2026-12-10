#!/usr/bin/env python3
"""Build the 4-frame walk sheet from clean FLUX.2 reference poses.

A = contact (right leg forward), B = passing, C = opposite contact,
D = passing. The 44px head band of A is stamped onto every frame, so the
head cannot turn or change size while the body animates.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_walk_puppet as b
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = [
    "art/raw/walk_nearback_ref.png",
    "art/raw/walkpose_b_raw.png",
    "art/raw/walkpose_f_raw.png",
    "art/raw/walkpose_h_raw.png",
]


def graft_near_arm(src: Image.Image, dst: Image.Image) -> Image.Image:
    """Copy the visible near arm (skin/white pixels right of the bib) from one
    frame to another, keeping the destination torso intact."""
    s = np.asarray(src.convert("RGBA")).astype(int)
    d = np.asarray(dst.convert("RGBA")).copy()
    R, G, B = s[..., 0], s[..., 1], s[..., 2]
    skin = (R > 175) & (G > 115) & (G < 215) & (B < 170) & (R > G) & (G > B)
    white = (R > 205) & (G > 205) & (B > 205)
    mask = (skin | white) & (s[..., 3] > 0)
    mask[:38] = False
    mask[:, :34] = False
    mask[:, 60:] = False
    mask = ndimage.binary_dilation(mask, iterations=1)
    d[mask] = s[mask].astype(np.uint8)
    return Image.fromarray(d)


def main() -> None:
    base = b.fit(os.path.join(ROOT, SOURCES[0]))
    # Reuse the idle head so the idle -> walk transition does not change the face.
    idle = Image.open(os.path.join(ROOT, "assets/sprites/player_idle.png")).convert("RGBA")
    head = idle.crop((0, 0, b.W, 44))
    frames = []
    for rel in SOURCES:
        f = b.fit(os.path.join(ROOT, rel))
        f.paste((0, 0, 0, 0), (0, 0, b.W, 44))
        f.alpha_composite(head, (0, 0))
        frames.append(f)
    # The passing frame loses the near arm in the source render; borrow the
    # contact frame's arm so the arm is present throughout the cycle.
    frames[1] = graft_near_arm(frames[3], frames[1])
    sheet = Image.new("RGBA", (b.W * 4, b.H), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.alpha_composite(f, (i * b.W, 0))
    out = os.path.join(ROOT, "assets/sprites/player_walk.png")
    sheet.save(out)
    sheet.resize((b.W * 4 * 8, b.H * 8), Image.Resampling.NEAREST).save(
        os.path.join(ROOT, "art/captures/walk_rig/flux_walk_preview_8x.png"))
    print("wrote", out)


if __name__ == "__main__":
    main()
