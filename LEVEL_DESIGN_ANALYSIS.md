# 关卡设计问题分析

> 结论先行：**当前仓库里的两关都无法通关**，而且不是"太难"，是硬阻断。
> 根因分三层：数据层（关卡文件被 tab 污染）、物理层（关卡用了跳不上去的高度）、设计层（没有教学曲线、没有风险回报、垂直空间浪费）。
>
> 本文所有数字都来自两个可复现的工具：
> - `tools/analyze_level.py`：重建运行时碰撞世界，按 `player.gd` 的真实常量做 60Hz 物理模拟，输出可达性图。
> - `tests/physics_probe.tscn`：Godot headless 实测跳跃包络。

## 1. 实测物理事实（关卡设计的"度量衡"）

`godot --headless --fixed-fps 60 --path . tests/physics_probe.tscn` 的输出：

| 项目 | 实测结果 | 设计含义 |
|---|---|---|
| 单跳最大上升 | **230.4 px = 3.60 格** | 任何 ≥4 格（256px）的墙/水管**不可越过** |
| 3 格墙（192px） | 可越过（需要合适起跳点） | 3 格是"有难度但可行"的上限 |
| 4 格墙（256px） | **不可越过** | — |
| 3 格坑（192px） | 步行跳可过 | 安全坑宽 |
| 4 格坑（256px） | **只有助跑跳能过** | 步行跳差 20px |
| 5、6 格坑 | 只有极限助跑跳能过 | 设计上应视为不可用 |
| 空中二段跳 | **存在**（见 §2.3） | 关卡不能依赖它，也不能被它绕过 |

分析器用同一套常量独立算出 230.0px / 3.59 格，与引擎实测一致，所以静态分析结果可信。

## 2. 三层问题

### 2.1 数据层：关卡文件被 tab 污染（最严重）

`gen_levels.py` 用空格生成 20 行 ASCII 地图，`LevelData` 按 `row[x]` **逐字符**索引列。磁盘上的文件里，前导空格被换成了 tab：

```
level_1.txt：99 个 tab    level_2.txt：39 个 tab
```

tab 只占 1 个字符，于是**凡是前面有空白的内容整行左移**（1-1 最多左移 138 列）。引擎实测：

```
MAP 1 row8 coin columns = [3, 4, 5, 47, 77, 78, 79, 129, 130, 131]
设计意图                   = [9, 10, 11, ...]
```

后果（分析器结果）：

| 关卡 | 玩家最远能到 | 可达金币 | 可顶方块 | 可达检查点 |
|---|---|---|---|---|
| 1-1（磁盘版） | **x = 5** | 0 / 19 | 1 / 20 | 0 / 2 |
| 1-2（磁盘版） | **x = 9** | 2 / 14 | 1 / 15 | 0 / 2 |

1-1 的具体情况：出生点 `S` 在 x=3，右边 3 格就是一根 3 格水管，水管正上方又压着砖块和问号块，合成一堵 256px 的墙。玩家开局 5 格就卡死。

这不是设计，是数据事故。`gen_levels.py` 重跑即可得到设计意图版，但它从未被重跑，也没有任何校验拦住 tab。

### 2.2 物理层：即使按设计意图，也通不了关

用 `gen_levels.py` 重新生成（纯空格）后分析：

| 关卡 | 最远能到 | 阻断点 | 说明 |
|---|---|---|---|
| 1-1 | x = 130 | `(131,11)` 的 **4 格水管** | 256px > 230px |
| 1-2 | x = 84 | `(85..88)` 的 4 格坑 + 坑上方 row 11 的三块平台 | 平台在 256px 高处：跳不上；满跳时又正好撞头，钻不过 |

把 1-1 的水管降到 3 格后仍不通关：能到 x=151，接着被 `x=152` 的**下行阶梯**挡住——阶梯最高一级 6 格（384px）正对来路。

不可达内容（设计意图版）：

- 1-1：5 个问号块永远顶不到（`162..166` 的拱形）；3 个金币够不到。
- 1-2：9 个方块、8 个金币、**第 2 个检查点**够不到。

### 2.3 物理层：空中二段跳 bug

`player.gd` 在起跳那一帧之后才刷新 coyote：

```gdscript
_handle_jump(delta)          # 起跳：_coyote = 0
...
if is_on_floor():            # 读的是上一帧 move_and_slide 的结果 → 仍是 true
    _coyote = COYOTE_TIME    # 于是 coyote 又被填满 0.1s
```

实测（`physics_probe`）：起跳后第 3 帧再按一次跳，得到 `vy -363 → -1223` 的**第二次完整起跳**。玩家 83ms 内连按两下跳就能跳 7 格高。

影响：4 格水管、6 格阶梯这些"不可能"的墙实际能被二段跳绕过——也就是说**现在的关卡是靠一个 bug 才能通关的**，而真正的单跳包络（3.6 格）从来没被关卡设计尊重过。

### 2.4 设计层：修好阻断之后仍然不合格

