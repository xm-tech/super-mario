# Super Mario: Pixel Adventure

用 **Godot 4.8** 复刻的横版超级马里奥风格平台游戏。1920×1080 设计分辨率、像素美术、chiptune 音乐，包含两关、金币/砖块/道具、板栗仔与乌龟、检查点、旗杆结算和完整菜单流程。

![Level 1](art/captures/capture_l1_start.png)

![行走循环](art/captures/hero/walk_8f.gif)

| | |
|---|---|
| ![Level 2](art/captures/capture_l2_goal_area.png) | ![Title](art/captures/ui_main_menu.png) |

## 运行

- 引擎：Godot **4.8**（`config_version=5`，GL Compatibility 渲染器）。
- 直接运行：

```bash
godot --path .
# macOS
/Applications/Godot.app/Contents/MacOS/Godot --path .
```

- 主场景：`scenes/ui/main_menu.tscn`。窗口默认 1280×720 缩放显示，内部渲染分辨率为 **1920×1080**（`display/window/size/viewport_width/height`），可在项目设置或窗口设置里全屏。
- 首轮启动建议先 `--import` 让 Godot 导入 `assets/` 下的 PNG/WAV：

```bash
godot --headless --path . --import
```

## 导出（macOS）

仓库里不包含导出产物（`build/` 在 `.gitignore` 里）。要得到可直接运行的应用，自己导出：

```bash
godot --headless --path . --export-release "macOS" build/SuperMarioPixelAdventure.zip
```

解压后打开 `Super Mario- Pixel Adventure.app`；未签名的构建若被 Gatekeeper 拦截，右键 → 打开。也可以用 `./run.sh` 直接从源码启动。

## 操作

| 动作 | 按键 |
|---|---|
| 移动 | `A` / `D` 或 `←` / `→` |
| 跳跃 | `Space` / `Z` / `W` / `↑` |
| 加速跑 | `Shift` / `X` |
| 重开本关 | `R` |
| 暂停菜单 | `Esc` / `P` |

暂停菜单支持继续、重开本关、回到标题；标题、游戏结束、通关界面均可用键盘或鼠标操作。

## 玩法内容

- **1-1 草原**（204 列，教学）：按"先教一个动作、再让它变难"排节拍——贴地金币与问号块 → 蘑菇与第一只板栗仔 → 2 格坑 → 1→2→3 阶梯 → 2 格/3 格水管 → 可站上去的砖平台 → 3 格坑 → 石台与悬空蘑菇块 → 砖块走廊 → 5 级阶梯与旗杆。**全程不需要助跑**。
- **1-2 黄昏**（210 列，进阶）：把 1-1 学过的动作组合提速——**4 格助跑坑**、跨坑砖桥与桥上的乌龟、阶梯峡谷、三块平台跨 5 格坑、敌人走廊、5 格高塔（塔顶必须助跑跳到对面石台）、终点冲刺。**必须掌握助跑跳**。通关后进入 COURSE CLEAR。
- 生命 3 条，死亡扣命并从检查点复活；时间 300 秒；金币 100 枚 +1 命（两关合计 123 枚，可达成）；大/小形态、受伤缩小、无敌闪烁、踩敌反弹、顶砖/破砖、旗杆按剩余时间加分。
- 最高分写入 `user://save.cfg`，标题/结算界面显示。

## 关卡设计门禁

关卡是 `resources/levels/level_*.txt` 的 20 行 ASCII 地图，由 `tools/gen_levels.py` 生成。改关卡后必须过这几道检查：

```bash
python3 tools/gen_levels.py        # 重新生成（写盘后会回读校验，拒绝空格与 tab）
python3 tools/analyze_level.py     # 静态可达性 + 设计 lint，必须全部通过
godot --headless --fixed-fps 60 --path . tests/level_data_test.tscn   # 地图/实体落位回归
godot --headless --fixed-fps 60 --path . tests/level_jump_test.tscn   # 关键跳跃在真实引擎里重放
```

