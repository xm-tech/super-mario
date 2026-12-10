#!/usr/bin/env python3
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_gen

STYLE = ("16-bit SNES pixel art game asset, crisp chunky pixels, thick dark outlines, bright saturated "
         "colors, side-scrolling platformer, centered, on a plain solid pure magenta background (#FF00FF), "
         "no text, no watermark")
HERO = ("cheerful red-capped plumber hero with blue overalls, white gloves, brown boots and a black "
        "mustache, side view, full body, facing right, feet at the bottom")
JOBS = [
    ("e", 11, "mid-step pose, right knee raised high in front, left leg straight back, left arm swung forward"),
    ("f", 22, "mid-step pose, left knee raised high in front, right leg straight back, right arm swung forward"),
    ("g", 33, "walking pose, legs wide apart, right foot planted forward, left foot behind on tiptoe, arms swinging"),
    ("h", 44, "walking pose, legs passing close together, upright posture, arms hanging at sides"),
]
for key, seed, pose in JOBS:
    out = os.path.join("art/raw", f"walkpose_{key}_raw.png")
    t0 = time.time()
    imgs, _ = comfy_gen.generate(
        f"{STYLE}, {HERO}, {pose}, no ground shadow, no floor",
        negative="3d render, realistic, blurry, text, watermark, extra characters, drop shadow, multiple characters",
        width=512, height=512, steps=10, cfg=4.5, seed=seed, prefix=f"walkpose_{key}",
    )
    comfy_gen.download(imgs[0], out)
    print(json.dumps({"pose": key, "seed": seed, "path": out, "seconds": round(time.time() - t0, 1)}), flush=True)
print("DONE", flush=True)
