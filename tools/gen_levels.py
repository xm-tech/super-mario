#!/usr/bin/env python3
"""Generates the ASCII level maps used by res://scenes/levels/level.tscn.

Legend (see scripts/resources/level_data.gd):
  space empty   X ground(grass top)   D dirt   B brick tile   = stone tile
  ? coin block  M mushroom block      b breakable brick block
  P pipe        G goomba   K koopa    C coin   S player start
  F goal       H checkpoint           T castle
Ground surface is row 15; rows 16-19 are dirt. Level is 20 rows tall, 64px tiles.
"""
from pathlib import Path

WIDTH = 208
ROWS = 20
GROUND_ROW = 15
OUT = Path(__file__).resolve().parent.parent / "resources" / "levels"


def blank(width: int) -> list[list[str]]:
    return [[" "] * width for _ in range(ROWS)]


def fill_ground(grid: list[list[str]], x0: int, x1: int, width: int) -> None:
    for x in range(max(0, x0), min(width, x1)):
        grid[GROUND_ROW][x] = "X"
        for y in range(GROUND_ROW + 1, ROWS):
            grid[y][x] = "D"


def pit(grid: list[list[str]], x0: int, x1: int) -> None:
    for x in range(x0, x1):
        for y in range(GROUND_ROW, ROWS):
            grid[y][x] = " "


def put(grid: list[list[str]], x: int, y: int, ch: str) -> None:
    if 0 <= x < len(grid[0]) and 0 <= y < ROWS:
        grid[y][x] = ch


def pipe(grid: list[list[str]], x: int, height: int) -> None:
    """2-wide pipe; height counts tiles from the ground surface upward."""
    top = GROUND_ROW - height
    put(grid, x, top, "P")
    # Pipe is authored as a single marker: the scene draws a 2xH pipe sprite.
    # Occupation of the right column is implied by the sprite; keep map clear.


def stairs(grid: list[list[str]], x: int, heights: list[int]) -> int:
    for i, h in enumerate(heights):
        for y in range(GROUND_ROW - h, GROUND_ROW):
            put(grid, x + i, y, "=")
    return x + len(heights)


def coin_row(grid: list[list[str]], x: int, y: int, count: int) -> None:
    for i in range(count):
        put(grid, x + i, y, "C")


def build_level_1() -> list[list[str]]:
    w = WIDTH
    g = blank(w)
    fill_ground(g, 0, w, w)

    # --- opening ---
    put(g, 3, GROUND_ROW - 1, "S")
    put(g, 9, 11, "?")
    coin_row(g, 9, 8, 3)
    put(g, 12, 11, "B")
    put(g, 13, 11, "?")
    put(g, 14, 11, "B")
    put(g, 13, 8, "?")
    put(g, 18, GROUND_ROW - 1, "G")
    pipe(g, 21, 3)

    # --- first gap ---
    pit(g, 25, 27)
    coin_row(g, 25, 10, 2)
    put(g, 30, 11, "?")
    put(g, 32, 11, "B")
    put(g, 33, 11, "b")
    put(g, 34, 11, "B")
    put(g, 35, 10, "C")
    put(g, 36, 10, "C")
    put(g, 39, GROUND_ROW - 1, "H")

    # --- pipe & enemies ---
    put(g, 43, GROUND_ROW - 1, "G")
    put(g, 45, GROUND_ROW - 1, "G")
    pipe(g, 48, 2)
    put(g, 52, 11, "M")
    put(g, 53, 8, "C")
    # staircase up then a drop
    stairs(g, 56, [1, 2, 3, 4])
    stairs(g, 61, [4, 3, 2, 1])
    pit(g, 66, 68)
    coin_row(g, 66, 11, 2)

    # --- koopa & brick bridge ---
    put(g, 71, GROUND_ROW - 1, "K")
    put(g, 73, 11, "B")
    put(g, 74, 11, "?")
    put(g, 75, 11, "B")
    put(g, 74, 10, "C")
    pipe(g, 79, 3)
    put(g, 83, 11, "b")
    put(g, 84, 11, "b")
    put(g, 85, 11, "b")
    coin_row(g, 83, 8, 3)
    put(g, 89, GROUND_ROW - 1, "G")
    put(g, 92, GROUND_ROW - 1, "G")
    put(g, 95, GROUND_ROW - 1, "H")

    # --- overhang & pit with platform ---
    stairs(g, 99, [1, 2, 3, 4, 5])
    put(g, 105, 9, "?")
    put(g, 106, 9, "?")
    put(g, 108, GROUND_ROW - 1, "K")
    pit(g, 112, 116)
    put(g, 113, 11, "=")
    put(g, 114, 11, "=")
    coin_row(g, 113, 9, 2)
    put(g, 119, 11, "b")
    put(g, 120, 11, "?")
    put(g, 121, 11, "b")
    put(g, 125, GROUND_ROW - 1, "G")
    put(g, 127, GROUND_ROW - 1, "G")

    # --- tall pipe & double staircase ---
    pipe(g, 131, 4)
    coin_row(g, 135, 8, 3)
    stairs(g, 139, [1, 2, 3, 4, 5, 6])
    pit(g, 147, 149)
    stairs(g, 152, [6, 5, 4, 3, 2, 1])
    put(g, 159, GROUND_ROW - 1, "K")
    put(g, 162, 11, "?")
    put(g, 163, 10, "?")
    put(g, 164, 9, "?")
    put(g, 165, 10, "?")
    put(g, 166, 11, "?")

    # --- final gauntlet ---
    put(g, 170, GROUND_ROW - 1, "G")
    put(g, 172, GROUND_ROW - 1, "G")
    put(g, 174, GROUND_ROW - 1, "G")
    pipe(g, 176, 2)
    stairs(g, 180, [1, 2, 3, 4, 5, 6, 7, 8])
    put(g, 190, GROUND_ROW - 1, "F")
    put(g, 193, GROUND_ROW - 1, "T")
    return g