1. **没有教学曲线**。开局 6 格内同时出现 4 格高的方块、7 格高的金币、3 格水管；1-1 和 1-2 的元素表几乎相同。
2. **垂直空间浪费**。20 行里只有 row 7–14 有内容，row 0–6 全空；相机 y 被夹在 460–620，实际可用的是 row 2–14 共 13 行，现在只用了 8 行。
3. **方块高度错位**。所有 row 11（4 格高）的方块只能顶、不能站；所有 row 9/10（5–6 格）的方块连顶都顶不到。看起来像平台的方块没有一块能站。
4. **零风险回报**。金币全在主路径上，没有隐藏区、没有分支；两关合计 33 个金币，"100 金币 +1 命"永远拿不到。
5. **敌人和道具会自己掉坑**。板栗仔 `edge_turn=false`，走到坑边直接掉下去；蘑菇只会往右走且不认悬崖，1-2 的蘑菇会直接掉进 x=63 的坑。
6. **第二个检查点是摆设**。`GameState.set_checkpoint()` 在已有检查点时直接 return，两关各 2 个检查点，只有第一个有效。
7. **1-2 名不副实**。地面高度、元素、节奏与 1-1 一致，只是坑更多，没有"竞技型"该有的垂直变化。
8. **终点阶梯是装饰**。8 格阶梯爬上去之后只是掉下来拿旗。
9. **限时无压力**。208 格按 520px/s 跑完约 26 秒，限时 300 秒。

## 3. 复现方式

```bash
# 跳跃包络实测（引擎内）
godot --headless --fixed-fps 60 --path . tests/physics_probe.tscn

# 关卡静态分析（磁盘上的关卡）
python3 tools/analyze_level.py

# 分析"设计意图版"（重新生成，不写回仓库）
python3 tools/gen_levels.py && python3 tools/analyze_level.py
```

`analyze_level.py` 的判定口径：

- `goal_reachable` = 存在一条只靠"走/落/单跳"从出生点到旗杆的路径；
- `coins_unreachable` / `blocks_unreachable` = 没有任何可达路径能碰到 / 顶到的奖励块（?/M）；
- `traps` = 进得去但出不来、且到不了终点的落脚点（软锁）；
- `hardest technique` = 通关路上必须掌握的最难动作（walk < drop < hop < run-jump < run+coyote）；
- 同时用 100px（小）和 148px（大）两种身高各跑一遍——变大后身高 148px，任何只有 2 格净空的通道都会把大形态卡住。

---

# 附：重做结果（2026-12）

以上是重做前的状态记录。关卡已经按下面的方案重做，工具与测试保留为长期门禁。

## 修掉的问题

| 问题 | 处理 |
|---|---|
| 关卡文件被 tab 污染 | `tools/gen_levels.py` 重新生成（纯空格），写盘后回读校验；`analyze_level.py` 把 tab 列为 lint 错误；`tests/level_data_test.tscn` 断言文件无 tab |
| 4 格水管、6 格下行阶梯、坑上方的 row 11 平台 | 全部重排：新关卡里需要攀爬的高度一律 ≤3 格，水管 ≤3 格，下行阶梯只从高处进入 |
| 空中二段跳 bug | `player.gd` 起跳帧不再回填 coyote（实测 `second_jump=false`，走下边缘后 5 帧内仍可起跳） |
| 第二个检查点不生效 | `GameState.set_checkpoint()` 改为"更靠右的检查点覆盖旧的"；已经过的检查点不再重复触发 |
| 蘑菇 / 板栗仔自己掉坑 | 蘑菇加了悬崖探测并掉头；板栗仔 `edge_turn = true` |
| 金币从来没画在正确位置 | `coin.gd` 在 `_ready()` 里记录的基准 y 是 0，之后每帧把金币拉回 y≈0（屏幕外）。改为首帧锚定，`level.gd` 也在入树前就设好位置；`level_data_test` 断言每枚金币落在地图给它的格子里 |

## 新关卡

**1-1 草原（204 列，教学）**——按"先教一个动作，再让它变难"的顺序排节拍：

1. 平地 + 贴地金币 + 第一个问号块
2. 蘑菇块 + 第一只板栗仔（头顶金币引导起跳）
3. 2 格坑（走跳就能过）
4. 1→2→3 阶梯
5. 2 格水管 → 3 格水管（3 格是可越过的高度上限）
6. 可以站上去的 row 12 砖平台
7. 3 格坑 + 金币弧线
8. 检查点 1
9. 乌龟 + 石台 + 悬在台顶的蘑菇块
10. 砖块走廊 + 两只板栗仔
11. 检查点 2
12. 石台 + 坑、砖平台上的乌龟
13. 第二个坑、水管、敌人组合
14. 5 级阶梯 → 旗杆 → 城堡

**1-2 黄昏（210 列，进阶）**——把 1-1 学过的动作组合起来并提速：

