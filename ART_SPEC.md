# ART SPEC — Super Mario: Pixel Adventure

You are the art producer for a Godot 4.8 side-scrolling platformer at 1920×1080.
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
- The hero is **not** produced by this pipeline: its anchor frame and two poses come
  from the image model and the walk cycle from one MiniMax-H3-Max video
  (768P, 5 s, first frame = last frame = the anchor frame). See "Hero rebuild" below.

## Style lock (use verbatim in every prompt)

```
16-bit SNES pixel art game asset, crisp chunky pixels, thick dark outlines, bright saturated
colors, side-scrolling platformer, centered, on a plain solid pure magenta background (#FF00FF),
no text, no watermark
```

Hero description (repeat exactly whenever the hero appears):

```
a young explorer adventurer, orange explorer hat with goggles pushed up on the brim, green scarf,
teal jacket, dark slate-blue trousers, brown ankle boots, pale yellow fingerless gloves,
clean-shaven face, side view, full body
```

The hero is an **original** character. Never put a well-known character name, a franchise name or
any existing sprite / retired character render into a prompt or into a reference image.

Negative prompt for every sprite:
`3d render, realistic, blurry, text, watermark, extra characters, drop shadow`

The magenta background is keyed out. Do not use white/blue backgrounds.

## Deliverables (exact paths, exact pixel sizes)

Transparent sprites: RGBA PNG, trimmed then centered on the target canvas, feet/visual
anchor at bottom-center. Pixel-art look: downscale with NEAREST (integer factor) or
LANCZOS + light unsharp; do not leave soft photographic edges.

