#!/usr/bin/env python3
"""Build the 4-frame side-view walk sheet from the FLUX.2 reference frames.

Same sources as tools/build_walk_from_flux.py, but the normalisation targets
the defects that made the old sheet read as "not one character":

* **Body length is pinned, not bounding-box height.**  The four drawings were
  rendered independently, so their head/body ratios differ.  Each frame is
  scaled so that its body (topmost overalls row -> feet) is exactly as long as
  the idle sprite's body, and placed so that the shoulder line and the feet
  land on the idle sprite's rows.
* **The idle head is stamped at a fixed torso-relative position.**  The old
  builder pasted the head wherever the generated cap happened to be, which
  made the head slide ~8px sideways against the torso between frames.  The
  head now always sits exactly where it sits on the idle sprite, and the drawn
  (smaller, differently shaped) head above the shoulder line is erased.
* **Torso-anchored placement.**  The overalls mean in the y 45-73 band is
  aligned to the idle sprite's torso x, so the body does not slide sideways.
* **Horizontal body normalisation.**  The four drawings differ in bulk, so each
  body is squeezed or stretched by one factor (0.80-1.30) chosen by a small
  deterministic solver: it keeps the torso-width range under 2.5px and
  minimises the spread of the total alpha area.  `--no-normalize-width` keeps
  the drawn widths instead.
* **Uniform 1px outline on the body.**  The outermost opaque ring below the
  head band is repainted with the idle sprite's outline colour, so outline
  weight cannot jitter between frames.  The stamped head is left byte-exact.
* **Palette snap** to the union of the shipped idle/hurt/jump colours, with the
  FLUX overalls blue pre-toned (green * 0.80) so it lands on idle's blue.

Output: assets/sprites/player_walk.png -- 4 frames x 96x112 = 384x112.

Usage:
    /Users/maxiongmiao/ComfyUI-Installs/ComfyUI/ComfyUI/.venv/bin/python \
        tools/build_walk_from_frames.py --preview
"""
import argparse
import json
import os
import sys
from functools import reduce

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components, polish, resize_pm  # noqa: E402

SOURCES = [
    ("contact_a", "art/raw/mref_a_501.png"),
    ("passing_b", "art/raw/mref_b_501.png"),
    ("contact_c", "art/raw/mref_c_501.png"),
    ("passing_d", "art/raw/mref_d_501.png"),
]
OUT = os.path.join(ROOT, "assets", "sprites", "player_walk.png")
CAPTURE = os.path.join(ROOT, "art", "captures", "walk_rig")
IDLE = os.path.join(ROOT, "assets", "sprites", "player_idle.png")

W, H = 96, 112
FRAMES = 4
IDLE_W = 64
HEAD_BAND = 34          # rows of cap + face + neck in the idle sprite
HEAD_X = (W - IDLE_W) // 2   # the idle head sits centred on the 96px canvas
BLUE_TONE = 0.80        # FLUX draws the overalls brighter/cyaner than idle
STYLE_SPRITES = ("player_idle", "player_hurt", "player_jump")
TORSO_BAND = (45, 73)

# Horizontal body normalisation: the factor range a frame may be squeezed or
# stretched by, the factors the solver samples, and the torso-width range it
# aims for (the sheet check allows 3px, the solver leaves a margin).
WIDTH_MIN, WIDTH_MAX = 0.80, 1.30
WIDTH_SAMPLES = tuple(round(WIDTH_MIN + 0.05 * i, 2)
                      for i in range(int(round((WIDTH_MAX - WIDTH_MIN) / 0.05)) + 1))
MAX_TORSO_RANGE = 2.5


# ------------------------------------------------------------------ measuring
def load_style_palette() -> np.ndarray:
    """Union colour palette of the three shipped idle/hurt/jump sprites."""
    cols = []
    for name in STYLE_SPRITES:
        path = os.path.join(ROOT, "assets", "sprites", f"{name}.png")
        arr = np.asarray(Image.open(path).convert("RGBA"))
        cols.append(arr[arr[..., 3] > 200][:, :3])
    return np.unique(np.concatenate(cols), axis=0)


