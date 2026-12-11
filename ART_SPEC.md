# ART SPEC — Super Mario: Pixel Adventure

You are the art producer for a Godot 4.7 side-scrolling platformer at 1920×1080.
All art is generated locally with ComfyUI (FLUX.2 Klein 4B) and processed into
game-ready PNGs. The game code is being written in parallel by the lead; **do not
edit any `.gd`, `.tscn`, `.tres`, or `project.godot` files**. You own `art/`,
`assets/sprites/`, `assets/tiles/`, and `tools/process_art.py` / `tools/gen_*.py`.

## Pipeline facts (already validated)

- ComfyUI: `http://127.0.0.1:8188`, v0.39.2, FLUX.2 Klein 4B on Apple MPS.
- Helper: `python3 tools/comfy_gen.py --prompt "..." --width 1024 --height 1024 --steps 8 --cfg 5 --seed 1234 --out art/raw/name.png`
  - It submits, polls, downloads and prints JSON. One image ≈ 1–2 min warm. Do NOT
	run several in parallel; the server is single-queue.
  - 8 steps is enough for small assets; use 12–16 for the title art and walk sheet.
- Post-processing MUST use the ComfyUI venv Python (has PIL 12 + numpy):
  `/Users/maxiongmiao/ComfyUI-Installs/ComfyUI/ComfyUI/.venv/bin/python`
- System `python3` has NO PIL. Use `bash` + venv python for processing.

## Style lock (use verbatim in every prompt)

```
16-bit SNES pixel art game asset, crisp chunky pixels, thick dark outlines, bright saturated
colors, side-scrolling platformer, centered, on a plain solid pure magenta background (#FF00FF),
no text, no watermark
```

Hero description (repeat exactly whenever the hero appears):

```
cheerful red-capped plumber hero with blue overalls, white gloves, brown boots and a black
mustache, side view, full body
```

Negative prompt for every sprite:
`3d render, realistic, blurry, text, watermark, extra characters, drop shadow`

The magenta background is keyed out. Do not use white/blue backgrounds.

## Deliverables (exact paths, exact pixel sizes)

Transparent sprites: RGBA PNG, trimmed then centered on the target canvas, feet/visual
anchor at bottom-center. Pixel-art look: downscale with NEAREST (integer factor) or
LANCZOS + light unsharp; do not leave soft photographic edges.

