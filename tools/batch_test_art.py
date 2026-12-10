#!/usr/bin/env python3
"""Batch test: asset styles for the Mario-like game."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_gen

STYLE = (
    "16-bit SNES pixel art game asset, crisp chunky pixels, thick dark outlines, "
    "bright saturated colors, side-scrolling platformer, centered, "
    "on a plain solid pure magenta background (#FF00FF), no text, no watermark"
)

JOBS = [
    ("goomba", 1024, 1024, 8,
     "a grumpy brown mushroom-shaped walking enemy with angry black eyebrows and small feet, "
     "side view, full body, " + STYLE),
    ("player_sheet", 1024, 512, 12,
     "a horizontal sprite sheet strip showing the same cheerful red-capped plumber hero with blue overalls "
     "in 4 walk-cycle poses left to right: idle, step, mid-stride, step, each full body side view, "
     "evenly spaced in a row with clear magenta gaps between poses, " + STYLE),
    ("hills", 1024, 512, 8,
     "a long row of rolling green grass hills with soft rounded tops, distant background layer, "
     "side view, " + STYLE),
    ("title", 1024, 576, 12,
     "key art illustration for a retro pixel-art platformer game: the red-capped plumber hero with blue overalls "
     "running happily across bright green hills under a blue sky with fluffy white clouds and a golden question "
     "block, dynamic composition, no text, 16-bit SNES pixel art, crisp chunky pixels, bright saturated colors"),
]


def main():
    results = []
    for name, w, h, steps, prompt in JOBS:
        t0 = time.time()
        imgs, seed = comfy_gen.generate(
            prompt,
            negative="3d render, realistic, blurry, text, watermark, extra characters",
            width=w, height=h, steps=steps, cfg=5.0, seed=1234, prefix="test_" + name,
        )
        out = comfy_gen.download(imgs[0], f"art/raw/test_{name}.png")
        results.append({"name": name, "path": out, "seed": seed, "seconds": round(time.time() - t0, 1)})
        print(json.dumps(results[-1]), flush=True)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