def outline_colour() -> np.ndarray:
    """Most common dark opaque colour of the idle sprite (its outline)."""
    arr = np.asarray(Image.open(IDLE).convert("RGBA"))
    px = arr[arr[..., 3] > 200][:, :3]
    dark = px[px.max(axis=1) < 90]
    if len(dark) == 0:
        return np.array([0, 0, 0], dtype=np.uint8)
    vals, counts = np.unique(dark, axis=0, return_counts=True)
    return vals[int(np.argmax(counts))].astype(np.uint8)


def blue_mask(arr: np.ndarray) -> np.ndarray:
    """Overalls blue.  Strict enough to ignore the pale emblem on the cap."""
    r, g, b = (arr[..., i].astype(int) for i in range(3))
    return (b > 130) & (b > r + 60) & (g > 50) & (arr[..., 3] > 128)


def cap_box(arr: np.ndarray):
    """Bounding box (x0, x1, y0, y1) of the bright red cap."""
    r, g, b = (arr[..., i].astype(int) for i in range(3))
    alpha = arr[..., 3] > 128
    ys = np.where(alpha.any(axis=1))[0]
    top, bottom = int(ys.min()), int(ys.max())
    red = (r > 170) & (g < 80) & (b < 80) & alpha
    band = red[top:top + int(0.42 * (bottom - top + 1))]
    lab, n = ndimage.label(band)
    if n == 0:
        raise RuntimeError("no red cap found")
    sizes = ndimage.sum(band, lab, range(1, n + 1))
    yy, xx = np.where(lab == int(np.argmax(sizes)) + 1)
    return int(xx.min()), int(xx.max()), int(yy.min()) + top, int(yy.max()) + top


def skin_mask(arr: np.ndarray) -> np.ndarray:
    r, g, b = (arr[..., i].astype(int) for i in range(3))
    return (r > 200) & (g > 140) & (b > 80) & (r > b + 25) & (arr[..., 3] > 128)


def chin_row(arr: np.ndarray):
    """Bottom row of the face: the largest skin blob that sits under the cap.

    The chin is the landmark that separates the drawn head (which is thrown
    away and replaced by the idle head) from the drawn body (which is kept).
    Returns None when no face blob qualifies (the blob can break up once the
    drawing is scaled down), so callers can fall back to a proportional row.
    """
    cb = cap_box(arr)
    lab, n = ndimage.label(skin_mask(arr))
    best = None
    for k in range(1, n + 1):
        yy, xx = np.where(lab == k)
        if yy.min() < cb[2] or yy.min() > cb[3] + 20:
            continue
        if min(xx.max(), cb[1]) - max(xx.min(), cb[0]) < 0.3 * (cb[1] - cb[0]):
            continue
        if best is None or len(yy) > best[0]:
            best = (len(yy), int(yy.max()))
    return best[1] if best else None


def bottom_row(arr: np.ndarray) -> int:
    ys = np.where((arr[..., 3] > 128).any(axis=1))[0]
    return int(ys.max())


def face_span(arr: np.ndarray) -> int:
    """Rows from the chin down to the last opaque row (inclusive)."""
    chin = chin_row(arr)
    if chin is None:
        raise RuntimeError("no face found under the cap")
    return bottom_row(arr) - chin


def torso_center(arr: np.ndarray) -> float:
    """Mean x of the overalls in the torso band; ignores head, arms and legs."""
    r, g, b = (arr[..., i].astype(int) for i in range(3))
    alpha = arr[..., 3] > 128
    blue = (b > 130) & (b > r + 60) & (g > 50) & alpha
    blue[:TORSO_BAND[0]] = False
    blue[TORSO_BAND[1]:] = False
    _, xs = np.where(blue)
    return float(xs.mean()) if len(xs) else W / 2.0


