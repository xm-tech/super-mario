#!/usr/bin/env python3
"""Validate the 4x64x112 walk sheet produced by tools/build_walk_puppet.py."""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = os.path.join(ROOT, "assets/sprites/player_walk.png")
W, H = 64, 112
HEAD_H = 44


def load_frames():
    sheet = Image.open(SHEET).convert("RGBA")
    if sheet.size != (W * 4, H):
        raise AssertionError(f"sheet must be {W*4}x{H}, got {sheet.size}")
    return [np.array(sheet.crop((i * W, 0, (i + 1) * W, H))).astype(np.int16) for i in range(4)]


def bbox(frame):
    a = frame[:, :, 3] > 32
    ys, xs = np.where(a)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def white_centroid(frame, y0, y1):
    a = frame[y0:y1]
    m = (a[:, :, 0] > 205) & (a[:, :, 1] > 205) & (a[:, :, 2] > 205) & (a[:, :, 3] > 128)
    ys, xs = np.where(m)
    return (float(xs.mean()), float(ys.mean() + y0)) if len(xs) else (None, None)


def brown_centroid(frame):
    m = (frame[:, :, 0] > 90) & (frame[:, :, 1] < 145) & (frame[:, :, 2] < 95) & (frame[:, :, 3] > 128)
    ys, xs = np.where(m)
    return float(xs.mean()), float(ys.mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--four-phase", action="store_true", help="allow four distinct phases instead of A/B/A/B")
    args = ap.parse_args()
    frames = load_frames()
    metrics = {}
    tops = [bbox(f)[1] for f in frames]
    bottoms = [bbox(f)[3] for f in frames]
    metrics["top_y"] = tops
    metrics["bottom_y"] = bottoms
    assert len(set(bottoms)) == 1 and bottoms[0] == H, "all frames must touch the ground line"
    assert len(set(tops)) == 1, "head top must be locked"

    head_diff = max(int(np.abs(frames[i][:HEAD_H] - frames[0][:HEAD_H]).max()) for i in range(4))
    metrics["head_max_diff"] = head_diff
    assert head_diff <= 2, "head band must be identical across frames"

    same02 = int(np.abs(frames[0] - frames[2]).max())
    same13 = int(np.abs(frames[1] - frames[3]).max())
    metrics["frame0_vs_2"] = same02
    metrics["frame1_vs_3"] = same13
    if args.four_phase:
        diffs = [int(np.abs(frames[i] - frames[i - 1]).max()) for i in range(1, 4)]
        metrics["phase_diffs"] = diffs
        assert all(d > 8 for d in diffs), "all four phases must be visibly distinct"
    else:
        assert same02 == 0 and same13 == 0, "frames 0/2 and 1/3 must be the same phase"

    legs0 = frames[0][74:].copy(); legs1 = frames[1][74:].copy()
    glove_x = [white_centroid(f, 40, 70)[0] for f in frames]
    boot_x = [brown_centroid(f)[0] for f in frames]
    metrics["glove_x"] = glove_x
    metrics["boot_x"] = boot_x
    assert all(c is not None for c in glove_x), "gloves must be visible"
    assert max(glove_x) - min(glove_x) >= 6, "gloves must swing across the cycle"

    def boot_edges(fr):
        m = (fr[:, :, 0] > 90) & (fr[:, :, 1] < 145) & (fr[:, :, 2] < 95) & (fr[:, :, 3] > 128)
        m[:84] = False
        ys, xs = np.where(m)
        return int(xs.min()), int(xs.max())
    edges = [boot_edges(f) for f in frames]
    metrics["boot_edges"] = edges
    assert max(e[0] for e in edges) - min(e[0] for e in edges) >= 2 or \
        max(e[1] for e in edges) - min(e[1] for e in edges) >= 2, "boot silhouette must shift across the cycle"

    nonempty0 = int((legs0[:, :, 3] > 0).sum())
    nonempty1 = int((legs1[:, :, 3] > 0).sum())
    metrics["leg_pixels"] = [nonempty0, nonempty1]
    assert nonempty0 > 200 and nonempty1 > 200
    for i in range(4):
        assert (frames[i][74:, :, 3] > 0).sum() > 150

    out = os.path.join(ROOT, "art/captures/walk_metrics.json")
    with open(out, "w") as fh:
        json.dump(metrics, fh, indent=2)
    print(json.dumps(metrics, indent=2))
    print("VERIFY WALK OK")


if __name__ == "__main__":
    main()