1. 热身：问号块 + 乌龟
2. **第一个 4 格坑**（长跑道 + 金币弧线，按"助跑坑"设计）
3. 砖桥跨 4 格坑，桥上有乌龟
4. 上行阶梯 → 3 格坑 → 从高处落到下行阶梯顶端
5. 检查点 1
6. 三块平台跨 5 格坑
7. 敌人走廊（2 乌龟 + 2 板栗仔），头顶砖块可顶；从平台助跑跳上砖顶有额外一排金币
8. 检查点 2
9. 5 格高塔 → 蘑菇块悬在第 4 级上方 → 从塔顶助跑跳到对面石台（**必须助跑**）
10. 砖桥 + 水管 + 敌人
11. 第二个 4 格坑 + 平台上的乌龟
12. 终点冲刺：水管 → 3 格坑 → 4 格坑 → 阶梯 → 旗杆

## 验证结果

```
level 1   最难动作 hop      52 金币全可达   8 个奖励块全可顶   2 个检查点可达   0 软锁   0 lint
level 1 [大]  同上
level 2   最难动作 run-jump 71 金币全可达   6 个奖励块全可顶   2 个检查点可达   0 软锁   0 lint
level 2 [大]  同上
```

两关合计 123 枚金币，"100 金币 +1 命"第一次成为可达成目标（重做前两关共 33 枚）。

回归测试：`tests/level_data_test.tscn`（当时 34 项，现为 42 项）、`tests/physics_probe.tscn`（跳跃包络 + 二段跳 + coyote + 墙/坑实测），以及原有的 smoke / item / enemy / respawn / death_flow / pause 全部通过。

## 引擎内复验（2026-12，第二轮）

上面所有结论都来自 `tools/analyze_level.py`——一个**独立的物理模型**。模型说"能过"不等于引擎里真能过，所以补了 `tests/level_jump_test.tscn`：启动真实的关卡场景，用真实输入动作驱动真实玩家，把两关 13 个关键跳跃各按"走跳 → 贴边走跳 → 走跳+coyote → 助跑跳 → 贴边助跑跳 → 助跑+coyote"顺序试一遍，报出每个跳跃**真正需要的最低技巧**，并要求它不超过关卡承诺的上限（1-1 走跳，1-2 助跑跳）。

这一轮查出三件事：

| 发现 | 结论 | 处理 |
|---|---|---|
| 1-2 高塔的蘑菇块悬在**塔顶正上方** `(110,6)` | 站在塔顶中间起跳必撞头、掉坑；只有贴着塔顶右沿（身体半悬在边缘上）助跑起跳才能过。分析器把它算成普通 `run-jump`，因为模型允许在平台边缘外侧起跳 | 蘑菇块挪到第 4 级上方 `(109,6)`。现在站在塔顶中间助跑起跳即可（实测起跳点 x=7072，落在 7462,768，即对面石台顶） |
| "4 格坑必须助跑" | 不准确：在坑沿前约 12px 内起跳的走跳也能过，窗口只有 2 帧左右。`physics_probe` 当初只在坑沿前 20px 以外起跳，结论偏保守 | 4 格坑仍按"助跑坑"设计，但 `gen_levels.py` / `README` / 本文件的口径都改成"助跑跳，或贴边走跳" |
| 分析器把"身体已离开平台"的起跳点当成站立起跳 | 技巧档位会报乐观（高塔那条就是） | `analyze_level.py` 现在按起跳瞬间身体是否着地判定 coyote，新增 `walk+coyote` 档；两关结论不变（1-1 `hop`，1-2 `run-jump`） |

复验结果（13 项全部通过，引擎实测的最低技巧）：

```
1-1 第一个 2 格坑        walk        1-2 第一个 4 格坑        walk-edge
1-1 3 格坑               walk        1-2 砖桥（3 格高）       walk
1-1 3 格水管             walk        1-2 阶梯峡谷             walk
1-1 石台顶 → 3 格坑      walk        1-2 水面平台链（5 格坑）  walk
1-1 第二个 3 格坑        walk        1-2 高塔 → 对面石台      run
1-1 终点 5 级阶梯        walk        1-2 第二个 4 格坑        walk-edge
                                      1-2 终点 4 格坑          walk-edge
```

`LEVEL_JUMP checks=13 failures=0`，其余测试（level_data 当时 34 项、smoke / item / enemy / respawn / death_flow / pause）全部 0 失败。

## 第三轮：外部改写与加载器免疫（2026-12）

复验刚结束、验证器开始核对时（09:11:45），两个关卡文件被**外部进程**整体改写：`level_1.txt` / `level_2.txt` 变成 1992 B / 2191 B，各含 **71 / 82 个 tab**。按 tab 宽 4 展开后与生成器输出逐字节相同——内容没变，只是前导空格被转成了 tab。当时机器上只有 VS Code 在运行，我无法确认具体是哪个编辑器动作。

这正是本次重做声称根除的缺陷类别，而它又复发了：在那个状态下 `analyze_level.py` 报 1-2 `goal reachable: False`、最远 x=21、59/71 金币不可达、两个检查点均不可达、2 只敌人悬空；1-1 有 1 枚金币不可达、1 个奖励块顶不到、1 只敌人悬空、大形态 1 处软锁。

根因不在关卡数据，而在**格式本身**：地图按字符索引列，行首空格是数据。此前的修复只做了"检测"（生成器写盘回读校验、分析器 lint、`level_data_test` 断言无 tab），没有任何一层能让游戏在地图被 tab 化之后仍然正确。

