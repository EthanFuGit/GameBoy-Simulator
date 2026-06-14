# Task 13: 存档系统 (Phase 4.2)

> 对应 DDD FR-07
> 预估工期: 1 天

## 目标

实现模拟器状态的全量保存和加载（Save State），使用 Pydantic 序列化。

## 前置依赖
- Task 00 (所有数据模型)
- Task 01-11 (所有核心模块实现完成)

## 任务清单

### 1. 存档数据结构 (`gb_simulator/models/save_state.py`)
- [ ] `SaveStateData(BaseModel)`:
  - version: str = "1.0"
  - cpu_state: CPUState
  - ppu_state: PPUState
  - apu_state: APUState
  - memory_state: MemoryState
  - mbc_state: MBC3State
  - timestamp: float (time.time())

### 2. 存档管理器 (`gb_simulator/core/save_manager.py`)
- [ ] `SaveManager(save_dir: str = "./saves")`: 初始化存档目录
- [ ] `save(slot: int, gb: GBSystem) -> bool`:
  - 从 GBSystem 各模块收集当前状态
  - 构造 SaveStateData
  - 序列化为 JSON (Pydantic .model_dump_json)
  - 压缩 (可选: zlib/gzip)
  - 写入 `saves/<rom_name>/slot_<n>.sav`
- [ ] `load(slot: int, gb: GBSystem) -> bool`:
  - 读取存档文件
  - 反序列化
  - 恢复到 GBSystem 各模块
  - 各模块提供 `set_state(state)` / `get_state() -> state` 方法

### 3. 各模块状态导出/导入接口
每个核心模块需实现:
- [ ] CPU: `get_state() -> CPUState` / `set_state(CPUState)`
- [ ] PPU: `get_state() -> PPUState` / `set_state(PPUState)`
- [ ] APU: `get_state() -> APUState` / `set_state(APUState)`
- [ ] Memory: `get_state() -> MemoryState` / `set_state(MemoryState)`
- [ ] MBC3: `get_state() -> MBC3State` / `set_state(MBC3State)`

### 4. MBC3 电池存档 (SRAM)
- [ ] 与 Save State 独立
- [ ] ROM 加载时自动检测 .sav 文件 (与 ROM 同目录)
- [ ] 关闭模拟器时自动保存 SRAM (如果 MBC 支持电池)
- [ ] 使用原始二进制格式 (非 JSON)
- [ ] 文件命名: `<rom_name>.sav`

### 5. 存档槽管理
- [ ] 支持 4 个快速存档槽 (slot 0-3)
- [ ] 快捷键: F5 存档, F7 读档
- [ ] F6/F8: 切换槽位
- [ ] 存档时触发 `SaveStateEvent` (EventBus)
- [ ] 存档失败时显示提示

### 6. 存档兼容性
- [ ] 版本号校验 (version 字段)
- [ ] 存档结构变化的向前兼容 (取值为 None 时使用默认值)

## 验收标准
- [ ] 游戏中 F5 存档 → F7 读档后游戏状态完全一致
- [ ] 读档后画面、音频、输入均正常
- [ ] 存档文件为有效 JSON
- [ ] SRAM .sav 文件正确保存和加载
- [ ] 不同槽位独立
- [ ] 存档损坏时有错误提示

## 注意事项
- 存档时需要在 VBlank 期间保存以确保一致性 (可选优化)
- 存档文件较大 (约几百KB), 考虑使用 gzip 压缩
- SRAM 存档使用二进制格式 (不是 JSON) — 与真实硬件 .sav 文件兼容
- Save State 和 SRAM 存档是不同的概念，分别管理
- get_state/set_state 方法需要在各核心模块中添加 (可能涉及轻微重构)
