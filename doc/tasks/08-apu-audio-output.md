# Task 08: APU 音频输出 — Pygame 集成 (Phase 3.4)

> 对应 DDD §5.6.5, §5.1.3 (解决 P-04)
> 预估工期: 1 天

## 目标

将 APU 合成的数字音频输出到 Pygame 音频系统，实现低延迟音频播放。

## 前置依赖
- Task 07 (APU 核心)
- Task 01 (EmulatorApp 框架)

## 任务清单

### 1. Pygame 音频初始化 (DDD P-04)
- [ ] **必须在 `pygame.init()` 之前**调用:
  ```python
  pygame.mixer.pre_init(
      frequency=44100,   # 采样率
      size=-16,          # 16-bit 有符号
      channels=2,        # 立体声
      buffer=1024        # 缓冲区大小
  )
  ```

### 2. 音频采样生成 (`_generate_sample`)
- [ ] 下采样周期: CYCLES_PER_SAMPLE = 4_194_304 / 44100 ≈ 95.1
- [ ] 获取 4 通道输出值 (-1.0~1.0):
  ```
  left = [ch1, ch2, ch3, ch4] 中 NR51 选择左声道的通道叠加
  right = [ch1, ch2, ch3, ch4] 中 NR51 选择右声道的通道叠加
  ```
- [ ] NR51 声道路由:
  - Bit 0: Ch1→Right, Bit 1: Ch2→Right, Bit 2: Ch3→Right, Bit 3: Ch4→Right
  - Bit 4: Ch1→Left, Bit 5: Ch2→Left, Bit 6: Ch3→Left, Bit 7: Ch4→Left
- [ ] NR50 主音量: so1_volume (左, 0-7), so2_volume (右, 0-7)
  - `left = left * so1_volume / 7 * 0.25` (每组通道输出 ÷4 归一化)
  - `right = right * so2_volume / 7 * 0.25`
- [ ] 转换为 16-bit: `int16_sample = int(clamp(value, -1.0, 1.0) * 32767)`
- [ ] 追加到音频缓冲区: `[(left_sample, right_sample), ...]`

### 3. 音频推送到 Pygame (`_push_audio`)
- [ ] 从 APU 获取音频缓冲区
- [ ] 转换为 numpy stereo array (N×2, int16)
- [ ] 使用 `pygame.sndarray.make_sound(array)` 创建 Sound 对象
- [ ] `sound.play()` 播放
- [ ] 清空 APU 缓冲区

### 4. 缓冲管理
- [ ] 每帧生成约 44100/59.7275 ≈ 738.4 个采样对
- [ ] 缓冲策略: 累积够一定量 (如 1024 采样) 后再推送
- [ ] **关键**: 不要每个采样单独播放 (会导致严重延迟和噪音)

### 5. APU 寄存器读写集成
- [ ] 实现 Memory → APU 的寄存器桥接:
  - NR10-NR14 (0xFF10-0xFF14): Channel 1
  - NR20-NR24 (0xFF15-0xFF19): Channel 2 (NR21 未使用)
  - NR30-NR34 (0xFF1A-0xFF1E): Channel 3
  - NR40-NR44 (0xFF1F-0xFF23): Channel 4 (NR41 未使用)
  - NR50-NR52 (0xFF24-0xFF26): 主控
  - Wave RAM (0xFF30-0xFF3F): Channel 3 波形数据

## 验收标准
- [ ] blargg `dmg_sound` 所有测试通过
- [ ] 音频播放无明显延迟 (< 50ms)
- [ ] 立体声左右声道正确分离
- [ ] 主音量控制生效
- [ ] 无音频爆音/杂音

## 注意事项
- `pre_init` 必须在 `pygame.init()` **之前**，否则无效
- buffer=1024 是权衡值: 太小延迟低但可能爆音, 太大延迟高
- 采样率 44100 是 Pygame mixer 的默认值，选择它避免重采样
- 16-bit 有符号 (-32768~32767) 是标准音频格式
- 如果延迟仍过高，考虑改用 `pygame.mixer.music` 流式播放
