# Task 02: CPU 核心 — 寄存器与指令译码 (Phase 2.1)

> 对应 DDD §5.2
> 预估工期: 3-4 天

## 目标

实现 SM83 CPU 的寄存器组、指令译码框架、以及全部 256 条主指令 + 256 条 CB 前缀指令。

## 前置依赖
- Task 00 (数据模型)
- Task 01 (GBSystem 主循环)

## 任务清单

### 1. CPU 核心类 (`gb_simulator/core/cpu.py`)
- [ ] `CPU.__init__(self, memory: Memory)`:
  - 初始化寄存器: a=0x01, f=0xB0, b=0x00, c=0x13, d=0x00, e=0xD8, h=0x01, l=0x4D, pc=0x0100, sp=0xFFFE
  - ime=False, halted=False, stopped=False, ei_delay=False
- [ ] `CPU.step() -> int`:
  - 处理 EI 延迟
  - 取指 → 译码 → 执行 → 返回消耗的 T-cycles 数
- [ ] `CPU.handle_interrupts() -> int`:
  - 检查 IME 和 IE/IF
  - 触发最高优先级中断 (VBlank > LCD > Timer > Serial > Joypad)
  - 返回中断处理消耗的 cycles (20 T-cycles)

### 2. 内存访问辅助方法
- [ ] `_read_byte(addr)`, `_read_word(addr)`
- [ ] `_write_byte(addr, value)`, `_write_word(addr, value)`
- [ ] `_push_word(value)`, `_pop_word() -> int`
- [ ] `_read_imm8()`, `_read_imm16()`

### 3. Flag 操作
- [ ] `_set_flag_z(value)`, `_set_flag_n(value)`, `_set_flag_h(value)`, `_set_flag_c(value)`
- [ ] `_get_flag_z()`, `_get_flag_n()`, `_get_flag_h()`, `_get_flag_c()`

### 4. 全部主指令 (0x00-0xFF)
按功能分组实现:

**Load 指令 (LD)**
- [ ] LD r,r', LD r,n, LD r,(HL), LD (HL),r, LD (HL),n
- [ ] LD A,(BC), LD A,(DE), LD (BC),A, LD (DE),A
- [ ] LD A,(nn), LD (nn),A
- [ ] LD A,(C) — 0xF2
- [ ] LD (C),A — 0xE2
- [ ] LD (HL+),A, LD (HL-),A, LD A,(HL+), LD A,(HL-)
- [ ] LD (nn),SP, LD HL,SP+e, LD SP,HL

**算术指令 (ADD/ADC/SUB/SBC)**
- [ ] ADD/ADC/SUB/SBC A,r, ADD/ADC/SUB/SBC A,n, ADD/ADC/SUB/SBC A,(HL)
- [ ] ADD HL,rr, ADD SP,e
- [ ] INC/DEC r, INC/DEC (HL), INC/DEC rr, INC/DEC SP

**逻辑指令 (AND/OR/XOR/CP)**
- [ ] AND/OR/XOR/CP r, AND/OR/XOR/CP n, AND/OR/XOR/CP (HL)

**旋转/移位指令**
- [ ] RLCA, RLA, RRCA, RRA

**控制流**
- [ ] JP nn, JP cc,nn, JP (HL), JR e, JR cc,e
- [ ] CALL nn, CALL cc,nn, RET, RET cc, RETI
- [ ] RST vec (0x00, 0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38)

**杂项**
- [ ] DAA, CPL, CCF, SCF, NOP, HALT, STOP, DI, EI

### 5. CB 前缀指令 (0xCB00-0xCBFF)
按功能分组实现:

**旋转指令**
- [ ] RLC/RRC/RL/RR r 和 (HL)
- [ ] SLA/SRA/SWAP/SRL r 和 (HL)

**位测试指令**
- [ ] BIT b,r, BIT b,(HL)
- [ ] RES b,r, RES b,(HL)
- [ ] SET b,r, SET b,(HL)

### 6. 关键边界情况
- [ ] **DDD P-10**: HRAM 读取范围 0xFF80-0xFFFE (127 bytes)
- [ ] **HALT bug**: IME=0 且 (IE & IF & 0x1F) != 0 时, 执行 HALT 后 PC 不递增
- [ ] **EI 延迟**: EI 指令执行后, 下一条指令执行完才使能 IME
- [ ] **DAA 指令**: 严格按照 Pan Docs 伪代码实现
- [ ] **16-bit INC/DEC**: 不修改 flag (DDD §5.2.2)
- [ ] **LD HL,SP+e**: 正确计算 H/C flag

## 验收标准
- [ ] 所有 blargg `cpu_instrs` 测试 ROM 通过 (11/11)
- [ ] 所有 blargg `instr_timing` 测试 ROM 通过
- [ ] 每条指令返回精确 T-cycle 数
- [ ] `mypy --strict` 通过
- [ ] 单元测试覆盖率 > 95%

## 注意事项
- 每条指令的 T-cycle 数必须精确 (参考 Pan Docs)
- HALT bug 是真实硬件行为, 必须实现
- PREFIX CB 指令表 (256 条) 和主指令表 (256 条) 是分开的
- 寄存器初始值是 DMG 启动后的默认值 (不是全 0)
