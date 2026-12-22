#!/usr/bin/env python3
"""Draw an 8-pose OpenPose walk cycle for SDXL + ControlNet.

Same OpenPose/COCO-18 layout as the old pose_a..d references, but generated
parametrically so the stride, arm swing, hip bob and knee bend are consistent:

  * left  (near) arm/leg vs right (far) arm/leg are in opposite phase,
  * the support leg is straight, the swing leg bends at the knee,
  * the near foot lands in front and slides back while planted,
  * hips dip at contact and rise at passing, and the whole body bobs with it.

Output: art/raw/pose_ref/pose_00.png ... pose_07.png
Preview: art/captures/posegen/skeletons_sheet.png
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "art" / "raw" / "pose_ref"
CAPTURE = ROOT / "art" / "captures" / "posegen"

W = H = 768
CX = 400            # body centre x
HIP_Y = 430         # hip height at mid bob
GROUND = 660
STRIDE = 74
LIFT = 56
BOB = 8
THIGH = 125
SHIN = 125
UPPER_ARM = 70
FOREARM = 60
ARM_SWING = 50

# OpenPose COCO-18: 0 nose, 1 neck, 2 r_shoulder, 3 r_elbow, 4 r_wrist,
# 5 l_shoulder, 6 l_elbow, 7 l_wrist, 8 r_hip, 9 r_knee, 10 r_ankle,
# 11 l_hip, 12 l_knee, 13 l_ankle, 14 r_eye, 15 l_eye, 16 r_ear, 17 l_ear
COLORS = [
    (255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0),
    (0, 255, 0), (0, 255, 85), (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255),
    (0, 0, 255), (85, 0, 255), (170, 0, 255), (255, 0, 255), (255, 0, 170), (255, 0, 85),
]
LIMBS = [
    (1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7),
    (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
    (1, 0), (0, 14), (14, 16), (0, 15), (15, 17),
]


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def two_bone(hip: tuple[float, float], ankle: tuple[float, float],
             l1: float, l2: float, sign: float) -> tuple[float, float]:
    """Knee/elbow position; sign=-1 bends the joint toward +x, +1 toward -x."""
    dx, dy = ankle[0] - hip[0], ankle[1] - hip[1]
    d = clamp(math.hypot(dx, dy), 1.0, l1 + l2 - 0.5)
    ca = clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1.0, 1.0)
    a = math.acos(ca)
    base = math.atan2(dy, dx)
    ang = base + sign * a
    return hip[0] + l1 * math.cos(ang), hip[1] + l1 * math.sin(ang)


def pose(t: float) -> dict[int, tuple[float, float]]:
    # near (left) foot: swing back->front for t in [0,.5), stance front->back for [.5,1)
    if t < 0.5:
        u = t / 0.5
        nx = -STRIDE + 2 * STRIDE * u
        ny = GROUND - LIFT * math.sin(math.pi * u)
        fx = STRIDE - 2 * STRIDE * u
        fy = GROUND
    else:
        u = (t - 0.5) / 0.5
        nx = STRIDE - 2 * STRIDE * u
        ny = GROUND
        fx = -STRIDE + 2 * STRIDE * u
        fy = GROUND - LIFT * math.sin(math.pi * u)

    hy = HIP_Y + BOB * math.cos(4 * math.pi * t)   # low at contact, high at passing

    l_shoulder = (CX - 10, hy - 90)
    r_shoulder = (CX + 10, hy - 90)
    l_hip = (CX - 8, hy)
    r_hip = (CX + 8, hy)

    l_ankle = (CX + nx, ny)
    r_ankle = (CX + fx, fy)
    l_knee = two_bone(l_hip, l_ankle, THIGH, SHIN, -1)   # knee toward +x
    r_knee = two_bone(r_hip, r_ankle, THIGH, SHIN, -1)

    swing = math.cos(2 * math.pi * t)                    # +1 near arm forward
    l_wrist = (l_shoulder[0] + ARM_SWING * swing, hy + 10)
    r_wrist = (r_shoulder[0] - ARM_SWING * swing, hy + 10)
    l_elbow = two_bone(l_shoulder, l_wrist, UPPER_ARM, FOREARM, +1)
    r_elbow = two_bone(r_shoulder, r_wrist, UPPER_ARM, FOREARM, +1)

    neck = (CX, hy - 108)
    nose = (CX + 52, hy - 130)
    r_eye = (CX + 44, hy - 142)
    l_eye = (CX + 32, hy - 140)
    r_ear = (CX + 16, hy - 124)
    l_ear = (CX + 8, hy - 128)

    return {
        0: nose, 1: neck,
        2: r_shoulder, 3: r_elbow, 4: r_wrist,
        5: l_shoulder, 6: l_elbow, 7: l_wrist,
        8: r_hip, 9: r_knee, 10: r_ankle,
        11: l_hip, 12: l_knee, 13: l_ankle,
        14: r_eye, 15: l_eye, 16: r_ear, 17: l_ear,
    }


def draw(kps: dict[int, tuple[float, float]], near_first: bool = False) -> Image.Image:
    im = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(im)
    # far (right) limbs first, then torso/head, then near (left) limbs
    order = [1, 2, 3, 4, 8, 9, 10, 5, 6, 7, 11, 12, 13]
    if near_first:
        order = [1, 5, 6, 7, 11, 12, 13, 2, 3, 4, 8, 9, 10]
    body = [(1, 2), (2, 3), (3, 4), (1, 5), (5, 6), (6, 7),
            (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13)]
    head = [(1, 0), (0, 14), (14, 16), (0, 15), (15, 17)]
    for a, b in body:
        i = LIMBS.index((a, b))
        d.line([kps[a], kps[b]], fill=COLORS[i], width=7)
    for a, b in head:
        i = LIMBS.index((a, b))
        d.line([kps[a], kps[b]], fill=COLORS[i], width=5)
    for k, p in kps.items():
        r = 9 if k in (0, 1) else 7
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=COLORS[k])
    return im


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CAPTURE.mkdir(parents=True, exist_ok=True)
    frames = []
    for i in range(8):
        t = i / 8.0
        img = draw(pose(t))
        img.save(OUT_DIR / f"pose_{i:02d}.png")
        frames.append(img)
    prev = Image.new("RGB", (W // 2 * 4, H // 2 * 2), (24, 24, 24))
    for i, img in enumerate(frames):
        prev.paste(img.resize((W // 2, H // 2), Image.Resampling.LANCZOS),
                   ((i % 4) * (W // 2), (i // 4) * (H // 2)))
    prev.save(CAPTURE / "skeletons_sheet.png")
    print(f"wrote 8 skeletons -> {OUT_DIR}; preview -> {CAPTURE / 'skeletons_sheet.png'}")


if __name__ == "__main__":
    main()
