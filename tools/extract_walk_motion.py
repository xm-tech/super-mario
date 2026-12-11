#!/usr/bin/env python3
"""Extract joint angles from the Blender walk reference video.

The video is decoded from MP4 (not the PNG render) and the flat-coloured
joint markers are tracked by colour.  Output: art/processed/walk_motion.json
with 48 raw frames plus the 12 frames selected for the sprite sheet.
"""
from __future__ import annotations

import json
import math
import os

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO = os.path.join(ROOT, "art/raw/walk_video/ref_walk.mp4")
META = os.path.join(ROOT, "art/raw/walk_video/skeleton.json")
OUT = os.path.join(ROOT, "art/processed/walk_motion.json")
W = H = 512
ORTHO = 2.15
CAM_Z = 1.05


def world_to_px(p):
    return (p[0] / ORTHO + 0.5) * W, (0.5 - (p[1] - CAM_Z) / ORTHO) * H


def px_to_world(px, py):
    return (px / W - 0.5) * ORTHO, CAM_Z + (0.5 - py / H) * ORTHO


def build_palette(frame, meta):
    pal = {}
    for name, (x, z) in meta["poses"][0].items():
        px, py = world_to_px((x, z))
        pal[name] = frame[int(round(py)), int(round(px))].astype(int)
    return pal


def track(frame, color, fallback, tol=14):
    diff = np.abs(frame.astype(int) - color[None, None, :]).sum(axis=2)
    mask = (diff < tol).astype(np.uint8)
    if mask.sum() < 4:
        return fallback
    ys, xs = np.where(mask > 0)
    # Largest connected blob (the marker), not stray antialias pixels.
    n, labels, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
    if n <= 1:
        return fallback
    idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return px_to_world(cents[idx][0], cents[idx][1])


def angle(a, b):
    """Forward-positive angle from vertical, in degrees."""
    return math.degrees(math.atan2(b[0] - a[0], a[1] - b[1]))


def main():
    # Re-encode from the PNG sequence if needed: Blender writes PNG frames.
    if not os.path.exists(VIDEO):
        files = sorted(
            os.path.join(ROOT, "art/raw/walk_video/frames", f)
            for f in os.listdir(os.path.join(ROOT, "art/raw/walk_video/frames"))
            if f.endswith(".png")
        )
        writer = cv2.VideoWriter(VIDEO, cv2.VideoWriter_fourcc(*"mp4v"), 24, (W, H))
        for f in files:
            writer.write(cv2.imread(f))
        writer.release()

    cap = cv2.VideoCapture(VIDEO)
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    meta = json.load(open(META))
    pal = build_palette(frames[0], meta)

    poses = []
    for i, frame in enumerate(frames):
        true0 = meta["poses"][min(i, len(meta["poses"]) - 1)]
        pos = {}
        for name, p in true0.items():
            pos[name] = track(frame, pal[name], (p[0], p[1]))
        # angles in the side-view plane
        # Rigid limbs are driven by the whole limb vector, which avoids relying
        # on elbow/knee markers that can be occluded by the hip/shoulder.
        hip_r = angle(pos["hipR"], pos["ankleR"])
        hip_l = angle(pos["hipL"], pos["ankleL"])
        knee_r = knee_l = 0.0
        sh_r = angle(pos["shoulderR"], pos["wristR"])
        sh_l = angle(pos["shoulderL"], pos["wristL"])
        elb_r = elb_l = 0.0
        poses.append({
            "frame": i,
            "pelvis": pos["pelvis"],
            "hipR": hip_r, "hipL": hip_l, "kneeR": knee_r, "kneeL": knee_l,
            "shoulderR": sh_r, "shoulderL": sh_l, "elbowR": elb_r, "elbowL": elb_l,
            "ankleR_z": pos["ankleR"][1], "ankleL_z": pos["ankleL"][1],
            "ankleR_x": pos["ankleR"][0], "ankleL_x": pos["ankleL"][0],
        })

    # One 24-frame cycle; 12 evenly spaced frames (2-frame stride).
    selected = [poses[i] for i in range(0, 24, 2)]
    base = selected[0]
    mean_pelvis = sum(p["pelvis"][1] for p in selected) / len(selected)
    for p in selected:
        p["near_leg_deg"] = p["hipR"] - base["hipR"]
        p["far_leg_deg"] = p["hipL"] - base["hipL"]
        p["near_arm_deg"] = p["shoulderR"] - base["shoulderR"]
        p["far_arm_deg"] = p["shoulderL"] - base["shoulderL"]
        p["bob_px"] = (p["pelvis"][1] - mean_pelvis) * 64.0
        p["lift_near"] = max(0.0, (p["ankleR_z"] - 0.055) * 64.0)
        p["lift_far"] = max(0.0, (p["ankleL_z"] - 0.055) * 64.0)
    out = {
        "source": os.path.relpath(VIDEO, ROOT),
        "fps": 24,
        "cycle_frames": 24,
        "selected": selected,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as fh:
        json.dump(out, fh, indent=1)
    print("MOTION frames=%d selected=%d" % (len(frames), len(selected)))
    for p in selected:
        print(
            "f%02d near_leg=%+6.1f far_leg=%+6.1f near_arm=%+6.1f far_arm=%+6.1f bob=%+.1f lift=%.1f/%.1f"
            % (p["frame"], p["near_leg_deg"], p["far_leg_deg"], p["near_arm_deg"],
               p["far_arm_deg"], p["bob_px"], p["lift_near"], p["lift_far"])
        )


if __name__ == "__main__":
    main()