| 措施 | 说明 |
|---|---|
| 加载器免疫 | `scripts/resources/level_data.gd` 新增 `parse_text()`：发现 tab 就按 4 宽展开回空格并 `push_warning`（提示用 `tools/gen_levels.py` 重新生成），`load_level()` 改为调用它。tab 版地图现在解析出的网格与原地图逐格相同 |
| 回归测试 | `tests/level_data_test.tscn` 每关新增两项：把地图按编辑器的方式转成 tab（换算结果正好是 71 / 82 个 tab，与外部改写一致），断言它确实含 tab、且解析出的网格与原地图完全相同 |
| 预防 | 新增 `.editorconfig`，把 `resources/levels/*.txt` 固定为空格缩进、关闭行尾空白裁剪 |
| 恢复 | `python3 tools/gen_levels.py` 重新生成：2205 B / 2437 B，0 tab |

仓库里的地图仍然必须是无 tab 的规范形式——`analyze_level.py` 的 lint 与 `level_data_test` 继续拒绝 tab。tab 宽 4 是这次改写实际使用的宽度；若某个编辑器用别的 tab 宽，展开后仍会错位，此时警告会提示重新生成。

改写修复后的复验：分析器两关 × 大小体型全绿（终点可达、0 金币不可达、0 奖励块不可顶、检查点可达、0 软锁、0 lint，1-1 `hop` / 1-2 `run-jump`）；`level_jump_test` 13/13；`level_data_test` 当时 34 项全过；smoke / item / enemy / respawn / death_flow / pause 均 0 失败。

## 第四轮：把空白从格式里去掉（2026-12）

第三轮复验结束不到两小时，两个关卡文件**第三次**被改写（11:46，仍是 71 / 82 个 tab）。第三轮已经写明"根因在格式本身：行首空格是数据"，但采取的措施仍然是检测与兜底，没有动格式，所以同一个缺陷照样复发。