`analyze_level.py` 用 `player.gd` 的真实常量做 60Hz 物理模拟，重建运行时碰撞世界（地块、?/M/b 方块、水管），对**小形态（100px）和大形态（148px）各跑一遍**，要求：终点可达、所有金币可吃、所有 ?/M 奖励块可顶、两个检查点可达、没有"进得去出不来"的软锁、无 lint 问题。它还会报出通关必须掌握的最难动作；起跳时身体已经悬空的跳跃会被单独记成 `walk+coyote` / `run+coyote`，不会混进普通跳跃里。

`tests/level_jump_test.tscn` 补分析器的盲区：分析器是独立物理模型，而模型允许在平台边缘外侧起跳，容易把"必须走出边缘再按跳"当成普通跳跃。这个测试启动**真实关卡场景 + 真实玩家 + 真实输入**，把两关 13 个关键跳跃各按"走跳 → 贴边走跳 → 走跳+coyote → 助跑跳 → 贴边助跑跳 → 助跑+coyote"试一遍，报出每个跳跃真正需要的最低技巧，并要求它不超过关卡承诺的上限（1-1 为走跳，1-2 为助跑跳）。1-2 高塔的蘑菇块原本悬在塔顶正上方，就是这个测试发现的。

地图按字符索引列，**空格子写成显式字符 `.`，整张地图不含任何空白**：没有行首缩进可被转成 tab，也没有行尾空白可被裁掉，所以任何编辑器格式化都改不动网格。空格表示空格子的旧格式仍然能加载——`scripts/resources/level_data.gd` 在 `parse_text()` 里把 `.` 归一化成空格，内存里的表示不变，tab 仍按 4 宽展开并打警告作为兜底。`tests/level_data_test.tscn` 断言地图文件里既没有 tab 也没有空格、每行都是满宽，并断言旧格式副本与被 tab 化的副本都解析出同一张网格；`analyze_level.py` 的 lint 把空格和 tab 都列为错误。

改动始于 2026-12：地图原本用行首空格表示空格子，外部编辑器（当时机器上只有 VS Code 在运行）先后三次把前导空格改写成 tab，静默挪动了关卡里所有物体。前两轮只做了检测与加载器兜底，文件仍会被改写；第三轮才把空白从格式里彻底去掉。完整过程见 [LEVEL_DESIGN_ANALYSIS.md](LEVEL_DESIGN_ANALYSIS.md)。

设计约束（由 `tests/physics_probe.tscn` 与 `tests/level_jump_test.tscn` 在引擎里实测）：单跳最高 **230px = 3.6 格**（4 格墙不可越过）；3 格坑走跳可过；**4 格坑要助跑跳，或者在坑沿前约 12px 内起跳的走跳**（窗口只有 2 帧左右，正常游玩需要助跑）；row 11 的方块净空 3 格（两种形态都能从下面走、能顶、不能站），row 12 的方块净空 2 格（能站、只有小形态能从下面走）；起跳点正上方不能悬方块。

分析口径与重做前的完整问题清单见 [LEVEL_DESIGN_ANALYSIS.md](LEVEL_DESIGN_ANALYSIS.md)。


## 场景化架构

```
main_menu / level / win_screen / game_over
  level.tscn
    Sky (CanvasLayer, 渐变天空)
    Background (ParallaxBackground, 云/山丘/灌木)
    Terrain (TileMapLayer, 运行时根据 ASCII + 图集生成碰撞)
    Entities (Node2D, 运行时生成)
      Player / Goomba / Koopa / Coin / Mushroom / ItemBlock / BrickBlock / Pipe
      Goal / Checkpoint / Castle / 各种 Effect
    Camera2D (平滑跟随 + 前瞻 + 纵向夹取)
    HUD (CanvasLayer)
    PauseMenu (CanvasLayer, process_mode=ALWAYS)
```

设计原则：

