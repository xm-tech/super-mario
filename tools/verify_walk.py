#!/usr/bin/env python3
"""Validate the 4x96x112 walk sheet (tools/build_walk_from_flux.py).

Four FLUX.2 reference drawings (contact / passing / contact / passing) are
post-processed into the idle/hurt/jump style: same height, torso-aligned,
idle head stamped back, colours snapped to the common palette.  The checks
pin what must hold for a real frame-by-frame walk: every frame is a full
character with cap/shirt, overalls, gloves and boots; the boots stay on the
ground line; the legs and arms move between phases; and the frames are
genuinely different drawings.
"""
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = os.path.join(ROOT, "assets/sprites/player_walk.png")
W, H = 96, 112
FRAMES = 4


def load_frames():
    sheet = Image.open(SHEET).convert("RGBA")
    if sheet.size != (W * FRAMES, H):
        raise AssertionError(f"sheet must be {W * FRAMES}x{H}, got {sheet.size}")
    return [np.array(sheet.crop((i * W, 0, (i + 1) * W, H))).astype(np.int16) for i in range(FRAMES)]


def bbox(frame):
    a = frame[:, :, 3] > 32
    ys, xs = np.where(a)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def masks(f):
    r, g, b, a = f[:, :, 0], f[:, :, 1], f[:, :, 2], f[:, :, 3] > 128
    return {
        "red": (r > 150) & (g < 90) & (b < 90) & a,          # cap + shirt
        "blue": (b > 110) & (b > r + 40) & a,                # overalls
        "brown": (r > 60) & (g > 30) & (g < 160) & (b < 100) & (r > g + 10) & a,  # boots
        "white": (r > 190) & (g > 190) & (b > 190) & a,      # gloves / eyes
        "pink": (r > 140) & (b > 140) & (np.abs(r - b) < 100) & (g < 107) & a,    # leftover background
    }


def main():
    frames = load_frames()
    metrics = {}

    boxes = [bbox(f) for f in frames]
    tops = [b[1] for b in boxes]
    bottoms = [b[3] for b in boxes]
    metrics["top_y"] = tops
    metrics["bottom_y"] = bottoms
    assert set(bottoms) == {H}, "all frames must touch the ground line"
    bob = max(tops) - min(tops)
    metrics["bob_y"] = bob
    assert 0 <= bob <= 6, "head height must stay within a small bob range"

    wcx, legspans, boot_lo, boot_hi = [], [], [], []
    counts = {"red": [], "blue": [], "brown": [], "white": [], "pink": []}
    for f in frames:
        m = masks(f)
        for k, v in m.items():
            counts[k].append(int(v.sum()))
        assert m["red"].sum() > 80, "cap/shirt must be present in every frame"
        assert m["blue"].sum() > 150, "overalls must be present in every frame"
        assert m["brown"].sum() > 50, "boots must be present in every frame"
        assert m["white"].sum() > 40, "gloves must be present in every frame"
        assert m["pink"].sum() == 0, "background/pink pixels must be fully keyed out"
        a = f[:, :, 3] > 32
        legs = a.copy()
        legs[:84] = False
        xs = np.where(legs)[1]
        legspans.append(int(xs.max() - xs.min() + 1) if len(xs) else 0)
        ys, xs = np.where(m["brown"])
        boot_lo.append(int(xs.min()))
        boot_hi.append(int(xs.max()) + 1)
        # white glove centre in the arm band (eyes/logo are above y=45)
        wm = m["white"].copy()
        wm[:45] = False
        wm[86:] = False
        wx = np.where(wm)[1]
        wcx.append(round(float(wx.mean()), 1) if len(wx) else -1.0)
    metrics["color_pixels"] = counts
    metrics["leg_span"] = legspans
    metrics["boot_left"] = boot_lo
    metrics["boot_right"] = boot_hi
    metrics["white_centroid_x"] = wcx
    assert max(legspans) - min(legspans) >= 10, "legs must open and close across the cycle"
    assert max(boot_lo) - min(boot_lo) >= 6, "the back boot must travel forward across the cycle"
    assert max(boot_hi) - min(boot_hi) >= 6, "the front boot must travel back across the cycle"
    assert min(wcx) > 0, "gloves must remain visible in every frame"
    assert max(wcx) - min(wcx) >= 6, "the arms must swing across the cycle"

    for i in range(FRAMES):
        for j in range(i + 1, FRAMES):
            assert int(np.abs(frames[i] - frames[j]).max()) > 0, f"frames {i}/{j} must differ"
    for i in range(1, FRAMES):
        assert int(np.abs(frames[i] - frames[i - 1]).max()) > 0, "adjacent frames must differ"

    out = os.path.join(ROOT, "art/captures/walk_metrics.json")
    with open(out, "w") as fh:
        json.dump(metrics, fh, indent=2)
    print(json.dumps(metrics, indent=2))
    print("VERIFY WALK OK")


if __name__ == "__main__":
    main()
