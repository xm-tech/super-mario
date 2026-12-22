# Super Mario: Pixel Adventure

用 **Godot 4.7** 复刻的横版超级马里奥风格平台游戏。1920×1080 设计分辨率、像素美术、chiptune 音乐，包含两关、金币/砖块/道具、板栗仔与乌龟、检查点、旗杆结算和完整菜单流程。

![Level 1](art/captures/capture_l1_start.png)

![行走循环](art/captures/walk_rig/walk_8f_preview.gif)

| | |
|---|---|
| ![Level 2](art/captures/capture_l2_goal_area.png) | ![Title](art/captures/ui_main_menu.png) |

## 运行

- 引擎：Godot **4.7.2**（`config_version=5`，GL Compatibility 渲染器）。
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

## 已导出（macOS）

`build/SuperMarioPixelAdventure.zip` 是可直接运行的 macOS 应用（Godot 4.7.2 release 模板，universal）。解压后打开 `Super Mario- Pixel Adventure.app`；本构建未签名，若 Gatekeeper 拦截请右键 → 打开。也可用 `./run.sh` 直接从源码启动。

重新导出：

```bash
godot --headless --path . --export-release "macOS" build/SuperMarioPixelAdventure.zip
```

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

- **1-1 草原**：问号块、砖块、金币、蘑菇、水管、板栗仔、检查点、阶梯、旗杆与城堡。
- **1-2 黄昏**：更密集的深坑、金币阵、乌龟，节奏更快的“竞技型”第二关；通关后进入 COURSE CLEAR。
- 生命 3 条，死亡扣命并从检查点复活；时间 300 秒；金币 100 枚 +1 命；大/小形态、受伤缩小、无敌闪烁、踩敌反弹、顶砖/破砖、旗杆按剩余时间加分。
- 最高分写入 `user://save.cfg`，标题/结算界面显示。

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
- `tools/build_walk_from_flux.py`：把 4 张 FLUX 行走帧确定性后处理：扣品红背景、按高度缩放到 112、放入 96×112 画布并按背带裤躯干均值水平对齐、按红帽位置贴回 idle 同款头部、把颜色统一映射到 idle/hurt/jump 联合色板（蓝色先做 0.80 绿通道色调匹配），输出 384×112 行走条与指标/预览。`tools/verify_walk.py` 与 `tests/walk_anim_test.tscn` 做自动验收。
- 风格提示词、精确尺寸和验收标准见 `ART_SPEC.md`；生成原图在 `art/raw/`，处理结果在 `assets/sprites/`、`assets/tiles/`、`assets/sprites/title_bg.png`。
- 替换美术只需保持**文件名与尺寸**：玩家 `player_idle/jump/hurt.png` 64×112、`player_walk.png` 384×112（4×96×112）；敌人、金币、方块、水管、旗子、城堡、云/山/灌木；`assets/tiles/atlas_terrain.png` 128×128（左上草皮、右上泥土、左下砖、右下石块）。

**行走循环（2026-12）**：当前方案为 **FLUX.2 多参考 4 帧 + 确定性后处理**。`test_flux_multiref.py` 用 idle 角色图 + OpenPose 骨架（contact / passing / contact / passing）生成 4 张完整人物；`build_walk_from_flux.py` 负责统一高度、躯干对齐、锁定 idle 头部、把颜色统一到 idle/hurt/jump 联合色板。成品 **4 帧 × 96×112 = 384×112**，游戏内 8fps 播放（`player.gd` 按 4 帧切 sheet，`WALK_FRAMES = 4`）。行走帧宽 96 是为了容纳完整步幅；idle 仍是 64×112，两套图都按躯干中心对齐，切换动画时角色不位移、头部不变样。预览见 `art/captures/walk_rig/idle_vs_walk_4f.png`、`flux_walk_preview_8x.png`、`flux_walk_4f.gif`；指标见 `art/captures/walk_rig/flux_walk_metrics.json` 与 `art/captures/walk_metrics.json`。

> 旧方案（SDXL + ControlNet 7 帧、拆件摆姿 rig、视频动作迁移）已停用，历史截图留在 `art/captures/walk_rig/`，不再参与构建。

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
godot --headless --path . tests/walk_anim_test.tscn    # 行走 4 帧/384×112/头部一致/摆臂摆腿
godot --headless --path . tests/respawn_test.tscn      # 每条命/检查点复活落在地面
python3 tools/verify_walk.py                          # 行走图 4×96×112 步态/摆臂/摆腿验收
# 真实渲染截图（需图形环境）
godot --path . scenes/debug/capture.tscn -- 1
godot --path . scenes/debug/capture.tscn -- 2
godot --path . scenes/debug/ui_capture.tscn
```

## 构建与版本校验

```bash
godot --headless --path . --export-release "macOS" build/SuperMarioPixelAdventure.zip
open build/SuperMarioPixelAdventure.zip
```

导出的 app 可用 `--asset-check` 打印包内行走图哈希；editor 与导出包应一致，避免运行到旧的 `.pck`：

```bash
"Super Mario- Pixel Adventure.app/Contents/MacOS/Super Mario- Pixel Adventure" --headless --asset-check
# ASSET_CHECK walk (768, 112) hash=3921274850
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

- 大马里奥形态通过缩放小马里奥贴图实现（未单独生成大形态帧），近看比例略粗。
- 1-2 的 4 格宽深坑需要按住加速跑起跳，属于有意提高的难度；普通步行跳不过去。
- 引擎首次启动会重新导入资源，耗时数秒；WAV 采用 Godot 默认 QOA 压缩，听感与源文件略有差异。
