# GB Simulator — 任务总览 README

> 基于 `detail_design.md` v2.0 生成 | 2026-06-13

## 开发阶段

### Phase 1: 基础与核心可运行 (预计 3-4 天)

| Task | 文件 | 预估 | 内容 |
|------|------|------|------|
| 00 | [00-project-scaffold.md](00-project-scaffold.md) | 1-2 天 | 项目骨架、数据模型、枚举、常量 |
| 01 | [01-clock-system.md](01-clock-system.md) | 1 天 | 时钟同步主循环 (GBSystem)、帧限速 |
| 09 | [09-timer.md](09-timer.md) | 1 天 | Timer (DIV/TIMA) |

### Phase 2: 核心模块 (预计 7-8 天)

| Task | 文件 | 预估 | 内容 |
|------|------|------|------|
| 02 | [02-cpu-core.md](02-cpu-core.md) | 3-4 天 | SM83 全指令集 (256+256) |
| 03 | [03-memory.md](03-memory.md) | 2 天 | 内存映射、OAM DMA、访问限制 |
| 04 | [04-mbc3.md](04-mbc3.md) | 2 天 | MBC3 Bank 切换 + RTC |

### Phase 3: 渲染与音频 (预计 8-9 天)

| Task | 文件 | 预估 | 内容 |
|------|------|------|------|
| 05 | [05-ppu-state-machine.md](05-ppu-state-machine.md) | 3-4 天 | PPU 4 模式状态机 + STAT 中断 |
| 06 | [06-ppu-render.md](06-ppu-render.md) | 3 天 | PPU 渲染管线 (BG/Window/Sprite) |
| 07 | [07-apu-core.md](07-apu-core.md) | 3-4 天 | APU 4 通道 + Frame Sequencer |
| 08 | [08-apu-audio-output.md](08-apu-audio-output.md) | 1 天 | Pygame 音频输出 |
| 10 | [10-input.md](10-input.md) | 0.5 天 | 手柄输入 |
| 11 | [11-eventbus.md](11-eventbus.md) | 0.5 天 | EventBus (仅低频事件) |

### Phase 4: 集成与优化 (预计 5-7 天)

| Task | 文件 | 预估 | 内容 |
|------|------|------|------|
| 12 | [12-app-layer.md](12-app-layer.md) | 1 天 | Pygame 应用层 |
| 13 | [13-save-state.md](13-save-state.md) | 1 天 | 存档系统 |
| 14 | [14-integration-testing.md](14-integration-testing.md) | 3-5 天 | Test ROM 验证 + 兼容性修复 |

## 关键设计准则 (所有 Task 必须遵守)

### 1. 时钟同步: 直接调用, 不走 EventBus
```
CPU → PPU  : ppu.step(cycles)    # 直接调用, 每秒 ~100 万次
CPU → APU  : apu.step(cycles)     # 直接调用
CPU → Timer: timer.step(cycles)   # 直接调用
```

### 2. EventBus 仅用于低频事件
```
ROM_LOADED, SAVE_STATE, LOAD_STATE, DEBUG_BREAKPOINT
EMULATOR_PAUSE, EMULATOR_RESUME
```

### 3. Pygame 音频: pre_init 必须在 init 之前
```python
pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=1024)
pygame.init()
```

### 4. HRAM 大小: 127 bytes (0xFF80-0xFFFE)
不是 128 bytes — DDD P-10 修正

### 5. DMG 精确调色板 (DDD P-06)
```python
DMG_COLORS = {
    0: (0xE0, 0xF8, 0xD0),  # 最浅
    1: (0x88, 0xC0, 0x70),  # 浅灰
    2: (0x34, 0x68, 0x56),  # 深灰
    3: (0x08, 0x18, 0x20),  # 最深
}
```

## 建议开发顺序

1. **Task 00** → 先搭好数据模型和项目骨架
2. **Task 01** → 实现主循环 (此时可启动空白窗口)
3. **Task 09** → Timer (简单模块)
4. **Task 03** → Memory (CPU 依赖)
5. **Task 04** → MBC3 (Memory 依赖)
6. **Task 02** → CPU (最复杂模块, 建议拆分子任务)
7. **Task 11** → EventBus (穿插, 简单)
8. **Task 05 + 06** → PPU (一起做, 状态机+渲染紧密耦合)
9. **Task 07 + 08** → APU (一起做, 核心+输出紧密耦合)
10. **Task 10** → Input (简单)
11. **Task 12** → App 层 (组装所有模块)
12. **Task 13** → 存档 (所有模块完成后)
13. **Task 14** → 集成测试 (持续进行)

## 测试验证工具

| 工具 | 验证目标 | 通过标准 |
|------|---------|---------|
| blargg cpu_instrs | CPU 指令 | 11/11 Passed |
| blargg instr_timing | 指令周期 | All Passed |
| dmg-acid2 | PPU 渲染 | 画面一致 |
| blargg dmg_sound | APU 音频 | All Passed |
| mooneye-gb | MBC/Timer | 尽可能多 |

## 参考文档
- 详细设计: `doc/detail_design.md`
- Pan Docs: https://gbdev.io/pandocs/
- PyBoy: https://github.com/Baekalfen/PyBoy
