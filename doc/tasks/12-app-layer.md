# Task 12: Pygame 应用层 — 窗口、渲染、帧限速 (Phase 4.1)

> 对应 DDD §5.1.3
> 预估工期: 1 天

## 目标

实现完整的 Pygame 应用层：窗口管理、画面渲染、帧率控制和用户交互。

## 前置依赖
- Task 01 (GBSystem 主循环)
- Task 05-06 (PPU 渲染管线)
- Task 08 (APU 音频输出)
- Task 10 (Input)

## 任务清单

### 1. EmulatorApp 主类 (`gb_simulator/app/emulator.py`)
- [ ] `EmulatorApp.__init__()`:
  - Pygame 音频预初始化 (`pre_init`)
  - `pygame.init()`
  - 创建窗口: `set_mode((160 * scale, 144 * scale))` (scale 默认 3x)
  - 设置窗口标题
  - 初始化 `pygame.time.Clock()`
  - 初始化 GBSystem
- [ ] `run()`: 主事件循环
  ```
  while running:
    1. 处理 pygame 事件 (QUIT, KEYDOWN, KEYUP)
    2. vblank = gb.run_frame()  # 执行一帧模拟
    3. if vblank: render_frame()  # 仅在 VBlank 时渲染
    4. push_audio()               # 推送音频
    5. clock.tick(TARGET_FPS)     # 帧限速
  ```
- [ ] `load_rom(filepath)`: 加载 ROM, 触发 ROM_LOADED 事件

### 2. 画面渲染 (`_render_frame`)
- [ ] 从 PPU 获取 framebuffer:
  - shape: (160, 144, 3), dtype=uint8
  - 颜色: (R, G, B) 三个通道
- [ ] 转换为 Pygame surface:
  - `pygame.surfarray.make_surface(framebuffer.swapaxes(0, 1))`
  - (numpy 是 (width, height), pygame 是 (height, width))
- [ ] 缩放到窗口大小:
  - `pygame.transform.scale(surface, (160*scale, 144*scale))`
  - 使用 `pygame.transform.smoothscale` 可选 (更好看但更慢)
- [ ] `screen.blit(scaled, (0, 0))` + `pygame.display.flip()`

### 3. 音频推送 (`_push_audio`)
- [ ] 从 APU 获取 audio_buffer
- [ ] 如果 buffer 长度 >= 512 采样 → 推送到 Pygame:
  - `sound = pygame.sndarray.make_sound(audio_buffer)`
  - `sound.play()`
- [ ] 清空 APU 缓冲区

### 4. 命令行入口
- [ ] `__main__.py`: 支持命令行参数
  - `python -m gb_simulator <rom_file>` — 直接加载 ROM
  - `--scale N` — 设置缩放倍数 (默认 3)
  - `--fullscreen` — 全屏模式
- [ ] `python -m gb_simulator` (无参数): 打开空白模拟器窗口

### 5. 快捷键
- [ ] `F5`: 快速存档 (slot 0)
- [ ] `F7`: 快速读档 (slot 0)
- [ ] `ESC`: 退出
- [ ] `F11`: 全屏切换

### 6. 窗口标题
- [ ] 无 ROM: "GB Simulator"
- [ ] 加载 ROM: "GB Simulator - <ROM 标题>"
- [ ] 显示 FPS (可选): "GB Simulator - Tetris [59.7 fps]"

## 验收标准
- [ ] 窗口正确显示 480×432 (3x 缩放)
- [ ] 加载 .gb ROM 后正确显示游戏画面
- [ ] 帧率稳定在 ~59.7 fps
- [ ] 音频同步播放, 无明显延迟
- [ ] ESC/快捷键功能正常
- [ ] 空窗口启动不崩溃

## 注意事项
- `pygame.mixer.pre_init` 必须在 `pygame.init()` 之前
- scale 为 1 时窗口大小 160×144 (非常小)
- `make_surface` 需要 `swapaxes(0, 1)` 因为 numpy 和 pygame 的坐标轴不同
- 不要在每帧都创建新窗口/display mode
- clock.tick(TARGET_FPS) 用于帧限速, 避免 CPU 100%
