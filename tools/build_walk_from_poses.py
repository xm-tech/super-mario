#!/usr/bin/env python3
"""Build the 7-frame walk sheet from pose+ControlNet SDXL renders (pipeline stage 3).

Input:   art/raw/cn_walk_ipa_walk/<pose>_<seed>.png  (768x768, pink/mauve background)
Output:  assets/sprites/player_walk.png (896x112, 7 x 128x112), previews + metrics.

Per frame: key the lavender/pink background (border flood + global pink key so
purple ground shadows are removed), crop the character to its coloured bbox
(the black ground line is excluded by stopping at the brown boot bottom),
resample with a per-frame height target that carries the skeleton hip bob
(down at contact, up at passing), centre horizontally and sit the boots on
y=111, then quantise to 32 colours.  All frames are independently drawn
images, so the walk is a real frame-by-frame animation rather than a sliding
cut-out.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
FRAME_W, FRAME_H = 128, 112
COUNT = 7
TARGET_H = 110   # bare character height at mid bob (before the hip bob)
MAX_W = 124
DEFAULT_SEEDS = "501,501,501,501,501,501,501"
DEFAULT_POSES = "01,02,03,04,05,06,07"
# pose i is phase i/8 of the 8-pose cycle; the skeleton hip bobs by BOB=8 px
# on a ~370 px figure => ~2 px on the 112 px sprite (down at contact, up at passing).
BOB_PERIOD = 0.5


def background_mask(a: np.ndarray) -> np.ndarray:
    """True where the pixel is pink/lavender background.

    Global strict key catches enclosed purple ground shadows; a border flood
    with a looser lavender test catches the light bluish gradient corners that
    the strict key misses.  Character colours (red/blue/white/skin/brown) are
    all excluded by the "r > 120" / "b > g" tests.
    """
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    strict = (r > 30) & (b > 30) & ((r - g) > 20) & ((b - g) > 20) & (np.abs(r - b) < 100)
    loose = ((b > g + 15) & (r > 120) & (g < 190)).astype(np.uint8)
    h, w = loose.shape
    flood = loose.copy()
    ff = np.zeros((h + 2, w + 2), np.uint8)
    for x in range(0, w, 4):
        for y in (0, h - 1):
            if flood[y, x] == 1:
                cv2.floodFill(flood, ff, (x, y), 2)
    for y in range(0, h, 4):
        for x in (0, w - 1):
            if flood[y, x] == 1:
                cv2.floodFill(flood, ff, (x, y), 2)
    return strict | (flood == 2)


def frame_from_image(path: Path, pose_index: int, bob_amp: float) -> tuple[Image.Image, dict]:
    img = Image.open(path).convert("RGB")
    a = np.asarray(img).astype(np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    bg = background_mask(a)
    alpha = np.where(bg, 0, 255).astype(np.uint8)
    alpha[:2, :] = 0
    alpha[-2:, :] = 0
    alpha[:, :2] = 0
    alpha[:, -2:] = 0

    # Post-fix trouser colours: SDXL sometimes paints a leg skin-coloured or
    # adds a bright-yellow inner-leg highlight.  Below the hip line, recolour
    # large skin-coloured components and bright-yellow pixels to the frame's
    # own overalls blue (light blue for the yellow highlight).
    r32, g32, b32 = a[..., 0], a[..., 1], a[..., 2]
    pants_m = (b32 > 110) & (b32 > r32 + 40) & (alpha > 0)
    pants_m[:440] = False
    if pants_m.any():
        pants = np.median(np.column_stack([r32[pants_m], g32[pants_m], b32[pants_m]]), axis=0).astype(int)
        light = np.clip(pants + np.array([70, 70, 0]), 0, 255)
        skin_m = ((r32 > 200) & (g32 > 140) & (g32 < 225) & (b32 > 90) & (b32 < 200)
                  & (r32 > b32 + 50) & (g32 > b32 + 10) & (alpha > 0)).astype(np.uint8)
        skin_m[:440] = 0
        n_lab, lab, stats, _ = cv2.connectedComponentsWithStats(skin_m, 8)
        for k in range(1, n_lab):
            if stats[k, cv2.CC_STAT_AREA] > 400:
                a[lab == k, :3] = pants
        yel = (r32 > 200) & (g32 > 200) & (b32 < 120) & (alpha > 0)
        yel[:440] = False
        a[yel, :3] = light

    # Brown boots define the ground line; everything below the brown boot
    # bottom is a generated ground line/shadow, not part of the character.
    brown = (r > 90) & (g > 50) & (g < 150) & (b < 95) & (r > g + 15) & (alpha > 0)
    ys_b, _ = np.where(brown)
    if len(ys_b) == 0:
        raise SystemExit(f"no brown boots in {path}")
    yb = int(ys_b.max())
    alpha[yb + 1:, :] = 0

    # Coloured pixels only for the bbox (black outline excluded).
    colour = (alpha > 0) & (a.max(axis=2) > 70)
    ys, xs = np.where(colour)
    if len(xs) == 0:
        raise SystemExit(f"no character pixels in {path}")
    x0 = max(0, int(xs.min()) - 2)
    y0 = max(0, int(ys.min()) - 2)
    x1 = min(a.shape[1], int(xs.max()) + 3)
    y1 = min(a.shape[0], yb + 1)

    crop_rgb = a[y0:y1, x0:x1, :].astype(np.float32) / 255.0
    crop_a = (alpha[y0:y1, x0:x1] / 255.0).astype(np.float32)
    h, w = crop_rgb.shape[:2]

    t = pose_index / 8.0
    bob_px = int(round(bob_amp * math.cos(2 * math.pi * t / BOB_PERIOD)))
    target_h = min(FRAME_H, TARGET_H - bob_px)
    scale = min(target_h / h, MAX_W / w)
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    prem = (crop_rgb * crop_a[..., None]).astype(np.float32)
    prem_small = cv2.resize(prem, (nw, nh), interpolation=cv2.INTER_AREA)
    alpha_small = cv2.resize(crop_a, (nw, nh), interpolation=cv2.INTER_AREA)
    rgb_small = prem_small / np.clip(alpha_small[..., None], 1e-4, 1.0)
    rgb_small = np.clip(rgb_small, 0.0, 1.0)
    a_small = np.where(alpha_small > 0.5, 255, 0).astype(np.uint8)

    rgb_img = Image.fromarray((rgb_small * 255).astype(np.uint8)).quantize(
        colors=32, method=Image.MEDIANCUT).convert("RGB")
    q = np.asarray(rgb_img)
    frame = Image.new("RGBA", (FRAME_W, FRAME_H), (0, 0, 0, 0))
    px = FRAME_W // 2 - nw // 2
    py = 111 - nh + 1
    px = max(0, min(FRAME_W - nw, px))
    py = max(0, min(FRAME_H - nh, py))
    layer = Image.fromarray(np.dstack([q, a_small]), "RGBA")
    frame.alpha_composite(layer, (px, py))
    info = {"source": path.name, "bbox": [x0, y0, x1, y1], "scale": round(scale, 4),
            "placed": [px, py, nw, nh], "bob_px": bob_px}
    return frame, info


def preview(frames: list[Image.Image], labels: list[str], preview_dir: Path) -> None:
    preview_dir.mkdir(parents=True, exist_ok=True)
    scale = 4
    pw, ph = FRAME_W * scale, FRAME_H * scale
    sheet = Image.new("RGB", (pw * len(frames), ph + 24), (232, 232, 232))
    d = ImageDraw.Draw(sheet)
    cells = []
    for k, f in enumerate(frames):
        big = f.resize((pw, ph), Image.NEAREST)
        bg = Image.new("RGBA", big.size, (246, 246, 246, 255))
        bg.alpha_composite(big)
        sheet.paste(bg.convert("RGB"), (k * pw, 24))
        d.text((k * pw + 6, 6), labels[k], fill=(0, 0, 0))
        cells.append(bg.convert("RGBA"))
    sheet.save(preview_dir / "walk_8f_contact_sheet.png")
    cells[0].save(preview_dir / "walk_8f_preview.gif", save_all=True,
                  append_images=cells[1:], duration=125, loop=0, disposal=2)


def build_sheet(src: str = "art/raw/cn_walk_ipa_walk",
                poses: str = DEFAULT_POSES, seeds: str = DEFAULT_SEEDS,
                bob_amp: float = 2.0, preview_dir: str | None = "art/captures/walk_rig"):
    """Build the 7-frame sheet; returns (PIL RGBA sheet, metrics dict)."""
    seed_list = [s.strip() for s in seeds.split(",")]
    pose_list = [p.strip() for p in poses.split(",")]
    if len(seed_list) != COUNT or len(pose_list) != COUNT:
        raise SystemExit(f"need {COUNT} poses and seeds, got {len(pose_list)} / {len(seed_list)}")
    frames, infos, labels = [], [], []
    for i in range(COUNT):
        pose_idx = int(pose_list[i])
        path = ROOT / src / f"{pose_list[i]}_{seed_list[i]}.png"
        frame, info = frame_from_image(path, pose_idx, bob_amp)
        frames.append(frame)
        info["pose"] = pose_list[i]
        infos.append(info)
        labels.append(f"pose {pose_list[i]} / seed {seed_list[i]}")
    sheet = Image.new("RGBA", (FRAME_W * COUNT, FRAME_H), (0, 0, 0, 0))
    for k, f in enumerate(frames):
        sheet.alpha_composite(f, (k * FRAME_W, 0))
    if preview_dir:
        preview(frames, labels, ROOT / preview_dir)
    metrics = {
        "source": src,
        "poses": pose_list,
        "seeds": seed_list,
        "frames": infos,
        "sheet": [sheet.width, sheet.height],
        "alpha_pixels": [int((np.asarray(f)[:, :, 3] > 0).sum()) for f in frames],
        "style": "pose+ControlNet SDXL renders; one full drawing per frame; 7-frame cycle 01-07",
    }
    if preview_dir:
        (ROOT / preview_dir / "walk_8f_metrics.json").write_text(json.dumps(metrics, indent=2))
    return sheet, metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="art/raw/cn_walk_ipa_walk")
    ap.add_argument("--poses", default=DEFAULT_POSES)
    ap.add_argument("--seeds", default=DEFAULT_SEEDS)
    ap.add_argument("--out", default="assets/sprites/player_walk.png")
    ap.add_argument("--preview", default="art/captures/walk_rig")
    ap.add_argument("--bob-amp", type=float, default=2.0)
    args = ap.parse_args()
    sheet, _ = build_sheet(args.src, args.poses, args.seeds, args.bob_amp, args.preview)
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"wrote {out} ({sheet.width}x{sheet.height})")


if __name__ == "__main__":
    main()