- **场景优先、组合优于继承**：玩家、敌人、金币、方块、特效、UI 都是独立可实例化场景；`Level` 只负责编排。
- **数据驱动关卡**：`resources/levels/level_*.txt` 是 20 行 ASCII 地图，`LevelData` 负责解析、查询表面高度、坑位与像素宽度；`Level` 按字符生成实体。新增关卡只需加地图文件和 `GameState.LEVEL_COUNT`。
- **autoload 只放跨场景状态**：`GameState`（分数/生命/关卡/检查点/存档）、`AudioManager`（音乐与音效池）、`Transition`（淡入淡出切场景）。玩法逻辑全部在场景脚本内，避免全局状态膨胀。
- **信号解耦**：玩家 `died/jumped`、敌人 `stomped`、旗杆 `reached` 等通过 signal 通知 Level/HUD，不互相硬引用。
- **调试可复现**：`tests/` 下有 headless 冒烟测试、暂停测试、死亡/通关流程测试；`scenes/debug/capture.tscn` 可在真实渲染下抓取两关截图。

## 美术：ComfyUI 生成流程

美术全部由本机 **ComfyUI + FLUX.2 Klein 4B** 生成，脚本在 `tools/`：

- `tools/comfy_gen.py`：向本地 `http://127.0.0.1:8188` 提交 workflow、轮询、下载 PNG。
- `tools/process_art.py`：品红抠图、去地面阴影、裁剪/居中/底部对齐、统一画布、拼合 128×128 地形图集，并写 `assets/sprites/manifest.json`。
- `tools/blender_walk_ref.py`：Blender headless 生成侧视走路参考视频（48 帧、纯色关节球 + 2D IK），输出 `art/raw/walk_video/ref_walk.mp4` 与 `skeleton.json`。
- `tools/extract_walk_motion.py`：用 OpenCV 从视频按颜色跟踪关节/肢体，输出 `art/processed/walk_motion.json`（12 个采样帧的髋角、肩角、起伏与抬脚高度）。
- `tools/make_openpose_poses.py`：生成 4 张 OpenPose 行走骨架（`art/raw/pose_ref/pose_{a,b,c,d}.png`：接触/过渡/反向接触/反向过渡），作为 FLUX 多参考生成的动作约束。
- 旧版行走工具（已停用，仅保留作参考）：`tools/build_walk_video_rig.py` 的视频动作迁移、`tools/walk_pose_skeletons.py` 的 8 相位骨架、`tools/controlnet_walk_ipa.py` 的 SDXL ControlNet 逐帧生成、`tools/build_walk_from_poses.py` 的 7 帧构建。
- `tools/test_flux_multiref.py`：FLUX.2 Klein 4B 多参考生成器（参考 `assets/sprites/player_idle.png` + `art/raw/pose_ref/pose_{a,b,c,d}.png`），输出 `art/raw/mref_{a,b,c,d}_501.png`（1024×1024，MPS 约 10 分钟/帧）；需要本机 ComfyUI 运行在 `127.0.0.1:8188`。
- 上述旧步行工具的中间产物（`art/raw/walk_video/`、`art/raw/pose_ref/`、`art/raw/mref_*`、`art/raw/cn_walk*`、`art/processed/walk_motion.json`）已在资源清理中删除：git 跟踪过的部分可从历史恢复，其余需重跑对应脚本重新生成。
- `tools/build_walk_from_frames.py`（**已停用**，旧角色 4 帧方案，仅保留作参考）：把 4 张 FLUX 行走帧确定性重做成 384×112 行走条：扣品红背景、按“下巴→脚底”长度缩放到与 idle 一致并让脚底贴画布底线、按背带裤躯干均值水平对齐、把 idle 头部固定贴回画布 `(16, 0)`（旧流程按生成图帽子位置贴头，头部会横向跳动约 8px）、清掉领口下的红球残留与零星杂点、身体统一 1px 描边、把颜色统一映射到 idle/hurt/jump 联合色板（蓝色先做 0.80 绿通道色调匹配），并用一个小求解器给每帧选一个横向系数（0.80–1.30），同时把躯干宽度极差压在 2.5px 内、把 alpha 面积变异系数压到最小（`--no-normalize-width` 可关闭）。输出 384×112 行走条与指标/预览。`tools/verify_walk.py` 与 `tests/walk_anim_test.tscn` 做自动验收。
- `tools/build_walk_from_flux.py`：旧版构建器，仅作历史参考，不再产出线上资产。
- `tools/build_hero_from_video.py`：**当前主角构建器**。以原创探险家锚点帧（`art/raw/hero_anchor/anchor_1.png`）为唯一身份来源：idle 直接取自锚点帧，jump/hurt 取自以锚点帧为参考图生成的两张姿势图，walk 来自一段 H3-Max 首尾帧走路视频（`art/raw/hero_video/h3_walk_20261223.mp4`）。所有帧走同一条确定性管线：扣品红背景 → **按脸部宽度缩放**（不用包围盒高度，头身比逐帧恒定）→ 青色夹克（躯干）对齐画布中心、脚底贴底边 → 吸附到 idle/jump/hurt 的 32 色联合色板 → 统一 1px 外描边；走路帧在原始帧号上要求窗口连续、首尾姿势闭合且**必须真有运动**，均匀取 8 相位。输出 8 帧 × 96×112 = 768×112、指标 `hero_metrics.json` 与 4× 预览。`tools/verify_walk.py` 与 `tests/walk_anim_test.tscn` 做自动验收。
- 风格提示词、精确尺寸和验收标准见 `ART_SPEC.md`；生成原图在 `art/raw/`，处理结果在 `assets/sprites/`、`assets/tiles/`、`assets/sprites/title_bg.png`。
- 替换美术只需保持**文件名与尺寸**：玩家 `player_idle/jump/hurt.png` 64×112、`player_walk.png` 768×112（8×96×112）；敌人 `goomba_walk.png` 768×101（8×96×101）、`koopa_walk.png` 768×134（8×96×134），单帧兜底 `goomba.png` 96×96、`koopa.png` 96×128；金币、方块、水管、旗子、城堡、云/山/灌木；`assets/tiles/atlas_terrain.png` 128×128（左上草皮、右上泥土、左下砖、右下石块）。

