#!/usr/bin/env python3
"""Generates the ASCII level maps used by res://scenes/levels/level.tscn.

Legend (see scripts/resources/level_data.gd):
  . empty       X ground(grass top)   D dirt   B brick tile   = stone tile
  ? coin block  M mushroom block      b breakable brick block
  P pipe        G goomba   K koopa    C coin   S player start
  F goal        H checkpoint          T castle
Ground surface is row 15; rows 16-19 are dirt. Level is 20 rows tall, 64px tiles.

Design rules (all measured with tests/physics_probe.tscn and enforced by
tools/analyze_level.py):
  * a single jump rises 230 px = 3.6 tiles, so anything the player has to climb
    is at most 3 tiles high; 4 tiles is impossible;
  * a pit of 3 tiles is cleared by a walking jump; a 4 tile pit is cleared by a
    running jump, or by a walk jump taken off within ~12 px of the edge (measured
    in tests/level_jump_test.tscn: a ~2 frame window), so it is used as a
    "needs a run-up" beat; 5+ is out of reach;
  * a block at row 11 leaves 3 tiles of headroom (both player sizes fit under
    it) and can be bumped but never stood on; a block at row 12 leaves 2 tiles
    (the big player has to jump over it) and can be stood on;
  * pipes are 2 columns wide and at most 3 tiles tall;
  * a descending staircase may only be entered from the top, so it is always
    placed behind a platform or a pit that the player reaches from above;
  * nothing may hang over the spot a jump has to start from: a block above the
    take-off surface turns the jump into a head bump.

Every level is written as a chain of teaching beats. Each beat function takes
the grid and the first free column and returns the next free column, so the
layout can be read and edited without counting columns by hand.
"""
from pathlib import Path

ROWS = 20
GROUND_ROW = 15
OUT = Path(__file__).resolve().parent.parent / "resources" / "levels"

# An empty cell is written as an explicit character, never as a space. The game
# indexes columns by character, so a row that starts with whitespace is one
# editor's "convert indentation to tabs" away from silently moving every object
# in the level, and a row that ends with whitespace is one "trim trailing
# whitespace" away from being shortened. A map with no whitespace at all gives
# an editor nothing to mangle.
EMPTY = "."


class Grid:
    def __init__(self, width: int) -> None:
        self.width = width
        self.rows = [[EMPTY] * width for _ in range(ROWS)]

    # --- primitives ---------------------------------------------------------
    def put(self, x: int, y: int, ch: str) -> None:
        if not (0 <= x < self.width and 0 <= y < ROWS):
            raise ValueError(f"({x},{y}) is outside the {self.width}x{ROWS} map")
        if self.rows[y][x] != EMPTY:
            raise ValueError(f"({x},{y}) already holds {self.rows[y][x]!r}, cannot place {ch!r}")
        self.rows[y][x] = ch

    def ground(self, x0: int, x1: int) -> None:
        for x in range(max(0, x0), min(self.width, x1)):
            self.rows[GROUND_ROW][x] = "X"
            for y in range(GROUND_ROW + 1, ROWS):
                self.rows[y][x] = "D"

    def pit(self, x0: int, x1: int) -> None:
        for x in range(x0, x1):
            for y in range(GROUND_ROW, ROWS):
                self.rows[y][x] = EMPTY

    # --- entities -----------------------------------------------------------
    def start(self, x: int) -> None:
        self.put(x, GROUND_ROW - 1, "S")

    def block(self, x: int, row: int, kind: str = "?") -> None:
        self.put(x, row, kind)

    def block_row(self, x: int, row: int, pattern: str) -> None:
        for i, ch in enumerate(pattern):
            if ch not in (" ", EMPTY):
                self.block(x + i, row, ch)

    def pipe(self, x: int, height: int) -> None:
        """2-wide pipe; the sprite covers columns x and x+1."""
        if height > 3:
            raise ValueError("a pipe taller than 3 tiles cannot be jumped over")
        top = GROUND_ROW - height
        for column in (x, x + 1):
            for y in range(top, GROUND_ROW):
                if self.rows[y][column] != EMPTY:
                    raise ValueError(f"pipe at ({x},{top}) overlaps {self.rows[y][column]!r} at ({column},{y})")
        self.put(x, top, "P")

    def stairs(self, x: int, heights: list[int]) -> int:
        for i, h in enumerate(heights):
            for y in range(GROUND_ROW - h, GROUND_ROW):
                self.put(x + i, y, "=")
        return x + len(heights)

    def coin(self, x: int, row: int) -> None:
        self.put(x, row, "C")

    def coin_row(self, x: int, row: int, count: int) -> None:
        for i in range(count):
            self.coin(x + i, row)

    def coin_arc(self, x: int, row: int, count: int) -> None:
        """A shallow arc that traces a jump: up, flat, down."""
        for i in range(count):
            offset = 0
            if i == 0 or i == count - 1:
                offset = 1
            self.coin(x + i, row + offset)

    def enemy(self, x: int, kind: str = "G", row: int = GROUND_ROW - 1) -> None:
        self.put(x, row, kind)

    def checkpoint(self, x: int) -> None:
        self.put(x, GROUND_ROW - 1, "H")

    def goal(self, x: int) -> None:
        self.put(x, GROUND_ROW - 1, "F")

    def castle(self, x: int) -> None:
        self.put(x, GROUND_ROW - 1, "T")

    # --- output -------------------------------------------------------------
    def render(self) -> str:
        # Every row is written at full width. There is nothing to rstrip: an
        # empty cell is EMPTY, so no row has trailing whitespace either.
        return "\n".join("".join(row) for row in self.rows) + "\n"


