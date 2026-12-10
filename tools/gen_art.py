#!/usr/bin/env python3
"""Sequential raw-art generator for Super Mario: Pixel Adventure.

Runs one ComfyUI job at a time (server is single-queue). Raw files are kept in
art/raw/ with descriptive names. Seeds are fixed at 1234 unless --force-retry
retries a named asset, in which case seed is incremented.

Usage:
  python3 tools/gen_art.py                 # generate all missing raws
  python3 tools/gen_art.py --only goomba   # one asset
  python3 tools/gen_art.py --only goomba --retry   # force regenerate (seed+1)
  python3 tools/gen_art.py --list
"""
import argparse
import json
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_gen  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "art", "raw")

STYLE = (
    "16-bit SNES pixel art game asset, crisp chunky pixels, thick dark outlines, bright saturated "
    "colors, side-scrolling platformer, centered, on a plain solid pure magenta background (#FF00FF), "
    "no text, no watermark"
)
HERO = (
    "cheerful red-capped plumber hero with blue overalls, white gloves, brown boots and a black "
    "mustache, side view, full body"
)
NEG = "3d render, realistic, blurry, text, watermark, extra characters, drop shadow"

# Tile / background style: same look, but full-bleed (no chroma background).
TILE_STYLE = (
    "16-bit SNES pixel art game tile texture, crisp chunky pixels, thick dark outlines, bright "
    "saturated colors, side-scrolling platformer, flat top-light shading, square tile filling the "
    "entire frame edge to edge, no background, no text, no watermark"
)
KEYART_STYLE = (
    "16-bit SNES pixel art game key art illustration, crisp chunky pixels, thick dark outlines, "
    "bright saturated colors, side-scrolling platformer, full-bleed scene background, no text, "
    "no watermark"
)

ASSETS = [
    # id, raw name, w, h, steps, prompt
    dict(
        id="player_walk", raw="player_walk_raw.png", w=1024, h=512, steps=14,
        prompt=f"{STYLE}, {HERO}, four-frame walk cycle sprite sheet, four evenly spaced full-body "
        "walking poses arranged in one horizontal row, all four frames facing right, legs mid-stride, "
        "game animation frames, clean separation between frames",
    ),
    dict(
        id="player_idle", raw="player_idle_raw.png", w=1024, h=1024, steps=8,
        prompt=f"{STYLE}, {HERO}, standing idle relaxed pose, facing right, arms at sides, "
        "full body visible, feet at the bottom",
    ),
    dict(
        id="player_jump", raw="player_jump_raw.png", w=1024, h=1024, steps=8,
        prompt=f"{STYLE}, {HERO}, jumping in the air with one fist raised up, legs tucked under body, "
        "facing right, excited expression, full body",
    ),
    dict(
        id="player_hurt", raw="player_hurt_raw.png", w=1024, h=1024, steps=8,
        prompt=f"{STYLE}, {HERO}, dizzy hurt expression with swirly eyes and open mouth, knocked "
        "backward, arms bent up in front of the chest, knees bent and wobbling, facing right, "
        "full body, compact silhouette, no stars, no ground shadow",
    ),
    dict(
        id="goomba", raw="goomba_raw.png", w=1024, h=1024, steps=10,
        prompt=f"{STYLE}, brown mushroom-shaped grumpy walking enemy with angry eyebrows and small "
        "feet, side view, full body, no ground shadow, no floor",
    ),
    dict(
        id="koopa", raw="koopa_raw.png", w=1024, h=1024, steps=10,
        prompt=f"{STYLE}, green turtle enemy with a yellow shell and red shoes, standing upright on "
        "two legs, tall posture, walking side view, full body, no ground shadow, no floor",
    ),
    dict(
        id="coin", raw="coin_raw.png", w=512, h=512, steps=8,
        prompt=f"{STYLE}, shiny gold coin with an embossed star emblem, front view, single coin, "
        "thick dark outline, no text",
    ),
    dict(
        id="mushroom", raw="mushroom_raw.png", w=512, h=512, steps=8,
        prompt=f"{STYLE}, red mushroom power-up with white spots and cute eyes, front view, "
        "thick dark outline",
    ),
    dict(
        id="block_question", raw="question_block_raw.png", w=512, h=512, steps=8,
        prompt=f"{STYLE}, golden yellow question mark block, beveled cube, front view, game item "
        "block, thick dark outline",
    ),
    dict(
        id="block_brick", raw="brick_block_raw.png", w=512, h=512, steps=8,
        prompt=f"{STYLE}, orange-brown brick block, beveled edges, front view, game item block, "
        "thick dark outline",
    ),
    dict(
        id="block_used", raw="used_block_raw.png", w=512, h=512, steps=8,
        prompt=f"{STYLE}, dull brown empty used block, beveled edges, front view, game item block, "
        "thick dark outline",
    ),
    dict(
        id="pipe", raw="pipe_raw.png", w=1024, h=1024, steps=10,
        prompt=f"{STYLE}, green warp pipe with a metallic rim, tall vertical pipe, full body, "
        "front view, thick dark outline",
    ),
    dict(
        id="flag", raw="flag_raw.png", w=512, h=512, steps=8,
        prompt=f"{STYLE}, red triangular pennant flag with a white circle emblem, game flag, "
        "front view, thick dark outline, no text",
    ),
    dict(
        id="castle", raw="castle_raw.png", w=1024, h=1024, steps=12,
        prompt=f"{STYLE}, red-brick castle with a black doorway and battlements, front view, "
        "game level castle, thick dark outline",
    ),
    dict(
        id="cloud", raw="cloud_raw.png", w=512, h=512, steps=8,
        prompt=f"{STYLE}, fluffy white cartoon cloud, game background element, thick dark outline, "
        "front view",
    ),
    dict(
        id="hill", raw="hill_raw.png", w=1024, h=512, steps=10,
        prompt=f"{STYLE}, rounded green hill with darker green spots, distant background element, "
        "wide, thick dark outline",
    ),
    dict(
        id="bush", raw="bush_raw.png", w=512, h=512, steps=8,
        prompt=f"{STYLE}, round green bush, game background element, thick dark outline, front view",
    ),
    dict(
        id="tile_grass", raw="tile_grass_raw.png", w=512, h=512, steps=8,
        prompt=f"{TILE_STYLE}, grass-topped ground tile texture, bright green grass on top and "
        "brown dirt below, blocky game tile",
    ),
    dict(
        id="tile_dirt", raw="tile_dirt_raw.png", w=512, h=512, steps=8,
        prompt=f"{TILE_STYLE}, brown dirt ground tile texture, small pebbles and darker patches, "
        "blocky game tile",
    ),
    dict(
        id="tile_brick", raw="tile_brick_raw.png", w=512, h=512, steps=8,
        prompt=f"{TILE_STYLE}, orange-brown brick wall tile texture, staggered brick pattern, "
        "blocky game tile",
    ),
    dict(
        id="tile_stone", raw="tile_stone_raw.png", w=512, h=512, steps=8,
        prompt=f"{TILE_STYLE}, grey stone block wall tile texture, chunky square stones with dark "
        "mortar lines, blocky game tile",
    ),
    dict(
        id="title_bg", raw="title_bg_raw.png", w=1280, h=720, steps=16,
        prompt=f"{KEYART_STYLE}, {HERO}, running across bright green rolling hills, blue sky with "
        "fluffy white clouds, a golden question mark block floating in the air, dynamic hero pose, "
        "cheerful colorful scene",
    ),
]


