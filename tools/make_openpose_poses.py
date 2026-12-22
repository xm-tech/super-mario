#!/usr/bin/env python3
"""Draw OpenPose (COCO-18) skeletons for the four walk phases.

Run: python3 tools/make_openpose_poses.py
Output: art/raw/pose_ref/pose_{a,b,c,d}.png (512x512, black background).
The ControlNet expects the standard OpenPose limb colours.
"""
import os
from PIL import Image, ImageDraw

W = H = 512
BG = (0, 0, 0)
COLORS = [
    (255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0),
    (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85),
    (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255),
    (0, 0, 255), (85, 0, 255), (170, 0, 255), (255, 0, 255),
    (255, 0, 170), (255, 0, 85),
]
# COCO-18: 0 nose, 1 neck, 2 Rsho, 3 Relb, 4 Rwri, 5 Lsho, 6 Lelb, 7 Lwri,
# 8 Rhip, 9 Rknee, 10 Rankle, 11 Lhip, 12 Lknee, 13 Lankle,
# 14 Reye, 15 Leye, 16 Rear, 17 Lear
PAIRS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9),
         (9, 10), (1, 11), (11, 12), (12, 13), (1, 0), (0, 14), (14, 16),
         (0, 15), (15, 17)]


def draw_pose(points, path, name):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for idx, (a, b) in enumerate(PAIRS):
        if a in points and b in points:
            d.line([points[a], points[b]], fill=COLORS[idx], width=14)
    for i, p in points.items():
        r = 7 if i not in (0, 1) else 9
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=COLORS[i])
    img.save(path)
    print("wrote", path, name)


# mid-stride, facing right; torso around x=250..280, feet around y=440
A = {0: (316, 178), 1: (285, 218), 2: (300, 222), 3: (250, 255), 4: (205, 232),
     5: (270, 224), 6: (320, 258), 7: (365, 282), 8: (265, 300), 9: (320, 360),
     10: (365, 435), 11: (290, 302), 12: (230, 360), 13: (175, 430),
     14: (325, 172), 15: (300, 174), 16: (310, 168), 17: (292, 170)}
C = {0: (316, 178), 1: (285, 218), 2: (300, 222), 3: (320, 258), 4: (365, 282),
     5: (270, 224), 6: (250, 255), 7: (205, 232), 8: (265, 300), 9: (230, 360),
     10: (175, 430), 11: (290, 302), 12: (320, 360), 13: (365, 435),
     14: (325, 172), 15: (300, 174), 16: (310, 168), 17: (292, 170)}
B = {0: (322, 182), 1: (290, 222), 2: (305, 226), 3: (270, 268), 4: (235, 250),
     5: (275, 228), 6: (315, 270), 7: (350, 300), 8: (268, 304), 9: (285, 365),
     10: (300, 440), 11: (292, 306), 12: (335, 350), 13: (330, 390),
     14: (330, 176), 15: (306, 178), 16: (315, 172), 17: (298, 174)}
# D is the mirror of B's limbs about the body centre (x=280), with the
# left/right labels swapped, so the LEFT leg is the support leg and the RIGHT
# knee is lifted.  The head stays facing right.
D = {0: (322, 182), 1: (290, 222),
     2: (285, 228), 3: (245, 270), 4: (210, 300),   # right arm: back
     5: (255, 226), 6: (290, 268), 7: (325, 250),   # left arm: forward
     8: (268, 306), 9: (225, 350), 10: (230, 390),  # right leg: knee lifted
     11: (292, 304), 12: (275, 365), 13: (260, 440), # left leg: support
     14: (330, 176), 15: (306, 178), 16: (315, 172), 17: (298, 174)}
# Narrow the limb spread so a 110px-tall sprite still fits a 64px-wide cell.
for _pose in (A, B, C, D):
    for _i in range(2, 14):
        _x, _y = _pose[_i]
        _pose[_i] = (round(280 + (_x - 280) * 0.9), _y)


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "art/raw/pose_ref")
    os.makedirs(out, exist_ok=True)
    draw_pose(A, os.path.join(out, "pose_a.png"), "right leg forward / left arm forward")
    draw_pose(B, os.path.join(out, "pose_b.png"), "right support / left knee lifted")
    draw_pose(C, os.path.join(out, "pose_c.png"), "left leg forward / right arm forward")
    draw_pose(D, os.path.join(out, "pose_d.png"), "left support / right knee lifted")