**主角重做（2026-12）**：主角已换成**原创 16-bit 探险家**（橙帽 + 护目镜、绿围巾、青色夹克、深灰蓝长裤、棕色短靴、浅黄露指手套）。原因是生成模型拒绝渲染知名角色，且旧 4 帧行走条由 4 张独立生成图拼成，头部尺寸、身体比例与头部位置逐帧漂移（头部相对躯干横向跳动约 7px）。当前方案为 **原创锚点帧 + H3-Max 首尾帧走路视频 + 确定性后处理**：`build_hero_from_video.py` 按脸部宽度缩放、躯干居中、脚底贴底、吸附 32 色联合色板、统一 1px 描边，并在视频里选出一个连续、闭合且真正有运动的周期，均匀取 8 相位。成品 **8 帧 × 96×112 = 768×112**，游戏内 14fps 播放（`player.gd` 按 8 帧切 sheet，`WALK_FRAMES = 8`）。idle 仍是 64×112，所有贴图按躯干中心对齐，切换动画时角色不位移。验收除步态断言外，包含跨帧一致性（头部宽高极差 ≤1px、头部轮廓 IoU ≥0.85、躯干中心极差 ≤1.5px、头部相对躯干摆幅 ≤4px、alpha 面积变异系数 ≤8%、相邻帧与闭环 IoU、统一色板、与 idle 头部的一致性）。预览见 `art/captures/hero/walk_8f.gif`、`art/captures/hero/walk_8f_preview_8x.png`；指标见 `art/processed/hero/hero_metrics.json` 与 `art/captures/walk_metrics.json`。旧角色贴图归档在 `art/legacy_player/`。

