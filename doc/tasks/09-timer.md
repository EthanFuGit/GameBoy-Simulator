# Task 09: Timer 定时器模块 (Phase 2.4)

> 对应 DDD §5.7
> 预估工期: 1 天

## 目标

实现 Game Boy 的定时器系统：DIV 分频器、TIMA 定时器计数器及其中断逻辑。

## 前置依赖
- Task 03 (Memory, 含 DIV/TIMA/TMA/TAC I/O 寄存器)
- Task 01 (GBSystem 主循环调用 timer.step)

## 任务清单

### 1. Timer 核心类 (`gb_simulator/core/timer.py`)
- [ ] `Timer.__init__(self, memory: Memory)`:
  - div_counter = 0
  - tima_counter = 0
  - interrupt_pending = False
- [ ] `Timer.step(cycles: int)`: 推进指定 T-cycles

### 2. DIV 分频器 (0xFF04)
- [ ] DIV 始终以 256 T-cycles 周期递增
  - `div_counter += cycles`
  - 每当 div_counter >= 256: DIV++, div_counter -= 256
- [ ] DIV 是只读寄存器 (写入任何值都重置为 0)
- [ ] 写入 DIV 同时重置内部 16-bit 计数器为 0
- [ ] 实现 `write_div(value)`: 重置 DIV=0, div_counter=0

### 3. TIMA 定时器 (0xFF05-0xFF07)
- [ ] TAC (0xFF07) 控制:
  - Bit 2: 使能位 (1=启用)
  - Bit 1-0: 频率选择
    - 00: 4096 Hz (1024 T-cycles) — freq_divider=256
    - 01: 262144 Hz (16 T-cycles) — freq_divider=4
    - 10: 65536 Hz (64 T-cycles) — freq_divider=16
    - 11: 16384 Hz (256 T-cycles) — freq_divider=64
  - **修正**: DDD 使用 TIMER_FREQUENCIES = [1024, 16, 64, 256] (T-cycles 分频)
- [ ] TIMA 仅在 TAC bit 2=1 时递增
  - `tima_counter += cycles`
  - 每当 tima_counter >= freq_divider: TIMA++, tima_counter -= freq_divider
- [ ] TIMA 溢出 (TIMA > 0xFF):
  - TIMA = TMA (0xFF06)
  - 请求 Timer 中断 (IF bit 2)
  - interrupt_pending = True
- [ ] 主循环 (GBSystem.run_frame) 中检测 interrupt_pending
  - 置 IF bit 2
  - 清除 interrupt_pending

### 4. 关键边界情况
- [ ] 写入 TIMA 取消该 T-cycle 内的溢出中断请求
- [ ] TAC 改变时不重置 TIMA (但改变频率后第一次 TIMA 递增延迟增加)
- [ ] **关键**: 时钟停止 (STOP) 时 DIV 重置为 0, TIMA 不受影响

## 验收标准
- [ ] DIV 寄存器持续递增 (256 Hz)
- [ ] TIMA 根据 TAC 频率正确递增
- [ ] TIMA 溢出时正确重载 TMA 值
- [ ] Timer 中断正确触发
- [ ] mooneye-gb acceptance 测试 Timer 相关项通过
- [ ] 单元测试覆盖率 > 95%

## 注意事项
- DIV 寄存器的高 8 位映射到 0xFF04 (内部 16-bit 计数器的高 8 位)
- 写入 DIV 重置为 0x00, 不只是重置低 8 位
- TIMA 频率分频器的值可能需要在不同实现间调整
- interrupt_pending 由主循环检测并设置 IF, Timer 本身不直接写 IF
