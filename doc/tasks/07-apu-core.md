# Task 07: APU 音频核心 — 4通道与Frame Sequencer (Phase 3.3)

> 对应 DDD §5.6 (解决 P-03)
> 预估工期: 3-4 天

## 目标

实现完整的 APU (Audio Processing Unit)，包括 4 个音频通道的完整逻辑、Frame Sequencer 512Hz 定序器、LFSR 噪声生成。

## 前置依赖
- Task 00 (APUState 数据模型, 常量)
- Task 03 (Memory, 含 APU I/O 寄存器读写)

## 任务清单

### 1. APU 核心类 (`gb_simulator/core/apu.py`)
- [ ] `APU.__init__()`: 初始化 APUState, 音频缓冲区
- [ ] `APU.step(cycles: int)`: 推进指定 T-cycles
  - **注意**: 如果性能不足, 可改成每 4 T-cycles 推进 (DDD §9)
- [ ] `APU.get_audio_buffer() -> numpy.ndarray`: 返回待播放的音频采样
- [ ] `APU.read_register(addr) -> int`: 读取 APU 寄存器
- [ ] `APU.write_register(addr, value)`: 写入 APU 寄存器

### 2. Frame Sequencer (DDD §5.6.4)
- [ ] 周期: 8192 T-cycles (512 Hz)
- [ ] 8 步循环 (steps 0-7):

| Step | 操作 | 频率 |
|------|------|------|
| 0 | 长度计数器 | 256 Hz |
| 1 | - | - |
| 2 | 长度计数器 + 频率扫描 | 128 Hz |
| 3 | - | - |
| 4 | 长度计数器 | 256 Hz |
| 5 | - | - |
| 6 | 长度计数器 + 频率扫描 | 128 Hz |
| 7 | 音量包络 | 64 Hz |

- [ ] `_clock_frame_sequencer()`: 推进 step, 触发对应操作
- [ ] `_clock_length_counters()`: 更新所有 4 通道长度计数器
- [ ] `_clock_sweep()`: 更新 Channel 1 频率扫描
- [ ] `_clock_envelopes()`: 更新 Channel 1/2/4 音量包络

### 3. Channel 1 & 2 — 方波通道 (`_tick_channel1`, `_tick_channel2`)
- [ ] 频率定时器: timer = (2048 - frequency) × 4, 减到 0 时 duty_position 前进
- [ ] 4 种占空比波形: 12.5%, 25%, 50%, 75% (`DUTY_WAVEFORMS`)
- [ ] 音量包络: envelope_period 控制变化速度, direction 控制增减
- [ ] 长度计数器: 最大 64, 减到 0 时通道禁用
- [ ] DAC 禁用检查: 如果 DAC off, 通道输出为 0
- [ ] **Channel 1 独有** — 频率扫描:
  - `_calculate_sweep_frequency()`: delta = shadow_freq >> shift
  - direction=0 (递增): new = shadow_freq + delta
  - direction=1 (递减): new = shadow_freq - delta, 同时设 negate_used=True
  - 新频率超出 2047 → 通道禁用
  - **注意**: 递减模式第二次计算时使用减法 (negate_used 已设置)

### 4. Channel 3 — 波形通道 (`_tick_channel3`)
- [ ] 频率定时器: timer = (2048 - frequency) × 2
- [ ] 波形 RAM: 16 bytes = 32 个 4-bit 采样
- [ ] 从 position 读 4-bit 采样:
  - 偶数 position → 高 4 位 (byte >> 4)
  - 奇数 position → 低 4 位 (byte & 0x0F)
- [ ] 输出级别: 0=静音, 1=100%, 2=50%, 3=25%
- [ ] 长度计数器: 最大 256

### 5. Channel 4 — 噪声通道 (`_tick_channel4`)
- [ ] 频率定时器: timer = `NOISE_DIVISORS[divisor_code] << clock_shift`
- [ ] **LFSR (15-bit)**:
  - xor_bit = (lfsr & 1) ^ ((lfsr >> 1) & 1)
  - lfsr = (lfsr >> 1) | (xor_bit << 14)
  - width_mode (7-bit): 同时设 bit 6 = xor_bit
- [ ] 输出: 当 (lfsr & 1) == 0 时播放当前音量
- [ ] 音量包络和长度计数器: 与 Channel 1/2 相同

### 6. 单个 T-cycle 推进 (`_tick`)
```
1. Frame Sequencer timer++ (8192 T-cycles 周期)
2. 各通道频率定时器推进
3. 下采样: downsample_timer++, 达阈值时生成采样
```

### 7. 通道输出混合 (`_get_channel_output`)
- [ ] 各通道返回 -1.0 到 1.0 之间的 float
- [ ] Channel 1/2: (volume * wave) / 15.0 × 2 - 1
- [ ] Channel 3: (sample >> shift) / 15.0 × 2 - 1 (考虑 output_level)
- [ ] Channel 4: volume / 15.0 × 2 - 1 (仅限 lfsr bit 0 = 0)

## 验收标准
- [ ] blargg `dmg_sound` 测试 ROM 全部通过
- [ ] 4 通道均能独立发声
- [ ] Frame Sequencer 512Hz 周期正确
- [ ] 频率扫描 (Channel 1) 正确
- [ ] LFSR 噪声生成正确
- [ ] 长度计数器正确禁用通道
- [ ] 单元测试覆盖率 > 90%

## 注意事项
- NR52 bit 7=0 时所有 APU 寄存器写操作仍然生效 (只禁止读)
- DAC 禁用后重新启用不恢复通道输出
- Channel 4 宽度模式 (7-bit) 改变 LFSR bit 6 行为
- 频率扫描的 negate_used 标志影响后续计算
- Wave RAM 可被 CPU 在任意时间写入 (但可能导致毛刺)