改写来源后来查清了：不是外部编辑器，而是 **Godot 脚本编辑器自己的 `text_editor/behavior/files/convert_indent_on_save`**（默认开启）。它对保存的任何文件生效，不只是脚本，会把每 4 个行首空格换成一个 tab——markdown 也一样（上游 issue [godotengine/godot#86092](https://github.com/godotengine/godot/issues/86092)）。`.editorconfig` 拦不住它。详见 `EDITOR_NOTES.md`。

做法：空格子改写成显式字符 `.`，地图文件不再含任何空白——没有空格、没有 tab、没有行尾空白，每行按满宽写出。编辑器既没有缩进可以转成 tab，也没有行尾空白可以裁掉，这一类改写不再有落点。

| 措施 | 说明 |
|---|---|
| 格式 | `tools/gen_levels.py` 新增 `EMPTY = "."`，`Grid` 用它填充、`render()` 不再 rstrip；`main()` 拒绝写出含空格或 tab 的地图，并回读校验磁盘文件与生成的网格逐字节相同 |
| 加载器 | `scripts/resources/level_data.gd` 的 `parse_text()` 把 `.` 归一化成空格，内存表示与下游代码完全不变；tab 展开保留，作为旧格式地图的兜底 |
| 分析器 | `tools/analyze_level.py` 的 `Level.EMPTY_CHARS = (" ", ".")`；lint 新增"文件含空格"错误 |
| 回归测试 | `tests/level_data_test.tscn` 断言文件既无 tab 也无空格、每行都是满宽，并断言旧格式副本与它的 tab 化副本都解析出同一张网格 |
| 文档 | `.editorconfig` 改为只防编辑器把空白加回来；README 说明新格式与旧格式兼容 |

网格等价性：重新生成的两张地图与 HEAD 逐格相同（`.` 与空格视为同一空格子，按宽度补齐后 0 格差异），文件里空格与 tab 均为 0；`analyze_level.py` 两关 × 大小体型全绿、0 lint。

当前状态（2026-12 末）：`level_data_test` 42 项、全部 11 个 headless 测试 0 失败（level_data / smoke / item / enemy / respawn / mushroom_move / respawn_form / enemy_anim / death_flow / pause / level_jump 13/13）。

残留风险与守卫口径：编辑器仍可能增删字符，而不是只改空白。实测各类的守卫如下。

| 改动 | 运行时网格 | 谁拦住 |
|---|---|---|
| 缩进转 tab | 无缩进可转 | 已消除 |
| 行中或行首插入 tab | 展开后整行右移 | `level_data_test` 无 tab 断言、分析器 lint、加载器告警 |
| 插入前导或行尾空格 | 整行右移或变宽 | `level_data_test` 无空格 + 满宽断言、分析器 lint、加载器"混合格式"告警 |
| 截断某一行 | 该行尾部的东西静默消失 | `level_data_test` 满宽断言、分析器 lint 的行宽检查 |
| 出现图例外的字符 | 多出一个未知格子 | 分析器 lint 的未知字符检查 |
| CRLF 行尾 | 不变（加载器 `rstrip("\r")`） | `level_data_test` 满宽断言（文件已不是生成器输出的原样） |
| UTF-8 BOM | 不变（Godot 解码时剥离） | 不报错；分析器用 `utf-8-sig` 读取，与运行时一致 |

## 第五轮：烘焙为场景（2026-12）

第四轮的格式与守卫解决了改写问题，但制作方式仍停在"写 ASCII 地图"这一层，暴露出三个动机问题：

1. **制作层要手写绝对列号**：所有实体位置都是字符画里的列号，挪一个坑或一根水管要人工数格子、连带改金币弧线和平台，容易错位。
2. **单字符图例没有参数空间**：`?` 块的内容、管道高度、关卡音乐/天空/提示语都无处表达，只能在关卡脚本里硬编码或靠约定。
3. **编辑器里看不到关卡**：Godot 编辑器里打开关卡是一片空场景，关卡内容在运行时按字符现搭，无法可视化检查、拖动或预览。

做法是把**关卡场景变成唯一源**，ASCII 地图降级为导出产物：

```
scenes/levels/level_1.tscn / level_2.tscn   （唯一源，编辑器里直接打开、可视化编辑）
  -> tools/export_level_map.gd              （场景导出为 resources/levels/level_N.txt）
  -> tools/analyze_level.py                 （读导出地图，静态可达性 + lint）
  -> tests/                                 （读导出地图与场景做回归）
```

### 新增工具与契约

| 工具 | 职责 |
|---|---|
| `tools/build_tileset.gd` | 生成外置 TileSet `resources/tiles/terrain_tileset.tres`：tile 64、物理层 layer 1 / mask 0、每格满格碰撞 |
| `tools/bake_level_from_map.gd` | 一次性把地图烘焙成场景；烘焙后回读校验与源地图逐字节一致才落盘 |
| `tools/level_map_export.gd` | `class_name LevelMapExport`，`static func build_text(root) -> Dictionary` 返回 `{ok, text, errors}`，按 `scene_file_path` 识别实体 |
| `tools/export_level_map.gd` | 场景 → 地图；临时文件 + 回读校验 + 原子替换，失败非 0 退出且不落盘 |
| `tools/export_physics_constants.gd` | 导出 `player.gd` 常量到 `resources/levels/physics_constants.json`（16 个键） |
| `tools/check_levels.sh` | 一键门禁，13 步（导出地图 → 分析器 → level_data / level_jump / smoke / item / enemy / respawn / mushroom_move / respawn_form / enemy_anim / death_flow / pause） |

新增资源与场景：`resources/tiles/terrain_tileset.tres`、`resources/levels/physics_constants.json`、`scenes/levels/level_1.tscn`、`scenes/levels/level_2.tscn`（根节点名 `Level`）。已删除 `tools/gen_levels.py` 与 `scenes/levels/level.tscn`。

场景结构：根节点 `Level` 带导出属性 `music`、`sky_top`、`sky_bottom`、`background_tint`、`intro_message`、`map_size`（单位：格）；`Terrain` 是引用外置 TileSet 的 `TileMapLayer`；`Entities` 下是烘焙好的实体；出生点是根节点子节点 `Start`（`Marker2D`）。

### 运行时变化

- `scripts/levels/level.gd` 现在 `class_name Level`，有 `const DEATH_Y := 1500.0` 与上述根节点导出属性；运行时不再引用 `LevelData`、不再建 TileSet、不再按字符生成实体。
- 出生点来自根节点子节点 `Start`；检查点复活取 `checkpoints` 组里 x 最接近 `GameState.checkpoint_x` 的节点，找不到时用向下射线找 layer 1 第一个表面。
- 相机边界 = `map_size × 64`（不能用 `get_used_rect()`，否则 `limit_bottom` 变小会改变纵向夹取）。
- `GameState.LEVEL_SCENE` 常量已删除，改为 `GameState.level_scene_path(index)`（越界回退到 1）。
- `scripts/resources/level_data.gd` 保留（常量 + 解析），只供工具与测试使用。
- `scripts/ui/pause_menu.gd` 改用 `level_scene_path()`。

### 分析器与测试

- `tools/analyze_level.py` 不再硬编码物理/几何常量，改为读 `resources/levels/physics_constants.json`（可用 `--constants <path>` 覆盖）；文件缺失、缺键或值非数字会报错并以非 0 退出。
- `tests/level_data_test.gd` 新增两项：① parity——把烘焙场景（未加入场景树的实例）重新导出，必须与已提交的地图文件逐字节相等；② 常量一致性——`physics_constants.json` 的 16 个键必须与 `Player.*`、`LevelData.TILE_SIZE`/`GROUND_ROW`、`Level.DEATH_Y` 相等。
- 其余测试与调试脚本改用 `GameState.level_scene_path()` 加载关卡；`tests/respawn_monitor.gd` 改为直接用 `LevelData` 读地图。

### 验证结果

- `tools/check_levels.sh` 13 步全过，输出 `LEVEL GATE OK`。
- 导出结果与改造前地图逐字节相同（`level_1.txt` 4100 字节、`level_2.txt` 4220 字节，sha256 未变）。
- 分析器：1-1 最难动作 `hop`、1-2 `run-jump`；两关 × 大小体型终点可达、0 金币不可达、0 奖励块不可顶、2 个检查点可达、0 软锁、0 lint。
- `tests/level_jump_test.tscn` 13/13；`tests/level_data_test.tscn` 0 失败；其余 headless 测试 0 失败。

### 遗留限制

1. `.tscn` 里 TileMapLayer 的格子数据是二进制块，`git diff` 不可读、冲突难合；可读的 diff 靠导出的 `.txt`，所以**改场景后必须重新导出并与场景一起提交**。
2. 导出器对图例表达不了的东西硬失败：未知节点类型、实体不在格点、格子冲突、管道不在地面行或高度不在 1..3、`ItemBlock.content` 不在 {coin, mushroom}、Start/Goal/Castle 数量不为 1。要加新元素或新参数，得同时改导出器、分析器与关卡脚本。
3. 管道高度由 `pipe.gd` 在运行时 `_ready()` 应用（脚本不是 `@tool`），所以在编辑器里看到的管道是默认高度，运行时才正确。
4. 全新检出的工作区需要先跑一次 `godot --headless --path . --import`，否则全局类（`Level`、`LevelMapExport`）解析不到。
5. 分析器常量来自 JSON 导出，改 `player.gd` 后仍需人工记得重新导出（`level_data_test` 会拦住不一致）。

## 第六轮：双向同步 + 新元素 + 三关内容（2026-12）

> 本节记录多 Agent 改造的收尾阶段（Phase 4）。前五轮建立的门禁（分析器、`level_data_test`、`level_jump_test`）仍然是长期门禁；这一轮把“关卡场景作唯一源、ASCII 只是导出产物”改成**两侧都认的双向同步**，并补上第三关与一批新元素。

### 动机

第五轮把场景变成唯一源后，制作上仍有摩擦：

1. **ASCII 地图不能直接改**：地图是导出产物，想调一个坑或一排金币也必须开编辑器改 `.tscn`；而 `.tscn` 的 TileMapLayer 格子数据是二进制块，`git diff` 不可读、冲突难合。
2. **加一关要改代码**：关卡数量、关卡路径与测试列表写死在若干脚本里，新增 1-3 需要到处改常量与列表。
3. **图例没有参数空间**：单字符地图表达不了 1UP 块、无敌星块、隐藏砖、多金币砖、弹簧、尖刺、移动平台、飞行 / 跳跃敌人；`ItemBlock.content` 也停在 coin / mushroom 两种。
4. **测试的隐含假设**：`death_flow_monitor.gd` 写死“第 2 关是最后一关”，`enemy_test.gd` 把“第一个带 `player_contact` 的节点”当敌人（尖刺出现后会误选）。

### 做法

**双向同步**：`tools/sync_levels.gd` 读 `resources/levels/sync_state.json`（记录上一次同步时地图与场景文件字节的 sha256，**要提交**），对每个自动发现的关卡判定：

| 两侧状态 | 动作 |
|---|---|
| 两侧都没变 | `up-to-date`，跳过 |
| 只有地图变 | 烘焙（地图覆盖场景） |
| 只有场景变 | 导出（场景覆盖地图） |
| 两侧都变 | 报 `CONFLICT`、打印行列级差异（差异行 / 格计数 + 前 10 个不同格）、非 0 退出；需 `--prefer map` 或 `--prefer scene` 明确胜方 |
| 没有状态记录 | 以 ASCII 为准（烘焙） |
| 只有一侧 | 补另一侧：只有地图 → 烘焙；只有场景 → 导出 |

`--verify` 不写任何文件，只把场景实例化（不入场景树，不跑 `_ready()`）后导出到内存，与地图逐字节比对，`tools/check_levels.sh` 第 1 步使用它。

**自动发现**：`tools/level_map_export.gd` 扫描 `scenes/levels/level_<N>.tscn` 与 `resources/levels/level_<N>.txt` 取并集；`GameState.LEVEL_COUNT` 启动时扫描场景目录；`LevelData.level_indices()` 扫描地图目录；`analyze_level.py` 的默认列表扫描 `level_<N>.txt`；`level_data_test` 用同一套并集发现关卡；`check_levels.sh` 不写死关卡号。**加一关 = 放一个 `level_N.txt` + 跑一次同步，不需要改任何代码**（Phase 3 新增 1-3 时 `tools/` 与 `scripts/` 零改动）。

**表现属性留在场景侧**：`music` / `sky_top` / `sky_bottom` / `background_tint` / `intro_message` 不进入 ASCII；烘焙已有场景时保留旧场景的这五个属性，新场景用默认值；`map_size` 由地图推导。

**图例扩展（单字符，参数靠位置）**：新增方块 / 机关 / 敌人字符——`1`（1UP 块）、`*`（无敌星块）、`h`（隐藏砖：content coin + hidden）、`o`（多金币砖，可顶 10 次）、`w`（弹簧，`SPRING_VELOCITY = -1900`）、`n`（尖刺）、`m` + `>`（移动平台起点 + 终点标记；同行右侧最近的 `>`，否则同列下方最近的 `>`，终点格必须为空）、`L`（飞行敌人）、`J`（跳跃敌人）。完整图例见 `README.md`。

**物理常量**：`resources/levels/physics_constants.json` 从 16 个键扩到 **17 个键**，新增 `spring_velocity`（来自 `scripts/blocks/spring.gd` 的 `SPRING_VELOCITY = -1900`），由 `tools/export_physics_constants.gd` 导出；分析器与 `level_data_test` 都读它 / 校验它（`level_data_test` 用常量表校验 16 键，并单独把 `spring_velocity` 与 `spring.gd` 比对）。

### 工具契约

| 工具 | 职责 |
|---|---|
| `tools/sync_levels.gd` | 双向同步入口：自动发现关卡、读 `sync_state.json`、按上述规则烘焙 / 导出 / 报冲突；`--verify` 只读比对 |
| `resources/levels/sync_state.json` | 同步状态：`{ "<N>": { "map_sha256", "scene_sha256" } }`，记录两侧文件字节的 sha256，**必须提交** |
| `tools/bake_level_from_map.gd` | 地图 → 场景；保留旧场景五个表现属性，`map_size` 由地图推导；回读导出必须逐字节复现源地图 |
| `tools/export_level_map.gd` + `tools/level_map_export.gd` | 场景 → 地图；临时文件 + 回读校验 + 原子替换，失败非 0 退出且不落盘；实体按 `scene_file_path` 识别 |
| 导出器硬失败条件 | 未知节点类型 / 字符、实体不在格点、格子冲突、管道不在地面行或高度不在 1..3、`content` 不在 `{coin, mushroom, one_up, star}`、`S` / `F` / `T` 数量不为 1、移动平台缺终点或终点被占 / 配对不符 |
| `tools/analyze_level.py` | 读 17 键 `physics_constants.json`；重建碰撞世界时加入弹簧、尖刺、隐藏砖、移动平台路径；自动发现三关；报 `spring jumps` 与 `platform-dependent jumps` |
| `tools/check_levels.sh` | 14 步门禁：① `sync --verify` ② 分析器 ③ `level_data_test` ④ `level_jump_test` ⑤ smoke ⑥ item ⑦ enemy ⑧ respawn ⑨ mushroom_move ⑩ respawn_form ⑪ enemy_anim ⑫ death_flow ⑬ pause ⑭ `elements_test`；全过输出 `LEVEL GATE OK` |

新增场景 / 脚本：`scenes/blocks/spring.tscn`、`spike.tscn`、`moving_platform.tscn`、`coin_brick.tscn`；`scenes/entities/flyer.tscn`、`hopper.tscn`；对应 `scripts/blocks/` 与 `scripts/entities/` 脚本；`resources/levels/level_3.txt`、`scenes/levels/level_3.tscn`。

### 运行时变化

- 弹簧 `spring.gd`：`StaticBody2D`，`SPRING_VELOCITY = -1900`，玩家落到 / 站到顶部且不是上升状态时弹起（带压板补间和音效）。
- 尖刺 `spike.gd`：`StaticBody2D`，不是实体碰撞，接触按敌人接触规则受伤（大形态缩小、小形态死亡）。
- 移动平台 `moving_platform.gd`：`AnimatableBody2D`，`@export var target_offset: Vector2`，碰撞体 64×16，速度 96 px/s，两端各停 0.4 s，会带着玩家移动。
- 多金币砖 `coin_brick.gd`：`MAX_COINS = 10`，每次从下方顶给 1 枚金币，10 次后变成空砖。
- 飞行敌人 `flyer.gd` 与跳跃敌人 `hopper.gd`：都继承 `EnemyBase`，可被踩死；飞行敌人水平巡逻 + 正弦上下浮动、撞墙 / 关卡边缘折返；跳跃敌人每 1.2 s 跳一次（`JUMP_VELOCITY = -900`）。
- `item_block.gd`：`content` 扩展为 coin / mushroom / one_up / star，并新增隐藏砖能力。**`CanvasItem` 原生已有同名 `hidden` 信号，脚本不能声明同名成员**，所以 `hidden` 通过 `_get_property_list` / `_get` / `_set` 暴露为动态属性（检查器可见、`.tscn` 存为 `hidden = true`）；访问必须用 `get("hidden")` / `set("hidden", ...)`，不能写 `node.hidden`。隐藏砖出现前无碰撞、不可站，从下方顶才出现并给出 content。
- 玩家 `player.gd`：新增无敌星状态（`star_active`，`STAR_TIME = 8.0`）；无敌期间侧碰消灭敌人且仍可踩敌。
- `GameState`：`LEVEL_COUNT` 从写死常量改为启动时扫描 `scenes/levels/level_<N>.tscn` 得到的最高编号（`_scan_level_count()`）。

### 分析器与测试变化

- 分析器三关 × 大小体型全部通过：终点可达、0 金币不可达、0 奖励块不可顶、检查点可达、0 软锁、0 lint。最难动作：1-1 `hop`，1-2 `run-jump`，1-3 `run-jump`。
- 分析器把移动平台路径的每一格都当作可站立面，因此 `platform-dependent jumps` 只是**乐观**统计（1-1 大小形态均 88 处；1-3 小形态 219 处、大形态 217 处），真实可用性靠引擎用例复核。
- `tests/level_jump_test.tscn` 从 13 例扩到 **32 例 0 失败**：原 13 例 + 1-1 / 1-2 各 5 例 + 1-3 9 例。
- 新增 `tests/elements_test.tscn`（**79 项 0 失败**）：每个用例在代码里搭一次性竞技场，不加载发布关卡，覆盖新场景加载、弹簧、尖刺、移动平台、隐藏砖、多金币砖、1UP 块、无敌星、飞行敌人、跳跃敌人。
- `tests/level_data_test.gd` 随图例更新：`KNOWN_CHARS = "XD=B?M1*hboPwmn>GKLCJSHFT"`，新增新图例解析样例（`1` / `*` / `h` / `o` / `w` / `n` / `m` / `>` / `L` / `J`）、`spring_velocity` 与 `spring.gd` 的一致性校验，关卡发现改为场景 + 地图并集。
- 修掉两个脆弱测试：
  - `tests/death_flow_monitor.gd` 原本写死“第 2 关是最后一关”，加第 3 关后通关不再进入胜利画面；改为 `GameState.level_index = GameState.LEVEL_COUNT` 后再调用 `level_complete()`。
  - `tests/enemy_test.gd` 原本取“第一个带 `player_contact` 的节点”当敌人，而尖刺也有 `player_contact`，1-1 加尖刺后会误选；改为只在 `enemies` 组里选，并优先 `goomba.tscn`。

### 三关现状（分析器实测）

| 关卡 | 尺寸 | 最难动作 | 金币 | 奖励块（`?M1*oh`） | 检查点 | 软锁 | lint |
|---|---|---|---|---|---|---|---|
| 1-1 草原（教学） | 282×20 | `hop` | 85 全可达 | 11 全可顶 | 2 可达 | 0 | 0 |
| 1-2 黄昏（助跑） | 292×20 | `run-jump` | 106 全可达 | 11 全可顶 | 2 可达 | 0 | 0 |
| 1-3 综合（综合关） | 288×20 | `run-jump` | 85 全可达 | 10 全可顶 | 2 可达 | 0 | 0 |

1-1：隐藏砖惊喜、弹簧 → 秘密高台、移动平台浅坑、可选高路上的 2 枚尖刺。1-2：弹簧 → 助跑高台、5 格无底坑、地面尖刺、1UP 秘密区。1-3：全部新元素——飞行 / 跳跃敌人、无敌星 + 敌人堆、弹簧 + 移动平台组合、6 格坑终局考核。三关合计 276 枚金币。

### 验证结果

- `tools/check_levels.sh` 14 步全绿，输出 `LEVEL GATE OK`（含第 1 步 `sync --verify` 三关逐字节一致）。
- 分析器 `python3 tools/analyze_level.py` 退出码 0，三关 × 大小体型全部通过（见上表）。
- `tests/level_jump_test.tscn` 32 例 0 失败；`tests/elements_test.tscn` 79 项 0 失败；其余 headless 测试 0 失败。

### 遗留限制

1. 分析器把移动平台路径的每一格都当作可站立面（偏乐观），真实平台只有 64×16 宽、速度 96 px/s、两端各停 0.4 s；报告里的 `platform-dependent jumps` 必须用 `level_jump_test` 的真实引擎用例复核。
2. 分析器不建模敌人（现有板栗仔 / 乌龟也一样），敌人堆、无敌星、飞行 / 跳跃敌人的公平性没有自动化验证。
3. 全程 headless，没有做编辑器 GUI 目视检查；管道高度由 `pipe.gd` 在运行时 `_ready()` 应用（不是 `@tool`），编辑器里看到的是默认高度。
4. 1-1 高路上的两枚尖刺上方各加了一块 `=` 顶板，是为了绕开旧的 `enemy_test` 选取逻辑（现已修好），属于可以后续清理的遗留设计。
5. Godot“保存时转换缩进”在本轮又触发过（`README.md` 12 处、`ART_SPEC.md` 9 处行首空格变 tab，`ui_theme.tres` 被重存），均已修复；把 `.md` / `.txt` 留在 Godot 脚本编辑器里打开就可能被改坏。
6. 全新检出需要先跑一次 `godot --headless --path . --import`，否则全局类（`Level`、`LevelMapExport`、`LevelData` 等）解析不到。
7. `ItemBlock.hidden` 是动态属性，必须 `get("hidden")` / `set("hidden", ...)` 访问，不能写 `node.hidden`（`CanvasItem` 已有同名信号）。
8. `.tscn` 的 TileMapLayer 格子数据仍是二进制块，`git diff` 不可读；可读的 diff 靠 `.txt`，改任一侧后要跑同步并把地图、场景与 `sync_state.json` 一起提交。
9. 分析器常量来自 JSON 导出，改 `player.gd` / `spring.gd` 后仍需重新导出（`level_data_test` 会拦住不一致）。