| # | Output path | Size (px) | Content / prompt gist |
|---|---|---|---|
| 1 | `assets/sprites/player_walk.png` | 12 frames × **64×112** (768×112) | Built by `tools/build_walk_video_rig.py` from the Blender walk video motion; one fixed upper body, video-driven arms/legs, boots on the ground line; see "Walk cycle rebuild" below. |
| 2 | `assets/sprites/player_idle.png` | **64×112** | same hero standing idle (from `art/raw/test_player.png` is an approved reference), 1024×1024 |
| 3 | `assets/sprites/player_jump.png` | **64×112** | same hero jumping, fist up, legs tucked, 1024×1024 |
| 4 | `assets/sprites/player_hurt.png` | **64×112** | same hero dizzy/knocked back (optional if time) |
| 5 | `assets/sprites/goomba.png` | **96×96** | brown mushroom-shaped grumpy walking enemy (approved reference `art/raw/test_goomba.png`), 1024×1024, remove ground shadow |
| 6 | `assets/sprites/koopa.png` | **96×128** | green turtle enemy, yellow shell, red shoes, walking side view, 1024×1024 |
| 7 | `assets/sprites/coin.png` | **48×64** | shiny gold coin with embossed star, front view, 512×512 |
| 8 | `assets/sprites/mushroom.png` | **64×64** | red mushroom power-up with white spots and cute eyes, 512×512 |
| 9 | `assets/sprites/block_question.png` | **64×64** | golden yellow ? block, beveled cube, front view, 512×512 |
| 10 | `assets/sprites/block_brick.png` | **64×64** | orange-brown brick block, beveled edges, 512×512 |
| 11 | `assets/sprites/block_used.png` | **64×64** | dull brown empty used block, 512×512 |
| 12 | `assets/sprites/pipe.png` | **128×192** | green warp pipe, metallic rim, vertical, full body, front view, 1024×1024 |
| 13 | `assets/sprites/flag.png` | **96×72** | red triangular pennant flag with white circle emblem, 512×512 |
| 14 | `assets/sprites/castle.png` | **384×320** | red-brick castle with black doorway and battlements, 1024×1024 |
| 15 | `assets/sprites/cloud.png` | **256×128** | fluffy white cartoon cloud, 512×512 |
| 16 | `assets/sprites/hill.png` | **512×256** | rounded green hill with darker green spots, distant background, 1024×512 |
| 17 | `assets/sprites/bush.png` | **256×128** | round green bush, 512×512 |
| 18 | `assets/tiles/atlas_terrain.png` | **128×128** (2×2 of 64×64) | quadrants: TL grass-top ground, TR dirt, BL brick, BR stone. Generate 4 textures, downscale to 64, compose. Tiles must read as game tiles (flat, top-light). |
| 19 | `assets/sprites/title_bg.png` | **1920×1080** | key art: the hero running across bright green hills, blue sky, clouds, golden ? block, dynamic, no text; generate 1280×720 then upscale |
| 20 | `assets/sprites/coin_popup.png` | **32×48** | small gold coin for the block-pop effect (reuse #7 downscaled is fine) |

Also generate (optional, only after the mandatory list is done):
- `assets/sprites/player_big_walk.png` (4 × 96×160) and `player_big_idle.png` (96×160) — same hero but super/tall form. If skipped, the game scales the small art, which is acceptable.

## Processing rules

1. Chroma key magenta: pixel is background when `R > 170 and B > 170 and G < 110`
   (also catch near-magenta anti-aliasing). Set alpha 0, then despill: clamp
   `G <= min(R,B)`, reduce R/B toward the average on semi-transparent fringe.
2. Remove isolated flecks and ground shadow: keep the largest connected alpha
   component (scipy may be absent — implement a simple BFS) or at minimum drop
   components smaller than 1% of the largest. The goomba test image has a purple
   ground shadow; it must be gone.
3. Trim to alpha bbox, resize to target size preserving aspect, center horizontally,
   bottom-align vertically on the exact canvas.
4. The walk sheet is **not** assembled from independently generated cells.
   `tools/build_walk_video_rig.py` builds the 12×64×112 strip from one fitted
   Mario cut-out driven by the Blender reference video (see "Walk cycle rebuild").
   Only that single source drawing is keyed/trimmed.
5. For `atlas_terrain.png`: render each of the 4 tiles to 64×64 and paste at
   (0,0),(64,0),(0,64),(64,64).
6. Save PNG with `optimize=True`. Write `assets/sprites/manifest.json`:
   `{"generated_at": "...", "items": [{"path","size","source_prompt","seed","raw"}]}`.
7. Build `art/processed/contact_sheet.png` (dark checkerboard background, all
   sprites labeled with target names) and **view it with `read_image`** to QA.
   Iterate on bad assets (wrong style, cropped, unreadable, leftover magenta).
   Do not accept obvious failures.

## Acceptance checklist

- [ ] Every mandatory path exists, is RGBA (sprites), and has the exact listed size.
- [ ] No magenta pixels remain in any sprite (`python` check: count pixels with
	  R>200,B>200,G<60 == 0).
- [ ] Walk strip has 12 distinct consistent frames, no clipping.
- [ ] Tiles look like a coherent set; atlas is exactly 128×128.
- [ ] Contact sheet reviewed visually; report any asset you consider weak.
- [ ] All raw generations kept under `art/raw/` with descriptive names.
- [ ] Final message: list of files + sizes + any deviations + contact sheet path.

Notes:
- The approved style references are `art/raw/test_player.png` (hero idle),
  `art/raw/test_player_sheet.png` (4-frame strip) and `art/raw/test_goomba.png`.
- Keep seeds fixed (1234) unless a prompt needs retries; record the seed used.
- The lead's game expects exactly these paths; a missing file = missing texture in-game.
- Do not run Godot. Do not touch the game scene/script files.


## Walk cycle rebuild (2026-12)

The original AI sheet alternated facing direction, repeated one stride and kept the arms static. The final animation is **motion transfer from a Blender reference video**, not per-frame AI redraw:

1. `tools/blender_walk_ref.py` renders a 48-frame, 24fps side-view stick walk (unique-colour joint spheres, 2D IK, ground contact) to `art/raw/walk_video/ref_walk.mp4`.
2. `tools/extract_walk_motion.py` decodes the MP4, tracks the coloured limb endpoints, converts them to hip/shoulder angles + pelvis bob + foot lift, and stores 12 sampled frames in `art/processed/walk_motion.json`.
3. `tools/build_walk_video_rig.py` uses those angles to pose reusable Mario cut-outs (head/torso, near/far arm, near/far trousers, boot). One drawing supplies the whole upper body, so the head cannot turn and the waist cannot grow a seam; the boots ride the trouser cuffs and stay on the ground line.
4. The shipped sheet is **768×112 = 12 frames × 64×112**, played at 16fps.

Verification:
- `tools/verify_walk.py`: 12 frames, ground line, 1–3px bob, near/far glove swing, both boots visible, left/right boot stride ≥6px, all frames distinct.
- `tests/walk_anim_test.tscn`: runtime contract for the Player animation (12 frames, speed >10fps, boot/glove extents).
- `tests/respawn_test.tscn`: every life/checkpoint respawn lands on solid ground.

Preview: `art/captures/walk_rig/walk_12f_preview.gif`; in-game contact: `art/captures/walk_seq/contact_in_game_12f.png`; metrics: `art/captures/walk_metrics.json`.

ControlNet experiment: SDXL + ControlNet Union (OpenPose) + IPAdapter was installed and tested (`tools/controlnet_walk_ipa.py`). It controls stride position but produced inconsistent clothing/backpack artifacts at this model scale, so it is kept as an optional experiment, not the production path.
