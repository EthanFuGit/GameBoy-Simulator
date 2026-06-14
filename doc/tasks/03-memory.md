# Task 03: Memory 内存子系统 (Phase 2.2)

> 对应 DDD §5.3 (解决 P-10)
> 预估工期: 2 天

## 目标

实现 Game Boy 完整内存映射，包括特殊内存访问规则 (OAM DMA, VRAM/OAM 访问限制, Echo RAM, DIV 寄存器)。

## 前置依赖
- Task 00 (数据模型, 含 MemoryState)
- Task 01 (GBSystem)

## 任务清单

### 1. Memory 核心类 (`gb_simulator/core/memory.py`)
- [ ] `Memory.__init__()`: 初始化所有内存区域 (rom, vram, wram, oam, io_regs, hram)
- [ ] `read_byte(addr) -> int`:
  - 完整地址映射 (0x0000-0xFFFF)
  - I/O 寄存器特殊处理 (调用对应模块的读方法)
  - VRAM/OAM 访问限制检查
  - Echo RAM 镜像 (0xE000-0xFDFF → 0xC000-0xDDFF)
  - 不可读区域返回 0xFF
- [ ] `write_byte(addr, value)`: 同理

### 2. 地址空间映射 (严格按 DDD §5.3.1)
- [ ] 0x0000-0x3FFF: ROM Bank 0 (16KB)
- [ ] 0x4000-0x7FFF: ROM Bank N (16KB, MBC3 切换)
- [ ] 0x8000-0x9FFF: VRAM (8KB)
- [ ] 0xA000-0xBFFF: External RAM (8KB, MBC3 管理)
- [ ] 0xC000-0xDFFF: WRAM (8KB)
- [ ] 0xE000-0xFDFF: Echo RAM (镜像 0xC000-0xDDFF)
- [ ] 0xFE00-0xFE9F: OAM (160 bytes)
- [ ] 0xFEA0-0xFEFF: 未使用 (返回 0x00)
- [ ] 0xFF00-0xFF7F: I/O Registers
- [ ] **0xFF80-0xFFFE: HRAM (127 bytes)** ← 修正 P-10
- [ ] 0xFFFF: IE Register

### 3. I/O 寄存器处理 (DDD §5.3.3)
- [ ] 0xFF00: P1/JOYP — 委托给 InputHandler
- [ ] 0xFF01-0xFF02: SB/SC — 串口 (初期 stub)
- [ ] 0xFF04: DIV — 委托给 Timer
- [ ] 0xFF05-0xFF07: TIMA/TMA/TAC — 委托给 Timer
- [ ] 0xFF0F: IF — 中断标志
- [ ] 0xFF10-0xFF3F: APU 寄存器 — 委托给 APU
- [ ] 0xFF40-0xFF4B: LCD 寄存器 — 委托给 PPU
- [ ] 0xFF46: DMA — OAM DMA 传输
- [ ] 0xFF47-0xFF49: BGP/OBP0/OBP1 — 调色板
- [ ] 0xFF4A-0xFF4B: WY/WX — 窗口位置
- [ ] 0xFFFF: IE — 中断使能

### 4. 特殊内存访问规则 (DDD §5.3.4)

#### OAM DMA
- [ ] 写入 0xFF46 触发 DMA: 从源地址复制 160 bytes 到 OAM (0xFE00-0xFE9F)
- [ ] 传输期间 (160 M-cycles = 640 T-cycles), CPU **仅可访问 HRAM** (0xFF80-0xFFFE)
- [ ] 实现 `is_dma_active()` 和 DMA 剩余 cycles 追踪

#### VRAM 访问限制
- [ ] PPU Mode 3 期间: CPU 读 VRAM 返回 0xFF, 写被忽略

#### OAM 访问限制
- [ ] PPU Mode 2 和 Mode 3 期间: CPU 读 OAM 返回 0xFF, 写被忽略

#### DIV 寄存器
- [ ] 写入任何值都重置 DIV 和内部 16-bit 计数器为 0

### 5. 中断辅助方法
- [ ] `set_interrupt_flag(InterruptType)`: 设置 IF 对应位
- [ ] `clear_interrupt_flag(InterruptType)`: 清除 IF 对应位
- [ ] `get_interrupt_flags() -> int`: 返回 (IE << 8) | IF

### 6. ROM 加载
- [ ] `load_rom(filepath: str)`: 加载 .gb 文件到 rom
- [ ] 解析 ROM 头 (0x0100-0x014F): 标题、MBC 类型、ROM 大小、RAM 大小
- [ ] 自动检测 MBC 类型并初始化对应控制器

## 验收标准
- [ ] 所有 blargg `mem_timing` 测试 ROM 通过
- [ ] OAM DMA 正确传输 160 bytes
- [ ] VRAM/OAM 访问限制在对应 PPU mode 下生效
- [ ] Echo RAM 写入同步到 WRAM
- [ ] HRAM 大小正确 (127 bytes, 0xFF80-0xFFFE)
- [ ] 单元测试覆盖率 > 95%

## 注意事项
- HRAM 结束地址是 0xFFFE (不是 0xFFFF) — 0xFFFF 是 IE 寄存器
- DMA 传输期间 CPU 只能访问 HRAM, 不要错误地阻止所有访问
- I/O 寄存器写操作需要通知对应模块 (调用模块的 write_xxx 方法)
- 使用 `Memory.read_byte_internal` / `write_byte_internal` 绕过访问限制供内部模块使用
