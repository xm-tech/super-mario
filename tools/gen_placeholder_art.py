#!/usr/bin/env python3
"""Creates simple placeholder sprites so the game runs before ComfyUI art lands.

Never overwrites an existing file: the artist's processed sprites win.
Run with the ComfyUI venv python (has Pillow):
  /Users/maxiongmiao/ComfyUI-Installs/ComfyUI/ComfyUI/.venv/bin/python tools/gen_placeholder_art.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SPRITES = ROOT / "assets" / "sprites"
TILES = ROOT / "assets" / "tiles"

OUTLINE = (35, 20, 12, 255)


def canvas(w: int, h: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    return image, ImageDraw.Draw(image)


def rect(d: ImageDraw.ImageDraw, xy, fill, outline=OUTLINE, width=4):
    d.rectangle(xy, fill=fill, outline=outline, width=width)


def save(image: Image.Image, relative: str) -> None:
    path = ROOT / relative
    if path.exists():
        print(f"skip (exists) {relative}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    print(f"wrote {relative} {image.size[0]}x{image.size[1]}")


def make_player(w: int = 64, h: int = 112, leg_phase: int = 0, jumping: bool = False) -> Image.Image:
    image, d = canvas(w, h)
    cx = w // 2
    # boots
    if jumping:
        rect(d, (cx - 26, h - 18, cx - 4, h - 4), (92, 52, 22, 255))
        rect(d, (cx + 2, h - 22, cx + 24, h - 8), (92, 52, 22, 255))
    else:
        rect(d, (cx - 26 + leg_phase * 6, h - 16, cx - 4 + leg_phase * 6, h - 2), (92, 52, 22, 255))
        rect(d, (cx + 2 - leg_phase * 6, h - 16, cx + 24 - leg_phase * 6, h - 2), (92, 52, 22, 255))
    # overalls
    rect(d, (cx - 22, h - 56, cx + 22, h - 12), (40, 96, 220, 255))
    rect(d, (cx - 22, h - 56, cx + 22, h - 46), (228, 60, 45, 255), width=2)
    # shirt sleeves / arms
    rect(d, (cx - 30, h - 56, cx - 18, h - 34), (245, 245, 245, 255))
    rect(d, (cx + 18, h - 56, cx + 30, h - 34), (245, 245, 245, 255))
    # head
    d.rounded_rectangle((cx - 20, h - 88, cx + 20, h - 56), radius=12, fill=(248, 200, 160, 255), outline=OUTLINE, width=3)
    # cap
    d.pieslice((cx - 24, h - 108, cx + 24, h - 74), 180, 360, fill=(225, 35, 35, 255), outline=OUTLINE, width=3)
    rect(d, (cx - 26, h - 82, cx + 26, h - 76), (200, 25, 30, 255), width=2)
    # face
    d.rectangle((cx - 12, h - 75, cx - 7, h - 70), fill=(20, 20, 20, 255))
    d.rectangle((cx + 7, h - 75, cx + 12, h - 70), fill=(20, 20, 20, 255))
    d.rectangle((cx - 10, h - 63, cx + 10, h - 59), fill=(40, 24, 12, 255))
    return image


def make_goomba() -> Image.Image:
    image, d = canvas(96, 96)
    d.ellipse((6, 8, 90, 82), fill=(150, 82, 30, 255), outline=OUTLINE, width=4)
    d.ellipse((14, 44, 82, 92), fill=(190, 120, 50, 255), outline=OUTLINE, width=3)
    d.rectangle((28, 46, 40, 58), fill=(255, 255, 255, 255))
    d.rectangle((56, 46, 68, 58), fill=(255, 255, 255, 255))
    d.rectangle((32, 48, 36, 56), fill=(20, 20, 20, 255))
    d.rectangle((60, 48, 64, 56), fill=(20, 20, 20, 255))
    d.rectangle((26, 34, 44, 40), fill=(40, 24, 12, 255))
    d.rectangle((52, 34, 70, 40), fill=(40, 24, 12, 255))
    d.rectangle((24, 84, 42, 92), fill=(70, 40, 16, 255))
    d.rectangle((54, 84, 72, 92), fill=(70, 40, 16, 255))
    return image


def make_koopa() -> Image.Image:
    image, d = canvas(96, 128)
    d.ellipse((10, 34, 86, 116), fill=(40, 170, 70, 255), outline=OUTLINE, width=4)
    d.ellipse((22, 44, 74, 100), fill=(230, 200, 60, 255), outline=OUTLINE, width=3)
    d.ellipse((56, 4, 94, 44), fill=(60, 190, 90, 255), outline=OUTLINE, width=3)
    d.rectangle((74, 18, 82, 26), fill=(20, 20, 20, 255))
    d.rectangle((24, 112, 44, 126), fill=(220, 90, 40, 255))
    d.rectangle((52, 112, 72, 126), fill=(220, 90, 40, 255))
    return image


def make_coin(w: int = 48, h: int = 64) -> Image.Image:
    image, d = canvas(w, h)
    d.ellipse((4, 2, w - 4, h - 2), fill=(255, 205, 40, 255), outline=OUTLINE, width=3)
    d.ellipse((10, 8, w - 10, h - 10), fill=(255, 235, 120, 255), outline=(190, 130, 20, 255), width=3)
    d.rectangle((w // 2 - 2, 18, w // 2 + 2, h - 18), fill=(200, 140, 30, 255))
    return image


def make_mushroom() -> Image.Image:
    image, d = canvas(64, 64)
    d.pieslice((2, 2, 62, 50), 180, 360, fill=(230, 40, 45, 255), outline=OUTLINE, width=3)
    d.rectangle((6, 34, 58, 48), fill=(245, 235, 215, 255), outline=OUTLINE, width=3)
    d.ellipse((16, 18, 30, 30), fill=(255, 255, 255, 255))
    d.ellipse((38, 14, 50, 26), fill=(255, 255, 255, 255))
    d.rectangle((22, 38, 27, 44), fill=(20, 20, 20, 255))
    d.rectangle((37, 38, 42, 44), fill=(20, 20, 20, 255))
    return image


def make_block(kind: str) -> Image.Image:
    image, d = canvas(64, 64)
    color = {"question": (240, 180, 30, 255), "brick": (185, 90, 45, 255), "used": (140, 105, 80, 255)}[kind]
    rect(d, (2, 2, 62, 62), color, width=5)
    rect(d, (7, 7, 57, 57), tuple(min(255, c + 30) for c in color[:3]) + (255,), width=3)
    if kind == "brick":
        d.line((6, 24, 58, 24), fill=OUTLINE, width=3)
        d.line((6, 44, 58, 44), fill=OUTLINE, width=3)
        d.line((32, 6, 32, 24), fill=OUTLINE, width=3)
        d.line((20, 24, 20, 44), fill=OUTLINE, width=3)
        d.line((44, 44, 44, 58), fill=OUTLINE, width=3)
    if kind == "question":
        d.rectangle((24, 14, 40, 46), outline=OUTLINE, width=5)
        d.rectangle((20, 12, 44, 22), fill=(255, 240, 160, 255))
        d.rectangle((26, 30, 38, 36), fill=OUTLINE)
        d.rectangle((20, 46, 44, 52), fill=OUTLINE)
    return image


def make_pipe() -> Image.Image:
    image, d = canvas(128, 192)
    rect(d, (16, 40, 112, 190), (46, 180, 70, 255), width=5)
    rect(d, (6, 6, 122, 48), (60, 200, 85, 255), width=5)
    rect(d, (16, 48, 34, 188), (120, 230, 140, 255), width=0)
    rect(d, (94, 48, 110, 188), (30, 140, 55, 255), width=0)
    return image


def make_flag() -> Image.Image:
    image, d = canvas(96, 72)
    d.polygon([(4, 4), (92, 18), (4, 60)], fill=(230, 40, 45, 255), outline=OUTLINE)
    d.ellipse((24, 22, 44, 42), fill=(255, 255, 255, 255))
    return image


def make_castle() -> Image.Image:
    image, d = canvas(384, 320)
    rect(d, (20, 90, 364, 318), (170, 70, 50, 255), width=6)
    for i in range(5):
        x = 20 + i * 72
        rect(d, (x, 60, x + 48, 96), (150, 58, 42, 255), width=5)
    d.pieslice((150, 190, 234, 318), 180, 360, fill=(30, 20, 20, 255), outline=OUTLINE, width=5)
    for y in range(110, 300, 34):
        d.line((20, y, 364, y), fill=(120, 45, 35, 255), width=3)
    return image


def make_cloud() -> Image.Image:
    image, d = canvas(256, 128)
    for x, y, r in ((56, 72, 44), (104, 52, 60), (160, 64, 50), (204, 80, 38)):
        d.ellipse((x - r, y - r, x + r, y + r), fill=(250, 250, 255, 255), outline=(210, 220, 240, 255), width=3)
    return image


def make_hill() -> Image.Image:
    image, d = canvas(512, 256)
    d.ellipse((-40, 40, 552, 320), fill=(70, 175, 70, 255), outline=(45, 120, 45, 255), width=5)
    for x, y in ((150, 130), (240, 90), (340, 140)):
        d.ellipse((x, y, x + 46, y + 30), fill=(52, 145, 55, 255))
    return image


def make_bush() -> Image.Image:
    image, d = canvas(256, 128)
    for x, y, r in ((50, 96, 40), (100, 76, 48), (156, 80, 44), (206, 98, 34)):
        d.ellipse((x - r, y - r, x + r, y + r), fill=(60, 175, 70, 255), outline=(40, 120, 45, 255), width=3)
    return image


def make_title_bg() -> Image.Image:
    image = Image.new("RGB", (1920, 1080), (92, 148, 252))
    d = ImageDraw.Draw(image)
    for y in range(1080):
        t = y / 1080
        d.line((0, y, 1920, y), fill=(int(92 + 70 * t), int(148 + 50 * t), int(252 - 30 * t)))
    d.ellipse((1480, 120, 1720, 360), fill=(255, 240, 150, 255))
    for x, y, r in ((200, 240, 90), (420, 190, 70), (1300, 300, 80)):
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 255))
    d.rectangle((0, 880, 1920, 1080), fill=(80, 180, 80, 255))
    d.ellipse((-200, 600, 900, 1300), fill=(65, 165, 75, 255))
    d.ellipse((900, 640, 2200, 1400), fill=(60, 155, 70, 255))
    return image


def make_atlas() -> Image.Image:
    image, d = canvas(128, 128)
    # TL grass top, TR dirt, BL brick, BR stone
    rect(d, (0, 0, 64, 64), (120, 80, 40, 255), width=0)
    d.rectangle((0, 0, 64, 18), fill=(80, 190, 70, 255))
    d.rectangle((0, 18, 64, 24), fill=(50, 130, 45, 255))
    for x in range(4, 64, 16):
        d.rectangle((x, 30, x + 8, 38), fill=(100, 65, 32, 255))
        d.rectangle((x + 8, 46, x + 16, 54), fill=(100, 65, 32, 255))
    rect(d, (64, 0, 128, 64), (115, 75, 38, 255), width=0)
    for y in range(4, 64, 14):
        for x in range(68, 128, 14):
            d.rectangle((x, y, x + 6, y + 6), fill=(90, 58, 30, 255))
    rect(d, (0, 64, 64, 128), (185, 90, 45, 255), width=0)
    d.line((0, 84, 64, 84), fill=(120, 50, 25, 255), width=3)
    d.line((0, 106, 64, 106), fill=(120, 50, 25, 255), width=3)
    d.line((20, 64, 20, 84), fill=(120, 50, 25, 255), width=3)
    d.line((44, 84, 44, 106), fill=(120, 50, 25, 255), width=3)
    d.line((12, 106, 12, 128), fill=(120, 50, 25, 255), width=3)
    rect(d, (64, 64, 128, 128), (130, 130, 140, 255), width=0)
    for y in range(68, 128, 12):
        d.line((66, y, 126, y + 8), fill=(100, 100, 110, 255), width=3)
    return image


def main() -> None:
    save(make_player(), "assets/sprites/player_idle.png")
    save(make_player(jumping=True), "assets/sprites/player_jump.png")
    save(make_player(), "assets/sprites/player_hurt.png")
    walk = Image.new("RGBA", (256, 112), (0, 0, 0, 0))
    for i, phase in enumerate((-1, 0, 1, 0)):
        walk.paste(make_player(leg_phase=phase), (i * 64, 0))
    save(walk, "assets/sprites/player_walk.png")
    save(make_goomba(), "assets/sprites/goomba.png")
    save(make_koopa(), "assets/sprites/koopa.png")
    save(make_coin(), "assets/sprites/coin.png")
    save(make_mushroom(), "assets/sprites/mushroom.png")
    save(make_block("question"), "assets/sprites/block_question.png")
    save(make_block("brick"), "assets/sprites/block_brick.png")
    save(make_block("used"), "assets/sprites/block_used.png")
    save(make_pipe(), "assets/sprites/pipe.png")
    save(make_flag(), "assets/sprites/flag.png")
    save(make_castle(), "assets/sprites/castle.png")
    save(make_cloud(), "assets/sprites/cloud.png")
    save(make_hill(), "assets/sprites/hill.png")
    save(make_bush(), "assets/sprites/bush.png")
    save(make_title_bg(), "assets/sprites/title_bg.png")
    save(make_coin(32, 48), "assets/sprites/coin_popup.png")
    save(make_atlas(), "assets/tiles/atlas_terrain.png")


if __name__ == "__main__":
    main()