**敌人动画重做（2026-12）**：板栗仔与乌龟原先只有单帧贴图，靠代码对 `Sprite2D` 做挤压/拉宽摆动来"走路"，观感僵硬。现在按主角同一套管线重做：**锚点帧 + H3-Max 首尾帧走路视频 + 确定性后处理**（`tools/build_enemy_from_video.py`）。与主角构建器的差别只有归一化规则：敌人视频里角色大小与位置是锁定的，所以**所有帧用同一个缩放系数**（由视频首帧即锚点帧推出，角色尺寸与原单帧贴图一致）、**水平映射恒定**（身体不会左右抖）、**每帧最低不透明行贴画布底边**（着地脚始终在地面线上，身体起伏保留）；随后吸附锚点色板、统一 1px 描边，并在视频里选出一个连续、闭合且真正有运动的周期均匀取 8 相位，再把相位旋转到与锚点姿势最接近的一帧作为第 0 帧。成品 `goomba_walk.png` **8 帧 × 96×101 = 768×101**、`koopa_walk.png` **8 帧 × 96×134 = 768×134**；游戏内由 `enemy_base.gd` 在 `_ready()` 里切成 8 个 `AtlasTexture` 播放（板栗仔 5.65fps、乌龟 8fps，对应视频里实测的 1.4167s / 1.0s 周期），单帧贴图 `goomba.png` / `koopa.png` 保留作兜底。踩扁仍是代码挤压（缩放与位置同步补间，脚底不离地）。预览见 `art/captures/enemy/*_walk_8f.gif` 与 `*_walk_8f_preview_8x.png`，指标见 `art/processed/enemy/*_metrics.json`；视频与请求体归档在 `art/raw/enemy_video/`。

> 视频模型路线早期用**旧角色**做锚点帧试过两次，都被服务端输出内容审核拦下（`1027 output new_sensitive`），没有产出视频；换成原创探险家锚点帧后一次成功（任务 `476897735365149`，768P，5 秒）。

> 旧方案（SDXL + ControlNet 7 帧、拆件摆姿 rig、视频动作迁移）已停用，不再参与构建；其生成图、抽帧与历史截图（`art/raw/cn_walk*`、`art/raw/walk_video/`、`art/captures/walk_rig*/` 等）已在资源清理中删除，恢复方式见上方说明。

> 美术为 AI 生成的同人像素风素材，风格在生成时锁定为 16-bit、粗描边、高饱和；个别素材可能存在透视/比例差异，已按“可用优先”处理。

## 音频

`tools/make_audio.py` 用 Python 标准库合成全部 chiptune：

- 音效：跳跃、金币、踩敌、顶砖、破砖、蘑菇、缩小、死亡、通关、暂停、检查点、1UP。
- 音乐：标题、1-1、1-2、通关、游戏结束、地下（备用）。
- 运行 `python3 tools/make_audio.py` 可确定性重建（波形、音高、循环接缝均做过校验），详见 `assets/audio/README.md`。
- `AudioManager` 运行时把音乐 WAV 设为向前循环；暂停时 duck 音乐。

## 测试