def build_level_2() -> list[list[str]]:
    w = 200
    g = blank(w)
    fill_ground(g, 0, w, w)
    # athletic sunset level: more air platforms, koopas, narrower footing
    put(g, 3, GROUND_ROW - 1, "S")
    put(g, 8, 11, "B")
    put(g, 9, 11, "?")
    put(g, 10, 11, "B")
    put(g, 12, GROUND_ROW - 1, "K")
    pit(g, 16, 19)
    put(g, 17, 11, "=")
    put(g, 18, 11, "=")
    coin_row(g, 17, 9, 2)
    put(g, 23, 10, "=")
    put(g, 24, 10, "=")
    put(g, 25, 10, "=")
    put(g, 24, 8, "C")
    put(g, 29, 11, "?")
    put(g, 31, GROUND_ROW - 1, "G")
    pipe(g, 34, 3)
    put(g, 39, GROUND_ROW - 1, "H")
    pit(g, 43, 47)
    put(g, 44, 12, "=")
    put(g, 45, 11, "=")
    put(g, 46, 12, "=")
    coin_row(g, 44, 9, 3)
    put(g, 51, 11, "M")
    put(g, 54, GROUND_ROW - 1, "K")
    stairs(g, 57, [1, 2, 3, 4])
    pit(g, 62, 65)
    put(g, 63, 10, "=")
    put(g, 64, 10, "=")
    stairs(g, 68, [4, 3, 2, 1])
    put(g, 74, GROUND_ROW - 1, "G")
    put(g, 76, GROUND_ROW - 1, "G")
    put(g, 79, 11, "b")
    put(g, 80, 11, "?")
    put(g, 81, 11, "b")
    coin_row(g, 79, 8, 3)
    pit(g, 85, 89)
    put(g, 86, 11, "=")
    put(g, 87, 11, "=")
    put(g, 88, 11, "=")
    put(g, 93, GROUND_ROW - 1, "H")
    pipe(g, 97, 4)
    put(g, 102, 9, "?")
    put(g, 103, 9, "?")
    put(g, 104, 9, "?")
    put(g, 108, GROUND_ROW - 1, "K")
    put(g, 110, GROUND_ROW - 1, "G")
    pit(g, 114, 118)
    put(g, 115, 11, "b")
    put(g, 116, 11, "b")
    put(g, 115, 9, "C")
    put(g, 116, 9, "C")
    put(g, 121, 10, "=")
    put(g, 122, 10, "=")
    put(g, 123, 10, "=")
    put(g, 126, 11, "?")
    put(g, 127, 11, "b")
    put(g, 128, 11, "?")
    put(g, 132, GROUND_ROW - 1, "K")
    stairs(g, 135, [1, 2, 3, 4, 5])
    pit(g, 142, 145)
    put(g, 143, 12, "=")
    put(g, 144, 12, "=")
    stairs(g, 148, [5, 4, 3, 2, 1])
    put(g, 156, GROUND_ROW - 1, "G")
    put(g, 158, GROUND_ROW - 1, "G")
    put(g, 160, GROUND_ROW - 1, "G")
    pipe(g, 164, 2)
    put(g, 168, 11, "M")
    coin_row(g, 170, 8, 3)
    stairs(g, 174, [1, 2, 3, 4, 5, 6, 7])
    put(g, 184, GROUND_ROW - 1, "F")
    put(g, 187, GROUND_ROW - 1, "T")
    return g


def render(grid: list[list[str]]) -> str:
    lines = ["".join(row).rstrip() for row in grid]
    return "\n".join(lines) + "\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, grid in (("level_1", build_level_1()), ("level_2", build_level_2())):
        text = render(grid)
        (OUT / f"{name}.txt").write_text(text)
        rows = text.splitlines()
        print(f"{name}: {len(rows)} rows, max width {max(len(r) for r in rows)}")


if __name__ == "__main__":
    main()
