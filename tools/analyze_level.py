#!/usr/bin/env python3
"""Static design + reachability analysis for the ASCII levels.

The level data is only 20 rows of ASCII, so a level can be checked without
launching the game. This tool rebuilds the same collision world the game builds
at runtime (tiles, ?/M/b blocks, pipes) and simulates the *real* player physics
from scripts/player/player.gd (60 Hz, same constants) to answer:

  * can the level be finished at all, and with which technique?
  * which coins / blocks / checkpoints are unreachable?
  * which jumps are so tight they need run + coyote time?
  * are there traps (places you can enter but never leave)?
  * does the level still work for the big (148 px) player?
  * lint: data problems such as tab characters, entities inside solids, enemies
    that spawn over a pit, blocks with no room for their mushroom.

Model notes
-----------
* The player is an AABB (40 wide, 100 tall; 148 tall when big) with its origin at
  the feet, moved with axis-separated sweeps - the same thing move_and_slide()
  does for a rectangle on a tile grid.
* A node is "standing on a surface": (cell_x, surface_y_px). Tiles and blocks
  give surfaces at multiples of 64; a pipe gives one at its own top.
* Edges are node -> node. Jumps are generated from the centre of every standable
  node plus the edge and overhanging positions of the nodes at the end of a
  platform run, with standing / walking / running take-off speeds, 0 or 5 frames
  of coyote time and a few "let go of the stick mid-air" variants so short hops
  are covered too. Walking along a run and walking off a ledge are edges as well.
* A jump that fires while the body is not resting on anything is a coyote jump
  and is reported as one ("walk+coyote" / "run+coyote"), so an overhanging
  take-off spot can never pass for a plain jump the player could just make.
* Enemies are not solid for the player, so they are ignored for reachability
  and reported separately as hazards.
* Blocks are treated as solid even for the big player (breaking a brick is not
  assumed), which keeps the analysis conservative.
* Only one jump per airtime is modelled, matching the fixed player (the old
  coyote refill that allowed a second jump in mid-air is gone).
* Player physics and grid constants are not hardcoded here: they are read from
  resources/levels/physics_constants.json (generated from the game by
  tools/export_physics_constants.gd), so the model cannot drift from
  scripts/player/player.gd.

Usage:
    python3 tools/analyze_level.py                 # both shipped levels
    python3 tools/analyze_level.py 1               # one level
    python3 tools/analyze_level.py --file a.txt    # any level file
    python3 tools/analyze_level.py --json out.json
    python3 tools/analyze_level.py --constants path/to/physics_constants.json
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEVEL_DIR = ROOT / "resources" / "levels"

# --- constants mirrored from the game -----------------------------------------
DT = 1.0 / 60.0

# Physics / geometry constants live in resources/levels/physics_constants.json
# (exported from scripts/player/player.gd by tools/export_physics_constants.gd).
# JSON key -> module-level name. The names below are populated by
# load_constants() before any analysis runs.
DEFAULT_CONSTANTS_PATH = LEVEL_DIR / "physics_constants.json"

CONSTANTS_KEYS = {
    "walk_speed": "WALK_SPEED",
    "run_speed": "RUN_SPEED",
    "ground_accel": "GROUND_ACCEL",
    "air_accel": "AIR_ACCEL",
    "friction": "FRICTION",
    "jump_velocity": "JUMP_VELOCITY",
    "spring_velocity": "SPRING_VELOCITY",
    "gravity": "GRAVITY",
    "max_fall": "MAX_FALL",
    "coyote_time": "COYOTE_TIME",
    "jump_buffer": "JUMP_BUFFER",
    "body_width": "BODY_W",
    "body_height_small": "BODY_H_SMALL",
    "body_height_big": "BODY_H_BIG",
    "tile": "TILE",
    "ground_row": "GROUND_ROW",
    "death_y": "DEATH_Y",
}

# Placeholders so the module-level names always exist; load_constants() fills
# them in from the JSON file.
TILE = GROUND_ROW = 0
WALK_SPEED = RUN_SPEED = GROUND_ACCEL = AIR_ACCEL = FRICTION = 0.0
JUMP_VELOCITY = SPRING_VELOCITY = GRAVITY = MAX_FALL = COYOTE_TIME = JUMP_BUFFER = 0.0
BODY_W = BODY_H_SMALL = BODY_H_BIG = DEATH_Y = 0.0


class ConstantsError(Exception):
    """The physics constants file is missing or malformed."""


def load_constants(path: Path | None = None) -> None:
    """Populate the module-level constants from the JSON file at *path*."""
    global TILE, GROUND_ROW
    global WALK_SPEED, RUN_SPEED, GROUND_ACCEL, AIR_ACCEL, FRICTION
    global JUMP_VELOCITY, SPRING_VELOCITY, GRAVITY, MAX_FALL, COYOTE_TIME, JUMP_BUFFER
    global BODY_W, BODY_H_SMALL, BODY_H_BIG, DEATH_Y

    path = DEFAULT_CONSTANTS_PATH if path is None else path
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ConstantsError(f"cannot read constants file {path}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConstantsError(f"constants file {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConstantsError(f"constants file {path} must hold a JSON object of name -> number")
    missing = [key for key in CONSTANTS_KEYS if key not in data]
    if missing:
        raise ConstantsError(f"constants file {path} is missing key(s): {', '.join(missing)}")
    values: dict[str, float] = {}
    for key, name in CONSTANTS_KEYS.items():
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConstantsError(
                f"constants file {path}: key '{key}' must be a number, got {value!r}"
            )
        values[name] = value
    # TILE and GROUND_ROW are grid coordinates; keep them integral like the
    # original constants even if the JSON stores 64.0 / 15.0.
    for name in ("TILE", "GROUND_ROW"):
        value = values[name]
        if isinstance(value, float) and value.is_integer():
            values[name] = int(value)
    for name, value in values.items():
        globals()[name] = value

SOLID_TILE_CHARS = "XD=B"
# `h` is a hidden block: a reward block that has no collision / standing
# surface until it is bumped from below.
BLOCK_CHARS = "?M1*hbo"
REWARD_BLOCK_CHARS = "?M1*oh"
SOLID_BLOCK_CHARS = "?M1*ob"
# Pipes and the one-cell mechanisms: spring, spike, moving platform + marker.
HAZARD_MECHANISM_CHARS = "Pwmn>"
ENEMY_CHARS = "GKJL"
ENTITY_CHARS = "GKLCJSHFT"
# Every character a map may contain; anything else is a corrupted cell.
# Must stay in sync with the legend in .tmp/level_contract.md (section 2).
KNOWN_CHARS = SOLID_TILE_CHARS + BLOCK_CHARS + HAZARD_MECHANISM_CHARS + ENTITY_CHARS

# Moving platform collider: 64 x 16, centred in its cell.
PLATFORM_HEIGHT = 16.0

TIERS = ["walk", "drop", "hop", "walk+coyote", "run-jump", "run+coyote"]
TIER_COST = {name: i for i, name in enumerate(TIERS)}

EPS = 0.01
MAX_JUMP_RISE = 0.0  # filled in by physics_envelope()


# --- level parsing ------------------------------------------------------------
@dataclass
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float
    kind: str  # tile / block / pipe / spring / platform
    cell: tuple[int, int] | None = None


class Level:
    # An empty cell is written as an explicit character in the map files, so a
    # row never starts or ends with whitespace. The older format used a space;
    # both are accepted here, anything else is an unknown cell.
    EMPTY_CHARS = (" ", ".")

    def __init__(self, path: Path):
        self.path = path
        # utf-8-sig so a BOM cannot end up as an unknown cell in row 0: Godot
        # strips it when decoding, and the analysis has to see the same map.
        self.raw = path.read_text(encoding="utf-8-sig")
        self.tabs = self.raw.count("\t")
        self.spaces = self.raw.count(" ")
        rows = [line.rstrip("\r") for line in self.raw.split("\n")]
        while rows and not rows[-1].strip():
            rows.pop()
        self.rows = rows
        self.height = len(rows)
        self.width = max(len(r) for r in rows)

        self.cells: dict[tuple[int, int], str] = {}
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch not in self.EMPTY_CHARS:
                    self.cells[(x, y)] = ch

        self.rects: list[Rect] = []
        self.solid_cells: dict[tuple[int, int], str] = {}
        self.pipes: list[Rect] = []
        for (x, y), ch in sorted(self.cells.items()):
            if ch in SOLID_TILE_CHARS:
                self.solid_cells[(x, y)] = ch
                self.rects.append(Rect(x * TILE, y * TILE, (x + 1) * TILE, (y + 1) * TILE, "tile", (x, y)))
            elif ch in SOLID_BLOCK_CHARS:
                self.solid_cells[(x, y)] = ch
                self.rects.append(Rect(x * TILE, y * TILE, (x + 1) * TILE, (y + 1) * TILE, "block", (x, y)))
            elif ch == "w":
                # spring: a standable full-cell surface (jumping from it uses
                # SPRING_VELOCITY)
                self.solid_cells[(x, y)] = ch
                self.rects.append(Rect(x * TILE, y * TILE, (x + 1) * TILE, (y + 1) * TILE, "spring", (x, y)))
        for (x, y), ch in sorted(self.cells.items()):
            if ch == "P":
                height_tiles = GROUND_ROW - y
                h = height_tiles * TILE
                base_y = GROUND_ROW * TILE
                # pipe.gd: 120 wide, height-4 tall, centred on the right edge of the marker cell
                rect = Rect(x * TILE + TILE - 60.0, base_y - h + 2.0, x * TILE + TILE + 60.0, base_y, "pipe", (x, y))
                self.pipes.append(rect)
                self.rects.append(rect)

        # Hidden blocks: no collision and no standing surface until bumped from below.
        self.ghost_blocks = {c for c, ch in self.cells.items() if ch == "h"}
        # Spikes: the spike cell and the cell directly above it are lethal
        # (neither standable nor passable).
        self.spikes = sorted(c for c, ch in self.cells.items() if ch == "n")
        self.lethal_cells: set[tuple[int, int]] = set()
        for (x, y) in self.spikes:
            self.lethal_cells.add((x, y))
            self.lethal_cells.add((x, y - 1))
        self.springs = sorted(c for c, ch in self.cells.items() if ch == "w")

        # Moving platforms `m` -> `>` pairing. Scan order: top to bottom, left to
        # right. Each `m` picks the nearest `>` to its right on the same row;
        # failing that, the nearest `>` below it in the same column. Every cell
        # on the straight path between the two is a standable platform surface.
        self.platforms: list[tuple[tuple[int, int], tuple[int, int]]] = []
        self.platform_errors: list[str] = []
        self.platform_cells: set[tuple[int, int]] = set()
        self.platform_rects: list[Rect] = []
        starts_m = sorted((c for c, ch in self.cells.items() if ch == "m"), key=lambda c: (c[1], c[0]))
        ends = sorted(c for c, ch in self.cells.items() if ch == ">")
        platform_offset = (TILE - PLATFORM_HEIGHT) * 0.5
        for (mx, my) in starts_m:
            same_row = [e for e in ends if e[1] == my and e[0] > mx]
            if same_row:
                end = min(same_row, key=lambda c: c[0])
            else:
                same_col = [e for e in ends if e[0] == mx and e[1] > my]
                end = min(same_col, key=lambda c: c[1]) if same_col else None
            if end is None:
                self.platform_errors.append(
                    f"moving platform at ({mx},{my}) has no end marker '>' to its right on the same row "
                    "or below it in the same column"
                )
                continue
            ex, ey = end
            self.platforms.append(((mx, my), end))
            if ey == my:
                path = [(x, my) for x in range(mx, ex + 1)]
            else:
                path = [(mx, y) for y in range(my, ey + 1)]
            self.platform_cells.update(path)
            # the end marker cell must be empty (nothing else in the grid can
            # share the cell itself, but a pipe from the left can cover it)
            if (ex, ey) in self.solid_cells or self.pipe_covers_cell(ex, ey):
                self.platform_errors.append(
                    f"moving platform end marker '>' at ({ex},{ey}) must be an empty cell but is occupied"
                )
        for (cx, cy) in sorted(self.platform_cells):
            top = cy * TILE + platform_offset
            rect = Rect(cx * TILE, top, (cx + 1) * TILE, top + PLATFORM_HEIGHT, "platform", (cx, cy))
            self.platform_rects.append(rect)
            self.rects.append(rect)

        self.coins = sorted(c for c, ch in self.cells.items() if ch == "C")
        self.blocks = sorted(c for c, ch in self.cells.items() if ch in BLOCK_CHARS)
        self.enemies = sorted(c for c, ch in self.cells.items() if ch in ENEMY_CHARS)
        self.checkpoints = sorted(c for c, ch in self.cells.items() if ch == "H")
        self.goal_cells = sorted(c for c, ch in self.cells.items() if ch == "F")
        self.starts = sorted(c for c, ch in self.cells.items() if ch == "S")
        self.mushroom_blocks = sorted(c for c, ch in self.cells.items() if ch == "M")

    def char(self, x: int, y: int) -> str:
        return self.cells.get((x, y), " ")

    def solid(self, x: int, y: int) -> bool:
        return (x, y) in self.solid_cells

    def pipe_covers_cell(self, x: int, y: int) -> bool:
        rx0, ry0, rx1, ry1 = x * TILE, y * TILE, (x + 1) * TILE, (y + 1) * TILE
        return any(
            rx0 < p.x1 - EPS and rx1 > p.x0 + EPS and ry0 < p.y1 - EPS and ry1 > p.y0 + EPS
            for p in self.pipes
        )

    def hidden_block_below_ok(self, x: int, y: int) -> bool:
        """A hidden block can only be bumped if the cell below it is an empty,
        safe cell with a standable surface somewhere beneath it in that column."""
        bx, by = x, y + 1
        if (bx, by) in self.cells:
            return False
        if (bx, by) in self.solid_cells or (bx, by) in self.lethal_cells:
            return False
        if self.pipe_covers_cell(bx, by):
            return False
        bottom = by * TILE
        return any(
            r.y0 >= bottom - EPS
            and r.x0 < (bx + 1) * TILE - EPS
            and r.x1 > bx * TILE + EPS
            for r in self.rects
        )

    def goal_rect(self) -> Rect | None:
        if not self.goal_cells:
            return None
        gx, gy = self.goal_cells[0]
        base_y = (gy + 1) * TILE
        cx = gx * TILE + TILE * 0.5
        return Rect(cx - 38.0, base_y - 576.0, cx + 38.0, base_y, "goal")


# --- physics ------------------------------------------------------------------
def move_toward(value: float, target: float, delta: float) -> float:
    if value < target:
        return min(value + delta, target)
    return max(value - delta, target)


@dataclass
class Body:
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    grounded: bool = True
    # default_factory so the value comes from the constants loaded at run time,
    # not from the placeholder present when this class is defined
    coyote: float = field(default_factory=lambda: COYOTE_TIME)
    buffer: float = 0.0
    height: float = field(default_factory=lambda: BODY_H_SMALL)
    on_spring: bool = False

    def aabb(self, x: float | None = None, y: float | None = None) -> tuple[float, float, float, float]:
        cx = self.x if x is None else x
        cy = self.y if y is None else y
        return (cx - BODY_W * 0.5, cy - self.height, cx + BODY_W * 0.5, cy)


class World:
    """Collision queries against the rebuilt level."""

    def __init__(self, level: Level):
        self.level = level
        self.solid_cells = level.solid_cells
        self.pipes = level.pipes
        self.platform_rects = level.platform_rects
        self.ghost_blocks = level.ghost_blocks
        self.lethal_cells = level.lethal_cells
        self.has_springs = bool(level.springs)
        self.nodes: set[tuple[int, float]] = set()

    def hits(self, x0: float, y0: float, x1: float, y1: float) -> list[Rect]:
        found: list[Rect] = []
        cx0 = int(x0 // TILE)
        cx1 = int(x1 // TILE)
        cy0 = int(y0 // TILE)
        cy1 = int(y1 // TILE)
        for cy in range(cy0, cy1 + 1):
            for cx in range(cx0, cx1 + 1):
                ch = self.solid_cells.get((cx, cy))
                if ch is None:
                    continue
                rx0, ry0, rx1, ry1 = cx * TILE, cy * TILE, (cx + 1) * TILE, (cy + 1) * TILE
                if x0 < rx1 - EPS and x1 > rx0 + EPS and y0 < ry1 - EPS and y1 > ry0 + EPS:
                    if ch in SOLID_TILE_CHARS:
                        kind = "tile"
                    elif ch == "w":
                        kind = "spring"
                    else:
                        kind = "block"
                    found.append(Rect(rx0, ry0, rx1, ry1, kind, (cx, cy)))
        for pipe in self.pipes:
            if x0 < pipe.x1 - EPS and x1 > pipe.x0 + EPS and y0 < pipe.y1 - EPS and y1 > pipe.y0 + EPS:
                found.append(pipe)
        return found

    def lethal_hit(self, x0: float, y0: float, x1: float, y1: float) -> bool:
        """True when the AABB overlaps a spike's lethal zone (the spike cell and
        the cell directly above it)."""
        if not self.lethal_cells:
            return False
        cx0 = int(x0 // TILE)
        cx1 = int(x1 // TILE)
        cy0 = int(y0 // TILE)
        cy1 = int(y1 // TILE)
        for cy in range(cy0, cy1 + 1):
            for cx in range(cx0, cx1 + 1):
                if (cx, cy) in self.lethal_cells:
                    return True
        return False

    def standing_on_spring(self, x: float, y: float) -> bool:
        if not self.has_springs:
            return False
        if abs(y / TILE - round(y / TILE)) > 1e-6:
            return False
        cy = int(round(y / TILE))
        cx0 = int((x - BODY_W * 0.5 + EPS) // TILE)
        cx1 = int((x + BODY_W * 0.5 - EPS) // TILE)
        for cx in range(cx0, cx1 + 1):
            if self.solid_cells.get((cx, cy)) == "w":
                return True
        return False

    def move_x(self, body: Body, dx: float) -> None:
        if dx == 0.0:
            return
        nx = body.x + dx
        x0, y0, x1, y1 = body.aabb(nx)
        found = self.hits(x0, y0, x1, y1)
        if found:
            if dx > 0:
                nx = min(r.x0 for r in found) - BODY_W * 0.5 - EPS
            else:
                nx = max(r.x1 for r in found) + BODY_W * 0.5 + EPS
            body.vx = 0.0
        body.x = nx

    def move_y(self, body: Body, dy: float) -> tuple[Rect | None, Rect | None]:
        """Returns (support_rect_when_landing, bumped_rect)."""
        ny = body.y + dy
        x0, y0, x1, y1 = body.aabb(None, ny)
        found = self.hits(x0, y0, x1, y1)
        support: Rect | None = None
        bump: Rect | None = None
        if found:
            if dy > 0:
                top = min(r.y0 for r in found)
                ny = top
                body.vy = 0.0
                support = next((r for r in found if abs(r.y0 - top) < 0.5), found[0])
            else:
                bottom = max(r.y1 for r in found)
                ny = bottom + body.height + EPS
                body.vy = 0.0
                bump = next((r for r in found if r.kind == "block"), found[0])
        # Hidden blocks have no collision until bumped from below; once a rising
        # body reaches one it appears and blocks further upward travel. A player
        # who already overlaps the block cell (taller than the 1-cell gap) cannot
        # rise at all. This never lets a jump pass upward through an `h`.
        if dy < 0 and self.ghost_blocks:
            bx0 = body.x - BODY_W * 0.5
            bx1 = body.x + BODY_W * 0.5
            for gx, gy in sorted(self.ghost_blocks):
                gx0, gy0, gx1, gy1 = gx * TILE, gy * TILE, (gx + 1) * TILE, (gy + 1) * TILE
                if not (bx0 < gx1 - EPS and bx1 > gx0 + EPS):
                    continue
                if body.y <= gy1 + EPS:
                    continue  # feet not below the block: not a bump from below
                if ny - body.height >= gy1 - EPS:
                    continue  # head stays below the block bottom
                if body.y - body.height >= gy1 - EPS:
                    cand = gy1 + body.height + EPS
                else:
                    cand = body.y  # already overlapping: cannot rise
                if cand > ny:
                    ny = cand
                    bump = Rect(gx0, gy0, gx1, gy1, "block", (gx, gy))
                    body.vy = 0.0
        # Moving platforms are modelled as one-way standable surfaces on every
        # cell of their path: a descending body lands on the highest platform
        # top at or below its old feet; upward travel is not blocked (so the
        # stacked cells of a vertical path do not wall each other off).
        if dy > 0 and self.platform_rects:
            old_y = body.y
            bx0 = body.x - BODY_W * 0.5
            bx1 = body.x + BODY_W * 0.5
            plat_top: Rect | None = None
            for r in self.platform_rects:
                if r.y0 < old_y - EPS:
                    continue  # platform top is above the old feet: cannot land on it
                if ny <= r.y0 + EPS:
                    continue  # feet do not reach this platform top this frame
                if not (bx0 < r.x1 - EPS and bx1 > r.x0 + EPS):
                    continue
                if plat_top is None or r.y0 < plat_top.y0:
                    plat_top = r
            if plat_top is not None and (support is None or plat_top.y0 < ny - EPS):
                ny = plat_top.y0
                body.vy = 0.0
                support = plat_top
        if support is None and bump is None:
            body.y = ny
            return None, None
        body.y = ny
        return support, bump


@dataclass
class SimResult:
    landing: tuple[int, float] | None
    tier: str
    bumps: set[tuple[int, int]] = field(default_factory=set)
    coins: set[tuple[int, int]] = field(default_factory=set)
    goal: bool = False
    died: bool = False
    coyote_used: bool = False
    spring_used: bool = False
    max_rise: float = 0.0
    frames: int = 0
    start_cell: tuple[int, float] | None = None


def simulate(
    world: World,
    level: Level,
    start_x: float,
    start_y: float,
    vx0: float,
    direction: int,
    run: bool,
    jump_at: int,
    release_at: int | None,
    body_height: float,
    goal_rect: Rect | None,
    max_frames: int = 240,
    start_grounded: bool = True,
) -> SimResult:
    body = Body(x=start_x, y=start_y, vx=vx0, vy=0.0, grounded=start_grounded, height=body_height)
    if start_grounded:
        body.on_spring = world.standing_on_spring(start_x, start_y)
    res = SimResult(landing=None, tier="hop")
    target = (RUN_SPEED if run else WALK_SPEED) * direction
    bumped: set[tuple[int, int]] = set()
    coins: set[tuple[int, int]] = set()
    origin_y = body.y
    was_air = False

    for frame in range(max_frames):
        input_dir = direction
        if release_at is not None and frame >= release_at:
            input_dir = 0

        if abs(input_dir) > 0.01:
            accel = GROUND_ACCEL if body.grounded else AIR_ACCEL
            body.vx = move_toward(body.vx, target, accel * DT)
        else:
            decel = FRICTION if body.grounded else AIR_ACCEL * 0.6
            body.vx = move_toward(body.vx, 0.0, decel * DT)

        jumped = False
        if frame == jump_at:
            body.buffer = JUMP_BUFFER
        if body.buffer > 0.0 and body.coyote > 0.0:
            if body.grounded and body.on_spring:
                body.vy = SPRING_VELOCITY
                res.spring_used = True
            else:
                body.vy = JUMP_VELOCITY
            body.buffer = 0.0
            body.coyote = 0.0
            jumped = True
            # a jump that fires while the body is in the air is a coyote jump:
            # it only works inside the window after walking off a ledge
            if not body.grounded:
                res.coyote_used = True

        body.vy = min(body.vy + GRAVITY * DT, MAX_FALL)

        # mirrors the fixed player.gd: the frame that starts a jump does not
        # refill the coyote window
        if jumped:
            body.coyote = 0.0
        elif body.grounded:
            body.coyote = COYOTE_TIME
        else:
            body.coyote = max(0.0, body.coyote - DT)
        body.buffer = max(0.0, body.buffer - DT)

        world.move_x(body, body.vx * DT)
        support, bump = world.move_y(body, body.vy * DT)
        if bump is not None and bump.cell is not None and bump.kind == "block":
            bumped.add(bump.cell)

        body.grounded = support is not None
        body.on_spring = body.grounded and world.standing_on_spring(body.x, body.y)
        if support is None:
            was_air = True
        res.max_rise = max(res.max_rise, origin_y - body.y)
        res.frames = frame + 1

        x0, y0, x1, y1 = body.aabb()
        # a path touching a spike's lethal zone fails outright (same idea as
        # hitting an enemy): nothing collected on that path counts
        if world.lethal_hit(x0, y0, x1, y1):
            res.died = True
            return res
        for cx, cy in level.coins:
            if x0 < cx * TILE + 52 and x1 > cx * TILE + 12 and y0 < cy * TILE + 60 and y1 > cy * TILE + 4:
                coins.add((cx, cy))
        if goal_rect is not None and x0 < goal_rect.x1 and x1 > goal_rect.x0 and y0 < goal_rect.y1 and y1 > goal_rect.y0:
            res.goal = True

        if body.y > DEATH_Y:
            res.died = True
            res.bumps = bumped
            res.coins = coins
            return res

        if support is not None and was_air:
            res.landing = landing_node(world, body, support)
            break

    res.bumps = bumped
    res.coins = coins
    return res


def landing_node(world: World, body: Body, support: Rect) -> tuple[int, float] | None:
    """Node for the surface the body just landed on."""
    sy = support.y0
    for cx in (int(body.x // TILE), int((body.x - BODY_W * 0.5 + 1) // TILE), int((body.x + BODY_W * 0.5 - 1) // TILE)):
        node = (cx, sy)
        if node in world.nodes:
            return node
    return None


# --- graph --------------------------------------------------------------------
def build_nodes(level: Level, world: World, body_height: float) -> set[tuple[int, float]]:
    """Every (cell_x, surface_y) the player can actually stand on."""
    candidates: set[tuple[int, float]] = set()
    for (cx, cy) in level.solid_cells:
        candidates.add((cx, cy * TILE))
    for pipe in level.pipes:
        for cx in range(int(pipe.x0 // TILE), int(pipe.x1 // TILE) + 1):
            candidates.add((cx, pipe.y0))
    for plat in level.platform_rects:
        if plat.cell is not None:
            candidates.add((plat.cell[0], plat.y0))

    nodes: set[tuple[int, float]] = set()
    for (cx, sy) in candidates:
        x0 = cx * TILE + TILE * 0.5 - BODY_W * 0.5
        x1 = cx * TILE + TILE * 0.5 + BODY_W * 0.5
        supported = any(abs(r.y0 - sy) < 0.5 and x0 < r.x1 - EPS and x1 > r.x0 + EPS for r in level.rects)
        if not supported:
            continue
        if world.hits(x0, sy - body_height, x1, sy):
            continue
        if world.lethal_hit(x0, sy - body_height, x1, sy):
            continue
        nodes.add((cx, sy))
    world.nodes = nodes
    return nodes


def build_edges(level: Level, world: World, body_height: float, nodes: set[tuple[int, float]]):
    goal_rect = level.goal_rect()
    edges: dict[tuple[int, float], list[SimResult]] = {n: [] for n in nodes}
    for node in sorted(nodes):
        tx, sy = node
        left_end = (tx - 1, sy) not in nodes
        right_end = (tx + 1, sy) not in nodes
        takeoffs = [tx * TILE + TILE * 0.5]
        if left_end:
            takeoffs += [tx * TILE + 20.0, tx * TILE, tx * TILE - 20.0]
        if right_end:
            takeoffs += [(tx + 1) * TILE - 20.0, (tx + 1) * TILE, (tx + 1) * TILE + 20.0]

        run_up_left = 0
        while (tx - run_up_left - 1, sy) in nodes:
            run_up_left += 1
        run_up_right = 0
        while (tx + run_up_right + 1, sy) in nodes:
            run_up_right += 1

        for takeoff in takeoffs:
            # a take-off spot inside a wall or a spike's lethal zone is not a
            # real position: skip it
            if world.hits(takeoff - BODY_W * 0.5, sy - body_height, takeoff + BODY_W * 0.5, sy):
                continue
            if world.lethal_hit(takeoff - BODY_W * 0.5, sy - body_height, takeoff + BODY_W * 0.5, sy):
                continue
            # a spot where the body does not rest on this surface is not somewhere
            # the player can stand: a jump from there is a coyote jump, and it
            # must be reported as one instead of as a plain jump
            supported = any(
                abs(r.y0 - sy) < 0.5
                and takeoff - BODY_W * 0.5 < r.x1 - EPS
                and takeoff + BODY_W * 0.5 > r.x0 + EPS
                for r in level.rects
            )
            for direction in (-1, 1):
                run_up = (run_up_left if direction > 0 else run_up_right) * TILE
                for run in (False, True):
                    top_speed = RUN_SPEED if run else WALK_SPEED
                    for vx0 in (0.0, top_speed):
                        if vx0 > 0.0 and run_up < 60.0:
                            continue
                        for jump_at in (0, 5):
                            for release_at in (None, 8, 16, 24, 32):
                                res = simulate(
                                    world, level, takeoff, sy, vx0 * direction, direction, run,
                                    jump_at, release_at, body_height, goal_rect,
                                    start_grounded=supported,
                                )
                                res.start_cell = node
                                if res.died or res.landing is None:
                                    if res.coins or res.bumps or res.goal:
                                        edges[node].append(res)
                                    continue
                                # holding run in the air reaches 520 px/s within
                                # 0.29 s, so any jump flown at run speed counts
                                if res.coyote_used:
                                    res.tier = "run+coyote" if run else "walk+coyote"
                                elif run:
                                    res.tier = "run-jump"
                                else:
                                    res.tier = "hop"
                                if res.landing not in nodes:
                                    continue
                                if res.landing == node:
                                    # a jump that bumps a hidden block straight
                                    # overhead lands on the same surface again;
                                    # keep it when it collected/bumped something
                                    if res.coins or res.bumps or res.goal:
                                        edges[node].append(res)
                                    continue
                                edges[node].append(res)
        # walking off a ledge without jumping
        for direction in (-1, 1):
            if (direction < 0 and not left_end) or (direction > 0 and not right_end):
                continue
            takeoff = tx * TILE - 20.0 if direction < 0 else (tx + 1) * TILE + 20.0
            res = simulate(world, level, takeoff, sy, WALK_SPEED * direction, direction, False, 10_000, None, body_height, goal_rect, start_grounded=False)
            res.start_cell = node
            res.tier = "drop"
            if not res.died and res.landing is not None and res.landing in nodes and res.landing != node:
                edges[node].append(res)

    for node in sorted(nodes):
        tx, sy = node
        right = (tx + 1, sy)
        if right in nodes:
            edges[node].append(SimResult(landing=right, tier="walk", start_cell=node))
            edges[right].append(SimResult(landing=node, tier="walk", start_cell=right))
    return edges


def reachable_from(start, edges) -> set:
    seen = {start}
    stack = [start]
    while stack:
        node = stack.pop()
        for edge in edges.get(node, []):
            if edge.landing is not None and edge.landing not in seen:
                seen.add(edge.landing)
                stack.append(edge.landing)
    return seen


def best_tiers(start, edges) -> dict:
    """Minimax cost: for each node, the hardest technique any route to it needs."""
    import heapq

    cost = {start: 0}
    heap = [(0, start)]
    while heap:
        c, node = heapq.heappop(heap)
        if c > cost.get(node, 1 << 30):
            continue
        for edge in edges.get(node, []):
            if edge.landing is None:
                continue
            nc = max(c, TIER_COST[edge.tier])
            if nc < cost.get(edge.landing, 1 << 30):
                cost[edge.landing] = nc
                heapq.heappush(heap, (nc, edge.landing))
    return cost


def reverse_edges(edges):
    rev: dict = {}
    for node, lst in edges.items():
        for edge in lst:
            if edge.landing is not None:
                rev.setdefault(edge.landing, []).append(edge)
    return rev


# --- lint ---------------------------------------------------------------------
def lint(level: Level) -> list[str]:
    problems: list[str] = []
    if level.tabs:
        problems.append(
            f"file contains {level.tabs} TAB characters: LevelData indexes columns by character, "
            "so every row with leading whitespace is shifted at runtime"
        )
    if level.spaces:
        problems.append(
            f"file contains {level.spaces} SPACE characters: an empty cell must be written as '.', "
            "so that no editor can turn a row's leading cells into indentation or trim its trailing ones"
        )
    ragged = [y for y, row in enumerate(level.rows) if len(row) != level.width]
    if ragged:
        problems.append(
            f"{len(ragged)} row(s) are not {level.width} columns wide (first: row {ragged[0]}): "
            "a shortened row silently drops everything after the cut"
        )
    unknown = sorted({(ch, x, y) for (x, y), ch in level.cells.items() if ch not in KNOWN_CHARS})
    if unknown:
        ch, x, y = unknown[0]
        problems.append(
            f"{len(unknown)} cell(s) hold a character outside the legend (first: {ch!r} at ({x},{y})): "
            f"known characters are {KNOWN_CHARS}"
        )
    for (x, y), ch in sorted(level.cells.items()):
        if ch in "CGKHFS" and level.solid(x, y):
            problems.append(f"'{ch}' at ({x},{y}) sits inside a solid cell")
    for (x, y) in level.coins:
        if level.solid(x, y):
            problems.append(f"coin at ({x},{y}) is inside a solid cell and can never be collected")
    for (x, y) in level.enemies:
        # flyers (`L`) are not affected by gravity; ground walkers/hoppers need ground
        if level.cells.get((x, y)) == "L":
            continue
        below = (x, y + 1)
        if not level.solid(*below):
            problems.append(f"enemy at ({x},{y}) has no ground below it ({below} is empty): it falls at once")
    for (x, y) in sorted(level.ghost_blocks):
        if not level.hidden_block_below_ok(x, y):
            problems.append(
                f"hidden block at ({x},{y}) has no standable empty cell below it: it can never be bumped"
            )
    problems.extend(level.platform_errors)
    for (x, y) in level.mushroom_blocks:
        # mushroom.gd emerges one cell above the block and walks right, turning
        # at walls and ledges, so it only needs room to come out
        if y - 1 < 0 or level.solid(x, y - 1):
            problems.append(f"mushroom block at ({x},{y}) has no free cell above it: the mushroom cannot emerge")
    for pipe in level.pipes:
        cell = pipe.cell
        if cell is None:
            continue
        height_tiles = GROUND_ROW - cell[1]
        if height_tiles > 3:
            problems.append(
                f"pipe at ({cell[0]},{cell[1]}) is {height_tiles} tiles tall: the jump tops out at "
                f"{MAX_JUMP_RISE:.0f}px, so it cannot be cleared"
            )
    return problems


def physics_envelope() -> dict:
    """Numbers a designer needs, measured from the real constants."""
    vy = JUMP_VELOCITY
    rise = 0.0
    frames = 0
    while True:
        vy = min(vy + GRAVITY * DT, MAX_FALL)
        rise -= vy * DT
        frames += 1
        if vy >= 0:
            break
    airtime = 2 * frames * DT
    return {
        "max_rise_px": rise,
        "max_rise_tiles": rise / TILE,
        "airtime_s": airtime,
        "walk_jump_px": WALK_SPEED * airtime,
        "walk_jump_tiles": WALK_SPEED * airtime / TILE,
        "run_jump_px": RUN_SPEED * airtime,
        "run_jump_tiles": RUN_SPEED * airtime / TILE,
    }


# --- reporting ----------------------------------------------------------------
def analyse(path: Path, body_height: float | None = None, verbose: bool = True, label: str = "") -> dict:
    if body_height is None:
        body_height = BODY_H_SMALL
    level = Level(path)
    world = World(level)
    nodes = build_nodes(level, world, body_height)
    edges = build_edges(level, world, body_height, nodes)

    start_marker = level.starts[0] if level.starts else (2, GROUND_ROW - 1)
    start = None
    for dy in range(1, level.height - start_marker[1]):
        cand = (start_marker[0], (start_marker[1] + dy) * TILE)
        if cand in nodes:
            start = cand
            break
    if start is None:
        start = (start_marker[0], (start_marker[1] + 1) * TILE)

    reach = reachable_from(start, edges)
    goal_hit = any(edge.goal for node in reach for edge in edges.get(node, []))

    coins_hit: dict[tuple[int, int], int] = {}
    bumps_hit: dict[tuple[int, int], int] = {}
    for node in reach:
        for edge in edges.get(node, []):
            for coin in edge.coins:
                coins_hit[coin] = min(coins_hit.get(coin, 1 << 30), TIER_COST[edge.tier])
            for bump in edge.bumps:
                bumps_hit[bump] = min(bumps_hit.get(bump, 1 << 30), TIER_COST[edge.tier])

    cost = best_tiers(start, edges)
    rev = reverse_edges(edges)
    goal_nodes = [n for n in reach if any(e.goal for e in edges.get(n, []))]
    can_finish: set = set(goal_nodes)
    stack = list(goal_nodes)
    while stack:
        node = stack.pop()
        for edge in rev.get(node, []):
            if edge.start_cell is not None and edge.start_cell not in can_finish:
                can_finish.add(edge.start_cell)
                stack.append(edge.start_cell)
    traps = sorted(reach - can_finish)

    path_tier = min((cost.get(n, 1 << 30) for n in goal_nodes), default=None)
    run_only = sorted(n[0] for n in reach if cost.get(n, 0) >= TIER_COST["run-jump"])
    unreachable_coins = [c for c in level.coins if c not in coins_hit]
    reward_blocks = [c for c in level.blocks if level.cells[c] in REWARD_BLOCK_CHARS]
    unreachable_blocks = [c for c in reward_blocks if c not in bumps_hit]
    unbumpable_bricks = [c for c in level.blocks if level.cells[c] == "b" and c not in bumps_hit]
    cp_unreachable = [c for c in level.checkpoints if (c[0], (c[1] + 1) * TILE) not in reach]

    # --- new elements: springs and moving platforms ---------------------------
    # Surfaces that only exist because they are on a moving platform path.
    platform_nodes = {
        n for n in nodes
        if any(r.kind == "platform" and r.cell is not None and r.cell[0] == n[0] and abs(r.y0 - n[1]) < 0.5
               for r in level.platform_rects)
    }
    reachable_platform_nodes = sorted(n for n in reach if n in platform_nodes)
    spring_jumps: dict[tuple[int, int], int] = {}
    platform_jumps: dict[tuple[int, int], int] = {}
    for node in reach:
        for edge in edges.get(node, []):
            if edge.landing is None:
                continue
            tier_cost = TIER_COST.get(edge.tier, TIER_COST["hop"])
            key = (node[0], edge.landing[0])
            if edge.spring_used:
                spring_jumps[key] = min(spring_jumps.get(key, 1 << 30), tier_cost)
            if node in platform_nodes or edge.landing in platform_nodes:
                platform_jumps[key] = min(platform_jumps.get(key, 1 << 30), tier_cost)
    spring_jump_list = [(a, b, TIERS[t]) for (a, b), t in sorted(spring_jumps.items())]
    platform_jump_list = [(a, b, TIERS[t]) for (a, b), t in sorted(platform_jumps.items())]

    pits = []
    x = 0
    while x < level.width:
        if not level.solid(x, GROUND_ROW) and not level.solid(x, GROUND_ROW + 1):
            x0 = x
            while x < level.width and not level.solid(x, GROUND_ROW) and not level.solid(x, GROUND_ROW + 1):
                x += 1
            pits.append((x0, x - x0))
        else:
            x += 1

    problems = lint(level)
    frontier = max((n[0] for n in reach), default=0)
    report = {
        "file": str(path),
        "label": label,
        "size": [level.width, level.height],
        "body_height": body_height,
        "nodes": len(nodes),
        "reachable_nodes": len(reach),
        "reach_frontier_x": frontier,
        "goal_reachable": goal_hit,
        "critical_tier": TIERS[path_tier] if path_tier is not None and path_tier < len(TIERS) else None,
        "run_jump_columns": run_only,
        "coins_total": len(level.coins),
        "coins_unreachable": unreachable_coins,
        "blocks_total": len(level.blocks),
        "reward_blocks": len(reward_blocks),
        "bricks_never_bumped": len(unbumpable_bricks),
        "blocks_unreachable": unreachable_blocks,
        "checkpoints": level.checkpoints,
        "checkpoints_unreachable": cp_unreachable,
        "enemies": level.enemies,
        "pits": pits,
        "traps": traps[:40],
        "trap_count": len(traps),
        "springs": level.springs,
        "spring_jumps": [list(j) for j in spring_jump_list],
        "moving_platforms": [[list(a), list(b)] for a, b in level.platforms],
        "platform_surfaces": len(platform_nodes),
        "platform_surfaces_reachable": len(reachable_platform_nodes),
        "platform_dependent_jumps": [list(j) for j in platform_jump_list],
        "lint": problems,
    }

    if verbose:
        title = label or path.name
        print(f"=== {title} ({level.width}x{level.height}, body {int(body_height)}px) ===")
        print(f"  standable surfaces  : {len(nodes)}   reachable: {len(reach)}   furthest x: {frontier}")
        print(f"  goal reachable      : {goal_hit}")
        if path_tier is not None and path_tier < len(TIERS):
            print(f"  hardest technique   : '{TIERS[path_tier]}'")
        print(f"  columns needing a running jump: {run_only}")
        print(f"  coins               : {len(level.coins)} total, {len(unreachable_coins)} unreachable {unreachable_coins}")
        print(f"  reward blocks ?/M   : {len(reward_blocks)} total, {len(unreachable_blocks)} never bumpable {unreachable_blocks}")
        print(f"  bricks never bumped : {len(unbumpable_bricks)} (structure only, fine)")
        print(f"  checkpoints         : {level.checkpoints} unreachable {cp_unreachable}")
        print(f"  pits (x, width)     : {pits}")
        print(f"  dead-end surfaces   : {len(traps)} {traps[:12]}")
        print(
            f"  spring jumps        : {len(level.springs)} spring(s) {level.springs}; "
            f"{len(spring_jump_list)} spring-assisted jump(s) {spring_jump_list[:12]}"
        )
        platform_pairs = [[list(a), list(b)] for a, b in level.platforms]
        print(
            f"  moving platforms    : {len(level.platforms)} platform(s) {platform_pairs}; "
            f"platform surfaces {len(platform_nodes)} ({len(reachable_platform_nodes)} reachable); "
            f"platform-dependent jumps {len(platform_jump_list)} {platform_jump_list[:12]}"
        )
        for problem in problems:
            print(f"  LINT {problem}")
    return report


LEVEL_FILE_RE = re.compile(r"^level_(\d+)\.txt$")


def default_level_files() -> list[tuple[Path, str]]:
    """Discover resources/levels/level_<N>.txt (N a positive integer), sorted by number."""
    found: list[tuple[int, str, Path]] = []
    for p in LEVEL_DIR.glob("level_*.txt"):
        m = LEVEL_FILE_RE.match(p.name)
        if not m:
            continue
        n = int(m.group(1))
        if n <= 0:
            continue
        found.append((n, p.name, p))
    found.sort(key=lambda t: (t[0], t[1]))
    return [(p, f"level {n}") for n, _, p in found]


def main() -> int:
    global MAX_JUMP_RISE
    argv = sys.argv[1:]
    json_out = None
    if "--json" in argv:
        i = argv.index("--json")
        json_out = Path(argv[i + 1])
        del argv[i:i + 2]
    constants_path = None
    if "--constants" in argv:
        i = argv.index("--constants")
        if i + 1 >= len(argv):
            print("error: --constants requires a file path", file=sys.stderr)
            return 1
        constants_path = Path(argv[i + 1])
        del argv[i:i + 2]
    files: list[tuple[Path, str]] = []
    if "--file" in argv:
        i = argv.index("--file")
        p = Path(argv[i + 1])
        del argv[i:i + 2]
        files.append((p, p.name))
    for arg in argv:
        if arg.isdigit():
            p = LEVEL_DIR / f"level_{arg}.txt"
            files.append((p, f"level {arg}"))

    try:
        load_constants(constants_path)
    except ConstantsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    env = physics_envelope()
    MAX_JUMP_RISE = env["max_rise_px"]
    print(
        "jump envelope: rise %.1f px (%.2f tiles), airtime %.3f s, walk jump %.0f px (%.2f tiles), run jump %.0f px (%.2f tiles)"
        % (
            env["max_rise_px"], env["max_rise_tiles"], env["airtime_s"],
            env["walk_jump_px"], env["walk_jump_tiles"], env["run_jump_px"], env["run_jump_tiles"],
        )
    )

    if not files:
        files = default_level_files()
    reports = []
    had_lint = False
    for path, label in files:
        for body_height, suffix in ((BODY_H_SMALL, ""), (BODY_H_BIG, " [big]")):
            report = analyse(path, body_height, label=label + suffix)
            reports.append(report)
            if report["lint"]:
                had_lint = True
    if json_out:
        json_out.write_text(json.dumps(reports, indent=2))
        print(f"wrote {json_out}")
    # lint problems (unknown chars, unpaired moving platforms, ...) are hard failures
    return 1 if had_lint else 0


if __name__ == "__main__":
    raise SystemExit(main())
