# Task 11: EventBus 低频事件总线 (Phase 3.6)

> 对应 DDD §6 (解决 P-08, P-09)
> 预估工期: 0.5 天

## 目标

实现 EventBus 用于低频事件通信。**仅用于低频事件**，高频时钟同步必须使用直接方法调用。

## 前置依赖
- Task 00 (Event 数据模型)

## 任务清单

### 1. EventBus 实现 (`gb_simulator/core/event_bus.py`)
- [ ] `EventBus` 类:
  - `_listeners: dict[EventType, list[Callable]]`
  - `subscribe(event_type, callback)` — 注册监听器
  - `emit(event: BaseModel)` — 发布事件
  - `unsubscribe(event_type, callback)` — 移除监听器

### 2. 事件数据模型使用 (DDD P-09 修正)
- [ ] **禁止使用 Dict[str, Any]**
- [ ] 每种事件使用具体的 Pydantic BaseModel:
  - `RomLoadedEvent`: rom_title, rom_size, mbc_type, has_battery
  - `SaveStateEvent`: slot, filepath
  - `DebugBreakpointEvent`: address, reason
- [ ] 使用 Union type: `EventData = RomLoadedEvent | SaveStateEvent | DebugBreakpointEvent | ...`

### 3. EventBus 使用场景 (仅在以下场景使用)
- [ ] ROM 加载完成 (`ROM_LOADED`):
  - 触发: Memory.load_rom() 完成后
  - 监听: UI 更新标题栏, 调试器刷新
- [ ] 按键事件 (`KEY_EVENT`):
  - 触发: 可选, 用于外部按键录制/回放
  - 注意: 高频按键不建议走 EventBus, 直接调用 InputHandler
- [ ] 存档保存/加载 (`SAVE_STATE`, `LOAD_STATE`):
  - 触发: 用户操作 (快捷键 F5/F7)
  - 监听: 存档管理器
- [ ] 调试断点 (`DEBUG_BREAKPOINT`):
  - 触发: CPU 遇到断点
  - 监听: 调试器 UI
- [ ] 暂停/恢复 (`EMULATOR_PAUSE`, `EMULATOR_RESUME`):
  - 触发: 用户操作
  - 监听: 所有需要暂停的组件

### 4. **严禁使用 EventBus 的场景** (DDD §4.2)
- [ ] ❌ CPU → PPU 时钟同步 → 用 `ppu.step(cycles)` 直接调用
- [ ] ❌ CPU → APU 时钟同步 → 用 `apu.step(cycles)` 直接调用
- [ ] ❌ CPU → Timer 时钟同步 → 用 `timer.step(cycles)` 直接调用
- [ ] ❌ CPU → Memory 读写 → 用 `memory.read_byte()` / `memory.write_byte()` 直接调用
- [ ] ❌ PPU → CPU 中断触发 → 用 `memory.set_interrupt_flag()` 直接调用
- [ ] ❌ Timer → CPU 中断触发 → 用 `memory.set_interrupt_flag()` 直接调用

### 5. GBSystem 集成
- [ ] GBSystem 持有 EventBus 实例
- [ ] 各模块通过 `self.event_bus` 访问 (可选)
- [ ] 应用层 (EmulatorApp) 可订阅事件做 UI 响应

## 验收标准
- [ ] EventBus 发布-订阅模式正常工作
- [ ] 无 Dict[str, Any] 类型 (mypy strict 通过)
- [ ] 所有时钟同步代码使用直接调用 (检查代码)
- [ ] 单元测试: 注册/触发/取消注册流程

## 注意事项
- EventBus 不是全局单例 — 由 GBSystem 持有，需要时传入其他模块
- 回调函数签名: `Callable[[BaseModel], None]`
- 不要在回调中执行耗时操作 (会阻塞主循环)
- 这是一条设计准则，执行 Phase 2-3 的任何 task 时必须遵守