# ------------------------------------------------------------------ cleanup
def drop_stray_red(arr: np.ndarray):
    """Remove red blobs just below the head band (a FLUX artifact).

    The passing_b drawing has a red ball in front of the neck.  The character
    wears no red below the cap, so any strongly red component in the narrow
    window under the head band that is not connected to the cap is a
    generation artifact.  The boots sit far below this window.
    """
    out = arr.copy()
    rgb = out[..., :3].astype(int)
    red = (rgb[..., 0] > 115) & (rgb[..., 1] < 95) & (rgb[..., 2] < 95) & (out[..., 3] > 0)
    lab, n = ndimage.label(red)
    if n == 0:
        return out, 0
    cap_label = lab[:HEAD_BAND]
    cap_label = int(np.bincount(cap_label[cap_label > 0]).argmax()) if (cap_label > 0).any() else 0
    window = np.zeros_like(red)
    window[HEAD_BAND:HEAD_BAND + 14, :] = True
    stray = red & window & (lab != cap_label)
    dark = (rgb.max(axis=2) < 90) & (out[..., 3] > 0)
    light = (rgb.min(axis=2) > 190) & (out[..., 3] > 0)
    # the stamped head must stay byte-exact, so no cleanup may reach into it
    dark[:HEAD_BAND] = False
    light[:HEAD_BAND] = False
    lab3, n3 = ndimage.label(light)
    light_sizes = ndimage.sum(light, lab3, range(1, n3 + 1)) if n3 else []
    lab2, n2 = ndimage.label(stray)
    removed = 0
    for k in range(1, n2 + 1):
        comp = lab2 == k
        if comp.sum() <= 80:
            # take the blob's dark outline with it, otherwise a stray stroke
            # survives next to the collar
            near = ndimage.binary_dilation(comp, iterations=2)
            near[:HEAD_BAND] = False
            out[near & (red | dark)] = 0
            # the ball also carries a pale highlight; it is a small island of
            # its own, while the shirt is a large one, so only small islands go
            for j in range(1, n3 + 1):
                if light_sizes[j - 1] <= 24 and (lab3 == j)[near].any():
                    out[lab3 == j] = 0
            removed += int(comp.sum())
    return out, removed


def drop_stray_pixels(arr: np.ndarray, max_size: int = 16):
    """Erase tiny opaque islands the cleanup passes leave behind.

    Removing a stray blob also removes part of its dark outline, which can
    leave one- or two-pixel crumbs floating next to the collar or along an
    arm.  The stamped head is never touched.
    """
    out = arr.copy()
    alpha = out[..., 3] > 0
    alpha[:HEAD_BAND] = False
    lab, n = ndimage.label(alpha)
    if n == 0:
        return out, 0
    sizes = ndimage.sum(alpha, lab, range(1, n + 1))
    crumbs = np.isin(lab, [k + 1 for k, s in enumerate(sizes) if s <= max_size])
    out[crumbs] = 0
    return out, int(crumbs.sum())