# ---------------------------------------------------------------------------
# 1-1  草原：教学关
# ---------------------------------------------------------------------------
def build_level_1() -> Grid:
    g = Grid(204)
    g.ground(0, g.width)

    # A. 走与吃：平地上先给三枚贴地金币，再给一个顶得着的问号块
    g.start(3)
    g.coin_row(8, 13, 3)
    g.block(13, 11, "?")

    # B. 蘑菇与第一只板栗仔：蘑菇块后面留出空地，敌人头顶有金币引导起跳
    g.block(18, 11, "M")
    g.coin_row(22, 12, 3)
    g.enemy(25, "G")

    # C. 第一个坑：2 格宽，走跳就能过，坑上方两枚金币标出落点
    g.pit(30, 32)
    g.coin_row(30, 12, 2)

    # D. 台阶：1→2→3，每级 1 格，阶梯上方三枚金币
    g.stairs(36, [1, 2, 3])
    g.coin_row(36, 10, 3)

    # E. 水管：先 2 格再 3 格，3 格是玩家能越过的上限
    g.pipe(44, 2)
    g.coin_row(44, 12, 2)
    g.pipe(50, 3)
    g.coin_row(50, 11, 2)

    # F. 可以站上去的砖平台：row 12（3 格高），平台上有金币；平台下只给小形态走
    g.block_row(58, 12, "bbbbb")
    g.coin_row(58, 10, 5)
    g.block(64, 11, "?")

    # G. 3 格坑 + 金币弧线：走跳刚好够，弧线画出抛物线
    g.pit(70, 73)
    g.coin_arc(70, 11, 3)

    # H. 第一个检查点
    g.checkpoint(78)

    # I. 乌龟与石台：石台 3 格高，蘑菇块悬在台顶正上方 3 格
    g.enemy(84, "K")
    g.stairs(88, [1, 2, 3])
    g.block(90, 8, "M")
    g.coin_row(88, 10, 3)
    g.pit(92, 94)

    # J. 砖块走廊：头顶一排砖块可以顶，下面两只板栗仔
    g.block_row(98, 11, "b?b?b")
    g.coin_row(98, 13, 5)
    g.enemy(101, "G")
    g.enemy(106, "G")

    # K. 第二个检查点
    g.checkpoint(112)

    # L. 石台 + 坑：从 3 格高的台顶跳过一个 3 格坑，落点有金币
    g.stairs(118, [1, 2, 3])
    g.pit(122, 125)
    g.coin_arc(122, 9, 3)
    g.block(128, 11, "?")

    # M. 砖平台上的乌龟：平台上站着一只乌龟，平台前的地面上一排金币
    g.block_row(134, 12, "bbbb")
    g.coin_row(134, 10, 4)
    g.enemy(136, "K", row=11)
    g.coin_row(130, 13, 4)

    # N. 第二个坑、水管与敌人组合
    g.pit(144, 147)
    g.coin_arc(144, 11, 3)
    g.pipe(152, 3)
    g.coin_row(152, 11, 2)
    g.enemy(158, "G")
    g.enemy(161, "G")
    g.block(165, 11, "M")

    # O. 终点：上行阶梯 → 旗杆 → 城堡
    g.stairs(172, [1, 2, 3, 4, 5])
    g.coin_row(172, 9, 5)
    g.goal(182)
    g.castle(188)
    return g


