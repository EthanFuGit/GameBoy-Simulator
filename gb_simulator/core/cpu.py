"""SM83 CPU — full instruction set (256 main + 256 CB prefix).

DDD §5.2
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gb_simulator.core.memory import Memory

from gb_simulator.models.constants import CLOCK_SPEED
from gb_simulator.models.cpu import CPURegisters, CPUState
from gb_simulator.models.enums import InterruptType


class CPU:
    """SM83 CPU emulation with full instruction set."""

    def __init__(self, memory: Memory) -> None:
        self.memory = memory
        self.reg = CPURegisters()
        self.ime: bool = False
        self.halted: bool = False
        self.stopped: bool = False
        self.ei_delay: bool = False
        self.halt_bug: bool = False
        self._di_cancel: bool = False  # DI executed this instruction, cancels pending IME
        self._int_cycles: int = 0  # cycles already stepped in subsystems during instruction
        self._last_total: int = 0  # full T-cycles of last instruction

    # ============================================================
    # Main step — called every instruction by GBSystem
    # ============================================================

    def step(self) -> int:
        """Execute one instruction. Returns T-cycles consumed (remaining external cycles after interleaved subsystem steps)."""
        if self.halted:
            return 4  # HALT: consume 1 M-cycle

        # Snapshot EI delay flag from previous instruction.
        # EI's delay defers IME enable to END of THIS instruction,
        # iff the delay flag was set at START. DI cancels via _di_cancel.
        ime_enable_at_end = self.ei_delay
        self.ei_delay = False  # Consume: only applies to this one instruction
        self._di_cancel = False

        self._int_cycles = 0
        opcode = self._fetch()
        if opcode == 0xCB:
            total = self._execute_cb()
        else:
            total = self._execute_main(opcode)
        self._last_total = total
        # Apply delayed IME enable (snapshotted at instruction start).
        # DI cancels this by setting _di_cancel during execution.
        if ime_enable_at_end and not self._di_cancel:
            self.ime = True

        # Return only cycles NOT already stepped in subsystems during instruction
        return total - self._int_cycles

    def handle_interrupts(self) -> int:
        """Check and handle pending interrupts. Returns T-cycles NOT already
        stepped in subsystems (external cycles for gb_system to step)."""
        if not self.ime and not self.halted:
            return 0

        self._int_cycles = 0

        ie = self.memory.read_byte(0xFFFF)
        if_ = self.memory.read_byte(0xFF0F)
        pending = ie & if_ & 0x1F

        # HALT wake-up behavior depends on IME:
        # - IME=0: wake on ANY pending interrupt (if_ & 0x1F != 0)
        # - IME=1: wake only on ENABLED interrupt (pending != 0), then service it
        if self.halted:
            if self.ime:
                # IME=1: only wake for enabled interrupts, then service
                if pending != 0:
                    self.halted = False
                    # Fall through to interrupt dispatch below
                else:
                    return 4  # Stay halted
            else:
                # IME=0: wake on any interrupt request
                if if_ & 0x1F:
                    self.halted = False
                    return 4  # Woke up, but IME=0 so no interrupt serviced
                return 4  # Stay halted

        if pending == 0:
            return 0

        if not self.ime:
            return 0

        # Find highest priority interrupt
        for irq in (InterruptType.VBLANK, InterruptType.LCD_STAT,
                     InterruptType.TIMER, InterruptType.SERIAL, InterruptType.JOYPAD):
            if pending & (1 << irq.value):
                self._service_interrupt(irq)
                # Interrupt dispatch: 5 M-cycles = 20 T-cycles total.
                # _push_word inside _service_interrupt already called step_int
                # for 2 M-cycles (reads). Return remaining external cycles.
                self._last_total = 20
                return 20 - self._int_cycles

        return 0

    def _service_interrupt(self, irq: InterruptType) -> None:
        """Service a single interrupt. Handles IE push edge case where
        the stack pointer points to IE register ($FFFF) during PC push,
        which can cancel or redirect the interrupt dispatch."""
        self.ime = False

        # Push PC high byte (SP-1). If this address is $FFFF (IE register),
        # the IE value changes and may cancel/redirect the interrupt.
        sp_after_high = (self.reg.sp - 1) & 0xFFFF
        pc_high = (self.reg.pc >> 8) & 0xFF
        self._write_byte(sp_after_high, pc_high)

        # Check if IE was overwritten by the high byte push
        if sp_after_high == 0xFFFF:
            ie_after = self.memory.read_byte(0xFFFF)
            if_after = self.memory.read_byte(0xFF0F)
            pending_after = ie_after & if_after & 0x1F

            if not (ie_after & (1 << irq.value)):
                # The dispatched interrupt was disabled mid-dispatch.
                # Check if another enabled interrupt is pending.
                if pending_after:
                    # Another interrupt takes over (e.g. IE push cleared
                    # VBLANK but kept STAT). Redirect to highest priority.
                    priority = (InterruptType.VBLANK, InterruptType.LCD_STAT,
                                InterruptType.TIMER, InterruptType.SERIAL,
                                InterruptType.JOYPAD)
                    for new_irq in priority:
                        if pending_after & (1 << new_irq.value):
                            irq = new_irq
                            break
                    else:
                        # Should not happen since pending_after > 0
                        irq = None

            if irq is None or not (ie_after & (1 << irq.value)):
                # No valid interrupt remains. Cancel dispatch.
                # Do NOT clear IF ??no interrupt was serviced.
                sp_after_low = (sp_after_high - 1) & 0xFFFF
                self._write_byte(sp_after_low, self.reg.pc & 0xFF)
                self.reg.sp = sp_after_low
                self.reg.pc = 0x0000
                return

        # Interrupt is confirmed: clear the IF flag for the dispatched interrupt
        self.memory.clear_interrupt_flag(irq)

        # Push PC low byte (SP-2)
        sp_after_low = (sp_after_high - 1) & 0xFFFF
        self._write_byte(sp_after_low, self.reg.pc & 0xFF)
        self.reg.sp = sp_after_low

        # Note: if SP was $0001, the low byte push goes to $FFFF (IE).
        # On real hardware, this is too late to cancel the dispatch.
        # The original vector is used regardless.

        self.reg.pc = 0x0040 + irq.value * 8

    # ============================================================
    # Fetch helpers
    # ============================================================

    def _fetch(self) -> int:
        val = self.memory.read_byte(self.reg.pc)
        if not self.halt_bug:
            self.reg.pc = (self.reg.pc + 1) & 0xFFFF
        else:
            self.halt_bug = False
        self.memory.step_int(4)
        self._int_cycles += 4
        return val

    def _fetch16(self) -> int:
        lo = self._fetch()
        hi = self._fetch()
        return lo | (hi << 8)

    # ============================================================
    # Memory access helpers
    # ============================================================

    def _read_byte(self, addr: int) -> int:
        val = self.memory.read_byte(addr)
        self.memory.step_int(4)
        self._int_cycles += 4
        return val

    def _write_byte(self, addr: int, value: int) -> None:
        self.memory.write_byte(addr, value)
        self.memory.step_int(4)
        self._int_cycles += 4

    def _idle(self) -> None:
        """Consume 1 M-cycle of internal CPU delay (no memory access)."""
        self.memory.step_int(4)
        self._int_cycles += 4

    def _read_word(self, addr: int) -> int:
        lo = self._read_byte(addr)
        hi = self._read_byte((addr + 1) & 0xFFFF)
        return lo | (hi << 8)

    def _write_word(self, addr: int, value: int) -> None:
        self._write_byte(addr, value & 0xFF)
        self._write_byte((addr + 1) & 0xFFFF, (value >> 8) & 0xFF)

    def _push_word(self, value: int) -> None:
        self.reg.sp = (self.reg.sp - 1) & 0xFFFF
        self._write_byte(self.reg.sp, (value >> 8) & 0xFF)
        self.reg.sp = (self.reg.sp - 1) & 0xFFFF
        self._write_byte(self.reg.sp, value & 0xFF)

    def _pop_word(self) -> int:
        lo = self._read_byte(self.reg.sp)
        self.reg.sp = (self.reg.sp + 1) & 0xFFFF
        hi = self._read_byte(self.reg.sp)
        self.reg.sp = (self.reg.sp + 1) & 0xFFFF
        return lo | (hi << 8)

    # ============================================================
    # Flag helpers
    # ============================================================

    def _flag_z(self) -> bool:
        return bool(self.reg.f & 0x80)

    def _flag_n(self) -> bool:
        return bool(self.reg.f & 0x40)

    def _flag_h(self) -> bool:
        return bool(self.reg.f & 0x20)

    def _flag_c(self) -> bool:
        return bool(self.reg.f & 0x10)

    def _set_z(self, v: bool) -> None:
        if v: self.reg.f |= 0x80
        else: self.reg.f &= 0x7F

    def _set_n(self, v: bool) -> None:
        if v: self.reg.f |= 0x40
        else: self.reg.f &= 0xBF

    def _set_h(self, v: bool) -> None:
        if v: self.reg.f |= 0x20
        else: self.reg.f &= 0xDF

    def _set_c(self, v: bool) -> None:
        if v: self.reg.f |= 0x10
        else: self.reg.f &= 0xEF

    # ============================================================
    # Register access helpers
    # ============================================================

    def _get_r8(self, idx: int) -> int:
        return [self.reg.b, self.reg.c, self.reg.d, self.reg.e,
                self.reg.h, self.reg.l, 0, self.reg.a][idx]

    def _set_r8(self, idx: int, val: int) -> None:
        val &= 0xFF
        tbl = [None, None, None, None, None, None, None, None]
        # Use if/elif for speed
        if idx == 0: self.reg.b = val
        elif idx == 1: self.reg.c = val
        elif idx == 2: self.reg.d = val
        elif idx == 3: self.reg.e = val
        elif idx == 4: self.reg.h = val
        elif idx == 5: self.reg.l = val
        elif idx == 7: self.reg.a = val

    def _get_r16_stk(self, idx: int) -> int:
        return [self.reg.bc, self.reg.de, self.reg.hl, self.reg.sp][idx]

    def _set_r16_stk(self, idx: int, val: int) -> None:
        val &= 0xFFFF
        if idx == 0: self.reg.b = (val >> 8) & 0xFF; self.reg.c = val & 0xFF
        elif idx == 1: self.reg.d = (val >> 8) & 0xFF; self.reg.e = val & 0xFF
        elif idx == 2: self.reg.h = (val >> 8) & 0xFF; self.reg.l = val & 0xFF
        elif idx == 3: self.reg.sp = val

    def _get_r16_af(self, idx: int) -> int:
        return [self.reg.bc, self.reg.de, self.reg.hl, self.reg.af][idx]

    def _set_r16_af(self, idx: int, val: int) -> None:
        val &= 0xFFFF
        if idx == 0: self.reg.b = (val >> 8) & 0xFF; self.reg.c = val & 0xFF
        elif idx == 1: self.reg.d = (val >> 8) & 0xFF; self.reg.e = val & 0xFF
        elif idx == 2: self.reg.h = (val >> 8) & 0xFF; self.reg.l = val & 0xFF
        elif idx == 3: self.reg.a = (val >> 8) & 0xFF; self.reg.f = val & 0xF0

    # ============================================================
    # Condition helpers
    # ============================================================

    def _cond(self, cc: int) -> bool:
        if cc == 0: return not self._flag_z()  # NZ
        elif cc == 1: return self._flag_z()    # Z
        elif cc == 2: return not self._flag_c() # NC
        elif cc == 3: return self._flag_c()    # C
        return False

    # ============================================================
    # ADD helpers (for 8-bit)
    # ============================================================

    def _add8(self, a: int, b: int, carry: int = 0) -> int:
        result = a + b + carry
        self._set_z((result & 0xFF) == 0)
        self._set_n(False)
        self._set_h((a & 0x0F) + (b & 0x0F) + carry > 0x0F)
        self._set_c(result > 0xFF)
        return result & 0xFF

    def _sub8(self, a: int, b: int, carry: int = 0) -> int:
        result = a - b - carry
        self._set_z((result & 0xFF) == 0)
        self._set_n(True)
        self._set_h((a & 0x0F) < (b & 0x0F) + carry)
        self._set_c(result < 0)
        return result & 0xFF

    def _add16(self, a: int, b: int) -> int:
        result = (a + b) & 0xFFFF
        self._set_n(False)
        self._set_h((a & 0xFFF) + (b & 0xFFF) > 0xFFF)
        self._set_c(a + b > 0xFFFF)
        return result

    def _add_sp_e(self, e: int) -> int:
        """ADD SP, e8: signed offset with Z=0, N=0, H/C flags."""
        e_signed = e if e < 128 else e - 256
        result = (self.reg.sp + e_signed) & 0xFFFF
        self._set_z(False)
        self._set_n(False)
        self._set_h((self.reg.sp & 0x0F) + (e & 0x0F) > 0x0F)
        self._set_c((self.reg.sp & 0xFF) + e > 0xFF)
        return result

    def _and8(self, val: int) -> None:
        self.reg.a &= val
        self._set_z(self.reg.a == 0)
        self._set_n(False)
        self._set_h(True)
        self._set_c(False)

    def _or8(self, val: int) -> None:
        self.reg.a |= val
        self._set_z(self.reg.a == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(False)

    def _xor8(self, val: int) -> None:
        self.reg.a ^= val
        self._set_z(self.reg.a == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(False)

    def _cp8(self, val: int) -> None:
        result = self.reg.a - val
        self._set_z((result & 0xFF) == 0)
        self._set_n(True)
        self._set_h((self.reg.a & 0x0F) < (val & 0x0F))
        self._set_c(self.reg.a < val)

    def _inc8(self, val: int) -> int:
        result = (val + 1) & 0xFF
        self._set_z(result == 0)
        self._set_n(False)
        self._set_h((val & 0x0F) == 0x0F)
        return result

    def _dec8(self, val: int) -> int:
        result = (val - 1) & 0xFF
        self._set_z(result == 0)
        self._set_n(True)
        self._set_h((val & 0x0F) == 0x00)
        return result

    def _rlc(self, val: int) -> int:
        carry = bool(val & 0x80)
        result = ((val << 1) & 0xFF) | (1 if carry else 0)
        self._set_z(result == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(carry)
        return result

    def _rrc(self, val: int) -> int:
        carry = bool(val & 0x01)
        result = (val >> 1) | (0x80 if carry else 0)
        self._set_z(result == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(carry)
        return result

    def _rl(self, val: int) -> int:
        carry = bool(val & 0x80)
        result = ((val << 1) & 0xFF) | (1 if self._flag_c() else 0)
        self._set_z(result == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(carry)
        return result

    def _rr(self, val: int) -> int:
        carry = bool(val & 0x01)
        result = (val >> 1) | (0x80 if self._flag_c() else 0)
        self._set_z(result == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(carry)
        return result

    def _sla(self, val: int) -> int:
        carry = bool(val & 0x80)
        result = (val << 1) & 0xFF
        self._set_z(result == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(carry)
        return result

    def _sra(self, val: int) -> int:
        carry = bool(val & 0x01)
        result = (val >> 1) | (val & 0x80)
        self._set_z(result == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(carry)
        return result

    def _srl(self, val: int) -> int:
        carry = bool(val & 0x01)
        result = val >> 1
        self._set_z(result == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(carry)
        return result

    def _swap(self, val: int) -> int:
        result = ((val & 0x0F) << 4) | ((val & 0xF0) >> 4)
        self._set_z(result == 0)
        self._set_n(False)
        self._set_h(False)
        self._set_c(False)
        return result

    def _bit(self, bit: int, val: int) -> None:
        self._set_z(not bool(val & (1 << bit)))
        self._set_n(False)
        self._set_h(True)

    def _daa(self) -> None:
        """Decimal Adjust Accumulator (DAA)."""
        a = self.reg.a
        adj = 0
        if self._flag_n():
            if self._flag_h():
                adj |= 0x06
            if self._flag_c():
                adj |= 0x60
            a = (a - adj) & 0xFF
        else:
            if self._flag_h() or (a & 0x0F) > 0x09:
                adj |= 0x06
            if self._flag_c() or a > 0x99:
                adj |= 0x60
                self._set_c(True)
            a = (a + adj) & 0xFF
        self._set_z(a == 0)
        self._set_h(False)
        self.reg.a = a

    # ============================================================
    # Main instruction dispatch
    # ============================================================

    def _execute_main(self, opcode: int) -> int:
        """Execute a main (non-CB) opcode. Returns T-cycles."""
        # Load/store from HL
        if opcode in (0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E):
            idx = [0, 1, 2, 3, 4, 5, None, 7][(opcode - 0x40) >> 3]
            if idx is not None:
                self._set_r8(idx, self._read_byte(self.reg.hl))
            return 8
        if opcode in (0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77):
            idx = opcode - 0x70
            self._write_byte(self.reg.hl, self._get_r8(idx))
            return 8
        if opcode == 0x36:  # LD (HL), n
            self._write_byte(self.reg.hl, self._fetch())
            return 12

        # 8-bit loads (LD r, r')
        if 0x40 <= opcode <= 0x7F and opcode not in (0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x76, 0x7E):
            dst = (opcode >> 3) & 0x07
            src = opcode & 0x07
            if dst != 6 and src != 6:  # skip (HL) cases handled above
                self._set_r8(dst, self._get_r8(src))
                return 4
            return 4

        # HALT
        if opcode == 0x76:
            if not self.ime:
                ie = self.memory.read_byte(0xFFFF)
                if_ = self.memory.read_byte(0xFF0F)
                if (ie & if_ & 0x1F) != 0:
                    self.halt_bug = True
                else:
                    self.halted = True
            else:
                self.halted = True
            return 4

        # ---- Dispatch by opcode pattern ----
        x = opcode >> 6  # top 2 bits
        y = (opcode >> 3) & 0x07  # middle 3 bits
        z = opcode & 0x07  # low 3 bits
        p = y >> 1  # register pair (0=BC, 1=DE, 2=HL, 3=SP/AF)
        q = y & 0x01  #

        if opcode == 0x00:  # NOP
            return 4
        elif opcode == 0x10:  # STOP
            self.stopped = True
            return 4
        elif opcode == 0x08:  # LD (nn), SP
            addr = self._fetch16()
            self._write_word(addr, self.reg.sp)
            return 20
        elif opcode == 0x18:  # JR e
            offset = self._fetch()
            self.reg.pc = (self.reg.pc + (offset if offset < 128 else offset - 256)) & 0xFFFF
            return 12
        elif opcode in (0x20, 0x28, 0x30, 0x38):  # JR cc, e
            offset = self._fetch()
            if self._cond((opcode >> 3) & 0x03):
                self.reg.pc = (self.reg.pc + (offset if offset < 128 else offset - 256)) & 0xFFFF
                return 12
            return 8

        # 16-bit immediate loads: LD rr, nn
        elif opcode in (0x01, 0x11, 0x21, 0x31):
            val = self._fetch16()
            rp = (opcode >> 4) & 0x03
            self._set_r16_stk(rp, val)
            return 12
        # 8-bit load immediate: LD r, n
        elif 0x06 <= opcode <= 0x3E and (opcode & 0x07) == 0x06 and opcode != 0x36:
            idx = (opcode >> 3) & 0x07
            self._set_r8(idx, self._fetch())
            return 8

        # LD A, (nn) / LD (nn), A
        elif opcode == 0xFA:
            self.reg.a = self._read_byte(self._fetch16())
            return 16
        elif opcode == 0xEA:
            self._write_byte(self._fetch16(), self.reg.a)
            return 16

        # LD A, (BC) / LD A, (DE) — opcodes 0x0A, 0x1A
        elif opcode in (0x0A, 0x1A):
            rp_idx = (opcode >> 4) & 0x03  # 0=BC, 1=DE
            addr = self._get_r16_stk(rp_idx)
            self.reg.a = self._read_byte(addr)
            return 8
        # LD A, (HL+) / LD A, (HL-) — opcodes 0x2A, 0x3A
        elif opcode in (0x2A, 0x3A):
            addr = self.reg.hl
            self.reg.a = self._read_byte(addr)
            self.reg.hl = addr + (1 if opcode == 0x2A else -1)
            return 8
        # LD (BC), A / LD (DE), A — opcodes 0x02, 0x12
        elif opcode in (0x02, 0x12):
            rp_idx = (opcode >> 4) & 0x03
            addr = self._get_r16_stk(rp_idx)
            self._write_byte(addr, self.reg.a)
            return 8
        # LD (HL+), A / LD (HL-), A — opcodes 0x22, 0x32
        elif opcode in (0x22, 0x32):
            addr = self.reg.hl
            self._write_byte(addr, self.reg.a)
            self.reg.hl = addr + (1 if opcode == 0x22 else -1)
            return 8

        # LD A, (C) / LD (C), A
        elif opcode == 0xF2:
            self.reg.a = self._read_byte(0xFF00 + self.reg.c)
            return 8
        elif opcode == 0xE2:
            self._write_byte(0xFF00 + self.reg.c, self.reg.a)
            return 8

        # LDH (n), A / LDH A, (n)
        elif opcode == 0xE0:
            self._write_byte(0xFF00 + self._fetch(), self.reg.a)
            return 12
        elif opcode == 0xF0:
            self.reg.a = self._read_byte(0xFF00 + self._fetch())
            return 12

        # LD SP, HL
        elif opcode == 0xF9:
            self.reg.sp = self.reg.hl
            return 8

        # LD HL, SP+e
        elif opcode == 0xF8:
            e = self._fetch()
            self.reg.hl = self._add_sp_e(e)
            return 12

        # PUSH / POP
        elif opcode in (0xC1, 0xC5, 0xD1, 0xD5, 0xE1, 0xE5, 0xF1, 0xF5):
            rp = [self.reg.bc, self.reg.de, self.reg.hl, self.reg.af][(opcode >> 4) & 0x03]
            if opcode & 0x04:  # bit 2 set = PUSH
                self._idle()  # M1: internal delay
                self._push_word(rp)
                return 16
            else:  # lower = pop
                val = self._pop_word()
                self._set_r16_af((opcode >> 4) & 0x03, val)
                return 12

        # INC (HL) / DEC (HL) — must be before general INC/DEC pattern
        elif opcode == 0x34:  # INC (HL)
            val = self._read_byte(self.reg.hl)
            self._write_byte(self.reg.hl, self._inc8(val))
            return 12
        elif opcode == 0x35:  # DEC (HL)
            val = self._read_byte(self.reg.hl)
            self._write_byte(self.reg.hl, self._dec8(val))
            return 12
        # INC r / DEC r
        elif (opcode & 0xC7) in (0x04, 0x05):
            idx = (opcode >> 3) & 0x07
            val = self._get_r8(idx)
            if (opcode & 0x01) == 0:  # INC
                self._set_r8(idx, self._inc8(val))
            else:  # DEC
                self._set_r8(idx, self._dec8(val))
            return 4

        # INC r16 / DEC r16
        elif (opcode & 0xC7) in (0x03, 0x0B):
            rp = (opcode >> 4) & 0x03
            val = self._get_r16_stk(rp)
            if opcode & 0x08:
                self._set_r16_stk(rp, (val - 1) & 0xFFFF)
            else:
                self._set_r16_stk(rp, (val + 1) & 0xFFFF)
            return 8

        # ADD A, r / ADC A, r / SUB r / SBC r / AND r / XOR r / OR r / CP r
        elif (opcode & 0xC0) == 0x80:
            idx = opcode & 0x07
            val = self._read_byte(self.reg.hl) if idx == 6 else self._get_r8(idx)
            cyc = 8 if idx != 6 else 8
            base = (opcode >> 3) & 0x07
            if base == 0:  # ADD
                self.reg.a = self._add8(self.reg.a, val)
            elif base == 1:  # ADC
                self.reg.a = self._add8(self.reg.a, val, 1 if self._flag_c() else 0)
            elif base == 2:  # SUB
                self.reg.a = self._sub8(self.reg.a, val)
            elif base == 3:  # SBC
                self.reg.a = self._sub8(self.reg.a, val, 1 if self._flag_c() else 0)
            elif base == 4:  # AND
                self._and8(val)
            elif base == 5:  # XOR
                self._xor8(val)
            elif base == 6:  # OR
                self._or8(val)
            elif base == 7:  # CP
                self._cp8(val)
            return 4 if idx != 6 else 8

        # ADD/ADC/SUB/SBC/AND/XOR/OR/CP A, n
        elif (opcode & 0xC7) == 0xC6:
            n = self._fetch()
            base = (opcode >> 3) & 0x07
            if base == 0: self.reg.a = self._add8(self.reg.a, n)
            elif base == 1: self.reg.a = self._add8(self.reg.a, n, 1 if self._flag_c() else 0)
            elif base == 2: self.reg.a = self._sub8(self.reg.a, n)
            elif base == 3: self.reg.a = self._sub8(self.reg.a, n, 1 if self._flag_c() else 0)
            elif base == 4: self._and8(n)
            elif base == 5: self._xor8(n)
            elif base == 6: self._or8(n)
            elif base == 7: self._cp8(n)
            return 8

        # ADD HL, rr
        elif opcode in (0x09, 0x19, 0x29, 0x39):
            rp = (opcode >> 4) & 0x03
            val = self._get_r16_stk(rp)
            self.reg.hl = self._add16(self.reg.hl, val)
            return 8

        # ADD SP, e
        elif opcode == 0xE8:
            e = self._fetch()
            self.reg.sp = self._add_sp_e(e)
            return 16

        # RET / RET cc
        elif opcode == 0xC9:
            self.reg.pc = self._pop_word()
            return 16
        elif opcode in (0xC0, 0xC8, 0xD0, 0xD8):
            if self._cond((opcode >> 3) & 0x03):
                self._idle()  # M1: internal delay (taken path)
                self.reg.pc = self._pop_word()
                self._idle()  # M4: internal delay
                return 20
            return 8

        # RETI
        elif opcode == 0xD9:
            self.reg.pc = self._pop_word()
            self._idle()  # M3: internal delay
            self.ime = True
            return 16

        # JP nn / JP HL
        elif opcode == 0xC3:
            self.reg.pc = self._fetch16()
            return 16
        elif opcode == 0xE9:
            self.reg.pc = self.reg.hl
            return 4

        # JP cc, nn
        elif opcode in (0xC2, 0xCA, 0xD2, 0xDA):
            addr = self._fetch16()
            if self._cond((opcode >> 3) & 0x03):
                self.reg.pc = addr
                return 16
            return 12

        # CALL nn / CALL cc, nn
        elif opcode == 0xCD:
            addr = self._fetch16()
            self._idle()  # M3: internal delay
            self._push_word(self.reg.pc)
            self.reg.pc = addr
            return 24
        elif opcode in (0xC4, 0xCC, 0xD4, 0xDC):
            addr = self._fetch16()
            if self._cond((opcode >> 3) & 0x03):
                self._idle()  # M3: internal delay (taken path)
                self._push_word(self.reg.pc)
                self.reg.pc = addr
                return 24
            return 12

        # RST
        elif opcode in (0xC7, 0xCF, 0xD7, 0xDF, 0xE7, 0xEF, 0xF7, 0xFF):
            self._idle()  # M1: internal delay
            self._push_word(self.reg.pc)
            self.reg.pc = opcode & 0x38
            return 16

        # Rotation / shift (non-CB)
        elif opcode == 0x07:  # RLCA
            self.reg.a = self._rlc(self.reg.a)
            self._set_z(False)
            return 4
        elif opcode == 0x0F:  # RRCA
            self.reg.a = self._rrc(self.reg.a)
            self._set_z(False)
            return 4
        elif opcode == 0x17:  # RLA
            self.reg.a = self._rl(self.reg.a)
            self._set_z(False)
            return 4
        elif opcode == 0x1F:  # RRA
            self.reg.a = self._rr(self.reg.a)
            self._set_z(False)
            return 4

        # DAA
        elif opcode == 0x27:
            self._daa()
            return 4

        # CPL
        elif opcode == 0x2F:
            self.reg.a ^= 0xFF
            self._set_n(True)
            self._set_h(True)
            return 4

        # CCF
        elif opcode == 0x3F:
            self._set_n(False)
            self._set_h(False)
            self._set_c(not self._flag_c())
            return 4

        # SCF
        elif opcode == 0x37:
            self._set_n(False)
            self._set_h(False)
            self._set_c(True)
            return 4

        # DI / EI
        elif opcode == 0xF3:  # DI
            self.ime = False
            self.ei_delay = False
            self._di_cancel = True
            return 4
        elif opcode == 0xFB:  # EI
            self.ei_delay = True
            # Do NOT touch ime here — delay is handled at end of next instruction
            return 4

        # Unknown opcode
        return 4

    # ============================================================
    # CB prefix instruction dispatch
    # ============================================================

    def _execute_cb(self) -> int:
        """Execute a CB-prefixed opcode. Returns T-cycles."""
        opcode = self._fetch()
        idx = opcode & 0x07
        bit = (opcode >> 3) & 0x07
        is_hl = idx == 6

        if is_hl:
            val = self._read_byte(self.reg.hl)
        else:
            val = self._get_r8(idx)

        base = opcode >> 6
        if base == 0:  # Rotate/Shift
            sub = (opcode >> 3) & 0x07
            result = val
            if sub == 0: result = self._rlc(val)
            elif sub == 1: result = self._rrc(val)
            elif sub == 2: result = self._rl(val)
            elif sub == 3: result = self._rr(val)
            elif sub == 4: result = self._sla(val)
            elif sub == 5: result = self._sra(val)
            elif sub == 6: result = self._swap(val)
            elif sub == 7: result = self._srl(val)
        elif base == 1:  # BIT
            self._bit(bit, val)
            return 12 if is_hl else 8
        elif base == 2:  # RES
            result = val & ~(1 << bit)
        else:  # base == 3: SET
            result = val | (1 << bit)

        if is_hl:
            self._write_byte(self.reg.hl, result)
            return 16  # except BIT which returns above
        else:
            self._set_r8(idx, result)
            return 8

    # ============================================================
    # State get/set for save states
    # ============================================================

    def get_state(self) -> CPUState:
        return CPUState(
            registers=self.reg.model_copy(deep=True),
            ime=self.ime,
            halted=self.halted,
            stopped=self.stopped,
            ei_delay=self.ei_delay,
            halt_bug=self.halt_bug,
        )

    def set_state(self, state: CPUState) -> None:
        self.reg = state.registers.model_copy(deep=True)
        self.ime = state.ime
        self.halted = state.halted
        self.stopped = state.stopped
        self.ei_delay = state.ei_delay
        self.halt_bug = state.halt_bug