# ------------------------------------------------------------------ build
def normalize(raw_path: str, head: Image.Image, chin_target: int, span_target: int,
              torso_target: float, palette_tree: cKDTree, palette: np.ndarray,
              outline: np.ndarray, width_factor: float = 1.0):
    im = Image.open(raw_path).convert("RGBA")
    im = keep_main_components(key_magenta(im))
    im = im.crop(im.getbbox())
    info = {"source": os.path.relpath(raw_path, ROOT), "raw_size": list(im.size)}

    src = np.asarray(im).copy()
    src_chin = chin_row(src)
    if src_chin is None:
        raise RuntimeError(f"no face found under the cap in {raw_path}")
    src_span = bottom_row(src) - src_chin
    scale = span_target / float(src_span)
    info["chin_row_src"] = int(src_chin)
    info["face_span_src"] = int(src_span)

    # Resize until chin -> feet is exactly as long as on the idle sprite, so
    # the stamped head and the feet both fit the 112px canvas.
    small, chin, span = None, 0, 0
    for _ in range(8):
        nw = max(1, int(round(im.width * scale * width_factor)))
        nh = max(1, int(round(im.height * scale)))
        if nw > W:
            raise RuntimeError(f"{raw_path}: scaled width {nw} exceeds the {W}px frame")
        small = polish(resize_pm(im, (nw, nh)))
        arr_small = np.asarray(small).copy()
        detected = chin_row(arr_small)
        chin = detected if detected is not None else int(round(src_chin * scale))
        span = bottom_row(arr_small) - chin
        if span == span_target:
            break
        scale *= span_target / float(span)
    info["scale"] = round(scale, 4)
    info["width_factor"] = round(width_factor, 4)
    info["scaled_width"] = int(nw)
    info["face_span_scaled"] = int(span)
    info["chin_row_scaled"] = int(chin)
    info["chin_detected"] = bool(detected is not None)
    # Feet on the ground line is the hard constraint; the chin may land one
    # row off the idle chin row, which stays inside the erased head band.
    dy = (H - 1) - bottom_row(arr_small)
    chin_placed = chin + dy
    if not (chin_target - 3 <= chin_placed <= HEAD_BAND - 1):
        raise RuntimeError(f"{raw_path}: chin lands on row {chin_placed}, "
                           f"outside the head band (target {chin_target})")
    info["dy"] = int(dy)
    info["chin_row_placed"] = int(chin_placed)

    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.alpha_composite(small, ((W - nw) // 2, dy))
    arr = np.asarray(canvas).copy()

    tc = torso_center(arr)
    dx = int(round(torso_target - tc))
    shifted = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shifted.alpha_composite(Image.fromarray(arr), (dx, 0))
    arr = np.asarray(shifted).copy()
    info["torso_center_before"] = round(tc, 2)
    info["torso_shift"] = dx

    # Throw the drawn head away (everything in the head band) and stamp the
    # idle head at its fixed position; the drawn body below row HEAD_BAND
    # stays, with its chin already aligned to the idle sprite's chin row.
    arr[:HEAD_BAND] = 0
    out = Image.fromarray(arr)
    out.alpha_composite(head, (HEAD_X, 0))
    arr = np.asarray(out).copy()
    info["head_mode"] = "idle head stamped at a fixed torso-relative position"

    arr, removed = drop_stray_red(arr)
    info["stray_red_px_removed"] = removed

    # FLUX draws the overalls brighter/cyaner than idle: tone the blue family
    # down before snapping so the snap picks idle's main blue.
    opaque = arr[..., 3] > 128
    rgb = arr[..., :3].astype(np.float32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    blue = opaque & (b > 130) & (b > r + 60) & (g > 25)
    blue[:HEAD_BAND] = False          # keep the stamped head byte-exact
    rgb[..., 1][blue] *= BLUE_TONE
    arr[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)

    # Snap every opaque colour onto the idle/hurt/jump palette (head excluded
    # so the stamped head stays byte-identical to the idle sprite).
    head_rows = np.zeros_like(opaque)
    head_rows[:HEAD_BAND] = True
    body_px = opaque & ~head_rows
    px = arr[..., :3][body_px].astype(np.int32)
    _, idx = palette_tree.query(px)
    arr[..., :3][body_px] = palette[idx]

    # Uniform 1px outline on the body only.
    alpha = arr[..., 3] > 128
    alpha[:HEAD_BAND] = False
    inner = ndimage.binary_erosion(alpha, iterations=1)
    ring = alpha & ~inner
    arr[..., :3][ring] = outline

    arr, crumbs = drop_stray_pixels(arr)
    info["stray_px_removed"] = crumbs

    info["torso_center"] = round(torso_center(arr), 2)
    info["alpha_px"] = int((arr[..., 3] > 128).sum())
    return Image.fromarray(arr), info


def torso_width(arr: np.ndarray) -> float:
    """Mean per-row width of the overalls inside the torso band."""
    r, g, b = (arr[..., i].astype(int) for i in range(3))
    alpha = arr[..., 3] > 128
    blue = (b > 110) & (b > r + 40) & alpha
    band = blue[TORSO_BAND[0]:TORSO_BAND[1]]
    return float(band.sum(axis=1).mean()) if band.size else 0.0


def alpha_area(arr: np.ndarray) -> int:
    return int((arr[..., 3] > 128).sum())


def solve_width_factors(sample, max_torso_range: float = MAX_TORSO_RANGE,
                        refine: float = 0.06, step: float = 0.01):
    """Pick one horizontal factor per frame so the four bodies match.

    The four drawings differ in bulk, and a narrow drawing can still carry a
    lot of alpha, so equalising the torso width alone leaves the total area
    spread too wide to pass the sheet's consistency checks.  Every candidate
    factor is therefore *built and measured* -- never interpolated, because a
    factor in the middle of a sampled range can still fail to fit the 96px
    canvas -- and the combination that keeps the torso-width range inside
    ``max_torso_range`` while minimising the area spread wins.

    ``sample(i, k)`` returns ``(alpha_area, torso_width)`` or ``None`` when the
    frame cannot be built at that factor.
    """
    n = len(SOURCES)

    def measure(i, k):
        if k < WIDTH_MIN - 1e-9 or k > WIDTH_MAX + 1e-9:
            return
        measured = sample(i, k)
        if measured is not None:
            curves[i][round(float(k), 2)] = measured

    def best_combo():
        """Vectorised search over every measured factor combination."""
        ks = [np.array(sorted(c), dtype=float) for c in curves]
        areas = [np.array([curves[i][k][0] for k in sorted(curves[i])], dtype=float)
                 for i, c in enumerate(curves)]
        widths = [np.array([curves[i][k][1] for k in sorted(curves[i])], dtype=float)
                  for i, c in enumerate(curves)]

        def spread_out(i, values):
            shape = [1] * n
            shape[i] = len(values)
            return values.reshape(shape)

        stacked = [spread_out(i, v) for i, v in enumerate(areas)]
        mean = sum(stacked) / n
        var = sum(v ** 2 for v in stacked) / n - mean ** 2
        cv = np.sqrt(np.maximum(var, 0.0)) / np.where(mean > 0, mean, 1.0)
        wstack = [spread_out(i, v) for i, v in enumerate(widths)]
        torso_range = reduce(np.maximum, wstack) - reduce(np.minimum, wstack)
        excess = np.maximum(0.0, torso_range - max_torso_range)
        score = excess * 1000.0 + cv
        flat = int(np.argmin(score))
        idx = np.unravel_index(flat, score.shape)
        chosen = [float(ks[i][idx[i]]) for i in range(n)]
        return chosen, (float(excess[idx]), float(cv[idx]), float(torso_range[idx]))

    curves = []
    for i in range(n):
        curves.append({})
        for k in WIDTH_SAMPLES:
            measure(i, k)
        if len(curves[i]) < 2:
            raise RuntimeError(f"frame {i}: not enough usable width factors")

    factors, score = best_combo()
    for i, k in enumerate(factors):
        for kk in np.arange(k - refine, k + refine + 1e-9, step):
            kk = round(float(kk), 2)
            if kk not in curves[i]:
                measure(i, kk)
    return best_combo()


def build(preview: bool = False, out_path: str = OUT, normalize_width: bool = True):
    idle_im = Image.open(IDLE).convert("RGBA")
    idle = np.asarray(idle_im)
    head = idle_im.crop((0, 0, IDLE_W, HEAD_BAND))
    chin_target = chin_row(idle)
    span_target = bottom_row(idle) - chin_target
    torso_target = torso_center(idle) + HEAD_X

    palette = load_style_palette()
    tree = cKDTree(palette.astype(np.float64))
    outline = outline_colour()

    def build_one(i: int, k: float):
        name, rel = SOURCES[i]
        raw_path = os.path.join(ROOT, rel)
        if not os.path.exists(raw_path):
            raise FileNotFoundError(raw_path)
        try:
            frame, info = normalize(raw_path, head, chin_target, span_target,
                                    torso_target, tree, palette, outline, k)
        except RuntimeError:
            return None
        info["name"] = name
        return frame, info

    def build_all(factors):
        out_frames, out_infos = [], []
        for i, k in enumerate(factors):
            built = build_one(i, k)
            if built is None:
                raise RuntimeError(f"{SOURCES[i][1]}: width factor {k} does not fit")
            out_frames.append(built[0])
            out_infos.append(built[1])
        return out_frames, out_infos

    def sample(i: int, k: float):
        built = build_one(i, k)
        if built is None:
            return None
        arr = np.asarray(built[0])
        return alpha_area(arr), torso_width(arr)

    factors = [1.0] * len(SOURCES)
    solve_score = None
    if normalize_width:
        factors, solve_score = solve_width_factors(sample)
    frames, infos = build_all(factors)

    sheet = Image.new("RGBA", (W * FRAMES, H), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.alpha_composite(f, (i * W, 0))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    sheet.save(out_path, "PNG", optimize=True)

    metrics = {
        "sheet": os.path.relpath(out_path, ROOT),
        "frame_size": [W, H],
        "frames": FRAMES,
        "palette_colors": int(len(palette)),
        "outline_rgb": [int(v) for v in outline],
        "chin_row_target": int(chin_target),
        "face_span_target": int(span_target),
        "torso_target_x": round(torso_target, 2),
        "head_x": HEAD_X,
        "scale_mode": "chin -> feet length",
        "width_normalised": bool(normalize_width),
        "width_factors": [round(k, 4) for k in factors],
        "width_solve": None if solve_score is None else {
            "torso_range_excess": round(solve_score[0], 3),
            "predicted_area_cv": round(solve_score[1], 4),
            "predicted_torso_range": round(solve_score[2], 3),
        },
        "head_mode": "idle head stamped at a fixed torso-relative position",
        "sources": infos,
    }
    os.makedirs(CAPTURE, exist_ok=True)
    with open(os.path.join(CAPTURE, "frames_walk_metrics.json"), "w") as fh:
        json.dump(metrics, fh, indent=2)
    print(json.dumps(metrics, indent=2))
    print("wrote", out_path, sheet.size)

    if preview:
        bg = Image.new("RGBA", (W * FRAMES * 6, H * 6), (242, 242, 242, 255))
        bg.alpha_composite(sheet.resize((W * FRAMES * 6, H * 6), Image.Resampling.NEAREST))
        bg.save(os.path.join(CAPTURE, "frames_walk_preview_6x.png"))

        idle_canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        idle_canvas.alpha_composite(idle_im, (HEAD_X, 0))
        compare = Image.new("RGBA", (W * (FRAMES + 1), H), (0, 0, 0, 0))
        compare.alpha_composite(idle_canvas, (0, 0))
        for i, f in enumerate(frames):
            compare.alpha_composite(f, ((i + 1) * W, 0))
        cbg = Image.new("RGBA", (W * (FRAMES + 1) * 4, H * 4), (242, 242, 242, 255))
        cbg.alpha_composite(compare.resize((W * (FRAMES + 1) * 4, H * 4), Image.Resampling.NEAREST))
        cbg.save(os.path.join(CAPTURE, "frames_idle_vs_walk.png"))

        gif_frames = []
        for f in frames:
            gif = Image.new("RGBA", (W, H), (242, 242, 242, 255))
            gif.alpha_composite(f)
            gif_frames.append(gif.convert("P", palette=Image.Palette.ADAPTIVE))
        gif_frames[0].save(
            os.path.join(CAPTURE, "frames_walk_4f.gif"),
            save_all=True,
            append_images=gif_frames[1:],
            duration=125,
            loop=0,
        )
        print("wrote preview in", CAPTURE)
    return sheet


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true", help="write preview/compare/gif captures")
    ap.add_argument("--out", default=OUT, help="output sheet path")
    ap.add_argument("--no-normalize-width", dest="normalize_width", action="store_false",
                    help="keep each drawn body width (skip the torso-width normalisation)")
    ap.set_defaults(normalize_width=True)
    args = ap.parse_args()
    build(preview=args.preview, out_path=args.out, normalize_width=args.normalize_width)


if __name__ == "__main__":
    main()
