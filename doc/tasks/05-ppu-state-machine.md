# Task 05: PPU 状态机与时序 (Phase 3.1)

> 对应 DDD §5.5.1, §5.5.4 (解决 P-02, P-05)
> 预估工期: 3-4 天

## 目标

实现 PPU 的 4 模式状态机和精确时序控制，包括 STAT 中断和 LCD 使能/禁用处理。**这是显示正确性的关键模块**。

## 前置依赖
- Task 03 (Memory, 含 VRAM/OAM 访问限制)
- Task 01 (GBSystem 主循环调用 ppu.step)

## 任务清单

### 1. PPU 核心类 (`gb_simulator/core/ppu.py`)
- [ ] `PPU.__init__(self, memory: Memory)`:
  - 初始化 PPUState (mode=OAM_SCAN, line=0, cycle_counter=0)
  - 创建 framebuffer: numpy array (160, 144, 3) dtype=uint8
- [ ] `PPU.step(cycles: int) -> PPUStepResult`:
  - 推进 PPU 指定 T-cycles
  - 返回 `PPUStepResult(vblank_triggered: bool, stat_irq: bool)`
- [ ] `PPU.get_framebuffer() -> NDArray`: 返回 160×144 RGB numpy array

### 2. 4 模式状态机 (DDD §5.5.1)

#### 扫描线 0-143 (可见行):
```
每行 456 T-cycles:
  Mode 2 (OAM Scan):  80 T-cycles          → STAT bit 1-0 = 10
  Mode 3 (Drawing):    172~289 T-cycles     → STAT bit 1-0 = 11
  Mode 0 (HBlank):     87~204 T-cycles      → STAT bit 1-0 = 00
```

#### 扫描线 144-153 (VBlank, 共 10 行):
```
每行 456 T-cycles:
  Mode 1 (VBlank):     456 T-cycles/行       → STAT bit 1-0 = 01
  总计: 4560 T-cycles
```

- [ ] `_oam_scan() -> int`: Mode 2, 返回实际消耗的 T-cycles (80)
- [ ] `_draw_scanline() -> int`: Mode 3, 返回实际消耗的 T-cycles
- [ ] `_hblank() -> int`: Mode 0, 返回实际消耗的 T-cycles
- [ ] `_vblank()`: Mode 1 处理

### 3. Mode 3 可变时序 (DDD §5.5.1)
- [ ] 基准: 172 T-cycles
- [ ] 每个当前行上的精灵额外增加 ~6-12 T-cycles (最多 10 个)
- [ ] SCX 低 3 位额外增加 0-7 T-cycles
- [ ] 窗口激活后额外增加 ~6 T-cycles
- [ ] Mode 0 持续时间 = 456 - 80 - Mode 3 实际时间

### 4. 状态转换触发
- [ ] Mode 3 结束时 → 进入 Mode 0
- [ ] Mode 0 结束时:
  - line < 143: → Mode 2, line+1
  - line == 143: → Mode 1, line+1
- [ ] Mode 1 结束时 (line 153, cycle_counter >= 456):
  - → Mode 2, line=0, frame_ready=True

### 5. STAT 中断 (DDD §5.5.4)
- [ ] Mode 进入时检查对应中断使能位 (STAT bit 3-6)
- [ ] LYC=LY 时检查 LYC 中断使能位 (STAT bit 6)
- [ ] **STAT IRQ Blocking** (DDD §5.5.4):
  - STAT 中断仅在信号上升沿触发 (描述为 "IRQ blocking")
  - 写入 STAT 不会立即触发, 仅在模式变化或 LYC 匹配变化时触发
- [ ] `_check_stat_interrupt(mode_changed, lyc_changed) -> bool`

### 6. LCD 禁/启用处理 (DDD §5.5.6, 解决 P-05)
- [ ] **LCD 禁用时 (LCDC bit 7: 1→0)**:
  - LY 立即重置为 0
  - 模式重置为 Mode 0 (HBlank)
  - cycle_counter 重置为 0
  - framebuffer 清为白色 (DMG_COLORS[0])
  - **注意**: 仅在 VBlank 期间禁用是安全的
- [ ] **LCD 启用时 (LCDC bit 7: 0→1)**:
  - 模式设置为 Mode 2 (OAM Scan)
  - cycle_counter=0, line=0, window_line_counter=0
  - STAT IRQ 线重置
  - **注意**: 立即从第二个 T-cycle 开始 OAM Scan

### 7. LCDC 寄存器位更新
- [ ] 实现 `write_lcdc(value)`:
  - 检测 lcd_enabled 变化
  - 更新所有 LCDC 位: window_tilemap_area, window_enabled, bg_window_tiledata, bg_tilemap_area, obj_size, obj_enabled, bg_window_enabled

## 验收标准
- [ ] dmg-acid2 测试 ROM 画面与参考图完全一致
- [ ] LY 在 0-153 之间正确循环
- [ ] Mode 切换时序符合 456 T-cycles/行
- [ ] STAT 中断仅在使能且状态变化时触发
- [ ] LCD 禁用后 framebuffer 为白色
- [ ] 单元测试覆盖率 > 90%

## 注意事项
- 每帧共 **154 扫描线** (144 可见 + 10 VBlank), 不是 144
- Mode 3 时长是**可变的**, 不是固定 172
- LCD 禁用时虽然屏幕不刷新, 但 PPU 仍需响应写入操作 (BGP/OBP 等)
- STAT IRQ Blocking 是常见 bug 源头 — 必须正确实现
