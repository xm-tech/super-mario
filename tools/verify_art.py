#!/usr/bin/env python3
"""Acceptance checks for the generated art. Run with the ComfyUI venv python."""
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EXPECTED = {
    "assets/sprites/player_walk.png": (768, 112),
    "assets/sprites/player_run.png": (1024, 112),
    "assets/sprites/one_up.png": (64, 64),
    "assets/sprites/player_idle.png": (64, 112),
    "assets/sprites/player_jump.png": (64, 112),
    "assets/sprites/player_hurt.png": (64, 112),
    "assets/sprites/goomba.png": (96, 96),
    "assets/sprites/goomba_walk.png": (768, 101),
    "assets/sprites/koopa.png": (96, 128),
    "assets/sprites/koopa_walk.png": (768, 134),
    "assets/sprites/coin.png": (48, 64),
    "assets/sprites/mushroom.png": (64, 64),
    "assets/sprites/block_question.png": (64, 64),
    "assets/sprites/block_brick.png": (64, 64),
    "assets/sprites/block_used.png": (64, 64),
    "assets/sprites/pipe.png": (128, 192),
    "assets/sprites/flag.png": (96, 72),
    "assets/sprites/castle.png": (384, 320),
    "assets/sprites/cloud.png": (256, 128),
    "assets/sprites/hill.png": (512, 256),
    "assets/sprites/bush.png": (256, 128),
    "assets/tiles/atlas_terrain.png": (128, 128),
    "assets/sprites/title_bg.png": (1920, 1080),
    "assets/sprites/coin_popup.png": (32, 48),
}
OPTIONAL = {
    "assets/sprites/player_big_walk.png": (384, 160),
    "assets/sprites/player_big_idle.png": (96, 160),
}


def check(rel, size):
    p = os.path.join(ROOT, rel)
    row = {"path": rel, "ok": False}
    if not os.path.exists(p):
        row["error"] = "MISSING"
        return row
    im = Image.open(p)
    row["size"] = list(im.size)
    row["mode"] = im.mode
    row["bytes"] = os.path.getsize(p)
    a = np.asarray(im.convert("RGBA")).astype(np.int16)
    R, G, B, A = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    strict = int(((R > 200) & (B > 200) & (G < 60)).sum())
    loose = int(((R > 150) & (B > 150) & (G < 110)).sum())
    row["magenta_strict"] = strict
    row["magenta_loose"] = loose
    row["alpha_frac"] = round(float((A > 0).mean()), 4)
    errs = []
    if list(im.size) != list(size):
        errs.append(f"size {im.size} != {size}")
    if im.mode != "RGBA":
        errs.append(f"mode {im.mode} != RGBA")
    if strict:
        errs.append(f"{strict} magenta px")
    # stray opaque pixels touching the canvas edge are usually clipped art
    if (A[0, :] > 0).any() and (A[-1, :] > 0).any() and (A[:, 0] > 0).any() and (A[:, -1] > 0).any():
        row["note"] = "alpha touches all 4 edges"
    row["ok"] = not errs
    row["errors"] = errs
    return row


def main():
    rows = []
    failed = 0
    for rel, size in EXPECTED.items():
        r = check(rel, size)
        rows.append(r)
        if not r["ok"]:
            failed += 1
            print(f"[FAIL] {rel}: {r.get('error') or ', '.join(r['errors'])}")
        else:
            print(f"[ok]   {rel:42s} {r['size'][0]:4d}x{r['size'][1]:<4d} "
                  f"{r['bytes']:7d}B alpha={r['alpha_frac']:.2f}")
    for rel, size in OPTIONAL.items():
        if os.path.exists(os.path.join(ROOT, rel)):
            r = check(rel, size)
            rows.append(r)
            print(f"[opt]  {rel:42s} {r['size'][0]:4d}x{r['size'][1]:<4d} ok={r['ok']}")
    # walk frame distinctness
    wp = os.path.join(ROOT, "assets/sprites/player_walk.png")
    if os.path.exists(wp):
        im = Image.open(wp).convert("RGBA")
        a = np.asarray(im.getchannel("A")) > 0
        n = im.width // 96
        ious = []
        for i in range(n - 1):
            m1, m2 = a[:, i * 96:(i + 1) * 96], a[:, (i + 1) * 96:(i + 2) * 96]
            inter = np.logical_and(m1, m2).sum()
            union = np.logical_or(m1, m2).sum()
            ious.append(round(float(inter / union), 3) if union else 0)
        print(f"[walk] {n} frames, adjacent IoU: {ious} (lower = more distinct)")
    # manifest
    mp = os.path.join(ROOT, "assets/sprites/manifest.json")
    if os.path.exists(mp):
        with open(mp) as f:
            man = json.load(f)
        missing = [it["path"] for it in man.get("items", [])
                   if not os.path.exists(os.path.join(ROOT, it["path"]))]
        print(f"[manifest] {len(man.get('items', []))} items, {len(missing)} missing files")
        failed += len(missing)
    else:
        print("[manifest] MISSING")
        failed += 1
    print("=" * 70)
    print("PASS" if failed == 0 else f"FAIL ({failed})")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