def gen_one(a, seed):
    out = os.path.join(RAW, a["raw"])
    print(f"[gen] {a['id']} -> {a['raw']} {a['w']}x{a['h']} steps={a['steps']} seed={seed}", flush=True)
    t0 = time.time()
    imgs, used = comfy_gen.generate(
        a["prompt"], NEG, a["w"], a["h"], a["steps"], 5.0, seed, prefix="mario_art"
    )
    comfy_gen.download(imgs[0], out)
    dt = time.time() - t0
    print(f"[ok]  {a['id']} saved {out} ({dt:.0f}s) seed={used}", flush=True)
    return {"id": a["id"], "raw": a["raw"], "seed": used, "prompt": a["prompt"],
            "width": a["w"], "height": a["h"], "steps": a["steps"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    ap.add_argument("--retry", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--seed", type=int, default=1234)
    args = ap.parse_args()

    if args.list:
        for a in ASSETS:
            print(a["id"], a["raw"], f"{a['w']}x{a['h']}", a["steps"])
        return

    os.makedirs(RAW, exist_ok=True)
    log_path = os.path.join(RAW, "generation_log.json")
    log = {}
    if os.path.exists(log_path):
        try:
            with open(log_path) as f:
                log = json.load(f)
        except Exception:
            log = {}

    todo = [a for a in ASSETS if args.only is None or a["id"] == args.only]
    if args.only:
        known = {a["id"] for a in ASSETS}
        if args.only not in known:
            sys.exit(f"unknown asset id {args.only!r}")

    for a in todo:
        out = os.path.join(RAW, a["raw"])
        if os.path.exists(out) and not args.retry:
            print(f"[skip] {a['id']} exists", flush=True)
            continue
        seed = args.seed
        if args.retry:
            seed = args.seed + 1
        for attempt in range(3):
            try:
                info = gen_one(a, seed + attempt)
                log[a["id"]] = info
                with open(log_path, "w") as f:
                    json.dump(log, f, indent=2)
                break
            except Exception:
                print(f"[err] {a['id']} attempt {attempt + 1} failed:\n{traceback.format_exc()}", flush=True)
                if attempt == 2:
                    raise
                time.sleep(5)
    print("[done] generation pass complete", flush=True)


if __name__ == "__main__":
    main()
