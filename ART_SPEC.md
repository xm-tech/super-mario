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
| 1 | `assets/sprites/player_walk.png` | 4 frames × **96×112** (384×112) | Built by `tools/build_walk_from_flux.py` from FLUX.2 multi-reference renders (`art/raw/mref_{a,b,c,d}_501.png`); every frame is a full drawing, idle head + palette locked; see "Walk cycle rebuild" below. |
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
4. The walk sheet **is** assembled from four independently generated frames, each
   driven by a fixed OpenPose skeleton with the idle sprite as an identity
   reference. The 4×96×112 strip is built by `tools/build_walk_from_flux.py`
   (see "Walk cycle rebuild" below): key the magenta background, scale to height
   112, align the torso on a 96px canvas, stamp the idle head, and map colours
   to the idle/hurt/jump palette.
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
- [ ] Walk strip has 4 distinct consistent frames, no clipping, feet on the ground line.
- [ ] Tiles look like a coherent set; atlas is exactly 128×128.
- [ ] Contact sheet reviewed visually; report any asset you consider weak.
- [ ] All raw generations kept under `art/raw/` with descriptive names.
- [ ] Final message: list of files + sizes + any deviations + contact sheet path.

Notes:
- The approved style references are `art/raw/test_player.png` (hero idle),
  `art/raw/test_player_sheet.png` (4-frame strip) and `art/raw/test_goomba.png`.
- Keep seeds fixed (1234) unless a prompt needs retries; record the seed used.
- The lead's game expects exactly these paths; a missing file = missing texture in-game.
- Frame-count changes must be updated together with the verifier and tests (player.gd / walk_anim_test.gd / verify_walk.py / verify_art.py / process_art.py).


## Walk cycle rebuild (2026-12)

History: the original AI sheet alternated facing direction and repeated one stride; a cut-out puppet (fixed upper body + sliding boots) was rejected as "robot / ice-skating"; a later SDXL + ControlNet 7-frame sheet still drifted from the idle art (red shirt, cyan overalls, smaller head, bloated boots). The current path is **FLUX.2 multi-reference 4 frames + deterministic post-process**:

1. `tools/make_openpose_poses.py` draws 4 OpenPose skeletons (contact / passing / opposite contact / opposite passing) to `art/raw/pose_ref/pose_{a,b,c,d}.png`.
2. `tools/test_flux_multiref.py` renders each skeleton with FLUX.2 Klein 4B, using `assets/sprites/player_idle.png` + the skeleton as references (seed 501, 1024×1024) to `art/raw/mref_{a,b,c,d}_501.png`.
3. `tools/build_walk_from_flux.py` keys out the magenta background, crops, scales to height 112, places each frame on a 96×112 canvas, aligns the torso by the overalls mean, stamps the exact idle head `(0,0,64,34)` at the red-cap position, pulls the overalls blue green channel down by 0.80, then snaps every opaque colour to the combined idle/hurt/jump palette. Output is **4 frames × 96×112 = 384×112**.
4. The Player plays the sheet at 8fps (`WALK_FRAMES = 4`, 96px slices). Idle stays 64×112; both sheets are torso-centred, so the character does not shift or change appearance when switching to walk.

Verification:
- `tools/verify_walk.py`: 4 frames, 384×112, feet on ground line, head height 0–6px bob, each frame has cap/shirt + overalls + boots + gloves, no pink background left, legs open/close ≥10px, boots travel ≥6px, arms swing ≥6px, all frames distinct.
- `tests/walk_anim_test.tscn`: runtime contract for the Player animation (4 frames, 384×112, each frame reuses the idle head exactly, 96×112 atlas slices, speed ≥6fps, colour/stride checks).
- `tests/respawn_test.tscn`: every life/checkpoint respawn lands on solid ground.

Preview: `art/captures/walk_rig/idle_vs_walk_4f.png`, `flux_walk_preview_8x.png`, `flux_walk_4f.gif`; metrics: `art/captures/walk_rig/flux_walk_metrics.json`, `art/captures/walk_metrics.json`.

Known limitations: the four FLUX drawings still differ slightly in limb shape and glove/boot shading; the idle head and palette are locked, but the body silhouette is not identical frame to frame. Pose b/d are generated from the same idle reference with the same seed.
