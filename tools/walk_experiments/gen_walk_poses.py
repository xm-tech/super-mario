#!/usr/bin/env python3
"""Generate four single-pose walk references with a fixed seed for consistency."""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_gen

STYLE = ("16-bit SNES pixel art game asset, crisp chunky pixels, thick dark outlines, bright saturated "
         "colors, side-scrolling platformer, centered, on a plain solid pure magenta background (#FF00FF), "
         "no text, no watermark")
HERO = ("cheerful red-capped plumber hero with blue overalls, white gloves, brown boots and a black "
        "mustache, side view, full body, facing right, feet at the bottom")
POSES = {
    "a": "walking pose, left leg forward and right leg back, right arm swung forward and left arm back, side profile",
    "b": "walking pose passing position, legs together, left knee lifted slightly, arms hanging at sides, side profile",
    "c": "walking pose, right leg forward and left leg back, left arm swung forward and right arm back, side profile",
    "d": "walking pose passing position, legs together, right knee lifted slightly, arms hanging at sides, side profile",
}
OUT = "art/raw"
SEED = 2024
for key, pose in POSES.items():
    out = os.path.join(OUT, f"walkpose_{key}_raw.png")
    t0 = time.time()
    imgs, _seed = comfy_gen.generate(
        f"{STYLE}, {HERO}, {pose}, no ground shadow, no floor",
        negative="3d render, realistic, blurry, text, watermark, extra characters, drop shadow, multiple characters",
        width=512, height=512, steps=10, cfg=4.5, seed=SEED, prefix=f"walkpose_{key}",
    )
    comfy_gen.download(imgs[0], out)
    print(json.dumps({"pose": key, "path": out, "seconds": round(time.time() - t0, 1)}), flush=True)
print("WALK POSES DONE", flush=True)
