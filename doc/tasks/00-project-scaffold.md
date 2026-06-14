# Task 00: 项目脚手架与数据模型 (Phase 1.1)

> 对应 DDD §4.1, §5.2.1, §5.3.2, §5.4.3, §5.5.2, §5.6.3, §8.1
> 预估工期: 1-2 天

## 目标

搭建 Python 项目骨架，定义所有 Pydantic 数据模型和枚举类型。

## 前置依赖

无

## 任务清单

### 1. 项目骨架
- [ ] 初始化 Python 项目: `pyproject.toml` (Python 3.12+, Pygame 2.5+, Pydantic v2, numpy, pytest, mypy, ruff)
- [ ] 创建目录结构:
  ```
  gb_simulator/
  ├── __init__.py
  ├── models/          # 数据模型
  ├── core/            # 核心模拟模块
  ├── app/             # Pygame 应用层
  └── tests/
  ```
- [ ] 配置 `ruff.toml` 和 `mypy.ini` (strict mode)
- [ ] 安装依赖: `pip install -e ".[dev]"`

### 2. 枚举定义 (`gb_simulator/models/enums.py`)
- [ ] `InterruptType`: VBLANK=0, LCD_STAT=1, TIMER=2, SERIAL=3, JOYPAD=4
- [ ] `PPUMode`: HBLANK=0, VBLANK=1, OAM_SCAN=2, DRAWING=3
- [ ] `EventType`: ROM_LOADED, KEY_EVENT, SAVE_STATE, LOAD_STATE, DEBUG_BREAKPOINT, EMULATOR_PAUSE, EMULATOR_RESUME

### 3. CPU 数据模型 (`gb_simulator/models/cpu.py`)
- [ ] `CPURegisters(BaseModel)`: a, f, b, c, d, e, h, l, pc, sp — 全都有 Field default 和 ge/le 约束
- [ ] 16-bit 组合属性: af, bc, de, hl (只读 @property)
- [ ] Flag 位属性: flag_z, flag_n, flag_h, flag_c
- [ ] `CPUState(BaseModel)`: registers, ime, halted, stopped, ei_delay, interrupt_master_enable

### 4. Memory 数据模型 (`gb_simulator/models/memory.py`)
- [ ] `MemoryState(BaseModel)`:
  - `rom`: bytearray (size 从 ROM 文件决定)
  - `vram`: bytearray(0x2000) — 修正: 8KB
  - `wram`: bytearray(0x2000) — 修正: 8KB
  - `oam`: bytearray(0xA0) — 160 bytes
  - `io_regs`: bytearray(0x80) — 128 bytes
  - `hram`: bytearray(0x7F) — **修正: 127 bytes (0xFF80-0xFFFE)**
  - `ie_register`: int

### 5. MBC3 数据模型 (`gb_simulator/models/mbc3.py`)
- [ ] `MBC3State(BaseModel)`:
  - rom_bank, ram_bank, ram_rtc_enabled, rtc_selected, rtc_register, latch_pending
  - RTC 寄存器: rtc_s/m/h/dl/dh (带 ge/le 约束)
  - 锁存副本: latched_s/m/h/dl/dh
  - sram: bytearray(0x8000) — 4 banks × 8KB

### 6. PPU 数据模型 (`gb_simulator/models/ppu.py`)
- [ ] `PPUState(BaseModel)`: mode, line, line_compare, cycle_counter, frame_ready
- [ ] LCDC 位 (8 bit): lcd_enabled, window_tilemap_area, window_enabled, bg_window_tiledata, bg_tilemap_area, obj_size, obj_enabled, bg_window_enabled
- [ ] STAT 中断使能位: lyc/mode2/mode1/mode0_interrupt_enabled
- [ ] 内部状态: window_line_counter, stat_irq_line
- [ ] `SpriteAttribute(BaseModel)`: y_pos, x_pos, tile_index, flags — 含 priority/y_flip/x_flip/palette 属性

### 7. APU 数据模型 (`gb_simulator/models/apu.py`)
- [ ] `SquareChannelState`: 全部字段 (enabled, dac_enabled, frequency, frequency_timer, duty, duty_position, volume, volume_initial, envelope_direction, envelope_period, envelope_timer, length_counter, length_enabled, sweep_period, sweep_direction, sweep_shift, sweep_timer, sweep_enabled, sweep_shadow_freq, sweep_negate_used)
- [ ] `WaveChannelState`: 全部字段 + wave_ram bytearray(16)
- [ ] `NoiseChannelState`: 全部字段 + lfsr (15-bit, ge=0 le=0x7FFF)
- [ ] `APUState`: enabled, channel1-4, so1_volume, so2_volume, nr51, frame_sequencer_step, frame_sequencer_timer, downsample_timer

### 8. Event 数据模型 (`gb_simulator/models/events.py`)
- [ ] `RomLoadedEvent(BaseModel)`: type, rom_title, rom_size, mbc_type, has_battery
- [ ] `SaveStateEvent(BaseModel)`: type, slot, filepath
- [ ] `DebugBreakpointEvent(BaseModel)`: type, address, reason
- [ ] `EventData = RomLoadedEvent | SaveStateEvent | DebugBreakpointEvent` (Union type)

### 9. 常量定义 (`gb_simulator/models/constants.py`)
- [ ] `CLOCK_SPEED = 4_194_304`, `CYCLES_PER_FRAME = 70_224`, `TARGET_FPS = 59.7275`
- [ ] `DMG_COLORS: dict[int, tuple[int, int, int]]` — 精确 RGB 值:
  - 0: (0xE0, 0xF8, 0xD0), 1: (0x88, 0xC0, 0x70), 2: (0x34, 0x68, 0x56), 3: (0x08, 0x18, 0x20)
- [ ] `DUTY_WAVEFORMS`, `NOISE_DIVISORS`, `TIMER_FREQUENCIES`

## 验收标准
- [ ] `mypy --strict` 通过
- [ ] `ruff check` 通过
- [ ] `pytest` 运行模型实例化测试通过 (验证 default 值和约束)
- [ ] 所有模型可正常 `import`

## 注意事项
- Pydantic 用于非热路径 (ROM 解析、存档等)
- **不要**在热路径内部状态用 Pydantic (用纯 Python 属性/dataclass) — 参见 DDD §8.1
- HRAM 大小是 **127 bytes (0x7F)** 不是 128 — DDD P-10 修正
