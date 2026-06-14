# Task 14: 集成测试与兼容性验证 (Phase 4.3)

> 对应 DDD §11 (测试策略)
> 预估工期: 3-5 天

## 目标

使用 blargg/dmg-acid2/mooneye-gb 等标准测试 ROM 进行全面验证，修复兼容性问题。

## 前置依赖
- Task 01-13 全部完成

## 任务清单

### 1. Test ROM 自动化测试框架 (`tests/test_roms/`)
- [ ] 下载标准测试 ROM 集到 `tests/test_roms/`
- [ ] 实现 `test_rom_runner.py`:
  - 加载 ROM → 运行指定帧数 → 截图 → 比较结果
- [ ] 支持文本结果检测 (blargg 测试 ROM 将结果写入串口/VRAM):
  - 检查特定内存地址的字符串 (如 "Passed"/"Failed")
- [ ] 支持画面比较 (dmg-acid2):
  - 截图与参考图逐像素比较
  - 容忍度设置 (例如 99.5% 像素匹配)

### 2. 测试 ROM 清单 (DDD §11.2)

#### CPU 测试
- [ ] **blargg cpu_instrs** (11 个 ROM):
  - 01-special, 02-interrupts, 03-op sp,hl, 04-op r,imm
  - 05-op rp, 06-ld r,r, 07-jr,jp,call,ret,rst
  - 08-misc instrs, 09-op r,r, 10-bit ops, 11-op a,(hl)
  - 目标: 11/11 全部通过
- [ ] **blargg instr_timing**: 指令周期精确性
- [ ] **blargg mem_timing**: 内存访问时序

#### PPU 测试
- [ ] **dmg-acid2**:
  - 目标: 画面与参考图完全一致
  - 验证: PPU 正确渲染引起的水印图
- [ ] **blargg oam_bug**: OAM bug 行为
  - 目标: 尽可能通过 (OAM bug 是已知难点)

#### APU 测试
- [ ] **blargg dmg_sound** (12 个 ROM):
  - 01-registers, 02-len ctr, 03-trigger
  - 04-sweep, 05-sweep details, 06-overflow on trigger
  - 07-overflow sweep, 08-overflow sweep no-div
  - 09-overflow len ctr, 10-overflow dmg bug
  - 11-overflow write, 12-overflow write trigger
  - 目标: 全部通过

#### 综合测试
- [ ] **mooneye-gb acceptance**:
  - 测试范围: MBC, Timer, Joypad, PPU, APU, Interrupts
  - 目标: 尽可能多通过
  - 优先: MBC3 相关测试、Timer 测试
- [ ] **mooneye-gb emulator-only**:
  - MBC1 (可选), HALT bug, OAM DMA 等

### 3. 自动化回归测试
- [ ] 在 CI/CD 中集成 Test ROM 运行:
  - `pytest tests/test_roms/ --test-rom-dir=tests/test_roms/`
- [ ] 每个 Test ROM 生成独立的测试用例
- [ ] 测试结果写入 JUnit XML 报告

### 4. 兼容性修复清单 (按 DDD §9 风险表)
按优先级修复常见兼容性问题:

#### P0 (致命)
- [ ] 时钟同步逻辑偏差 (检查 70224 cycles/帧)
- [ ] PPU 帧时序不准确 (检查 Mode 3 可变时长)
- [ ] STAT IRQ Blocking 未实现
- [ ] HALT bug 未正确处理

#### P1 (重要)
- [ ] OAM DMA 时序不精确
- [ ] VRAM/OAM 访问限制时机偏差
- [ ] EI 延迟实现不完整
- [ ] DAA 指令边界情况

#### P2 (优化)
- [ ] 频率扫描 negate 边界情况
- [ ] APU 通道触发的精确时序
- [ ] LCD 禁用/启用过渡帧行为

### 5. 性能基准测试
- [ ] 记录各游戏运行帧率 (目标: 59.7 fps)
- [ ] 记录 CPU 占用率 (目标: < 80% 单核)
- [ ] 使用 `cProfile` 定位性能热点:
  - CPU 指令执行
  - PPU 逐像素渲染
  - APU 逐 T-cycle 推进
- [ ] 如果帧率不达标, 按 DDD §8.4 优先级优化:
  1. numpy 加速 PPU 逐像素渲染
  2. APU 每 4 T-cycles 推进 (代替每 1 T-cycle)
  3. Cython 编译关键路径 (最后手段)

### 6. 手动游戏测试
选取代表性游戏手动测试:
- [ ] Tetris (DMG) — 简单游戏, 验证基本功能
- [ ] Super Mario Land — 完整游戏体验
- [ ] Pokemon Red/Blue (MBC3+RTC+Battery) — MBC3 和存档
- [ ] The Legend of Zelda: Link''s Awakening — MBC3+大ROM
- [ ] Kirby''s Dream Land — 验证音频

## 验收标准
- [ ] blargg cpu_instrs: 11/11 通过
- [ ] blargg instr_timing: 全部通过
- [ ] dmg-acid2: 画面一致
- [ ] blargg dmg_sound: 全部通过
- [ ] mooneye-gb acceptance: MBC/Timer 相关通过
- [ ] Tetris 可完整游玩
- [ ] 帧率稳定 59.7fps
- [ ] CPU 占用率 < 80%

## 注意事项
- Test ROM 可能需要在无头模式运行 (Pygame 窗口可被 GPU 加速干扰)
- blargg 测试 ROM 通过 VRAM 特定地址输出结果字符串 (需实现检测逻辑)
- dmg-acid2 的参考图可在网上找到
- 每个测试 ROM 的运行周期可能不同 (有些需要运行数百帧才能出结果)
- 修复问题时优先保证核心指令正确性, 再处理边界情况
- 记录所有已知未通过的测试和对应 issue
