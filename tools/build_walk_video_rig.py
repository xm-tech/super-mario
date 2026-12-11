#!/usr/bin/env python3
"""Bake the 12-frame walk sheet from the motion extracted from the Blender video.

Reuses the cut-out parts of build_walk_rig.py (fixed head/torso/seat, near/far
arms, near/far trousers, one flat boot) but replaces the sine walk with the
joint angles measured from art/processed/walk_motion.json.
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_walk_rig as rig

MOTION = ROOT / "art/processed/walk_motion.json"
OUT = ROOT / "assets/sprites/player_walk.png"
CAPTURE = ROOT / "art/captures/walk_rig"
FRAMES = 12
LEG_SCALE = 1.25
ARM_SCALE = 0.8
LIFT_SCALE = 0.5


def build() -> list[Image.Image]:
    base = rig.fit_base()
    upper = rig.build_upper(base)
    near_arm = rig.build_arm(base, near=True)
    far_arm = rig.build_arm(base, near=False)
    near_pants = rig.build_pants(base, near=True)
    far_pants = rig.build_pants(base, near=False)
    boot = rig.build_boot(base)
    nb_base = rig.pivot_of_bottom(near_pants, True)
    fb_base = rig.pivot_of_bottom(far_pants, False)
    boot_anchor = fb_base

    motion = json.load(open(MOTION))["selected"]
    assert len(motion) == FRAMES, (len(motion), FRAMES)

    frames = []
    for p in motion:
        near_deg = max(-45.0, min(45.0, p["near_leg_deg"] * LEG_SCALE))
        far_deg = max(-45.0, min(45.0, p["far_leg_deg"] * LEG_SCALE))
        near_arm_deg = max(-38.0, min(38.0, p["near_arm_deg"] * ARM_SCALE))
        far_arm_deg = max(-38.0, min(38.0, p["far_arm_deg"] * ARM_SCALE))
        bob = -round(p["bob_px"] * 0.8)
        lift_near = max(0, round(p["lift_near"] * LIFT_SCALE))
        lift_far = max(0, round(p["lift_far"] * LIFT_SCALE))

        hip_n = (24, rig.HIP_Y + bob)
        hip_f = (36, rig.HIP_Y + bob)
        bn = rig.rotate_point(nb_base, hip_n, near_deg)
        bf = rig.rotate_point(fb_base, hip_f, far_deg)

        far_arm_rot = rig.rotate_canvas(far_arm, (rig.ARM_FAR_PIVOT[0], rig.ARM_FAR_PIVOT[1] + bob), far_arm_deg)
        near_arm_rot = rig.rotate_canvas(near_arm, (rig.ARM_NEAR_PIVOT[0], rig.ARM_NEAR_PIVOT[1] + bob), near_arm_deg)
        far_pants_rot = rig.rotate_canvas(far_pants, hip_f, far_deg)
        near_pants_rot = rig.rotate_canvas(near_pants, hip_n, near_deg)
        far_boot = rig.shift(boot, round(bf[0] - boot_anchor[0]), -lift_far)
        near_boot = rig.shift(boot, round(bn[0] - boot_anchor[0]), -lift_near)

        frame = Image.new("RGBA", (rig.W, rig.H), (0, 0, 0, 0))
        frame.alpha_composite(far_arm_rot)
        frame.alpha_composite(far_boot)
        frame.alpha_composite(far_pants_rot)
        frame.alpha_composite(near_boot)
        frame.alpha_composite(near_pants_rot)
        frame.alpha_composite(upper, (0, bob))
        frame.alpha_composite(near_arm_rot)
        frames.append(frame)
    return frames


def main():
    frames = build()
    sheet = Image.new("RGBA", (rig.W * len(frames), rig.H), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.alpha_composite(f, (i * rig.W, 0))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT)
    CAPTURE.mkdir(parents=True, exist_ok=True)
    S = 6
    preview = Image.new("RGBA", (rig.W * len(frames) * S, rig.H * S), (246, 246, 246, 255))
    for i, f in enumerate(frames):
        preview.alpha_composite(f.resize((rig.W * S, rig.H * S), Image.Resampling.NEAREST), (i * rig.W * S, 0))
    preview.save(CAPTURE / "walk_12f_preview.png")
    gif = [f.resize((rig.W * S, rig.H * S), Image.Resampling.NEAREST) for f in frames]
    gif[0].save(CAPTURE / "walk_12f_preview.gif", save_all=True, append_images=gif[1:], duration=round(1000 / 16), loop=0, disposal=2)
    print("wrote %s (%dx%d), %d frames" % (OUT.relative_to(ROOT), sheet.width, sheet.height, len(frames)))


if __name__ == "__main__":
    main()
