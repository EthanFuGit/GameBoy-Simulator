

# GB Simulator — Detail Design Document (DDD)

---

| 字段 | 内容 |
|------|------|
| 文档标题 | GB Simulator Detail Design Document |
| 作者 | [你的姓名] |
| 审阅者 | [审阅人列表] |
| 版本 | v2.0 |
| 最后更新时间 | 2026-06-13 |
| 权威硬件参考 | [Pan Docs (gbdev.io)](https://gbdev.io/pandocs/) |
| 验证工具 | blargg test ROMs, dmg-acid2, mooneye-gb |

---

## 1. 摘要（Summary）

本项目旨在使用 Python 3.12 + Pygame 2.5 构建一个功能完整的 Game Boy（DMG）模拟器，覆盖 CPU（SM83）、PPU、APU、内存子系统（含 MBC3 + RTC）以及输入系统。

原始 prompt [1] 在软件工程层面（分层架构、Pydantic 数据模型、EventBus 通信、mypy/ruff/pytest 工具链）做得很好，但**严重缺失硬件时序规格和行为描述**，导致 vibe coding 生成的代码存在大量显示和声音问题。

本 DDD 在保留原始 prompt 的工程化架构基础上，**补全所有缺失的硬件时序约束、精确行为描述和 Pygame 特定配置**，确保 AI 代码生成器能够产出正确可用的模拟器代码。

---

## 2. 背景与上下文（Background & Context）

### 2.1 项目动机

Game Boy 模拟器是理解底层硬件架构的经典项目。选择 Python + Pygame 是为了降低开发门槛，便于使用 vibe coding 方式快速迭代。

### 2.2 原始 Prompt 存在的问题

基于对原始 prompt.md [1] 的 review，发现以下核心缺失：

| 问题编号 | 问题描述 | 严重性 |
|---------|---------|--------|
| P-01 | 完全缺失 CPU/PPU/APU 时钟同步机制 | 🔴 致命 |
| P-02 | 完全缺失 PPU 模式状态机精确时序 | 🔴 致命 |
| P-03 | 完全缺失 APU 实现细节（4 通道、Frame Sequencer、LFSR） | 🔴 致命 |
| P-04 | 完全缺失 Pygame 音频初始化配置 | 🔴 致命 |
| P-05 | 完全缺失 LCD 禁用时的特殊处理 | 🔴 致命 |
| P-06 | 缺失 DMG 调色板精确 RGB 值 | 🟡 重要 |
| P-07 | 帧率限速策略不明确 | 🟡 重要 |
| P-08 | EventBus 在高频路径上有性能隐患 | 🟡 重要 |
| P-09 | Event 数据模型使用 `Dict[str, Any]` 违反自身规则 | 🟡 重要 |
| P-10 | HRAM 大小错误（0xA0 应为 0x7F） | 🟡 重要 |

### 2.3 参考资料

- **Pan Docs**：https://gbdev.io/pandocs/ （权威 Game Boy 硬件文档）
- **blargg test ROMs**：CPU 指令正确性、APU 行为验证
- **dmg-acid2**：PPU 渲染正确性验证
- **mooneye-gb**：MBC、定时器等精确行为验证
- **PyBoy 项目**：Python Game Boy 模拟器参考实现

---

## 3. 需求与假设（Requirements & Assumptions）

### 3.1 功能性需求

| ID | 需求 | 优先级 |
|----|------|--------|
| FR-01 | 完整模拟 SM83 CPU 全部指令集（256 主指令 + 256 CB前缀指令） | P0 |
| FR-02 | 精确模拟 PPU 渲染管线（背景、窗口、精灵） | P0 |
| FR-03 | 实现 4 通道 APU 音频合成 | P0 |
| FR-04 | 支持 MBC3 内存银行控制器 + RTC | P0 |
| FR-05 | 支持手柄/键盘输入 | P0 |
| FR-06 | 支持 .gb ROM 加载与运行 | P0 |
| FR-07 | 支持存档保存/加载 | P1 |
| FR-08 | 支持 GBC 模式（扩展色彩） | P2 |

### 3.2 非功能性需求

| ID | 需求 | 目标值 |
|----|------|--------|
| NFR-01 | 帧率 | 稳定 59.7275 fps（原始 GB 帧率） |
| NFR-02 | 输入延迟 | < 1 帧（16.74ms） |
| NFR-03 | 音频延迟 | < 50ms |
| NFR-04 | CPU 占用率 | 单核 < 80% |
| NFR-05 | 测试覆盖率 | > 90% |
| NFR-06 | 类型检查 | mypy strict 模式通过 |

### 3.3 假设与约束

1. **目标平台**：DMG（原始 Game Boy）优先，GBC 为后续目标
2. **性能约束**：纯 Python 实现，热路径可能需要 numpy 加速；如帧率不达标，考虑 Cython 编译关键模块
3. **ROM 合法性**：仅支持用户自有 ROM，不捆绑任何受版权保护的 ROM
4. **Boot ROM**：可选支持，默认使用硬编码的 POST-boot 寄存器初始状态

---

## 4. 高层架构（High-Level Architecture）

### 4.1 架构图

```
┌─────────────────────────────────────────────────────────┐
│                     main.py                             │
│              (Pygame 初始化 / 事件循环 / 渲染)             │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│                    GBSystem                              │
│           (主循环 / 时钟同步 / EventBus)                   │
│                                                          │
│   ┌────────────────────────────────────────────────┐     │
│   │           主循环（同步核心）                      │     │
│   │                                                │     │
│   │   while cycles < CYCLES_PER_FRAME (70224):     │     │
│   │       c = cpu.step()       ──→ 直接调用         │     │
│   │       ppu.step(c)          ──→ 直接调用         │     │
│   │       apu.step(c)          ──→ 直接调用         │     │
│   │       timer.step(c)        ──→ 直接调用         │     │
│   │       cycles += c                              │     │
│   └────────────────────────────────────────────────┘     │
│                                                          │
│   EventBus ←── 低频事件：ROM_LOADED, KEY_EVENT,          │
│                SAVE_STATE, DEBUG_BREAKPOINT               │
└───────────┬──────┬──────┬──────┬──────┬──────┬──────────┘
            │      │      │      │      │      │
            ▼      ▼      ▼      ▼      ▼      ▼
         ┌─────┐┌─────┐┌─────┐┌──────┐┌─────┐┌──────┐
         │ CPU ││ PPU ││ APU ││Memory││Timer││Input │
         └──┬──┘└──┬──┘└──┬──┘└──┬───┘└──┬──┘└──┬───┘
            │      │      │      │       │      │
            ▼      ▼      ▼      ▼       ▼      ▼
         ┌─────────────────────────────────────────┐
         │       数据模型层 (Pydantic/dataclass)     │
         │  CPUState | PPUState | APUState | ...   │
         └─────────────────────────────────────────┘
```

### 4.2 关键架构决策

> **⚠️ 修正 P-08**：原始 prompt [1] 要求"所有通信通过 EventBus"，但这在模拟器场景中会导致严重性能问题。CPU 每秒执行约 100 万条指令，每条指令后都需要同步 PPU/APU/Timer。如果所有同步都走 EventBus（dict 查找 + 回调列表遍历），纯 Python 帧率根本无法达到 60fps。

**修正方案**：

| 通信类型 | 方式 | 原因 |
|---------|------|------|
| CPU↔PPU↔APU↔Timer 时钟同步 | **直接方法调用** | 高频热路径（每秒约 100 万次） |
| CPU↔Memory 读写 | **直接方法调用** | 高频热路径 |
| 中断触发（PPU→CPU, Timer→CPU） | **直接方法调用**（设置标志位） | 高频路径 |
| ROM 加载、按键输入、存档 | **EventBus** | 低频事件，解耦合理 |
| 调试/断点 | **EventBus** | 低频事件 |

---

## 5. 详细设计（Detailed Design）

---

### 5.1 时钟系统（解决 P-01：时钟同步机制）

这是整个模拟器正确运行的**基础**。

#### 5.1.1 主时钟规格

| 参数 | 值 | 说明 |
|------|-----|------|
| 主时钟频率 | 4,194,304 Hz (4.194304 MHz) | T-cycle 频率 |
| 机器周期 | 1,048,576 Hz | M-cycle = 4 T-cycles |
| 每帧 T-cycles | 70,224 | 154 扫描线 × 456 T-cycles/线 |
| 帧率 | 59.7275 fps | 4,194,304 ÷ 70,224 |
| 每帧时间 | 16.742706 ms | 1 ÷ 59.7275 |

#### 5.1.2 主循环同步逻辑

```python
CLOCK_SPEED: int = 4_194_304          # Hz
CYCLES_PER_FRAME: int = 70_224        # T-cycles
TARGET_FPS: float = 59.7275           # CLOCK_SPEED / CYCLES_PER_FRAME

class GBSystem:
    """Game Boy 系统核心，负责时钟同步和主循环。"""

    def __init__(self) -> None:
        self.memory = Memory()
        self.cpu = CPU(self.memory)
        self.ppu = PPU(self.memory)
        self.apu = APU()
        self.timer = Timer(self.memory)
        self.input_handler = InputHandler(self.memory)
        self.event_bus = EventBus()  # 仅用于低频事件

    def run_frame(self) -> bool:
        """执行一帧（精确 70224 T-cycles）。

        Returns:
            bool: 是否在本帧触发了 VBlank（表示有新画面可渲染）。
        """
        cycles_this_frame: int = 0
        vblank_triggered: bool = False

        while cycles_this_frame < CYCLES_PER_FRAME:
            # 1. 处理中断
            interrupt_cycles = self.cpu.handle_interrupts()
            if interrupt_cycles > 0:
                self.ppu.step(interrupt_cycles)
                self.apu.step(interrupt_cycles)
                self.timer.step(interrupt_cycles)
                cycles_this_frame += interrupt_cycles
                continue

            # 2. CPU 执行一条指令（返回消耗的 T-cycles）
            cpu_cycles: int = self.cpu.step()

            # 3. 同步推进所有组件（相同的 T-cycle 数）
            ppu_result = self.ppu.step(cpu_cycles)
            self.apu.step(cpu_cycles)
            self.timer.step(cpu_cycles)

            # 4. 检查 PPU 是否进入 VBlank
            if ppu_result.vblank_triggered:
                vblank_triggered = True

            # 5. 检查定时器中断
            if self.timer.interrupt_pending:
                self.memory.set_interrupt_flag(InterruptType.TIMER)
                self.timer.interrupt_pending = False

            cycles_this_frame += cpu_cycles

        return vblank_triggered
```

#### 5.1.3 帧限速策略（解决 P-07）

```python
import pygame
import time

class EmulatorApp:
    """Pygame 应用主循环。"""

    def __init__(self) -> None:
        # ⚠️ 音频必须在 pygame.init() 之前预初始化（解决 P-04）
        pygame.mixer.pre_init(
            frequency=44100,
            size=-16,
            channels=2,
            buffer=1024
        )
        pygame.init()
        self.screen = pygame.display.set_mode((160 * 3, 144 * 3))
        self.clock = pygame.time.Clock()
        self.gb = GBSystem()

    def run(self) -> None:
        """主事件循环。"""
        running: bool = True
        while running:
            # 处理 Pygame 事件
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                self.gb.input_handler.handle_event(event)

            # 执行一帧模拟
            vblank = self.gb.run_frame()

            # 仅在 VBlank 时更新显示
            if vblank:
                self._render_frame()

            # 输出音频采样
            self._push_audio()

            # 帧限速：以帧为单位限速，不以指令为单位
            self.clock.tick(TARGET_FPS)

    def _render_frame(self) -> None:
        """将 PPU 帧缓冲区渲染到 Pygame 窗口。"""
        framebuffer = self.gb.ppu.get_framebuffer()
        # framebuffer: 160×144 RGB numpy array
        surface = pygame.surfarray.make_surface(
            framebuffer.swapaxes(0, 1)
        )
        scaled = pygame.transform.scale(
            surface, self.screen.get_size()
        )
        self.screen.blit(scaled, (0, 0))
        pygame.display.flip()

    def _push_audio(self) -> None:
        """将 APU 音频缓冲区推送到 Pygame 音频流。"""
        audio_buffer = self.gb.apu.get_audio_buffer()
        if len(audio_buffer) > 0:
            sound = pygame.sndarray.make_sound(audio_buffer)
            sound.play()
```

---

### 5.2 CPU 模块（SM83）

#### 5.2.1 数据模型

```python
from pydantic import BaseModel, Field

class CPURegisters(BaseModel):
    """SM83 CPU 寄存器组。"""
    a: int = Field(default=0x01, ge=0x00, le=0xFF)
    f: int = Field(default=0xB0, ge=0x00, le=0xFF)  # Flags: Z N H C
    b: int = Field(default=0x00, ge=0x00, le=0xFF)
    c: int = Field(default=0x13, ge=0x00, le=0xFF)
    d: int = Field(default=0x00, ge=0x00, le=0xFF)
    e: int = Field(default=0xD8, ge=0x00, le=0xFF)
    h: int = Field(default=0x01, ge=0x00, le=0xFF)
    l: int = Field(default=0x4D, ge=0x00, le=0xFF)
    pc: int = Field(default=0x0100, ge=0x0000, le=0xFFFF)
    sp: int = Field(default=0xFFFE, ge=0x0000, le=0xFFFF)

    # --- 16-bit 组合寄存器访问（只读属性）---
    @property
    def af(self) -> int:
        return (self.a << 8) | self.f

    @property
    def bc(self) -> int:
        return (self.b << 8) | self.c

    @property
    def de(self) -> int:
        return (self.d << 8) | self.e

    @property
    def hl(self) -> int:
        return (self.h << 8) | self.l

    # --- Flag 位访问 ---
    @property
    def flag_z(self) -> bool:
        return bool(self.f & 0x80)

    @property
    def flag_n(self) -> bool:
        return bool(self.f & 0x40)

    @property
    def flag_h(self) -> bool:
        return bool(self.f & 0x20)

    @property
    def flag_c(self) -> bool:
        return bool(self.f & 0x10)


class CPUState(BaseModel):
    """CPU 完整状态。"""
    registers: CPURegisters = Field(default_factory=CPURegisters)
    ime: bool = False                    # 中断主使能
    ime_scheduled: bool = False          # EI 指令延迟一条生效
    halted: bool = False                 # HALT 状态
    halt_bug: bool = False               # HALT bug 标志
    stopped: bool = False                # STOP 状态
```

#### 5.2.2 POST-boot 硬件初始状态（DMG）

当不使用 Boot ROM 时，CPU/Memory 需要初始化为以下值：

| 寄存器 | 初始值 | 说明 |
|--------|--------|------|
| A | 0x01 | DMG 标识 |
| F | 0xB0 | Z=1, N=0, H=1, C=1 |
| B | 0x00 | |
| C | 0x13 | |
| D | 0x00 | |
| E | 0xD8 | |
| H | 0x01 | |
| L | 0x4D | |
| PC | 0x0100 | 入口点 |
| SP | 0xFFFE | |

#### 5.2.3 指令集

SM83 CPU 共有 **256 条主指令 + 256 条 CB 前缀指令**。每条指令消耗固定数量的 T-cycles（部分条件跳转指令根据条件是否满足有不同的 cycle 数）。

**指令周期表**（关键指令示例）：

| 操作码 | 助记符 | T-Cycles | 条件分支 T-Cycles |
|--------|--------|----------|-------------------|
| 0x00 | NOP | 4 | — |
| 0x01 | LD BC,d16 | 12 | — |
| 0x20 | JR NZ,r8 | 8 | 12（跳转时） |
| 0xC3 | JP a16 | 16 | — |
| 0xC9 | RET | 16 | — |
| 0xC0 | RET NZ | 8 | 20（返回时） |
| 0xCD | CALL a16 | 24 | — |
| 0xFB | EI | 4 | — |
| 0x76 | HALT | 4 | — |
| 0xCB xx | CB前缀 | 8-16 | — |

> 📌 **关键实现要求**：每条指令的 `step()` 方法必须返回精确的 T-cycle 消耗数，不可近似或统一为 4。这直接影响 PPU/APU 同步精度。

#### 5.2.4 中断系统

```python
from enum import IntEnum

class InterruptType(IntEnum):
    """中断类型及其对应 bit 位和跳转地址。"""
    VBLANK  = 0  # bit 0, 跳转 0x0040
    STAT    = 1  # bit 1, 跳转 0x0048
    TIMER   = 2  # bit 2, 跳转 0x0050
    SERIAL  = 3  # bit 3, 跳转 0x0058
    JOYPAD  = 4  # bit 4, 跳转 0x0060

INTERRUPT_VECTORS: dict[InterruptType, int] = {
    InterruptType.VBLANK: 0x0040,
    InterruptType.STAT:   0x0048,
    InterruptType.TIMER:  0x0050,
    InterruptType.SERIAL: 0x0058,
    InterruptType.JOYPAD: 0x0060,
}
```

**中断处理流程**（每条指令执行前检查）：

1. 检查 `IME` (中断主使能) 是否开启
2. 计算 `pending = IE & IF`（使能且待处理的中断）
3. 若 `pending != 0`：
   - 取最低位中断（优先级：VBLANK > STAT > TIMER > SERIAL > JOYPAD）
   - 关闭 IME
   - 将 PC 压入栈
   - 跳转到对应的中断向量地址
   - 清除 IF 中对应 bit
   - 消耗 20 T-cycles
4. 若 CPU 处于 HALT 状态且 `pending != 0`，即使 IME=0 也退出 HALT

**HALT bug**：如果 IME=0 且有 pending 中断时执行 HALT，CPU 退出 HALT 但 **PC 不递增**，导致下一条指令的第一个字节被读取两次。

**EI 延迟**：EI 指令不立即启用 IME，而是在**下一条指令执行完**后才启用。

---

### 5.3 Memory 模块

#### 5.3.1 内存映射

```
0x0000-0x3FFF: ROM Bank 0 (16KB, 固定)
0x4000-0x7FFF: ROM Bank 1-N (16KB, 可切换)
0x8000-0x9FFF: VRAM (8KB)
0xA000-0xBFFF: External RAM / RTC 寄存器 (8KB, 可切换)
0xC000-0xCFFF: WRAM Bank 0 (4KB)
0xD000-0xDFFF: WRAM Bank 1 (4KB, DMG 固定 / CGB 可切换)
0xE000-0xFDFF: Echo RAM (镜像 0xC000-0xDDFF, 不应使用)
0xFE00-0xFE9F: OAM (160 bytes)
0xFEA0-0xFEFF: 禁止区域 (读返回 0xFF)
0xFF00-0xFF7F: I/O 寄存器 (128 bytes)
0xFF80-0xFFFE: HRAM (127 bytes)  ← ⚠️ 修正 P-10：原 prompt 为 0xA0(160)，错误
0xFFFF:        IE 寄存器 (1 byte)
```

#### 5.3.2 数据模型（修正版）

```python
class MemoryState(BaseModel):
    """内存状态模型。"""
    rom_data: bytes                     # ROM 数据（可变大小）
    vram: bytearray = Field(
        default_factory=lambda: bytearray(0x2000)
    )  # 0x8000-0x9FFF, 8KB
    wram: bytearray = Field(
        default_factory=lambda: bytearray(0x2000)
    )  # 0xC000-0xDFFF, 8KB
    oam: bytearray = Field(
        default_factory=lambda: bytearray(0xA0)
    )  # 0xFE00-0xFE9F, 160 bytes
    io_regs: bytearray = Field(
        default_factory=lambda: bytearray(0x80)
    )  # 0xFF00-0xFF7F, 128 bytes
    hram: bytearray = Field(
        default_factory=lambda: bytearray(0x7F)  # ✅ 修正：127 bytes
    )  # 0xFF80-0xFFFE
    ie_register: int = Field(default=0x00, ge=0x00, le=0xFF)
    # External RAM 由 MBC 管理
```

#### 5.3.3 I/O 寄存器映射（关键寄存器）

| 地址 | 名称 | 说明 |
|------|------|------|
| 0xFF00 | P1/JOYP | 手柄输入 |
| 0xFF01 | SB | 串行传输数据 |
| 0xFF02 | SC | 串行传输控制 |
| 0xFF04 | DIV | 分频器寄存器（写入任何值重置为 0） |
| 0xFF05 | TIMA | 定时器计数器 |
| 0xFF06 | TMA | 定时器模数 |
| 0xFF07 | TAC | 定时器控制 |
| 0xFF0F | IF | 中断标志 |
| 0xFF10-0xFF3F | APU 寄存器 | 音频控制 |
| 0xFF40 | LCDC | LCD 控制 |
| 0xFF41 | STAT | LCD 状态 |
| 0xFF42 | SCY | 背景滚动 Y |
| 0xFF43 | SCX | 背景滚动 X |
| 0xFF44 | LY | 当前扫描线（只读） |
| 0xFF45 | LYC | LY 比较值 |
| 0xFF46 | DMA | OAM DMA 传输 |
| 0xFF47 | BGP | 背景调色板 |
| 0xFF48 | OBP0 | 精灵调色板 0 |
| 0xFF49 | OBP1 | 精灵调色板 1 |
| 0xFF4A | WY | 窗口 Y 位置 |
| 0xFF4B | WX | 窗口 X 位置 |
| 0xFFFF | IE | 中断使能 |

#### 5.3.4 特殊内存访问规则

1. **OAM DMA**：写入 0xFF46 触发 DMA 传输，从源地址复制 160 字节到 OAM。传输期间（160 M-cycles = 640 T-cycles），CPU 仅能访问 HRAM (0xFF80-0xFFFE)
2. **VRAM 访问限制**：PPU Mode 3 期间，CPU 读 VRAM 返回 0xFF
3. **OAM 访问限制**：PPU Mode 2 和 Mode 3 期间，CPU 读 OAM 返回 0xFF
4. **Echo RAM**：0xE000-0xFDFF 镜像 0xC000-0xDDFF，写入同步到 WRAM
5. **DIV 寄存器**：写入任何值都将 DIV 和内部 16-bit 计数器重置为 0

---

### 5.4 MBC3 模块

#### 5.4.1 Bank 切换逻辑

```
写入 0x0000-0x1FFF: RAM/RTC 使能（0x0A = 使能，其他 = 禁用）
写入 0x2000-0x3FFF: ROM Bank 选择（7-bit，0 自动映射为 1）
写入 0x4000-0x5FFF: RAM Bank / RTC 寄存器选择
    0x00-0x03: RAM Bank 0-3
    0x08-0x0C: RTC 寄存器 S/M/H/DL/DH
写入 0x6000-0x7FFF: Latch Clock Data（写入 0x00 后写入 0x01 锁存）
```

#### 5.4.2 RTC 寄存器

| 寄存器 | 地址编号 | 范围 | 说明 |
|--------|---------|------|------|
| RTC S | 0x08 | 0-59 | 秒 |
| RTC M | 0x09 | 0-59 | 分 |
| RTC H | 0x0A | 0-23 | 时 |
| RTC DL | 0x0B | 0-255 | 天数低 8 位 |
| RTC DH | 0x0C | 见下 | 天数高位 + 控制 |

RTC DH 位定义：
- Bit 0: 天数第 9 位
- Bit 6: HALT（0=运行, 1=停止）
- Bit 7: Day Counter Carry（天数溢出 512 时置位）

#### 5.4.3 数据模型

```python
class MBC3State(BaseModel):
    """MBC3 控制器状态。"""
    rom_bank: int = Field(default=1, ge=1, le=127)
    ram_bank: int = Field(default=0, ge=0, le=3)
    ram_rtc_enabled: bool = False
    rtc_selected: bool = False
    rtc_register: int = Field(default=0x08, ge=0x08, le=0x0C)
    latch_pending: bool = False

    # RTC 寄存器
    rtc_s: int = Field(default=0, ge=0, le=59)
    rtc_m: int = Field(default=0, ge=0, le=59)
    rtc_h: int = Field(default=0, ge=0, le=23)
    rtc_dl: int = Field(default=0, ge=0, le=255)
    rtc_dh: int = Field(default=0, ge=0, le=0xFF)

    # 锁存副本
    latched_s: int = 0
    latched_m: int = 0
    latched_h: int = 0
    latched_dl: int = 0
    latched_dh: int = 0

    # SRAM (4 banks × 8KB)
    sram: bytearray = Field(
        default_factory=lambda: bytearray(0x8000)
    )
```

---

### 5.5 PPU 模块（解决 P-02, P-05, P-06）

#### 5.5.1 PPU 状态机精确时序

PPU 以 **456 T-cycles 每扫描线** 运行，共 **154 扫描线** 每帧。

```
一帧 = 154 扫描线 × 456 T-cycles = 70,224 T-cycles

扫描线 0-143（可见行，共 144 行）:
  ┌──────────────┬───────────────────┬──────────────────┐
  │  Mode 2      │    Mode 3         │   Mode 0         │
  │  OAM Scan    │    Drawing        │   HBlank         │
  │  80 T-cycles │  172~289 T-cycles │  87~204 T-cycles │
  └──────────────┴───────────────────┴──────────────────┘
  (每行总计恒为 456 T-cycles)

扫描线 144-153（VBlank，共 10 行）:
  ┌──────────────────────────────────────────────────────┐
  │                    Mode 1 (VBlank)                    │
  │                    456 T-cycles/行                    │
  │                    共 4560 T-cycles                   │
  └──────────────────────────────────────────────────────┘
```

**Mode 3 可变时序说明**：
- 基准 172 T-cycles
- 每个当前行上的精灵（最多 10 个）额外增加约 6-12 T-cycles
- SCX 的低 3 位（滚动偏移的像素部分）会额外增加 0-7 T-cycles
- 窗口激活后额外增加约 6 T-cycles
- Mode 0 的持续时间 = 456 - 80 - Mode 3 实际时间

#### 5.5.2 数据模型

```python
from enum import IntEnum

class PPUMode(IntEnum):
    """PPU 工作模式。"""
    HBLANK = 0
    VBLANK = 1
    OAM_SCAN = 2
    DRAWING = 3


class PPUState(BaseModel):
    """PPU 完整状态。"""
    mode: PPUMode = PPUMode.OAM_SCAN
    line: int = Field(default=0, ge=0, le=153)        # LY
    line_compare: int = Field(default=0, ge=0, le=153) # LYC
    cycle_counter: int = 0    # 当前扫描线内已消耗的 T-cycles
    frame_ready: bool = False # 一帧渲染完成标志

    # LCDC 寄存器 (0xFF40) 各 bit
    lcd_enabled: bool = True           # Bit 7
    window_tilemap_area: bool = False  # Bit 6: 0=9800, 1=9C00
    window_enabled: bool = False       # Bit 5
    bg_window_tiledata: bool = True    # Bit 4: 0=8800, 1=8000
    bg_tilemap_area: bool = False      # Bit 3: 0=9800, 1=9C00
    obj_size: bool = False             # Bit 2: 0=8x8, 1=8x16
    obj_enabled: bool = False          # Bit 1
    bg_window_enabled: bool = True     # Bit 0

    # STAT 寄存器 (0xFF41) 中断使能位
    lyc_interrupt_enabled: bool = False    # Bit 6
    mode2_interrupt_enabled: bool = False  # Bit 5
    mode1_interrupt_enabled: bool = False  # Bit 4
    mode0_interrupt_enabled: bool = False  # Bit 3

    # 内部状态
    window_line_counter: int = 0  # 窗口内部行计数器
    stat_irq_line: bool = False   # STAT IRQ 信号线（用于 IRQ blocking）


class SpriteAttribute(BaseModel):
    """OAM 精灵属性（4 字节）。"""
    y_pos: int = Field(ge=0, le=255)       # 屏幕 Y + 16
    x_pos: int = Field(ge=0, le=255)       # 屏幕 X + 8
    tile_index: int = Field(ge=0, le=255)  # Tile 编号
    flags: int = Field(ge=0, le=255)       # 属性标志

    @property
    def priority(self) -> bool:
        """Bit 7: BG 和 Window 覆盖精灵。"""
        return bool(self.flags & 0x80)

    @property
    def y_flip(self) -> bool:
        """Bit 6: Y 轴翻转。"""
        return bool(self.flags & 0x40)

    @property
    def x_flip(self) -> bool:
        """Bit 5: X 轴翻转。"""
        return bool(self.flags & 0x20)

    @property
    def palette(self) -> int:
        """Bit 4: 调色板选择 (0=OBP0, 1=OBP1)。"""
        return (self.flags >> 4) & 1
```

#### 5.5.3 DMG 调色板精确 RGB 值（解决 P-06）

```python
import numpy as np
from numpy.typing import NDArray

# DMG 经典绿色调色板（基于真实硬件测量）
DMG_COLORS: dict[int, tuple[int, int, int]] = {
    0: (0xE0, 0xF8, 0xD0),  # 最浅（白/浅绿）
    1: (0x88, 0xC0, 0x70),  # 浅灰
    2: (0x34, 0x68, 0x56),  # 深灰
    3: (0x08, 0x18, 0x20),  # 最深（黑）
}

# 调色板解码函数
def decode_palette(palette_byte: int) -> list[int]:
    """将调色板寄存器（BGP/OBP0/OBP1）解码为 4 个颜色索引。

    Args:
        palette_byte: 调色板寄存器值 (0xFF47/0xFF48/0xFF49)

    Returns:
        长度为 4 的列表，每个元素是 0-3 的颜色编号。
    """
    return [
        (palette_byte >> (i * 2)) & 0x03
        for i in range(4)
    ]
```

#### 5.5.4 PPU 步进逻辑

```python
from dataclasses import dataclass

@dataclass
class PPUStepResult:
    """PPU step 返回结果。"""
    vblank_triggered: bool = False
    stat_interrupt: bool = False


class PPU:
    """PPU (Pixel Processing Unit) 实现。"""

    SCREEN_WIDTH: int = 160
    SCREEN_HEIGHT: int = 144
    SCANLINES_PER_FRAME: int = 154
    CYCLES_PER_SCANLINE: int = 456
    OAM_SCAN_CYCLES: int = 80
    MAX_SPRITES_PER_LINE: int = 10

    def __init__(self, memory: "Memory") -> None:
        self.memory = memory
        self.state = PPUState()
        self.framebuffer: NDArray[np.uint8] = np.zeros(
            (self.SCREEN_WIDTH, self.SCREEN_HEIGHT, 3),
            dtype=np.uint8
        )
        self._sprite_buffer: list[SpriteAttribute] = []

    def step(self, cycles: int) -> PPUStepResult:
        """推进 PPU 指定的 T-cycles。

        Args:
            cycles: 要推进的 T-cycles 数。

        Returns:
            PPUStepResult，包含是否触发 VBlank 和 STAT 中断。
        """
        result = PPUStepResult()

        # ⚠️ 解决 P-05: LCD 禁用时的特殊处理
        if not self.state.lcd_enabled:
            # LCD 禁用时：
            # - LY 锁定为 0
            # - 模式锁定为 Mode 0
            # - 不触发任何中断
            # - cycle_counter 不推进
            self.state.line = 0
            self.state.mode = PPUMode.HBLANK
            self.state.cycle_counter = 0
            return result

        self.state.cycle_counter += cycles

        # 根据当前模式处理状态转换
        if self.state.mode == PPUMode.OAM_SCAN:
            if self.state.cycle_counter >= self.OAM_SCAN_CYCLES:
                self._enter_mode3()

        elif self.state.mode == PPUMode.DRAWING:
            mode3_duration = self._calculate_mode3_duration()
            if self.state.cycle_counter >= self.OAM_SCAN_CYCLES + mode3_duration:
                self._render_scanline()
                self._enter_mode0()
                if self.state.mode0_interrupt_enabled:
                    result.stat_interrupt = True

        elif self.state.mode == PPUMode.HBLANK:
            if self.state.cycle_counter >= self.CYCLES_PER_SCANLINE:
                self.state.cycle_counter -= self.CYCLES_PER_SCANLINE
                self.state.line += 1

                if self.state.line == self.SCREEN_HEIGHT:
                    # 进入 VBlank
                    self._enter_mode1()
                    result.vblank_triggered = True
                    self.memory.set_interrupt_flag(InterruptType.VBLANK)
                    if self.state.mode1_interrupt_enabled:
                        result.stat_interrupt = True
                else:
                    # 下一可见行
                    self._enter_mode2()
                    if self.state.mode2_interrupt_enabled:
                        result.stat_interrupt = True

                # LYC 比较
                if self.state.line == self.state.line_compare:
                    if self.state.lyc_interrupt_enabled:
                        result.stat_interrupt = True

        elif self.state.mode == PPUMode.VBLANK:
            if self.state.cycle_counter >= self.CYCLES_PER_SCANLINE:
                self.state.cycle_counter -= self.CYCLES_PER_SCANLINE
                self.state.line += 1

                if self.state.line > 153:
                    # 新一帧开始
                    self.state.line = 0
                    self.state.window_line_counter = 0
                    self._enter_mode2()
                    if self.state.mode2_interrupt_enabled:
                        result.stat_interrupt = True

                # LYC 比较（VBlank 期间也要检查）
                if self.state.line == self.state.line_compare:
                    if self.state.lyc_interrupt_enabled:
                        result.stat_interrupt = True

        # ⚠️ STAT IRQ Blocking：只在信号从低→高变化时才触发中断
        if result.stat_interrupt:
            if not self.state.stat_irq_line:
                self.memory.set_interrupt_flag(InterruptType.STAT)
            self.state.stat_irq_line = True
        else:
            self.state.stat_irq_line = False

        return result

    def _calculate_mode3_duration(self) -> int:
        """计算 Mode 3 的可变持续时间。"""
        duration = 172  # 基准值

        # SCX 低 3 位导致的额外周期
        scx = self.memory.read_byte(0xFF43)
        duration += scx & 0x07

        # 当前行的精灵数量
        duration += len(self._sprite_buffer) * 6  # 每个精灵约 6 cycles

        # 窗口激活
        if self.state.window_enabled:
            wy = self.memory.read_byte(0xFF4A)
            wx = self.memory.read_byte(0xFF4B)
            if self.state.line >= wy and wx <= 166:
                duration += 6

        return min(duration, 289)  # 上限

    def _enter_mode0(self) -> None:
        self.state.mode = PPUMode.HBLANK

    def _enter_mode1(self) -> None:
        self.state.mode = PPUMode.VBLANK

    def _enter_mode2(self) -> None:
        self.state.mode = PPUMode.OAM_SCAN
        self._oam_scan()

    def _enter_mode3(self) -> None:
        self.state.mode = PPUMode.DRAWING
```

#### 5.5.5 渲染管线

```python
    def _oam_scan(self) -> None:
        """Mode 2: 扫描 OAM，找出当前扫描线要渲染的精灵（最多 10 个）。"""
        self._sprite_buffer = []
        sprite_height = 16 if self.state.obj_size else 8

        for i in range(40):  # OAM 中最多 40 个精灵
            addr = 0xFE00 + i * 4
            y_pos = self.memory.read_byte(addr)
            x_pos = self.memory.read_byte(addr + 1)
            tile_idx = self.memory.read_byte(addr + 2)
            flags = self.memory.read_byte(addr + 3)

            # 检查精灵是否在当前扫描线上
            screen_y = y_pos - 16
            if screen_y <= self.state.line < screen_y + sprite_height:
                self._sprite_buffer.append(SpriteAttribute(
                    y_pos=y_pos,
                    x_pos=x_pos,
                    tile_index=tile_idx,
                    flags=flags
                ))
                if len(self._sprite_buffer) >= self.MAX_SPRITES_PER_LINE:
                    break

        # DMG 上按 X 坐标排序（X 小的优先级高，X 相同按 OAM 索引）
        self._sprite_buffer.sort(key=lambda s: s.x_pos)

    def _render_scanline(self) -> None:
        """Mode 3: 渲染当前扫描线的像素。"""
        line = self.state.line
        if line >= self.SCREEN_HEIGHT:
            return

        bgp = decode_palette(self.memory.read_byte(0xFF47))
        obp0 = decode_palette(self.memory.read_byte(0xFF48))
        obp1 = decode_palette(self.memory.read_byte(0xFF49))

        # 背景/窗口颜色编号缓冲区（用于精灵优先级判断）
        bg_color_ids = [0] * self.SCREEN_WIDTH

        # 1. 渲染背景
        if self.state.bg_window_enabled:
            self._render_bg_line(line, bgp, bg_color_ids)

        # 2. 渲染窗口（在背景之上）
        if self.state.bg_window_enabled and self.state.window_enabled:
            self._render_window_line(line, bgp, bg_color_ids)

        # 3. 渲染精灵（在最上层）
        if self.state.obj_enabled:
            self._render_sprites_line(line, obp0, obp1, bg_color_ids)

    def _render_bg_line(
        self,
        line: int,
        palette: list[int],
        bg_color_ids: list[int]
    ) -> None:
        """渲染一行背景像素。"""
        scy = self.memory.read_byte(0xFF42)
        scx = self.memory.read_byte(0xFF43)

        tilemap_base = 0x9C00 if self.state.bg_tilemap_area else 0x9800
        tiledata_base = 0x8000 if self.state.bg_window_tiledata else 0x8800

        y = (line + scy) & 0xFF
        tile_row = y // 8
        pixel_row = y % 8

        for x in range(self.SCREEN_WIDTH):
            scrolled_x = (x + scx) & 0xFF
            tile_col = scrolled_x // 8
            pixel_col = scrolled_x % 8

            # 获取 tile 编号
            tilemap_addr = tilemap_base + tile_row * 32 + tile_col
            tile_num = self.memory.read_byte(tilemap_addr)

            # 计算 tile 数据地址
            if self.state.bg_window_tiledata:
                tile_addr = tiledata_base + tile_num * 16
            else:
                # 0x8800 模式：tile_num 是有符号数
                signed_num = tile_num if tile_num < 128 else tile_num - 256
                tile_addr = 0x9000 + signed_num * 16

            # 读取 tile 行数据（2 字节）
            byte1 = self.memory.read_byte(tile_addr + pixel_row * 2)
            byte2 = self.memory.read_byte(tile_addr + pixel_row * 2 + 1)

            # 提取颜色编号（bit 7 = 最左像素）
            bit = 7 - pixel_col
            color_id = ((byte2 >> bit) & 1) << 1 | ((byte1 >> bit) & 1)
            bg_color_ids[x] = color_id

            # 应用调色板
            color = palette[color_id]
            rgb = DMG_COLORS[color]
            self.framebuffer[x, line] = rgb

    def _render_window_line(
        self,
        line: int,
        palette: list[int],
        bg_color_ids: list[int]
    ) -> None:
        """渲染一行窗口像素。"""
        wy = self.memory.read_byte(0xFF4A)
        wx = self.memory.read_byte(0xFF4B) - 7  # WX 偏移

        if line < wy or wx >= self.SCREEN_WIDTH:
            return

        tilemap_base = 0x9C00 if self.state.window_tilemap_area else 0x9800
        tiledata_base = 0x8000 if self.state.bg_window_tiledata else 0x8800

        win_y = self.state.window_line_counter
        tile_row = win_y // 8
        pixel_row = win_y % 8

        rendered = False
        for x in range(max(0, wx), self.SCREEN_WIDTH):
            rendered = True
            win_x = x - wx
            tile_col = win_x // 8
            pixel_col = win_x % 8

            tilemap_addr = tilemap_base + tile_row * 32 + tile_col
            tile_num = self.memory.read_byte(tilemap_addr)

            if self.state.bg_window_tiledata:
                tile_addr = tiledata_base + tile_num * 16
            else:
                signed_num = tile_num if tile_num < 128 else tile_num - 256
                tile_addr = 0x9000 + signed_num * 16

            byte1 = self.memory.read_byte(tile_addr + pixel_row * 2)
            byte2 = self.memory.read_byte(tile_addr + pixel_row * 2 + 1)

            bit = 7 - pixel_col
            color_id = ((byte2 >> bit) & 1) << 1 | ((byte1 >> bit) & 1)
            bg_color_ids[x] = color_id

            color = palette[color_id]
            rgb = DMG_COLORS[color]
            self.framebuffer[x, line] = rgb

        if rendered:
            self.state.window_line_counter += 1

    def _render_sprites_line(
        self,
        line: int,
        obp0: list[int],
        obp1: list[int],
        bg_color_ids: list[int]
    ) -> None:
        """渲染一行精灵像素。"""
        sprite_height = 16 if self.state.obj_size else 8

        # 反向遍历：列表前面的精灵优先级更高，后渲染覆盖先渲染
        for sprite in reversed(self._sprite_buffer):
            sx = sprite.x_pos - 8
            sy = sprite.y_pos - 16

            if sx <= -8 or sx >= self.SCREEN_WIDTH:
                continue

            # 计算精灵行内偏移
            row = line - sy
            tile_idx = sprite.tile_index
            if self.state.obj_size:
                tile_idx &= 0xFE  # 8x16 模式：忽略最低位
                if sprite.y_flip:
                    row = sprite_height - 1 - row
                if row >= 8:
                    tile_idx += 1
                    row -= 8
            else:
                if sprite.y_flip:
                    row = 7 - row

            # 读取 tile 数据（精灵 tile 始终在 0x8000-0x8FFF）
            tile_addr = 0x8000 + tile_idx * 16 + row * 2
            byte1 = self.memory.read_byte(tile_addr)
            byte2 = self.memory.read_byte(tile_addr + 1)

            palette = obp1 if sprite.palette == 1 else obp0

            for pixel in range(8):
                px = sx + pixel
                if 0 <= px < self.SCREEN_WIDTH:
                    bit = 7 - pixel if not sprite.x_flip else pixel
                    color_id = ((byte2 >> bit) & 1) << 1 | ((byte1 >> bit) & 1)

                    # 颜色 0 为透明
                    if color_id == 0:
                        continue

                    # BG-over-OBJ 优先级：如果精灵标记了 priority
                    # 且背景颜色不为 0，则背景覆盖精灵
                    if sprite.priority and bg_color_ids[px] != 0:
                        continue

                    color = palette[color_id]
                    rgb = DMG_COLORS[color]
                    self.framebuffer[px, line] = rgb
```

#### 5.5.6 LCD 禁用/启用处理（解决 P-05）

```python
    def write_lcdc(self, value: int) -> None:
        """处理 LCDC 寄存器 (0xFF40) 写入。"""
        was_enabled = self.state.lcd_enabled
        self.state.lcd_enabled = bool(value & 0x80)

        if was_enabled and not self.state.lcd_enabled:
            # LCD 被禁用
            # 1. LY 立即重置为 0
            self.state.line = 0
            # 2. 模式重置为 Mode 0 (HBlank)
            self.state.mode = PPUMode.HBLANK
            # 3. cycle_counter 重置
            self.state.cycle_counter = 0
            # 4. 清除帧缓冲区为白色
            self.framebuffer[:] = DMG_COLORS[0]
            # ⚠️ 警告：LCD 只能在 VBlank 期间安全禁用
            #    在其他时间禁用可能损坏真实硬件

        if not was_enabled and self.state.lcd_enabled:
            # LCD 被启用
            # 1. 从 Mode 2 (OAM Scan) 开始
            self.state.mode = PPUMode.OAM_SCAN
            self.state.cycle_counter = 0
            self.state.line = 0
            self.state.window_line_counter = 0
            # 2. STAT IRQ 线重置
            self.state.stat_irq_line = False

        # 更新其他 LCDC 位...
        self.state.window_tilemap_area = bool(value & 0x40)
        self.state.window_enabled = bool(value & 0x20)
        self.state.bg_window_tiledata = bool(value & 0x10)
        self.state.bg_tilemap_area = bool(value & 0x08)
        self.state.obj_size = bool(value & 0x04)
        self.state.obj_enabled = bool(value & 0x02)
        self.state.bg_window_enabled = bool(value & 0x01)
```

#### 5.5.7 STAT IRQ Blocking

```
⚠️ STAT 中断的正确触发逻辑：

STAT 中断并非在每次条件满足时都触发。PPU 内部维护一条 "STAT IRQ 信号线"：

  stat_irq = (mode0_int_enable AND mode==0) OR
             (mode1_int_enable AND mode==1) OR
             (mode2_int_enable AND mode==2) OR
             (lyc_int_enable AND LY==LYC)

只有当此信号线从 LOW → HIGH（上升沿）时，才触发 STAT 中断。
如果信号线已经为 HIGH（例如 LYC 中断和 Mode 2 中断同时发生），
只触发一次中断，不会重复触发。

这就是 "STAT IRQ Blocking"，许多模拟器未正确实现此行为。
```

---

### 5.6 APU 模块（解决 P-03, P-04）

#### 5.6.1 APU 架构概览

```
┌─────────────────────────────────────────────────────────┐
│                        APU                               │
│                                                          │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐   │
│  │Channel 1 │ │Channel 2 │ │Channel 3 │ │Channel 4 │   │
│  │ 方波     │ │ 方波     │ │ 自定义   │ │ 噪声     │   │
│  │+频率扫频 │ │          │ │ 波形表   │ │ LFSR     │   │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘   │
│       │            │            │            │           │
│       ▼            ▼            ▼            ▼           │
│  ┌──────────────────────────────────────────────────┐   │
│  │                  混音器 (Mixer)                    │   │
│  │          NR51: 声道到输出的路由控制                  │   │
│  └────────────────────┬─────────────────────────────┘   │
│                       ▼                                  │
│  ┌──────────────────────────────────────────────────┐   │
│  │             主音量控制 (NR50)                      │   │
│  │         SO1 (右) / SO2 (左) 音量                   │   │
│  └────────────────────┬─────────────────────────────┘   │
│                       ▼                                  │
│  ┌──────────────────────────────────────────────────┐   │
│  │           音频缓冲区 → Pygame 输出                 │   │
│  └──────────────────────────────────────────────────┘   │
│                                                          │
│  ┌──────────────────────────────────────────────────┐   │
│  │           Frame Sequencer (512 Hz)                │   │
│  │  Step 0: Length           Step 4: Length           │   │
│  │  Step 1: —               Step 5: —                │   │
│  │  Step 2: Length+Sweep     Step 6: Length           │   │
│  │  Step 3: —               Step 7: Envelope         │   │
│  └──────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
```

#### 5.6.2 APU 寄存器映射

| 地址 | 名称 | Channel | 说明 |
|------|------|---------|------|
| 0xFF10 | NR10 | CH1 | 频率扫频（Sweep） |
| 0xFF11 | NR11 | CH1 | 占空比 + 长度 |
| 0xFF12 | NR12 | CH1 | 音量包络 |
| 0xFF13 | NR13 | CH1 | 频率低 8 位 |
| 0xFF14 | NR14 | CH1 | 触发 + 长度使能 + 频率高 3 位 |
| 0xFF16 | NR21 | CH2 | 占空比 + 长度 |
| 0xFF17 | NR22 | CH2 | 音量包络 |
| 0xFF18 | NR23 | CH2 | 频率低 8 位 |
| 0xFF19 | NR24 | CH2 | 触发 + 长度使能 + 频率高 3 位 |
| 0xFF1A | NR30 | CH3 | 声道开关 |
| 0xFF1B | NR31 | CH3 | 长度 |
| 0xFF1C | NR32 | CH3 | 输出级别 |
| 0xFF1D | NR33 | CH3 | 频率低 8 位 |
| 0xFF1E | NR34 | CH3 | 触发 + 长度使能 + 频率高 3 位 |
| 0xFF20 | NR41 | CH4 | 长度 |
| 0xFF21 | NR42 | CH4 | 音量包络 |
| 0xFF22 | NR43 | CH4 | 多项式计数器（LFSR 配置） |
| 0xFF23 | NR44 | CH4 | 触发 + 长度使能 |
| 0xFF24 | NR50 | — | 主音量 (SO1/SO2) |
| 0xFF25 | NR51 | — | 声道路由 |
| 0xFF26 | NR52 | — | 全局音频开关 + 状态 |
| 0xFF30-0xFF3F | Wave RAM | CH3 | 波形数据（16 字节 = 32 个 4-bit 采样） |

#### 5.6.3 数据模型

```python
class SquareChannelState(BaseModel):
    """方波通道状态（Channel 1 & 2）。"""
    enabled: bool = False
    dac_enabled: bool = False

    # 占空比 (0-3 对应 12.5%, 25%, 50%, 75%)
    duty: int = Field(default=0, ge=0, le=3)
    duty_position: int = Field(default=0, ge=0, le=7)

    # 频率
    frequency: int = Field(default=0, ge=0, le=2047)  # 11-bit
    frequency_timer: int = 0

    # 音量包络
    volume: int = Field(default=0, ge=0, le=15)
    volume_initial: int = Field(default=0, ge=0, le=15)
    envelope_direction: int = 0  # 0=递减, 1=递增
    envelope_period: int = Field(default=0, ge=0, le=7)
    envelope_timer: int = 0

    # 长度
    length_counter: int = Field(default=0, ge=0, le=64)
    length_enabled: bool = False

    # 频率扫频（仅 Channel 1）
    sweep_period: int = Field(default=0, ge=0, le=7)
    sweep_direction: int = 0  # 0=递增, 1=递减
    sweep_shift: int = Field(default=0, ge=0, le=7)
    sweep_timer: int = 0
    sweep_enabled: bool = False
    sweep_shadow_freq: int = 0
    sweep_negate_used: bool = False


class WaveChannelState(BaseModel):
    """波形通道状态（Channel 3）。"""
    enabled: bool = False
    dac_enabled: bool = False

    frequency: int = Field(default=0, ge=0, le=2047)
    frequency_timer: int = 0
    position: int = Field(default=0, ge=0, le=31)  # 32 个采样位置

    # 输出级别 (0=静音, 1=100%, 2=50%, 3=25%)
    output_level: int = Field(default=0, ge=0, le=3)

    length_counter: int = Field(default=0, ge=0, le=256)
    length_enabled: bool = False

    # 波形 RAM (16 bytes = 32 × 4-bit 采样)
    wave_ram: bytearray = Field(
        default_factory=lambda: bytearray(16)
    )


class NoiseChannelState(BaseModel):
    """噪声通道状态（Channel 4）。"""
    enabled: bool = False
    dac_enabled: bool = False

    # LFSR (Linear Feedback Shift Register)
    lfsr: int = Field(default=0x7FFF, ge=0, le=0x7FFF)  # 15-bit
    width_mode: bool = False  # False=15-bit, True=7-bit

    # 时钟
    clock_shift: int = Field(default=0, ge=0, le=15)
    divisor_code: int = Field(default=0, ge=0, le=7)
    frequency_timer: int = 0

    # 音量包络
    volume: int = Field(default=0, ge=0, le=15)
    volume_initial: int = Field(default=0, ge=0, le=15)
    envelope_direction: int = 0
    envelope_period: int = Field(default=0, ge=0, le=7)
    envelope_timer: int = 0

    # 长度
    length_counter: int = Field(default=0, ge=0, le=64)
    length_enabled: bool = False


class APUState(BaseModel):
    """APU 完整状态。"""
    enabled: bool = True  # NR52 bit 7

    channel1: SquareChannelState = Field(
        default_factory=SquareChannelState
    )
    channel2: SquareChannelState = Field(
        default_factory=SquareChannelState
    )
    channel3: WaveChannelState = Field(
        default_factory=WaveChannelState
    )
    channel4: NoiseChannelState = Field(
        default_factory=NoiseChannelState
    )

    # NR50: 主音量
    so1_volume: int = Field(default=7, ge=0, le=7)  # 右
    so2_volume: int = Field(default=7, ge=0, le=7)  # 左

    # NR51: 声道路由
    nr51: int = Field(default=0xFF, ge=0x00, le=0xFF)

    # Frame Sequencer
    frame_sequencer_step: int = Field(default=0, ge=0, le=7)
    frame_sequencer_timer: int = 0

    # 下采样
    downsample_timer: int = 0
```

#### 5.6.4 Frame Sequencer

```python
FRAME_SEQUENCER_PERIOD: int = 8192  # T-cycles (4194304 / 512 Hz)

# 占空比波形表
DUTY_WAVEFORMS: list[list[int]] = [
    [0, 0, 0, 0, 0, 0, 0, 1],  # 12.5%
    [1, 0, 0, 0, 0, 0, 0, 1],  # 25%
    [1, 0, 0, 0, 0, 1, 1, 1],  # 50%
    [0, 1, 1, 1, 1, 1, 1, 0],  # 75%
]

# LFSR 噪声通道除数表
NOISE_DIVISORS: list[int] = [8, 16, 32, 48, 64, 80, 96, 112]


class APU:
    """Audio Processing Unit 实现。"""

    SAMPLE_RATE: int = 44100
    # 每个音频采样对应的 CPU T-cycles
    CYCLES_PER_SAMPLE: float = 4_194_304 / 44100  # ≈ 95.1

    def __init__(self) -> None:
        self.state = APUState()
        self._audio_buffer: list[tuple[float, float]] = []  # (left, right)

    def step(self, cycles: int) -> None:
        """推进 APU 指定的 T-cycles。"""
        if not self.state.enabled:
            return

        for _ in range(cycles):
            self._tick()

    def _tick(self) -> None:
        """单个 T-cycle 推进。"""
        # 1. Frame Sequencer
        self.state.frame_sequencer_timer += 1
        if self.state.frame_sequencer_timer >= FRAME_SEQUENCER_PERIOD:
            self.state.frame_sequencer_timer = 0
            self._clock_frame_sequencer()

        # 2. 通道频率定时器
        self._tick_channel1()
        self._tick_channel2()
        self._tick_channel3()
        self._tick_channel4()

        # 3. 下采样（生成音频输出采样）
        self.state.downsample_timer += 1
        if self.state.downsample_timer >= int(self.CYCLES_PER_SAMPLE):
            self.state.downsample_timer = 0
            self._generate_sample()

    def _clock_frame_sequencer(self) -> None:
        """Frame Sequencer 步进（512 Hz，8 步循环）。"""
        step = self.state.frame_sequencer_step

        # Step 0, 2, 4, 6: 更新长度计数器 (256 Hz)
        if step % 2 == 0:
            self._clock_length_counters()

        # Step 2, 6: 更新频率扫频 (128 Hz)
        if step in (2, 6):
            self._clock_sweep()

        # Step 7: 更新音量包络 (64 Hz)
        if step == 7:
            self._clock_envelopes()

        self.state.frame_sequencer_step = (step + 1) % 8

    def _clock_length_counters(self) -> None:
        """更新所有通道的长度计数器。"""
        for ch in [self.state.channel1, self.state.channel2,
                   self.state.channel3, self.state.channel4]:
            if ch.length_enabled and ch.length_counter > 0:
                ch.length_counter -= 1
                if ch.length_counter == 0:
                    ch.enabled = False

    def _clock_sweep(self) -> None:
        """更新 Channel 1 的频率扫频。"""
        ch = self.state.channel1
        if not ch.sweep_enabled or ch.sweep_period == 0:
            return

        ch.sweep_timer -= 1
        if ch.sweep_timer <= 0:
            ch.sweep_timer = ch.sweep_period if ch.sweep_period else 8

            new_freq = self._calculate_sweep_frequency()
            if new_freq <= 2047 and ch.sweep_shift > 0:
                ch.frequency = new_freq
                ch.sweep_shadow_freq = new_freq
                # 溢出检查
                if self._calculate_sweep_frequency() > 2047:
                    ch.enabled = False

    def _calculate_sweep_frequency(self) -> int:
        """计算扫频后的新频率。"""
        ch = self.state.channel1
        delta = ch.sweep_shadow_freq >> ch.sweep_shift
        if ch.sweep_direction:
            ch.sweep_negate_used = True
            return ch.sweep_shadow_freq - delta
        else:
            return ch.sweep_shadow_freq + delta

    def _clock_envelopes(self) -> None:
        """更新 Channel 1, 2, 4 的音量包络。"""
        for ch in [self.state.channel1, self.state.channel2,
                   self.state.channel4]:
            if ch.envelope_period == 0:
                continue
            ch.envelope_timer -= 1
            if ch.envelope_timer <= 0:
                ch.envelope_timer = ch.envelope_period
                if ch.envelope_direction and ch.volume < 15:
                    ch.volume += 1
                elif not ch.envelope_direction and ch.volume > 0:
                    ch.volume -= 1

    def _tick_channel1(self) -> None:
        """Channel 1 频率定时器步进。"""
        ch = self.state.channel1
        ch.frequency_timer -= 1
        if ch.frequency_timer <= 0:
            ch.frequency_timer = (2048 - ch.frequency) * 4
            ch.duty_position = (ch.duty_position + 1) % 8

    def _tick_channel2(self) -> None:
        """Channel 2 频率定时器步进。"""
        ch = self.state.channel2
        ch.frequency_timer -= 1
        if ch.frequency_timer <= 0:
            ch.frequency_timer = (2048 - ch.frequency) * 4
            ch.duty_position = (ch.duty_position + 1) % 8

    def _tick_channel3(self) -> None:
        """Channel 3 频率定时器步进。"""
        ch = self.state.channel3
        ch.frequency_timer -= 1
        if ch.frequency_timer <= 0:
            ch.frequency_timer = (2048 - ch.frequency) * 2
            ch.position = (ch.position + 1) % 32

    def _tick_channel4(self) -> None:
        """Channel 4 LFSR 步进。"""
        ch = self.state.channel4
        ch.frequency_timer -= 1
        if ch.frequency_timer <= 0:
            divisor = NOISE_DIVISORS[ch.divisor_code]
            ch.frequency_timer = divisor << ch.clock_shift

            # LFSR 反馈
            xor_bit = (ch.lfsr & 1) ^ ((ch.lfsr >> 1) & 1)
            ch.lfsr = (ch.lfsr >> 1) | (xor_bit << 14)
            if ch.width_mode:
                ch.lfsr &= ~(1 << 6)
                ch.lfsr |= xor_bit << 6

    def _get_channel_output(self, channel_num: int) -> float:
        """获取指定通道的当前输出值（-1.0 到 1.0）。"""
        if channel_num == 1:
            ch = self.state.channel1
            if not ch.enabled or not ch.dac_enabled:
                return 0.0
            wave = DUTY_WAVEFORMS[ch.duty][ch.duty_position]
            return ((ch.volume * wave) / 15.0) * 2.0 - 1.0

        elif channel_num == 2:
            ch = self.state.channel2
            if not ch.enabled or not ch.dac_enabled:
                return 0.0
            wave = DUTY_WAVEFORMS[ch.duty][ch.duty_position]
            return ((ch.volume * wave) / 15.0) * 2.0 - 1.0

        elif channel_num == 3:
            ch = self.state.channel3
            if not ch.enabled or not ch.dac_enabled:
                return 0.0
            # 从波形 RAM 读取 4-bit 采样
            byte_idx = ch.position // 2
            sample = ch.wave_ram[byte_idx]
            if ch.position % 2 == 0:
                sample = (sample >> 4) & 0x0F
            else:
                sample = sample & 0x0F

            # 应用输出级别
            shift_amounts = [4, 0, 1, 2]  # 静音, 100%, 50%, 25%
            sample >>= shift_amounts[ch.output_level]

            return (sample / 15.0) * 2.0 - 1.0

        elif channel_num == 4:
            ch = self.state.channel4
            if not ch.enabled or not ch.dac_enabled:
                return 0.0
            # LFSR 的 bit 0 取反作为输出
            output = 1 if (ch.lfsr & 1) == 0 else 0
            return ((ch.volume * output) / 15.0) * 2.0 - 1.0

        return 0.0

    def _generate_sample(self) -> None:
        """生成一个音频采样（左右声道）。"""
        left = 0.0
        right = 0.0

        nr51 = self.state.nr51
        for ch_num in range(1, 5):
            output = self._get_channel_output(ch_num)

            # NR51 路由
            bit = ch_num - 1
            if nr51 & (1 << (bit + 4)):  # SO2 (左)
                left += output
            if nr51 & (1 << bit):        # SO1 (右)
                right += output

        # 应用主音量 (NR50)
        left = left * (self.state.so2_volume + 1) / 32.0
        right = right * (self.state.so1_volume + 1) / 32.0

        # 限幅
        left = max(-1.0, min(1.0, left))
        right = max(-1.0, min(1.0, right))

        self._audio_buffer.append((left, right))

    def get_audio_buffer(self) -> "NDArray[np.int16]":
        """获取并清空音频缓冲区，转换为 Pygame 可用的 numpy 数组。"""
        if not self._audio_buffer:
            return np.array([], dtype=np.int16)

        buffer = self._audio_buffer
        self._audio_buffer = []

        samples = np.array(buffer, dtype=np.float32)
        # 转换为 16-bit PCM
        pcm = (samples * 32767).astype(np.int16)
        return pcm
```

#### 5.6.5 Pygame 音频初始化（解决 P-04）

```python
# ⚠️ 关键：必须在 pygame.init() 之前调用 pre_init
# 否则会使用默认参数导致音频质量差或爆音

pygame.mixer.pre_init(
    frequency=44100,   # 采样率 44.1kHz
    size=-16,          # 16-bit 有符号采样
    channels=2,        # 立体声
    buffer=1024        # 缓冲区大小（太小爆音，太大延迟）
)
pygame.init()

# 每帧应生成的采样数：44100 / 59.7275 ≈ 738 个
SAMPLES_PER_FRAME: int = 738
```

#### 5.6.6 音频同步防累积

```python
def _push_audio(self) -> None:
    """推送音频到 Pygame，防止 LCD 禁用期间累积。"""
    audio_buffer = self.gb.apu.get_audio_buffer()

    # ⚠️ 解决 P-05 扩展：防止音频缓冲区无限累积
    # 当 LCD 禁用时，帧同步可能失效，导致音频采样持续生成但无 VBlank 节拍
    MAX_BUFFER_SAMPLES: int = SAMPLES_PER_FRAME * 3
    if len(audio_buffer) > MAX_BUFFER_SAMPLES:
        audio_buffer = audio_buffer[-SAMPLES_PER_FRAME:]

    if len(audio_buffer) > 0:
        sound = pygame.sndarray.make_sound(audio_buffer)
        sound.play()
```

---

### 5.7 Timer 模块

#### 5.7.1 定时器寄存器

| 地址 | 名称 | 说明 |
|------|------|------|
| 0xFF04 | DIV | 以 16384 Hz 递增（每 256 T-cycles），写入任何值重置为 0 |
| 0xFF05 | TIMA | 定时器计数器，溢出时触发中断并重载 TMA |
| 0xFF06 | TMA | 定时器模数（TIMA 溢出时的重载值） |
| 0xFF07 | TAC | 定时器控制：Bit 2 = 使能，Bit 1-0 = 频率选择 |

#### 5.7.2 TAC 频率选择

| TAC Bit 1-0 | 频率 | 每 N T-cycles 递增 TIMA |
|-------------|------|------------------------|
| 00 | 4096 Hz | 1024 |
| 01 | 262144 Hz | 16 |
| 10 | 65536 Hz | 64 |
| 11 | 16384 Hz | 256 |

#### 5.7.3 实现

```python
TIMER_FREQUENCIES: list[int] = [1024, 16, 64, 256]

class Timer:
    """定时器模块。"""

    def __init__(self, memory: "Memory") -> None:
        self.memory = memory
        self.div_counter: int = 0     # 内部 16-bit 计数器
        self.tima_counter: int = 0    # TIMA 步进计数器
        self.interrupt_pending: bool = False

    def step(self, cycles: int) -> None:
        """推进定时器。"""
        # DIV 始终以 256 T-cycles 递增
        self.div_counter += cycles
        while self.div_counter >= 256:
            self.div_counter -= 256
            div = self.memory.read_byte(0xFF04)
            self.memory.write_byte_internal(0xFF04, (div + 1) & 0xFF)

        # TIMA 仅在使能时递增
        tac = self.memory.read_byte(0xFF07)
        if tac & 0x04:  # 使能位
            freq_divider = TIMER_FREQUENCIES[tac & 0x03]
            self.tima_counter += cycles
            while self.tima_counter >= freq_divider:
                self.tima_counter -= freq_divider
                tima = self.memory.read_byte(0xFF05)
                tima += 1
                if tima > 0xFF:
                    # TIMA 溢出：重载 TMA 并请求中断
                    tma = self.memory.read_byte(0xFF06)
                    self.memory.write_byte_internal(0xFF05, tma)
                    self.interrupt_pending = True
                else:
                    self.memory.write_byte_internal(0xFF05, tima)

    def write_div(self, _value: int) -> None:
        """写入 DIV 寄存器（任何值都重置为 0）。"""
        self.memory.write_byte_internal(0xFF04, 0x00)
        self.div_counter = 0
```

---

### 5.8 Input 模块

#### 5.8.1 Joypad 寄存器 (0xFF00 / P1)

```
Bit 7-6: 未使用
Bit 5:   选择按钮组 (0=选中)
Bit 4:   选择方向组 (0=选中)
Bit 3:   下 / Start     (0=按下)
Bit 2:   上 / Select    (0=按下)
Bit 1:   左 / B         (0=按下)
Bit 0:   右 / A         (0=按下)
```

> ⚠️ 注意：按键状态是**低电平有效**（0=按下，1=未按下）。

#### 5.8.2 默认键盘映射

| Game Boy 按键 | 键盘按键 |
|--------------|---------|
| A | Z |
| B | X |
| Start | Enter |
| Select | Backspace |
| 上 | ↑ |
| 下 | ↓ |
| 左 | ← |
| 右 | → |

#### 5.8.3 实现

```python
class InputHandler:
    """手柄输入处理。"""

    KEYMAP: dict[int, tuple[str, int]] = {
        pygame.K_RIGHT:     ("direction", 0),
        pygame.K_LEFT:      ("direction", 1),
        pygame.K_UP:        ("direction", 2),
        pygame.K_DOWN:      ("direction", 3),
        pygame.K_z:         ("button", 0),  # A
        pygame.K_x:         ("button", 1),  # B
        pygame.K_BACKSPACE: ("button", 2),  # Select
        pygame.K_RETURN:    ("button", 3),  # Start
    }

    def __init__(self, memory: "Memory") -> None:
        self.memory = memory
        self.direction_state: int = 0x0F  # 4 bit，1=未按下
        self.button_state: int = 0x0F

    def handle_event(self, event: pygame.event.Event) -> None:
        """处理 Pygame 输入事件。"""
        if event.type not in (pygame.KEYDOWN, pygame.KEYUP):
            return

        mapping = self.KEYMAP.get(event.key)
        if mapping is None:
            return

        group, bit = mapping
        if event.type == pygame.KEYDOWN:
            if group == "direction":
                self.direction_state &= ~(1 << bit)
            else:
                self.button_state &= ~(1 << bit)
            # 按键按下触发 Joypad 中断
            self.memory.set_interrupt_flag(InterruptType.JOYPAD)
        else:
            if group == "direction":
                self.direction_state |= (1 << bit)
            else:
                self.button_state |= (1 << bit)

    def read_joypad(self) -> int:
        """读取 P1 寄存器 (0xFF00)。"""
        p1 = self.memory.read_byte(0xFF00)
        result = p1 | 0xCF  # 高 2 位未使用，低 4 位默认全 1

        if not (p1 & 0x20):  # Bit 5: 按钮组选中
            result = (result & 0xF0) | self.button_state
        if not (p1 & 0x10):  # Bit 4: 方向组选中
            result = (result & 0xF0) | self.direction_state

        return result
```

---

## 6. EventBus 设计（修正版，解决 P-09）

```python
from pydantic import BaseModel
from typing import Callable
from enum import Enum


class EventType(Enum):
    """事件类型（仅用于低频事件）。"""
    ROM_LOADED = "rom_loaded"
    KEY_EVENT = "key_event"
    SAVE_STATE = "save_state"
    LOAD_STATE = "load_state"
    DEBUG_BREAKPOINT = "debug_breakpoint"
    EMULATOR_PAUSE = "emulator_pause"
    EMULATOR_RESUME = "emulator_resume"


# ✅ 修正 P-09: 为每种事件定义具体的数据模型，不使用 Dict[str, Any]
class RomLoadedEvent(BaseModel):
    """ROM 加载完成事件。"""
    type: EventType = EventType.ROM_LOADED
    rom_title: str
    rom_size: int
    mbc_type: str
    has_battery: bool

class SaveStateEvent(BaseModel):
    """存档事件。"""
    type: EventType = EventType.SAVE_STATE
    slot: int
    filepath: str

class DebugBreakpointEvent(BaseModel):
    """调试断点事件。"""
    type: EventType = EventType.DEBUG_BREAKPOINT
    address: int
    reason: str


# 所有事件类型的联合
EventData = RomLoadedEvent | SaveStateEvent | DebugBreakpointEvent
# ... 可按需扩展


class EventBus:
    """事件总线（仅用于低频事件通信）。"""

    def __init__(self) -> None:
        self._listeners: dict[EventType, list[Callable[[BaseModel], None]]] = {}

    def subscribe(
        self, event_type: EventType, callback: Callable[[BaseModel], None]
    ) -> None:
        if event_type not in self._listeners:
            self._listeners[event_type] = []
        self._listeners[event_type].append(callback)

    def emit(self, event: BaseModel) -> None:
        event_type = getattr(event, "type", None)
        if event_type and event_type in self._listeners:
            for callback in self._listeners[event_type]:
                callback(event)

    def unsubscribe(
        self, event_type: EventType, callback: Callable[[BaseModel], None]
    ) -> None:
        if event_type in self._listeners:
            self._listeners[event_type].remove(callback)
```

---

## 7. 安全性设计

本项目为本地桌面应用，安全关注点较少，但仍需注意：

| 风险 | 措施 |
|------|------|
| 恶意 ROM 文件 | 在加载 ROM 时校验文件头魔数和大小合理性 |
| 路径遍历 | 存档路径使用白名单目录，禁止 `..` |
| 内存安全 | 所有内存访问通过 Memory 类统一处理，地址范围校验 |

---

## 8. 备选方案与设计决策

### 8.1 Pydantic vs dataclass vs 裸 dict

| 方案 | 优点 | 缺点 | 决策 |
|------|------|------|------|
| Pydantic BaseModel | 自动验证、序列化 | 性能开销 | ✅ 用于非热路径 |
| dataclass | 轻量 | 无自动验证 | ✅ 用于热路径内部状态 |
| 裸 dict | 最快 | 无类型安全 | ❌ 禁止 |

**决策**：数据模型定义使用 Pydantic（用于 ROM 头解析、存档等），热路径内部状态（如 PPU cycle counter）直接使用 Python 属性或 dataclass [1]。

### 8.2 EventBus vs 直接调用

已在 §4.2 详述。**决策**：高频时钟同步使用直接调用，低频事件使用 EventBus [1]。

### 8.3 音频输出方案

| 方案 | 优点 | 缺点 | 决策 |
|------|------|------|------|
| pygame.mixer.Sound | 简单 | 延迟较高 | ✅ 初始方案 |
| SDL2 audio callback | 低延迟 | 需要 ctypes 绑定 | ⬜ 备选优化 |
| PyAudio | 低延迟 | 额外依赖 | ⬜ 备选优化 |

### 8.4 纯 Python vs Cython 热路径

| 方案 | 帧率预估 | 复杂度 |
|------|---------|--------|
| 纯 Python | 约 10-30 fps | 低 |
| numpy 加速 PPU | 约 30-50 fps | 中 |
| Cython 编译 CPU/PPU | 约 60+ fps | 高 |

**决策**：Phase 1-3 使用纯 Python + numpy，Phase 4 根据实际帧率决定是否引入 Cython。

---

## 9. 风险与局限性

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| 纯 Python 性能不足 | 帧率 < 60fps | numpy 加速热路径；必要时 Cython |
| APU 逐 T-cycle 步进过慢 | CPU 占用率过高 | 可改为每 4 T-cycles 步进 APU |
| Pygame mixer 延迟 | 音频不同步 | 调整 buffer 参数；考虑 SDL2 callback |
| OAM DMA 时序未精确模拟 | 少数游戏兼容性 | 初版简化处理，后续补全 |
| 部分 CPU 指令边界情况 | 个别游戏异常 | 使用 blargg test ROM 持续验证 |

---

## 10. 发布计划与生命周期

### Phase 1: 核心可运行 (2 周)
- 项目脚手架 + 数据模型
- CPU 全指令集 + blargg cpu_instrs 测试通过
- Memory + MBC3 基础

### Phase 2: 画面显示 (2 周)
- PPU 状态机 + 精确时序
- 背景 + 窗口 + 精灵渲染
- dmg-acid2 测试通过

### Phase 3: 音频 + 输入 (2 周)
- APU 4 通道 + Frame Sequencer
- Pygame 音频输出
- 键盘输入
- 可完整运行简单游戏（如 Tetris）

### Phase 4: 优化 + 兼容性 (持续)
- 性能优化
- 更多游戏兼容性测试
- MBC3 RTC 完善
- 存档功能

---

## 11. 测试策略

### 11.1 单元测试

| 模块 | 测试要点 | 覆盖率目标 |
|------|---------|-----------|
| CPU | 每条指令 + 标志位 + 中断 | > 95% |
| Memory | 地址映射 + Bank 切换 + 访问限制 | > 95% |
| PPU | 模式转换时序 + 调色板 + 精灵优先级 | > 90% |
| APU | 波形生成 + Frame Sequencer + LFSR | > 90% |
| Timer | 频率切换 + 溢出 + DIV 重置 | > 95% |

### 11.2 集成测试（Test ROM）

| Test ROM | 验证目标 | 通过标准 |
|---------|---------|---------|
| blargg cpu_instrs | CPU 全指令正确性 | 11/11 全部通过 |
| blargg instr_timing | 指令周期精确性 | 全部通过 |
| blargg mem_timing | 内存访问时序 | 全部通过 |
| dmg-acid2 | PPU 渲染正确性 | 画面与参考图完全一致 |
| blargg dmg_sound | APU 正确性 | 全部通过 |
| mooneye-gb acceptance | MBC + Timer 等 | 尽可能多通过 |

---

## 12. 术语表

| 术语 | 含义 |
|------|------|
| T-cycle | CPU 主时钟周期（4.194304 MHz，约 238.4 ns） |
| M-cycle | 机器周期 = 4 T-cycles |
| DMG | Dot Matrix Game，原始 Game Boy 型号 |
| SM83 | Game Boy 使用的 CPU，类似 Z80 的变体 |
| PPU | Pixel Processing Unit，像素处理单元 |
| APU | Audio Processing Unit，音频处理单元 |
| MBC | Memory Bank Controller，内存银行控制器 |
| OAM | Object Attribute Memory，精灵属性内存 |
| VRAM | Video RAM，显存 |
| WRAM | Work RAM，工作内存 |
| HRAM | High RAM，高速内存（0xFF80-0xFFFE，127 字节） |
| LFSR | Linear Feedback Shift Register，线性反馈移位寄存器 |
| Frame Sequencer | APU 内部 512Hz 定序器，控制长度/扫频/包络更新 |
| STAT IRQ Blocking | PPU STAT 中断仅在信号上升沿触发的行为 |
| HALT bug | IME=0 时执行 HALT 导致 PC 不递增的硬件 bug |

---

## 13. 参考文献

1. **Pan Docs** — https://gbdev.io/pandocs/ （权威 Game Boy 硬件文档）
2. **Game Boy CPU (SM83) instruction set** — https://gbdev.io/pandocs/CPU_Instruction_Set.html
3. **blargg test ROMs** — https://github.com/retrio/gb-test-roms
4. **dmg-acid2** — https://github.com/mattcurrie/dmg-acid2
5. **mooneye-gb** — https://github.com/Gekkio/mooneye-gb
6. **PyBoy** — https://github.com/Baekalfen/PyBoy （Python Game Boy 模拟器参考）
7. **The Ultimate Game Boy Talk** — https://www.youtube.com/watch?v=HyzD8pNlpwI
8. 原始 prompt.md [1]

---

## 14. 子 Agent 派发策略（修正版）

基于原始 prompt [1] 的 Phase 1-4 框架，修正并补充硬件约束：

### Phase 1: 基础设施（子 Agent 1-2）
- 同原 prompt，无需修改

### Phase 2: 核心模块（子 Agent 3-6）
- **子 Agent 3 (GBSystem)**：必须实现 §5.1 的精确时钟同步主循环
- **子 Agent 4 (CPU)**：必须返回每条指令的精确 T-cycle 数；实现 §5.2 全部中断逻辑（含 HALT bug、EI 延迟）
- **子 Agent 5 (Memory)**：必须使用 §5.3 的修正数据模型（HRAM=127 字节）；实现 OAM DMA、VRAM/OAM 访问限制
- **子 Agent 6 (MBC3)**：同原 prompt + §5.4 RTC 细节

### Phase 3: 渲染和音频（子 Agent 7-9）
- **子 Agent 7 (PPU)**：必须实现 §5.5 的 4 模式状态机精确时序、Mode 3 可变时序、STAT IRQ Blocking、LCD 禁用处理、DMG 调色板精确 RGB
- **子 Agent 8 (APU)**：必须实现 §5.6 的 4 通道、Frame Sequencer（8 步循环）、LFSR、Pygame pre_init 配置
- **子 Agent 9 (Input)**：同原 prompt + §5.8 低电平有效注意事项

### Phase 4: 集成和优化（子 Agent 10-11）
- **子 Agent 10**：使用 §11.2 的 Test ROM 进行集成验证
- **子 Agent 11**：根据 §8.4 的性能评估决定优化方案

---

> 💡 **本文档基于对原始 prompt.md [1] 的深度 review 生成，补全了所有导致显示/声音 bug 的缺失硬件规格。请将此文档替代原始 prompt 作为 vibe coding 的输入，确保 AI 代码生成器获得足够精确的硬件行为描述。**