```bash
godot --headless --path . tests/smoke_test.tscn        # 移动/跳跃/金币/顶砖/踩敌/检查点/旗杆/关卡切换
godot --headless --path . tests/pause_test.tscn        # 暂停覆盖层开/关
godot --headless --path . tests/death_flow_test.tscn   # 死亡扣命/Game Over/重开/通关
godot --headless --path . tests/enemy_test.tscn        # 敌人踩踏判定
godot --headless --path . tests/item_test.tscn         # 金币/蘑菇/顶砖/破砖
godot --headless --path . tests/mushroom_move_test.tscn # 蘑菇道具必须走下问号块、落在实地、不掉进坑
godot --headless --path . tests/respawn_form_test.tscn  # 变大死亡复活后脚贴地、形态不跨实例串
godot --headless --path . tests/enemy_anim_test.tscn    # 板栗仔/乌龟 8 帧行走 sheet 接入、8 帧全部走到、暂停冻结、踩扁全程脚底贴地、朝向正确
godot --headless --path . tests/walk_anim_test.tscn    # 行走 8 帧/768×112/跨帧一致性/摆臂摆腿
godot --headless --path . tests/respawn_test.tscn      # 每条命/检查点复活落在地面
godot --headless --path . tests/level_data_test.tscn   # 关卡 ASCII 无空白、满宽、实体落在地图给的格子里
godot --headless --fixed-fps 60 --path . tests/level_jump_test.tscn   # 13 个关键跳跃在真实引擎里重放，报出最低技巧
godot --headless --fixed-fps 60 --path . tests/physics_probe.tscn   # 跳跃包络/二段跳/coyote/墙与坑实测
python3 tools/analyze_level.py                          # 关卡可达性与设计 lint（两种体型）

/Users/maxiongmiao/ComfyUI-Installs/ComfyUI/ComfyUI/.venv/bin/python tools/verify_walk.py   # 行走图 8×96×112 步态/跨帧一致性验收
# 真实渲染截图（需图形环境）
# 注意：project.godot 把窗口覆盖成 1280x720，不加 --resolution 时截图只有 1280x720；
# 仓库里的 art/captures/*.png 均为 1920x1080，重截时务必带上下面这个参数。
godot --resolution 1920x1080 --path . scenes/debug/capture.tscn -- 1
godot --resolution 1920x1080 --path . scenes/debug/capture.tscn -- 2
godot --resolution 1920x1080 --path . scenes/debug/ui_capture.tscn
godot --resolution 1920x1080 --path . scenes/debug/walk_capture.tscn   # 逐帧导出行走 8 帧到 art/captures/walk_seq/
```

## 构建与版本校验

```bash
godot --headless --path . --export-release "macOS" build/SuperMarioPixelAdventure.zip
open build/SuperMarioPixelAdventure.zip
```

导出的 app 可用 `--asset-check` 打印包内行走图哈希；editor 与导出包应一致，避免运行到旧的 `.pck`：

```bash
"Super Mario- Pixel Adventure.app/Contents/MacOS/Super Mario- Pixel Adventure" --headless --asset-check
# ASSET_CHECK walk (768, 112) hash=3804255855
```

## 目录

```
scenes/     场景（levels/entities/items/blocks/world/effects/ui/debug）
scripts/    对应脚本 + autoload + resources/level_data.gd
resources/  关卡 ASCII、UI 主题
assets/     sprites/ tiles/ audio/ fonts/
art/        raw/（ComfyUI 原图）、processed/（抠图中间产物）、captures/（截图）
tools/      comfy_gen.py / process_art.py / make_audio.py / blender_walk_ref.py / extract_walk_motion.py
tests/      headless 测试
ART_SPEC.md 美术规格与验收清单
```

## 已知限制

- 变大形态通过缩放小形态贴图实现（未单独生成大形态帧），近看比例略粗。
- 标题画面 `assets/sprites/title_bg.png` 已用新主角重做（原图 `art/raw/hero_title/hero_title_bg.png`，旧图归档在 `art/legacy_player/title_bg.png`）；按图像生成工具的规则我没有自行目视检查它。
- 行走动画存在滑步（已实测，不是估算）：成品 8 帧里支撑脚每帧后退约 11px（源视频 29 帧周期内支撑脚每帧后退约 18 视频像素，按构建缩放 0.1625、每取样帧间隔 3.625 视频帧换算得 10.6px；成品图上用靴底最低行跟踪与脚部模板平移匹配复测为 11.25px / 12px），即画出来的步幅约 85–90px/周期；而 330px/s、14fps、8 帧/周期下每周期前进 188.6px，约 55% 的位移是滑出来的。完全贴地需约 30fps（跑步 520px/s 时约 47fps）；`speed_scale` 与速度成正比，滑步比例在任何速度下都是同一 ~2.2 倍，无法靠它修正。当前保留 14fps。
- 1-2 的 4 格宽深坑按"助跑坑"设计：实测在坑沿前约 12px 内起跳的走跳也能过，但窗口只有 2 帧左右，正常游玩需要按住加速跑。
- 引擎首次启动会重新导入资源，耗时数秒；WAV 采用 Godot 默认 QOA 压缩，听感与源文件略有差异。
