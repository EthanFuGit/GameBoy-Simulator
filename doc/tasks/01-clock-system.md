# Task 01: 时钟系统和主循环 (Phase 1.2)

> 对应 DDD §5.1 (解决 P-01, P-07)
> 预估工期: 1 天

## 目标

实现 Game Boy 的精确 T-cycle 时钟同步主循环。这是整个模拟器正确运行的**基础**。

## 前置依赖
- Task 00 (数据模型和常量)

## 任务清单

### 1. GBSystem 核心类 (`gb_simulator/core/gb_system.py`)
- [ ] 实现 `GBSystem.__init__()`:
  - 初始化 Memory, CPU, PPU, APU, Timer, InputHandler
  - 初始化 EventBus (仅用于低频事件)
  - **不使用 EventBus 进行时钟同步** (DDD §4.2 修正 P-08)
- [ ] 实现 `GBSystem.run_frame() -> bool`:
  - 精确执行 70224 T-cycles/帧
  - 使用 `while cycles_this_frame < CYCLES_PER_FRAME:` 循环

### 2. 时钟同步逻辑（按 DDD §5.1.2 伪代码精确实现）
```
每帧循环:
  while cycles_this_frame < 70224:
    1. 处理中断 (cpu.handle_interrupts)
       → 同步推进 PPU/APU/Timer (相同 T-cycles 数)
    2. CPU 执行一条指令 → 返回消耗的 T-cycles 数
    3. 同步推进所有组件 (相同 T-cycles 数):
       ppu_result = ppu.step(cpu_cycles)
       apu.step(cpu_cycles)
       timer.step(cpu_cycles)
    4. 检查 PPU 是否进入 VBlank
    5. 检查定时器中断 (timer.interrupt_pending)
       → 置 IF 对应位, 清除 pending
    6. cycles_this_frame += cpu_cycles
```
- [ ] **关键**: CPU→PPU→APU→Timer 时钟同步使用直接方法调用，不走 EventBus
- [ ] 中断触发 (PPU→CPU, Timer→CPU) 使用直接方法调用设置标志位

### 3. 帧限速策略 (`gb_simulator/app/emulator_app.py`)
- [ ] 实现 `EmulatorApp` Pygame 主循环:
  ```
  1. 处理 Pygame 事件
  2. 调用 gb.run_frame() 执行一帧模拟
  3. 仅在 VBlank 时渲染画面
  4. 推送音频采样
  5. self.clock.tick(TARGET_FPS) — 以帧为单位限速
  ```
- [ ] **关键**: 必须在 `pygame.init()` 之前调用 `pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=1024)` — DDD P-04 修正

### 4. 帧渲染 (`_render_frame`)
- [ ] 从 PPU 获取 framebuffer (160×144 RGB numpy array)
- [ ] 使用 `pygame.surfarray.make_surface` + `pygame.transform.scale` 渲染到窗口
- [ ] 默认缩放 3x (480×432)

### 5. 音频推送 (`_push_audio`)
- [ ] 从 APU 获取 audio_buffer
- [ ] 使用 `pygame.sndarray.make_sound` + `sound.play()` 播放

## 验收标准
- [ ] `python -m gb_simulator` 启动后显示空白 Pygame 窗口 (无 ROM 时)
- [ ] 主循环正确计数 70224 cycles/帧
- [ ] `clock.tick(TARGET_FPS)` 限制帧率在 ~59.7 fps
- [ ] 无 EventBus 用于时钟同步 (检查代码: CPU.step 直接调用 ppu.step)

## 注意事项
- 不进行每指令帧限速 — 只在每帧结束时限速一次 (DDD P-07)
- 音频 `pre_init` 必须在 `pygame.init()` **之前**
- 此阶段无 ROM 时显示空白窗口是预期行为
