#!/usr/bin/env python3
"""Generate the dedicated 1UP mushroom sprite (green cap + clear "1UP" mark).

The 1UP block used to reuse the red mushroom sprite with a green tint, so
players mistook it for a growth mushroom and reported "ate a mushroom but did
not grow". This sprite makes the 1UP item visually unmistakable.

Never touches the shared art pipeline (process_art.py / gen_art.py / etc.).
Run with a Python that has Pillow, for example the ComfyUI venv:
  /Users/maxiongmiao/ComfyUI-Installs/ComfyUI/ComfyUI/.venv/bin/python tools/make_one_up_sprite.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "sprites" / "one_up.png"

SIZE = 64
CAP_OUTLINE = (16, 70, 38, 255)
CAP_FILL = (40, 196, 78, 255)
CAP_LIGHT = (104, 236, 132, 255)
SPOT = (252, 252, 252, 255)
STEM_FILL = (248, 240, 224, 255)
STEM_OUTLINE = (24, 44, 30, 255)
EYE = (20, 20, 20, 255)
TEXT_FILL = (255, 255, 255, 255)
TEXT_OUTLINE = (12, 48, 28, 255)

# 3x5 pixel glyphs for "1UP".
GLYPHS = {
    "1": (".#.", "##.", ".#.", ".#.", "###"),
    "U": ("#.#", "#.#", "#.#", "#.#", "###"),
    "P": ("##.", "#.#", "##.", "#..", "#.."),
}


def draw_text(image: Image.Image, text: str, origin: tuple[int, int], cell: int = 3, gap: int = 3) -> None:
    d = ImageDraw.Draw(image)
    x = origin[0]
    y = origin[1]
    for char in text:
        glyph = GLYPHS[char]
        for row, line in enumerate(glyph):
            for col, mark in enumerate(line):
                if mark != "#":
                    continue
                px = x + col * cell
                py = y + row * cell
                # 1px dark outline around every pixel keeps the white text crisp
                # against the bright green cap.
                d.rectangle((px - 1, py - 1, px + cell, py + cell), fill=TEXT_OUTLINE)
        x += len(glyph[0]) * cell + gap
    x = origin[0]
    for char in text:
        glyph = GLYPHS[char]
        for row, line in enumerate(glyph):
            for col, mark in enumerate(line):
                if mark != "#":
                    continue
                px = x + col * cell
                py = y + row * cell
                d.rectangle((px, py, px + cell - 1, py + cell - 1), fill=TEXT_FILL)
        x += len(glyph[0]) * cell + gap


def make_one_up() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)

    # Stem first, so the cap sits on top of it.
    d.rounded_rectangle((19, 38, 45, 60), radius=8, fill=STEM_FILL, outline=STEM_OUTLINE, width=3)
    d.rectangle((25, 46, 28, 52), fill=EYE)
    d.rectangle((36, 46, 39, 52), fill=EYE)

    # Green dome: top half of an ellipse whose bottom edge is flat at y=42.
    d.pieslice((1, 4, 63, 80), 180, 360, fill=CAP_FILL, outline=CAP_OUTLINE, width=4)
    # Soft highlight on the upper-left of the cap.
    d.ellipse((17, 11, 29, 17), fill=CAP_LIGHT)
    # White spots on the lower sides of the cap, clear of the "1UP" mark.
    d.ellipse((4, 28, 13, 37), fill=SPOT)
    d.ellipse((51, 28, 60, 37), fill=SPOT)

    draw_text(image, "1UP", (16, 19), cell=3, gap=3)
    return image


def main() -> None:
    image = make_one_up()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUT)
    print(f"wrote {OUT.relative_to(ROOT)} {image.size[0]}x{image.size[1]}")


if __name__ == "__main__":
    main()
