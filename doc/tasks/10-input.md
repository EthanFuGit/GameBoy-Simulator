# Task 10: Input 输入模块 (Phase 3.5)

> 对应 DDD §5.8
> 预估工期: 0.5 天

## 目标

实现 Game Boy 手柄输入处理，将 Pygame 键盘事件映射到 Joypad 寄存器。

## 前置依赖
- Task 03 (Memory, 含 P1/JOYP 寄存器)
- Task 01 (EmulatorApp 事件循环)

## 任务清单

### 1. InputHandler 核心类 (`gb_simulator/core/input.py`)
- [ ] `InputHandler.__init__(self, memory: Memory)`:
  - direction_state = 0x0F (4 bit, 1=未按下)
  - button_state = 0x0F
- [ ] `handle_event(event: pygame.event.Event)`: 处理 KEYDOWN/KEYUP
- [ ] `read_joypad() -> int`: 读取 P1 寄存器 (0xFF00)

### 2. 默认键盘映射 (DDD §5.8.2)
| Game Boy | 键盘 |
|----------|------|
| A | Z |
| B | X |
| Start | Enter |
| Select | Backspace |
| 上 | ↑ |
| 下 | ↓ |
| 左 | ← |
| 右 | → |

```python
KEYMAP: dict[int, tuple[str, int]] = {
    pygame.K_RIGHT:     ("direction", 0),
    pygame.K_LEFT:      ("direction", 1),
    pygame.K_UP:        ("direction", 2),
    pygame.K_DOWN:      ("direction", 3),
    pygame.K_z:         ("button", 0),     # A
    pygame.K_x:         ("button", 1),     # B
    pygame.K_BACKSPACE: ("button", 2),     # Select
    pygame.K_RETURN:    ("button", 3),     # Start
}
```

### 3. 按键状态管理
- [ ] KEYDOWN: 清除对应 bit (0=按下)
  - 触发 Joypad 中断
- [ ] KEYUP: 设置对应 bit (1=未按下)
- [ ] 两组独立: direction_state (4 bit) 和 button_state (4 bit)

### 4. P1 寄存器读取 (DDD §5.8.1)
- [ ] 格式:
  ```
  Bit 7-6: 未使用 (读为 1)
  Bit 5:   选择按键组 (0=选中)
  Bit 4:   选择方向组 (0=选中)
  Bit 3-0: 对应组的状态 (0=按下, 1=未按下)
  ```
- [ ] 读取逻辑:
  - result = P1 | 0xCF (高 2 位=1, 低 4 位=1)
  - 如果 Bit 5=0 (按键组选中): result 低 4 位 = button_state
  - 如果 Bit 4=0 (方向组选中): result 低 4 位 = direction_state
  - **可同时选中两组** (Bit 4 和 Bit 5 都为 0)
- [ ] Joypad 中断: 按键按下时 set_interrupt_flag(Joypad)

## 验收标准
- [ ] A/B/Start/Select 按键响应正确
- [ ] 方向键响应正确
- [ ] 同时按下多键正确反映在 P1 寄存器
- [ ] 按键组和方向组可独立或同时选中
- [ ] Joypad 中断在按键按下时触发
- [ ] mooneye-gb acceptance 测试 Joypad 相关项通过

## 注意事项
- **低电平有效**: 0=按下, 1=未按下
- P1 寄存器 bit 4/5 也是低电平有效 (0=选中)
- 两组可同时选中，低 4 位为两组状态的 AND
- 按键状态持续期间不会重复触发 Joypad 中断 (硬件只在下降沿触发)
- 如果用户需求可配置按键映射，可以在后续 Phase 添加