# ---------------------------------------------------------------------------
# 1-2  黄昏：进阶关
# ---------------------------------------------------------------------------
def build_level_2() -> Grid:
    g = Grid(210)
    g.ground(0, g.width)

    # A. 热身：问号块 + 一只乌龟
    g.start(3)
    g.block_row(8, 11, "b?b")
    g.coin_row(8, 13, 3)
    g.enemy(14, "K")

    # B. 助跑坑：长跑道之后是 4 格坑，只有助跑跳能过；金币弧线标出抛物线
    g.pit(22, 26)
    g.coin_arc(22, 10, 4)
    g.block(30, 11, "?")

    # C. 砖桥跨 4 格坑：桥比坑两端各长一格，桥上有乌龟，掉下去就是坑
    g.pit(36, 40)
    g.block_row(35, 12, "bbbbbb")
    g.coin_row(35, 10, 6)
    g.enemy(38, "K", row=11)

    # D. 阶梯峡谷：上行到 3 格 → 3 格坑 → 从高处落到下行阶梯的顶端
    g.stairs(46, [1, 2, 3])
    g.pit(50, 53)
    g.coin_arc(50, 9, 3)
    g.stairs(53, [3, 2, 1])
    g.coin_row(53, 10, 3)

    # E. 第一个检查点
    g.checkpoint(60)

    # F. 水面平台：连续三块平台跨过 5 格坑，每块平台上有金币
    g.pit(66, 71)
    g.block_row(66, 12, "bb")
    g.coin_row(66, 10, 2)
    g.block_row(69, 12, "bb")
    g.coin_row(69, 10, 2)
    g.block_row(72, 12, "bb")
    g.coin_row(72, 10, 2)

    # G. 敌人走廊：长平地上两只乌龟加两只板栗仔，头顶一排砖块可以顶；
    #    从水面平台助跑跳上砖块顶，可以拿到上面的一排金币（可选的高空路线）
    g.block_row(80, 11, "b?bb?b")
    g.coin_row(80, 13, 6)
    g.coin_row(80, 9, 6)
    g.enemy(82, "K")
    g.enemy(86, "G")
    g.enemy(90, "K")
    g.enemy(94, "G")

    # H. 第二个检查点
    g.checkpoint(100)

    # I. 高塔：5 格高的塔（每级 1 格），蘑菇块悬在第 4 级上方 —— 不能悬在塔顶正上方：
    #    那样从塔顶起跳会撞头，跳跃只剩"走出边缘再按跳"一条路（实测需要 run+coyote）
    g.stairs(106, [1, 2, 3, 4, 5])
    g.block(109, 6, "M")
    g.coin_row(106, 7, 5)
    g.pit(112, 116)
    g.stairs(116, [3, 2, 1])
    g.coin_row(116, 10, 3)

    # J. 砖桥 + 水管 + 敌人
    g.pit(124, 127)
    g.block_row(123, 12, "bbbbb")
    g.coin_row(123, 10, 5)
    g.pipe(132, 3)
    g.coin_row(132, 11, 2)
    g.enemy(138, "G")
    g.enemy(141, "K")
    g.block(145, 11, "?")

    # K. 第二个助跑坑 + 砖平台上的乌龟
    g.pit(150, 154)
    g.coin_arc(150, 10, 4)
    g.block_row(156, 12, "bbb")
    g.coin_row(156, 10, 3)
    g.enemy(157, "K", row=11)

    # L. 终点冲刺：3 格水管 → 3 格坑 → 4 格坑 → 阶梯 → 旗杆
    g.pipe(164, 3)
    g.pit(169, 172)
    g.coin_row(169, 12, 3)
    g.pit(176, 180)
    g.coin_arc(176, 10, 4)
    g.stairs(184, [1, 2, 3, 4, 5])
    g.coin_row(184, 9, 5)
    g.goal(194)
    g.castle(200)
    return g


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, grid in (("level_1", build_level_1()), ("level_2", build_level_2())):
        text = grid.render()
        if "\t" in text:
            raise SystemExit(f"{name}: refusing to write a map containing tabs")
        if " " in text:
            raise SystemExit(f"{name}: refusing to write a map containing spaces")
        path = OUT / f"{name}.txt"
        path.write_text(text)
        # the game indexes columns by character, so the file on disk has to be
        # byte-for-byte the generated grid: no editor may reformat it
        written = path.read_text()
        if written != text or "\t" in written or " " in written:
            raise SystemExit(f"{name}: the file on disk does not match the generated map")
        print(f"{name}: {len(text.splitlines())} rows, width {grid.width}, {len(text)} bytes")


if __name__ == "__main__":
    main()
