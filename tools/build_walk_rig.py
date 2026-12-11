#!/usr/bin/env python3
"""Bake an 8-frame side-view walk from one internally-consistent contact pose.

Plan A (second pass): a real cut-out walk, not a sliding-boot shuffle.

Rig layout on the 64x112 fitted contact pose (art/raw/walkpose_a_raw.png):
  upper  y<86: head, torso, shoulder caps, hip seat; reused every frame with a
          small vertical bob.  The arm sockets are filled from the torso colours
          so a swinging arm never exposes a hole.
  legs   y>=78: near/far trousers (blue) rotate about the hip under the seat;
          the flat boot is kept world-flat and follows the trouser cuff, so the
          planted foot does not tilt.  The seat (y78..86) covers the trouser
          tops at every hip angle.
  arms   near arm swings in front of the torso, far arm behind it; both rotate
          about the shoulder under a static 4px shoulder cap.

The cycle: near leg back -> front while the far leg is planted, then the other
half; arms swing opposite the legs; a 1px body bob at the contacts.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image

import build_walk_puppet as puppet

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "art" / "raw" / "walkpose_a_raw.png"
OUT = ROOT / "assets" / "sprites" / "player_walk.png"
CAPTURE = ROOT / "art" / "captures" / "walk_rig"

W, H = 64, 112
FRAMES = 8
SEAT_TOP = 78       # trouser tops start here, hidden under the seat
HIP_Y = 86          # hip pivot / seat bottom
LEG_SPLIT = 33
ARM_NEAR_PIVOT = (20, 48)
ARM_FAR_PIVOT = (44, 48)
LEG_DEG = 52.0
ARM_DEG = 32.0
LIFT = 3
BOB = 1


def fit_base() -> Image.Image:
    return puppet.fit(str(RAW))


def near_inner(y: int) -> int:
    """Inner silhouette of the near arm, row by row (arm is x <= value)."""
    if y < 56:
        return 24
    if y < 64:
        return 20
    if y < 72:
        return 17
    if y < 80:
        return 15
    return 14


def build_upper(base: Image.Image) -> Image.Image:
    arr = np.array(base).copy()
    src = np.array(base).astype(int)

    # arm sockets: keep the torso silhouette, swap the arm area for shirt /
    # overalls so a swinging arm never exposes transparency.
    shirt = tuple(int(v) for v in base.getpixel((28, 50))[:3])
    overalls = tuple(int(v) for v in base.getpixel((30, 66))[:3])
    for y in range(48, 78):
        col = shirt if y < 58 else overalls
        arr[y, 0:near_inner(y) + 1] = 0
        arr[y, near_inner(y) + 1:26] = (*col, 255)
    # the far arm is the torso's right edge in this pose: keep the bib and let
    # the far arm piece draw outside/behind it (no patch rectangle).
    arr[44:78, 38:64] = 0

    # hip seat: keep the painted overalls, but replace the white gloves that
    # cover the hip edges with the trousers' blue so the seat is continuous.
    seat = np.zeros((8, W, 4), np.uint8)
    for yy in range(78, 86):
        row = y_ = yy - 78
        xs = np.arange(13, 51)
        pix = src[yy, 13:51]
        white = (pix[:, 0] > 180) & (pix[:, 1] > 180) & (pix[:, 2] > 180)
        for k, x in enumerate(xs):
            if white[k]:
                row_pix = src[yy, 13:51]
                blues = row_pix[(row_pix[:, 2] > 120) & (row_pix[:, 0] < 95)]
                if len(blues):
                    pix[k] = blues[len(blues) // 2]
                else:
                    pix[k] = (0, 91, 255, 255)
        seat[row, 13:51] = pix
    arr[78:86] = seat
    arr[78:86, 0:13] = 0
    arr[78:86, 51:64] = 0
    # The fitted source has a 1px transparent seam between the overalls and the
    # leg block.  Copy the row above it so the waist is continuous.
    arr[85] = arr[84]
    arr[85, 0:13] = 0
    arr[85, 51:64] = 0
    # everything below the seat belongs to the leg pieces
    arr[86:, :, 3] = 0
    return Image.fromarray(arr)


def build_arm(base: Image.Image, near: bool) -> Image.Image:
    arr = np.zeros((H, W, 4), np.uint8)
    src = np.array(base)
    if near:
        for y in range(48, 82):
            inner = near_inner(y)
            arr[y, 0:inner + 1] = src[y, 0:inner + 1]
    else:
        arr[44:82, 38:64] = src[44:82, 38:64]
    return Image.fromarray(arr)


def build_pants(base: Image.Image, near: bool) -> Image.Image:
    src = np.array(base).astype(int)
    r, g, b, a = src[:, :, 0], src[:, :, 1], src[:, :, 2], src[:, :, 3]
    ys = np.mgrid[0:H, 0:W][0]
    xs = np.mgrid[0:H, 0:W][1]
    region = (xs >= 13) & (xs < LEG_SPLIT) if near else (xs >= LEG_SPLIT) & (xs < 50)
    m = (a > 0) & region & (ys >= HIP_Y) & (ys < 98)
    arr = np.zeros((H, W, 4), np.uint8)
    arr[m] = src[m].astype(np.uint8)
    return Image.fromarray(arr)


def build_boot(base: Image.Image) -> Image.Image:
    """One flat boot art (the far contact boot); used for both feet."""
    src = np.array(base).astype(int)
    r, g, b, a = src[:, :, 0], src[:, :, 1], src[:, :, 2], src[:, :, 3]
    blue = (b > 130) & (g > 60) & (r < 90)
    ys = np.mgrid[0:H, 0:W][0]
    xs = np.mgrid[0:H, 0:W][1]
    m = (a > 0) & (ys >= 96) & (~blue) & (xs >= 38)
    arr = np.zeros((H, W, 4), np.uint8)
    arr[m] = src[m].astype(np.uint8)
    return Image.fromarray(arr)


def pivot_of_bottom(pants: Image.Image, near: bool) -> tuple[float, float]:
    a = np.array(pants)[:, :, 3] > 0
    ys, xs = np.where(a)
    ymax = ys.max()
    row = xs[ys == ymax]
    return float((row.min() + row.max()) / 2.0), float(ymax)


def rotate_canvas(part: Image.Image, pivot: tuple[float, float], deg: float) -> Image.Image:
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.alpha_composite(part, (0, 0))
    return canvas.rotate(deg, resample=Image.Resampling.NEAREST, center=pivot, expand=False)


def shift(img: Image.Image, dx: int, dy: int) -> Image.Image:
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(img, (dx, dy))
    return out


def build() -> list[Image.Image]:
    base = fit_base()
    upper = build_upper(base)
    near_arm = build_arm(base, near=True)
    far_arm = build_arm(base, near=False)
    near_pants = build_pants(base, near=True)
    far_pants = build_pants(base, near=False)
    boot = build_boot(base)

    nb_base = pivot_of_bottom(near_pants, True)     # (18, 97)
    fb_base = pivot_of_bottom(far_pants, False)     # (39, 97)
    boot_anchor = fb_base                           # flat boot art anchor

    frames: list[Image.Image] = []
    for i in range(FRAMES):
        t = i / FRAMES
        ph = 2 * math.pi * t
        swing = (1 - math.cos(ph)) / 2              # 0 at contact, 1 at opposite
        near_deg = LEG_DEG * swing                  # near leg back -> front
        far_deg = -LEG_DEG * swing
        near_arm_deg = ARM_DEG * (1 + math.cos(ph)) / 2
        far_arm_deg = -ARM_DEG * (1 + math.cos(ph)) / 2
        bob = -BOB * round((1 + math.cos(2 * ph)) / 2)
        lift_near = LIFT * math.sin(math.pi * 2 * t) if t < 0.5 else 0.0
        lift_far = LIFT * math.sin(math.pi * 2 * (t - 0.5)) if t >= 0.5 else 0.0
        lift_near = max(0, round(lift_near))
        lift_far = max(0, round(lift_far))

        hip_n = (24, HIP_Y + bob)
        hip_f = (36, HIP_Y + bob)
        # trouser bottoms after rotation decide where the flat boot goes
        bn = rotate_point(nb_base, hip_n, near_deg)
        bf = rotate_point(fb_base, hip_f, far_deg)

        far_arm_rot = rotate_canvas(far_arm, (ARM_FAR_PIVOT[0], ARM_FAR_PIVOT[1] + bob), far_arm_deg)
        near_arm_rot = rotate_canvas(near_arm, (ARM_NEAR_PIVOT[0], ARM_NEAR_PIVOT[1] + bob), near_arm_deg)
        far_pants_rot = rotate_canvas(far_pants, hip_f, far_deg)
        near_pants_rot = rotate_canvas(near_pants, hip_n, near_deg)
        far_boot = shift(boot, round(bf[0] - boot_anchor[0]), -lift_far)
        near_boot = shift(boot, round(bn[0] - boot_anchor[0]), -lift_near)

        frame = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        frame.alpha_composite(far_arm_rot)
        frame.alpha_composite(far_boot)
        frame.alpha_composite(far_pants_rot)
        frame.alpha_composite(near_boot)
        frame.alpha_composite(near_pants_rot)
        frame.alpha_composite(upper, (0, bob))
        frame.alpha_composite(near_arm_rot)
        frames.append(frame)
    return frames


def rotate_point(p: tuple[float, float], pivot: tuple[float, float], deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    dx, dy = p[0] - pivot[0], p[1] - pivot[1]
    # PIL rotate(deg) is counter-clockwise in screen space: y grows down
    x = dx * math.cos(rad) + dy * math.sin(rad)
    y = -dx * math.sin(rad) + dy * math.cos(rad)
    return pivot[0] + x, pivot[1] + y


def build_sheet() -> Image.Image:
    frames = build()
    sheet = Image.new("RGBA", (W * len(frames), H), (0, 0, 0, 0))
    for i, frame in enumerate(frames):
        sheet.paste(frame, (i * W, 0))
    # Pixel-art alpha is binary; the fitted/rotated pieces carry 1..200 alpha
    # antialiasing that shows up as a pale seam at 1x.  Also copy row 84 onto
    # row 85, where the source render has a 1px transparent waist gap.
    arr = np.array(sheet).copy()
    alpha = arr[..., 3]
    arr[..., 3] = np.where(alpha >= 128, 255, 0)
    for i in range(len(frames)):
        x0 = i * W
        arr[85, x0:x0 + W] = arr[84, x0:x0 + W]
    return Image.fromarray(arr)


def main() -> None:
    sheet = build_sheet()
    frames = [sheet.crop((i * W, 0, (i + 1) * W, H)) for i in range(FRAMES)]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT)

    CAPTURE.mkdir(parents=True, exist_ok=True)
    preview = Image.new("RGBA", (W * len(frames) * 6, H * 6), (246, 246, 246, 255))
    for i, frame in enumerate(frames):
        preview.alpha_composite(
            frame.resize((W * 6, H * 6), Image.Resampling.NEAREST), (i * W * 6, 0)
        )
    preview.save(CAPTURE / "walk_8f_contact_sheet.png")
    preview.save(CAPTURE / "walk_8f_preview.png")
    gif_frames = [f.resize((W * 6, H * 6), Image.Resampling.NEAREST) for f in frames]
    gif_frames[0].save(
        CAPTURE / "walk_8f_preview.gif",
        save_all=True,
        append_images=gif_frames[1:],
        duration=round(1000 / 14),
        loop=0,
        disposal=2,
    )
    print(f"wrote {OUT.relative_to(ROOT)} ({sheet.width}x{sheet.height}), {len(frames)} frames")


if __name__ == "__main__":
    main()
