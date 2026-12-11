#!/usr/bin/env python3
"""Validate the 8x64x112 cut-out walk sheet produced by tools/build_walk_rig.py.

The rig re-poses one clean contact drawing instead of redrawing every frame:
the head/torso bob 1 px, the near/far arms swing around the shoulders and the
near/far trousers swing around the hips with the boots riding the cuffs.
The checks below pin the resulting gait: opposite arm/leg phase, a visible
left/right boot stride, a 1-2 px body bob and a continuous ground line.
"""
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = os.path.join(ROOT, "assets/sprites/player_walk.png")
W, H = 64, 112
FRAMES = 8


def load_frames():
    sheet = Image.open(SHEET).convert("RGBA")
    if sheet.size != (W * FRAMES, H):
        raise AssertionError(f"sheet must be {W * FRAMES}x{H}, got {sheet.size}")
    return [np.array(sheet.crop((i * W, 0, (i + 1) * W, H))).astype(np.int16) for i in range(FRAMES)]


def bbox(frame):
    a = frame[:, :, 3] > 32
    ys, xs = np.where(a)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def white_mask(frame):
    return (frame[:, :, 0] > 200) & (frame[:, :, 1] > 200) & (frame[:, :, 2] > 200) & (frame[:, :, 3] > 128)


def brown_mask(frame):
    # Boot leather: red/orange-brown with a mid green channel.  The hat/shirt
    # red has g<50, the skin has g>150, so both are excluded.
    m = (frame[:, :, 0] > 90) & (frame[:, :, 1] > 50) & (frame[:, :, 1] < 150) & \
        (frame[:, :, 2] < 95) & (frame[:, :, 3] > 128)
    m[:90] = False
    return m


def centroid(m):
    yy, xx = np.where(m)
    return float(xx.mean()), float(yy.mean()), int(m.sum())


def glove(frame, near):
    ys, xs = np.mgrid[0:H, 0:W]
    m = white_mask(frame) & (ys > 55) & ((xs < 28) if near else (xs >= 50))
    return centroid(m)


def boots(frame):
    m = brown_mask(frame)
    ys, xs = np.where(m)
    return int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max()), int(m.sum())


def main():
    frames = load_frames()
    metrics = {}

    tops = [bbox(f)[1] for f in frames]
    bottoms = [bbox(f)[3] for f in frames]
    metrics["top_y"] = tops
    metrics["bottom_y"] = bottoms
    assert set(bottoms) == {H}, "all frames must touch the ground line"
    bob = max(tops) - min(tops)
    metrics["bob_y"] = bob
    assert 1 <= bob <= 2, "the torso/head must bob 1-2 px across the cycle"

    near_gloves = [glove(f, True) for f in frames]
    far_gloves = [glove(f, False) for f in frames]
    assert min(g[2] for g in near_gloves) > 50, "near glove must stay visible"
    assert min(g[2] for g in far_gloves) > 10, "far glove must stay visible"
    metrics["near_glove_x"] = [round(g[0], 1) for g in near_gloves]
    metrics["far_glove_x"] = [round(g[0], 1) for g in far_gloves]
    assert abs(near_gloves[0][0] - near_gloves[4][0]) >= 6, "near arm must swing"
    assert abs(far_gloves[0][0] - far_gloves[4][0]) >= 3, "far arm must swing"
    assert (near_gloves[0][0] - near_gloves[4][0]) * (far_gloves[0][0] - far_gloves[4][0]) < 0, \
        "the two arms must swing in opposite directions"

    boot_stats = [boots(f) for f in frames]
    metrics["boot_edges"] = boot_stats
    assert min(b[4] for b in boot_stats) > 120, "both boots must stay visible in every frame"
    left = [b[0] for b in boot_stats]
    right = [b[1] for b in boot_stats]
    assert max(left) - min(left) >= 6, "the back boot must step forward across the cycle"
    assert max(right) - min(right) >= 6, "the front boot must step back across the cycle"
    assert min(left) >= 0 and max(right) < W, "boots must stay inside the frame"
    assert max(b[3] for b in boot_stats) <= H, "boots must stay above the ground line"
    assert (near_gloves[0][0] - near_gloves[4][0]) * (left[0] - left[4]) < 0, \
        "near arm and near leg must be in opposite phase (contralateral gait)"

    for i in range(FRAMES):
        for j in range(i + 1, FRAMES):
            assert int(np.abs(frames[i] - frames[j]).max()) > 0, f"frames {i}/{j} must differ"
    for i in range(1, FRAMES):
        assert int(np.abs(frames[i] - frames[i - 1]).max()) > 0, "adjacent frames must differ"

    lower_pixels = [int((f[88:, :, 3] > 0).sum()) for f in frames]
    metrics["lower_pixels"] = lower_pixels
    assert min(lower_pixels) > 100, "lower body must be present in every frame"

    out = os.path.join(ROOT, "art/captures/walk_metrics.json")
    with open(out, "w") as fh:
        json.dump(metrics, fh, indent=2)
    print(json.dumps(metrics, indent=2))
    print("VERIFY WALK OK")


if __name__ == "__main__":
    main()