| # | Output path | Size (px) | Content / prompt gist |
|---|---|---|---|
| 1 | `assets/sprites/player_walk.png` | 8 frames × **96×112** (768×112) | Built by `tools/build_hero_from_video.py` from one H3-Max first/last-frame walk video of the anchor frame (`art/raw/hero_video/h3_walk_20261223.mp4`); see "Hero rebuild" below. |
| 2 | `assets/sprites/player_idle.png` | **64×112** | the anchor frame `art/raw/hero_anchor/anchor_1.png`, normalised by the same builder |
| 3 | `assets/sprites/player_jump.png` | **64×112** | `art/raw/hero_anchor/jump_2.png` (image model, anchor frame as reference) |
| 4 | `assets/sprites/player_hurt.png` | **64×112** | `art/raw/hero_anchor/hurt_2.png` (image model, anchor frame as reference) |
| 5 | `assets/sprites/goomba.png` | **96×96** | brown mushroom-shaped grumpy walking enemy (approved reference `art/raw/test_goomba.png`), 1024×1024, remove ground shadow |
| 6 | `assets/sprites/koopa.png` | **96×128** | green turtle enemy, yellow shell, red shoes, walking side view, 1024×1024 |
| 7 | `assets/sprites/coin.png` | **48×64** | shiny gold coin with embossed star, front view, 512×512 |
| 8 | `assets/sprites/mushroom.png` | **64×64** | red mushroom power-up with white spots and cute eyes, 512×512 |
| 9 | `assets/sprites/block_question.png` | **64×64** | golden yellow ? block, beveled cube, front view, 512×512 |
| 10 | `assets/sprites/block_brick.png` | **64×64** | orange-brown brick block, beveled edges, front view, 512×512 |
| 11 | `assets/sprites/block_used.png` | **64×64** | dull brown empty used block, beveled edges, front view, 512×512 |
| 12 | `assets/sprites/pipe.png` | **128×192** | green warp pipe, metallic rim, vertical, full body, front view, 1024×1024 |
| 13 | `assets/sprites/flag.png` | **96×72** | red triangular pennant flag with white circle emblem, 512×512 |
| 14 | `assets/sprites/castle.png` | **384×320** | red-brick castle with black doorway and battlements, 1024×1024 |
| 15 | `assets/sprites/cloud.png` | **256×128** | fluffy white cartoon cloud, 512×512 |
| 16 | `assets/sprites/hill.png` | **512×256** | rounded green hill with darker green spots, distant background, 1024×512 |
| 17 | `assets/sprites/bush.png` | **256×128** | round green bush, 512×512 |
| 18 | `assets/tiles/atlas_terrain.png` | **128×128** (2×2 of 64×64) | quadrants: TL grass-top ground, TR dirt, BL brick, BR stone. Generate 4 textures, downscale to 64, compose. Tiles must read as game tiles (flat, top-light). |
| 19 | `assets/sprites/title_bg.png` | **1920×1080** | key art: the hero running across bright green hills, blue sky, clouds, golden ? block, dynamic, no text. Shipped file: generated with the anchor frame as reference (`art/raw/hero_title/hero_title_bg.png`, 2720×1536), centre-cropped to 16:9 and resized to 1920×1080. |
| 20 | `assets/sprites/coin_popup.png` | **32×48** | small gold coin for the block-pop effect (reuse #7 downscaled is fine) |
| 21 | `assets/sprites/goomba_walk.png` | 8 frames × **96×101** (768×101) | Built by `tools/build_enemy_from_video.py` from one H3-Max first/last-frame walk video of the anchor frame (`art/raw/enemy_anchor/goomba_anchor_clean.png` → `art/raw/enemy_video/h3_walk_goomba_20261224.mp4`); see "Enemy walk rebuild" below. |
| 22 | `assets/sprites/koopa_walk.png` | 8 frames × **96×134** (768×134) | same builder, anchor `art/raw/koopa_raw.png`, video `art/raw/enemy_video/h3_walk_koopa_20261224.mp4`. |
| 23 | `assets/sprites/player_run.png` | 8 frames × **128×112** (1024×112) | Built by `tools/build_hero_run_from_video.py` from one H3-Max first/last-frame run video of the anchor frame (`art/raw/hero_run_video/h3_run_20261224.mp4`); same face-width/palette/outline rules as the walk sheet, wider 128px frame for the run stride; see "Hero run" below. |

Also generate (optional, only after the mandatory list is done):
- `assets/sprites/player_big_walk.png` (8 × 96×160) and `player_big_idle.png` (96×160) — same hero but super/tall form. If skipped, the game scales the small art, which is acceptable.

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
4. The hero sprites are built by `tools/build_hero_from_video.py` (see "Hero rebuild"
   below) and the run sheet by `tools/build_hero_run_from_video.py` (see "Hero run"
   below); both must not be rebuilt by `tools/process_art.py`: every frame is keyed,
   scaled by **face width** (never by bounding-box height), torso-centred, dropped on
   the ground line, snapped to one 32-colour palette and given a uniform 1px outline.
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
- [ ] Walk strip has 8 distinct consistent frames, no clipping, feet on the ground line,
      and passes the cross-frame consistency checks in `tools/verify_walk.py`.
- [ ] Run strip has 8 distinct consistent 128×112 frames, no clipping, feet on the ground
      line, and passes `tools/verify_run.py` (structure + gait + idle-head match + stride).
- [ ] Tiles look like a coherent set; atlas is exactly 128×128.
- [ ] Contact sheet reviewed visually; report any asset you consider weak.
- [ ] All raw generations kept under `art/raw/` with descriptive names.
- [ ] Final message: list of files + sizes + any deviations + contact sheet path.

Notes:
- The only approved hero reference is the anchor frame `art/raw/hero_anchor/anchor_1.png`.
  The retired character's raw generations (`art/raw/test_player*.png`, `art/raw/player_*_raw*.png`)
  were removed during resource cleanup and are recoverable from git history; the retired sprites
  (archived in `art/legacy_player/`) must never be used as a prompt input or a reference image.
- Keep seeds fixed (1234) unless a prompt needs retries; record the seed used.
- The lead's game expects exactly these paths; a missing file = missing texture in-game.
- Frame-count changes must be updated together with the verifier and tests (player.gd / walk_anim_test.gd / verify_walk.py / verify_art.py / process_art.py).

## Hero rebuild (2026-12)

The hero was rebuilt from scratch as an **original 16-bit explorer**. Reason: the image
and video models refuse to render a well-known character, and the previous 4-frame walk
sheet was assembled from four independent drawings, so head size, body ratio and head
position drifted from frame to frame (the head slid ~7px sideways against the torso).

1. **Anchor frame** — the image model draws one original character on pure magenta
   (`art/raw/hero_anchor/anchor_1.png`, 1024×1024, request in
   `image-request-anchor.json`). It is the single identity source for everything else.
2. **Static poses** — `jump_2.png` and `hurt_2.png` are drawn with the anchor frame as the
   only reference image (`image-request-jump2.json`, `image-request-hurt2.json`).
3. **Walk video** — one MiniMax-H3-Max task (768P, 5 s, `reference_type: first_frame`,
   `input_image` = `last_frame_image` = the anchor frame, prompt in
   `art/raw/hero_video/h3_prompt.txt`, task id in `art/raw/hero_video/h3_request.json`).
   The character walks in place on the spot, fixed camera, magenta background, and ends on
   the standing pose it started from, so the clip contains several complete cycles.
4. **Deterministic post-process** — `tools/build_hero_from_video.py`:
   - key the magenta background, keep the main components, crop to the alpha bbox;
   - scale every frame by the **face width** (largest skin blob), never by bounding-box
     height, so the head-to-body ratio is identical in every frame;
   - centre the teal jacket (torso) on the canvas and drop the feet on the ground line;
   - snap every opaque colour onto one 32-colour palette built from idle/jump/hurt;
   - paint the outermost 1px alpha ring with the palette's darkest colour;
   - pick one walk cycle whose window is contiguous in original frame numbers, whose end
     pose matches its start pose, and which actually moves (a standing-still tail segment
     scores a near-perfect loop and would otherwise win); sample 8 evenly spaced phases.
   Output is **8 frames × 96×112 = 768×112**.
5. The Player plays the sheet at 14fps (`WALK_FRAMES = 8`, 96px slices). Idle stays
   64×112; every sheet is torso-centred, so the character does not shift or change
   appearance when switching to walk.

The retired walk builders (`tools/build_walk_from_frames.py`, `tools/build_walk_from_flux.py`,
`tools/build_walk_puppet.py`) are kept for reference only; they no longer produce shipped assets.
The `tools/walk_experiments/` scratch scripts were removed during resource cleanup; recover them
from git history if a reference implementation is needed.

Verification:
- `tools/verify_walk.py`: structure (768×112, 8 frames, feet on the ground line, 0–6px bob,
  scarf + jacket + trousers + boots + gloves in every frame, no magenta left, every opaque
  pixel on the idle/jump/hurt palette), gait (legs open/close ≥10px, each boot edge travels
  ≥6px, glove centroid swings ≥6px, all frames distinct) **and** cross-frame consistency
  (head width/height range ≤1px, head silhouette IoU ≥0.85 between any two frames and
  against the idle head, torso centre range ≤1.5px, chest width range ≤4px, head-vs-torso
  offset range ≤4px, alpha area CV ≤8%, adjacent-frame IoU in 0.30–0.97 including the loop,
  no step deviating >0.15 from the median step).
- `tests/walk_anim_test.tscn`: the same contract at runtime (8 frames, 768×112, 96×112 atlas
  slices, speed ≥6fps, structure + gait + consistency + palette checks).
- `tests/respawn_test.tscn`: every life/checkpoint respawn lands on solid ground.

Preview: `art/captures/hero/walk_8f.gif`, `art/captures/hero/walk_8f_preview_8x.png`,
`art/processed/hero/hero_preview_4x.png`; metrics: `art/processed/hero/hero_metrics.json`
(builder) and `art/captures/walk_metrics.json` (verifier).

Known limitations: the head sways up to ~3.5px against the torso across the cycle (natural
motion in the source clip, but above the 2px originally planned); at 330px/s the feet slide
noticeably at 14fps — measured, not estimated: on the shipped sheet the planted foot retreats
~11px per frame (18 video px per source frame × 0.1625 build scale × 3.625 source frames per
sampled frame = 10.6px; re-measured on the sheet as 11.25px by sole tracking and 12px by
template shift), so the drawn stride is ~85–90px per cycle against the 188.6px travelled per
cycle at 14fps, i.e. roughly 55% of the travel is sliding. Matching the ground exactly needs
~30fps (~37fps at the 520px/s run speed); `speed_scale` is proportional to speed, so the
~2.2× mismatch is identical at every speed and cannot be fixed through it. 14fps is kept;
the chest-width metric
includes the swinging sleeves, so its range is ~3px rather than ~1px; the rear leg is drawn
in a very dark shade in two frames. The run sheet below uses the same pipeline with a
16-frame source cycle and a wider frame; its slide numbers are recorded in "Hero run".

## Hero run (2026-12)

The hero used to have one sheet for both gaits: running played the walk frames faster
(`speed_scale`), so run and walk looked nearly identical except for speed. The run now has
its own 8-frame sheet built with the same **anchor frame + H3-Max first/last-frame video +
deterministic post-process** pipeline as the walk.

1. **Run video** — one MiniMax-H3-Max task (768P, 5 s, `reference_type: first_frame`,
   `input_image` = `last_frame_image` = `art/raw/hero_anchor/anchor_1.png`), prompt in
   `art/raw/hero_run_video/h3_prompt.txt`, request in `art/raw/hero_run_video/h3_request.json`,
   clip `art/raw/hero_run_video/h3_run_20261224.mp4` (768×768, 24 fps, 124 frames; task id
   `477256285065821`, node id `477256343904865`). The character stands, runs in place on the
   spot (leaning forward, elbows bent and fists pumping, long wide stride with high knees and
   horizontal back-kick, scarf streaming behind) and settles back on the standing pose.
2. **Deterministic post-process** — `tools/build_hero_run_from_video.py`: same rules as the
   walk builder (key magenta, scale every frame by **face width** 12.513px so the head/body
   scale matches idle/walk, drop the feet on the bottom row, snap to the
   idle/jump/hurt 32-colour palette, 1px darkest outline) with these run-specific changes:
   - **frame canvas 128×112** instead of 96×112. At the walk scale the widest run frame needs
     125px around the torso; on a 96px canvas the wide-stride frames would have to shrink
     8–29% (visible pumping) or be clipped. Height (112), bottom-row ground line and face
     width are identical to idle/walk, so the character does not change size when switching
     animations; no picked frame shrinks.
   - **horizontal anchoring on the alpha-mass centroid** (`mass_center_x`) instead of the
     walk builder's teal-jacket centroid (`jacket_center_x`). That teal classifier
     (hue 160–200, sat ≥0.45) also catches the swinging sleeves and parts of the trousers;
     on the run clip its centroid swings ~14px, which dragged the whole frame — and the head
     — sideways by the same amount (idle-head template dx 14px, bob 12px). Centring each
     frame on the centroid of its opaque pixels removes that sway completely; the source
     clip's own head motion (~7px peak-to-peak) is kept (dx 1.0px). The walk sheet is
     untouched and still uses the teal centroid.
   - **cycle guard `max_half_dup=0.74`** (`pick_cycle` gained optional `max_half_dup=None`
     and `extra_penalty=None` parameters; default off, walk/enemy picks are unchanged)
     **plus a head-stability score**. On this clip the raw picker prefers a 32-frame double
     period whose 8 samples are only 4 poses repeated twice; the guard rejects it and the
     candidates are ranked with
     `extra_penalty = 0.10·dx + 0.03·max(0, dy − 4) + 2.0·max(0, 0.90 − min_iou)`,
     where dx/dy/IoU come from matching the 28×21 idle head template on every picked frame
     (the same routine as `tools/verify_run.py`). It picks the real 16-source-frame stride
     window (frames 87–101 sampled every 2 frames: `[87, 89, 91, 93, 95, 97, 99, 101]`,
     loop IoU 0.915, half-cycle IoU 0.699, step IoU std 0.038), which also has the flattest
     head among the closed candidates (dx 1.0px, natural dy 8px, IoU ≥0.921): scanning all
     1758 candidate windows, the ten whose start pose matches their end pose (loop IoU
     ≥0.85) all bounce 8–12px, so no calmer closed cycle exists in this clip.
   - **vertical compression into a 4px band** — the picked cycle's natural head-top range is
     8px (rows 2–10) and its largest single-frame jump is 8px (12fps = 83ms), which read as
     an abrupt vertical jolt (feedback: "上下震动幅度有点大，会有些突兀和小小脱节"; the walk
     bobs 5px with a 4px worst step). Each frame is resampled vertically (nearest row, bottom
     row fixed, outline repainted) until the head top sits inside rows 4–8: 5 of the 8 frames
     move (87: 10→8, 93: 2→4, 95: 10→8, 99: 9→8, 101: 3→4, each a ≤2% height change) and the
     bob and the worst single-frame jump are both halved (head y `[8, 5, 5, 4, 8, 6, 8, 4]`).
     Frame width, face width, palette and the feet-on-bottom-row rule are untouched.
   Output is **8 frames × 128×112 = 1024×112**, byte-identical on rebuild
   (sha256 `763d48273462fc3aa0efb832a8e00767dc193423355d11dc1312f51fd4cac391`).
3. **Playback rate / foot slide** — grounded-boot tracking on the shipped sheet
   (`tools/verify_run.py`): the boot on the ground line sits at x
   `[93.3, 81.1, 59.6, 36.7, 94.3, 87.2, 64.1, 37.7]`, i.e. it retreats
   12.2 / 21.5 / 22.9 / 7.1 / 23.1 / 26.4px on six stance frames and re-lands in front twice
   (−57.6 / −55.6px). Drawn ground travel = **113.2px per cycle** (14.15px/frame), about
   1.26× the walk's ~90px; boot-to-boot span max 94px vs 63px walk.
   At `RUN_SPEED` = 520px/s (scripts/player/player.gd) a frame advances the character
   `520/F` px, so the slide fraction at fps F is `1 − 113.2·F/(520·8)`:

   | fps | 12 | 14 | 16 | 18 | 20 | 24 | 30 | 36 |
   |---|---|---|---|---|---|---|---|---|
   | cycle | 0.667s | 0.571s | 0.500s | 0.444s | 0.400s | 0.333s | 0.267s | 0.222s |
   | slide | 67.4% | 61.9% | 56.5% | 51.0% | 45.6% | 34.7% | 18.4% | 2.0% |

   Ground-matched fps = 520 × 8 / 113.2 ≈ **36.7**. **Recommended: play `run` at 12fps**
   (0.667s/cycle, 1.5 cycles per second, exactly 5 render frames per sprite frame at 60Hz)
   with `speed_scale = clamp(|v| / RUN_SPEED, 0.6, 1.2)` — `speed_scale` is proportional to
   speed, so the ratio drawn-stride/speed is constant at every speed. **Readability first,
   slide accepted**: the source clip is a 16-frame cycle at 24fps (0.667s; evenly sampled to
   8 frames that is 12fps), so 12fps replays the clip at its own cadence. The first rebuild
   played it at 30fps (0.267s/cycle, 8 frames in a quarter second), which read as flicker —
   a wide-stride bounding run flips poses faster than the eye parses at that rate; 16fps
   (0.500s/cycle, two cycles per second) was then reported as still too quick, so the sheet
   now plays at the clip's native rate. At 12fps the 67.4% residual slide is higher than the
   walk's ~55% and is deliberately traded for a readable, unhurried run; 14–16fps lands at
   62–56% if a slightly quicker cadence is wanted later. Removing the residual slide would
   need a re-recorded clip with a longer drawn ground travel (or resampling with a bigger
   stride) at ~37fps, not a `speed_scale` tweak.
4. **Wiring** — `scripts/player/player.gd` builds a looping `run` animation from the sheet
   (`RUN_FRAMES = 8`, `RUN_ANIM_FPS = 12.0`, 128×112 `AtlasTexture` slices; `walk` is
   unchanged at 8 frames, 14fps, 96×112). On the floor the run plays above
   `RUN_ANIM_ENTER = 380` px/s and holds down to `RUN_ANIM_EXIT = 350` px/s (hysteresis; the
   exit must stay above `WALK_SPEED = 330` so releasing run drops back to `walk`), with
   `speed_scale = clamp(|vx| / RUN_SPEED, 0.6, 1.2)`; slower speeds keep the walk/idle
   rules. `speed_scale` is reset to 1.0 for jump, hurt, idle, `reset_for_spawn()` and
   `freeze_for_win()`. Run frames are already centred on their alpha-mass centroid, so
   centring stays `centered = true` with no `sprite.offset`: the 96 → 128 canvas grows
   symmetrically around the torso, so the torso stays within ~0.7px (small) / ~0.9px (big,
   1.34×) of the same spot relative to `player.x` across walk ↔ run, and the boot row stays
   on the floor (0.07px). `tests/run_anim_test.tscn` (gate step 16, 111 checks) pins the
   sheet, the slices/fps/loop, the thresholds + hysteresis, the `speed_scale` rules, the
   walk/run alignment for both forms and the per-frame idle-head template match
   (head dx ≤ 8px, dy ≤ 8px, IoU ≥ 0.85 — the same 28×21 template search as
   `verify_run.py`, re-implemented in GDScript).

Verification: `python tools/verify_run.py` — sheet 1024×112, 8 frames of 128×112, feet on
row 111 in every frame, bob range 4px (≤14), all parts present (scarf/jacket/trousers/
boots/gloves), 0 magenta, every opaque pixel on the idle/jump/hurt palette, legs open/close
(leg span 36–97px), boot span max 94px (≥60; walk 63px), both boots travel (30 / 31px),
rear-most glove edge travels 24px (walk 16px) and glove centroid swings 21px, idle-head
silhouette template match **dx 1.0px and dy 4px** (hard checks ≤ 8px each, same numbers as
`tests/run_anim_test.gd`) with IoU 0.921–0.950 (≥0.85), head-vs-torso offset range 1.6px
(≤14; the run leans forward a steady ~11px), jacket centre range 2.0px (≤6; the verifier
now uses the builder's full teal mask sat ≥0.45 — the old bright-teal mask sat ≥0.75
included the pumping sleeves and hid the 14px body sway), alpha area CV 0.095, adjacent
IoU 0.44–0.54 in [0.30, 0.97], step deviation ≤0.060, half-cycle IoU ≤0.731 (≤0.75, not a
4-pose loop twice), drawn stride 113.2px with 6 retreat frames.

Preview: `art/captures/hero/run_8f.gif` (12fps), `art/captures/hero/run_8f_preview_8x.png`;
metrics: `art/processed/hero/hero_run_metrics.json` (builder, includes `head_per_frame`,
`head_dx_range`, `head_dy_range`, `head_iou_min`, `vertical_stabilization`) and
`art/captures/run_metrics.json` (verifier).

Known limitations: the source clip draws a bounding run — the same leg stays in front and
the other kicks back across the whole cycle — instead of a strict left–right alternation;
the legs cross during the two gathered phases, the grounded boot holds on the two peak
stride frames, and the head leans a steady ~11px ahead of the torso (10.7–12.3px, range
1.6px; the walk's 4px limit is raised to 14px for the run); the head bobs 4px vertically
across the cycle after the vertical compression (the clip's natural 8px / 8px worst step
read as an abrupt jolt), so 5 of the 8 frames are resampled by ≤2% in height — a real
flight phase, where the airborne frames would keep their feet off the ground line instead
of being pulled down onto it, needs a different normalisation and would break the
feet-on-bottom-row invariant and the grounded-boot stride measurement;
the face-width scale varies 0.160–0.174 across the eight frames (faces are a little narrower
when the head leans), so the head is matched as a silhouette (IoU ≥0.85) rather than locked
to a ±1px width like the walk; the scarf streams up to chin height, so the walk's "rows
above the first green row" head crop is not usable on this sheet; at 12fps the run slides
67.4% at 520px/s (item 3) — 12fps divides a 60Hz tick evenly (5 render frames per sprite
frame), while the 16fps it replaced did not (3.75).

## Enemy walk rebuild (2026-12)

The goomba and koopa used to be single-frame sprites animated by a code-driven squash/widen
wobble on a `Sprite2D`, which read as stiff. They now use real 8-frame walk cycles built by
the same pipeline as the hero: **anchor frame + H3-Max first/last-frame walk video +
deterministic post-process** (`tools/build_enemy_from_video.py`).

1. **Anchor frames** — the existing raw art: `art/raw/enemy_anchor/goomba_anchor_clean.png`
   (a copy of `art/raw/goomba_raw.png` with the ground shadow removed; the original is
   untouched) and `art/raw/koopa_raw.png`.
2. **Walk videos** — one MiniMax-H3-Max task each (768P, 5 s, `reference_type: first_frame`,
   `input_image` = `last_frame_image` = the anchor frame). Requests and clips are archived in
   `art/raw/enemy_video/` (`h3_request_goomba.json`, `h3_request_koopa.json`,
   `h3_walk_goomba_20261224.mp4`, `h3_walk_koopa_20261224.mp4`). Each clip contains several
   complete cycles, 124 frames at 24 fps.
3. **Deterministic post-process** — same helpers as the hero builder (keying, palette snap,
   1px outline, cycle selection), with normalisation rules that fit these enemies:
   - ONE constant scale for every frame, derived from the video's first frame (the anchor),
     so the character keeps the size of the existing single-frame sprite and cannot pump;
   - a constant horizontal mapping (the anchor's bbox centre maps to the canvas centre), so
     the body does not jitter sideways while the legs move;
   - every frame's lowest opaque row is placed on the canvas bottom row, so the planted foot
     is always on the ground line and the body bob stays visible;
   - snap every opaque colour onto one 32-colour palette built from the anchor image and
     paint the outermost 1px alpha ring with the palette's darkest colour;
   - pick one contiguous, closed, actually-moving cycle with the hero's `pick_cycle`, sample
     8 evenly spaced phases, then rotate the loop so sheet frame 0 is the sampled phase
     closest to the anchor pose.
   Output is **8 frames × 96×101 = 768×101** (goomba) and **8 frames × 96×134 = 768×134**
   (koopa). The builder is deterministic: rebuilding gives byte-identical sheets.
4. The enemies play the sheet through an `AnimatedSprite2D` whose `SpriteFrames` are built
   in code at `_ready()` (8 `AtlasTexture` slices, looping), at 5.65 fps (goomba, 1.4167 s
   cycle) and 8 fps (koopa, 1.0 s cycle). The single-frame `goomba.png` / `koopa.png` stay as
   a fallback when a sheet is missing. The stomp squash is still code-driven (scale and
   position tweened together so the bottom edge stays on the ground).

Verification:
- `tools/verify_art.py`: exact sizes, RGBA, no magenta.
- `tests/enemy_anim_test.tscn`: sheet exists, has 8 frames of `sheet_width / 8`, fps and loop
  wired, all 8 frames visited, freeze on pause, feet error <= 1px at spawn / walking /
  turn-around / every stomp frame, `flip_h` matches direction, stomp squashes and frees.

Preview: `art/captures/enemy/*_walk_8f.gif`, `art/captures/enemy/*_walk_8f_preview_8x.png`;
metrics: `art/processed/enemy/*_metrics.json`.

Known limitations: the goomba swivels between three-quarter and profile across its cycle
(source motion, not a sampling artefact), and its cap top bobs ~5px; the koopa's art width
varies 67–82px across the cycle because of the stride, while head and shell stay locked.
