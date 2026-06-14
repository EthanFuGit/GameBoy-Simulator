"""Tests for CPU instructions — Part 1: Core operations."""

import pytest

from gb_simulator.core.cpu import CPU
from gb_simulator.core.memory import Memory


class CpuTestBase:
    """Base class with helper methods for CPU testing."""

    @staticmethod
    def make_cpu(prog: list[int] | None = None) -> CPU:
        mem = Memory()
        if prog:
            rom = bytearray(max(len(prog), 0x200))
            for i, b in enumerate(prog):
                rom[i] = b & 0xFF
            mem.load_rom(bytes(rom))
        cpu = CPU(mem)
        cpu.reg.pc = 0
        return cpu

    @staticmethod
    def run(cpu: CPU, steps: int = 1) -> None:
        for _ in range(steps):
            cpu.step()


class TestNOP(CpuTestBase):
    def test_nop(self) -> None:
        cpu = self.make_cpu([0x00, 0x00, 0x00])
        self.run(cpu, 3)
        assert cpu.reg.pc == 3


class Test8bitLoads(CpuTestBase):
    def test_ld_r_r(self) -> None:
        cpu = self.make_cpu([0x48])  # LD C, B
        cpu.reg.b = 0x42
        cpu.reg.c = 0x00
        self.run(cpu)
        assert cpu.reg.c == 0x42

    def test_ld_r_n(self) -> None:
        cpu = self.make_cpu([0x06, 0xAB])  # LD B, n
        self.run(cpu)
        assert cpu.reg.b == 0xAB

    def test_ld_a_nn(self) -> None:
        cpu = self.make_cpu([0xFA, 0x00, 0xC0])  # LD A, (nn)
        cpu.memory.write_byte(0xC000, 0x55)
        self.run(cpu)
        assert cpu.reg.a == 0x55

    def test_ld_nn_a(self) -> None:
        cpu = self.make_cpu([0xEA, 0x00, 0xC0])  # LD (nn), A
        cpu.reg.a = 0x77
        self.run(cpu)
        assert cpu.memory.read_byte(0xC000) == 0x77

    def test_ld_hl_n(self) -> None:
        cpu = self.make_cpu([0x36, 0x42])  # LD (HL), n
        cpu.reg.hl = 0xC000
        self.run(cpu)
        assert cpu.memory.read_byte(0xC000) == 0x42

    def test_ld_a_bc(self) -> None:
        cpu = self.make_cpu([0x0A])  # LD A, (BC)
        cpu.reg.bc = 0xC000
        cpu.memory.write_byte(0xC000, 0x33)
        self.run(cpu)
        assert cpu.reg.a == 0x33

    def test_ld_a_hli(self) -> None:
        cpu = self.make_cpu([0x2A])  # LD A, (HL+)
        cpu.reg.hl = 0xC000
        cpu.memory.write_byte(0xC000, 0x11)
        self.run(cpu)
        assert cpu.reg.a == 0x11
        assert cpu.reg.hl == 0xC001

    def test_ld_a_hld(self) -> None:
        cpu = self.make_cpu([0x3A])  # LD A, (HL-)
        cpu.reg.hl = 0xC001
        cpu.memory.write_byte(0xC001, 0x11)
        self.run(cpu)
        assert cpu.reg.a == 0x11
        assert cpu.reg.hl == 0xC000

    def test_ld_hli_a(self) -> None:
        cpu = self.make_cpu([0x22])  # LD (HL+), A
        cpu.reg.hl = 0xC000
        cpu.reg.a = 0x99
        self.run(cpu)
        assert cpu.memory.read_byte(0xC000) == 0x99
        assert cpu.reg.hl == 0xC001

    def test_ld_nn_sp(self) -> None:
        cpu = self.make_cpu([0x08, 0x00, 0xC0])  # LD (nn), SP
        cpu.reg.sp = 0xFFFE
        self.run(cpu)
        assert cpu.memory.read_byte(0xC000) == 0xFE
        assert cpu.memory.read_byte(0xC001) == 0xFF

    def test_ld_sp_hl(self) -> None:
        cpu = self.make_cpu([0xF9])  # LD SP, HL
        cpu.reg.hl = 0xC000
        self.run(cpu)
        assert cpu.reg.sp == 0xC000

    def test_ldh_n_a(self) -> None:
        cpu = self.make_cpu([0xE0, 0x42])  # LDH (n), A
        cpu.reg.a = 0x55
        self.run(cpu)
        assert cpu.memory.read_byte(0xFF42) == 0x55

    def test_ldh_a_n(self) -> None:
        cpu = self.make_cpu([0xF0, 0x42])  # LDH A, (n)
        cpu.memory.write_byte(0xFF42, 0x66)
        self.run(cpu)
        assert cpu.reg.a == 0x66

    def test_ld_a_c(self) -> None:
        cpu = self.make_cpu([0xF2])  # LD A, (C)
        cpu.reg.c = 0x42
        cpu.memory.write_byte(0xFF42, 0x77)
        self.run(cpu)
        assert cpu.reg.a == 0x77

    def test_ld_r_hl(self) -> None:
        cpu = self.make_cpu([0x46])  # LD B, (HL)
        cpu.reg.hl = 0xC000
        cpu.memory.write_byte(0xC000, 0x88)
        self.run(cpu)
        assert cpu.reg.b == 0x88

    def test_ld_hl_r(self) -> None:
        cpu = self.make_cpu([0x70])  # LD (HL), B
        cpu.reg.hl = 0xC000
        cpu.reg.b = 0x99
        self.run(cpu)
        assert cpu.memory.read_byte(0xC000) == 0x99


class Test16bitLoads(CpuTestBase):
    def test_push_pop(self) -> None:
        cpu = self.make_cpu([0xC5, 0xD1])  # PUSH BC; POP DE
        cpu.reg.sp = 0xFFFE
        cpu.reg.bc = 0x1234
        self.run(cpu, 2)
        assert cpu.reg.de == 0x1234
        assert cpu.reg.sp == 0xFFFE

    def test_push_af(self) -> None:
        cpu = self.make_cpu([0xF5])  # PUSH AF
        cpu.reg.sp = 0xFFFE
        cpu.reg.af = 0x1230  # lower nibble of F is always 0
        self.run(cpu)
        val = cpu.memory.read_byte(cpu.reg.sp) | (cpu.memory.read_byte(cpu.reg.sp + 1) << 8)
        assert val & 0xFF == 0x30


class TestALU(CpuTestBase):
    def test_add_a_r(self) -> None:
        cpu = self.make_cpu([0x80])  # ADD A, B
        cpu.reg.a = 0x3C
        cpu.reg.b = 0x2A
        self.run(cpu)
        assert cpu.reg.a == 0x66
        assert cpu.reg.flag_z is False
        assert cpu.reg.flag_n is False
        assert cpu.reg.flag_c is False

    def test_add_a_hl(self) -> None:
        cpu = self.make_cpu([0x86])  # ADD A, (HL)
        cpu.reg.a = 0x10
        cpu.reg.hl = 0xC000
        cpu.memory.write_byte(0xC000, 0x20)
        self.run(cpu)
        assert cpu.reg.a == 0x30

    def test_add_a_carry(self) -> None:
        cpu = self.make_cpu([0x80])  # ADD A, B
        cpu.reg.a = 0xFF
        cpu.reg.b = 0x01
        self.run(cpu)
        assert cpu.reg.a == 0x00
        assert cpu.reg.flag_z is True
        assert cpu.reg.flag_c is True

    def test_add_half_carry(self) -> None:
        cpu = self.make_cpu([0x80])
        cpu.reg.a = 0x0F
        cpu.reg.b = 0x01
        self.run(cpu)
        assert cpu.reg.a == 0x10
        assert cpu.reg.flag_h is True

    def test_adc(self) -> None:
        cpu = self.make_cpu([0x88])  # ADC A, B
        cpu.reg.a = 0x00
        cpu.reg.b = 0x01
        cpu.reg.f = 0x10  # carry set
        self.run(cpu)
        assert cpu.reg.a == 0x02

    def test_sub_a_r(self) -> None:
        cpu = self.make_cpu([0x90])  # SUB B
        cpu.reg.a = 0x3E
        cpu.reg.b = 0x0F
        self.run(cpu)
        assert cpu.reg.a == 0x2F
        assert cpu.reg.flag_n is True

    def test_sub_borrow(self) -> None:
        cpu = self.make_cpu([0x90])  # SUB B
        cpu.reg.a = 0x00
        cpu.reg.b = 0x01
        self.run(cpu)
        assert cpu.reg.a == 0xFF
        assert cpu.reg.flag_c is True

    def test_sbc(self) -> None:
        cpu = self.make_cpu([0x98])  # SBC A, B
        cpu.reg.a = 0x02
        cpu.reg.b = 0x01
        cpu.reg.f = 0x10  # carry set
        self.run(cpu)
        assert cpu.reg.a == 0x00

    def test_and(self) -> None:
        cpu = self.make_cpu([0xA0])  # AND B
        cpu.reg.a = 0x5A
        cpu.reg.b = 0x3F
        self.run(cpu)
        assert cpu.reg.a == 0x1A
        assert cpu.reg.flag_h is True  # AND always sets H
        assert cpu.reg.flag_c is False

    def test_xor(self) -> None:
        cpu = self.make_cpu([0xA8])  # XOR B
        cpu.reg.a = 0xFF
        cpu.reg.b = 0xFF
        self.run(cpu)
        assert cpu.reg.a == 0x00
        assert cpu.reg.flag_z is True

    def test_or(self) -> None:
        cpu = self.make_cpu([0xB0])  # OR B
        cpu.reg.a = 0x0F
        cpu.reg.b = 0xF0
        self.run(cpu)
        assert cpu.reg.a == 0xFF

    def test_cp(self) -> None:
        cpu = self.make_cpu([0xB8])  # CP B
        cpu.reg.a = 0x42
        cpu.reg.b = 0x42
        self.run(cpu)
        assert cpu.reg.flag_z is True
        assert cpu.reg.flag_n is True
        assert cpu.reg.a == 0x42  # unchanged


class TestINC_DEC(CpuTestBase):
    def test_inc_r(self) -> None:
        cpu = self.make_cpu([0x04])  # INC B
        cpu.reg.b = 0x42
        self.run(cpu)
        assert cpu.reg.b == 0x43
        assert cpu.reg.flag_z is False

    def test_inc_r_overflow(self) -> None:
        cpu = self.make_cpu([0x04])
        cpu.reg.b = 0xFF
        self.run(cpu)
        assert cpu.reg.b == 0x00
        assert cpu.reg.flag_z is True

    def test_inc_r_half_carry(self) -> None:
        cpu = self.make_cpu([0x04])
        cpu.reg.b = 0x0F
        self.run(cpu)
        assert cpu.reg.flag_h is True

    def test_dec_r(self) -> None:
        cpu = self.make_cpu([0x05])  # DEC B
        cpu.reg.b = 0x01
        self.run(cpu)
        assert cpu.reg.b == 0x00
        assert cpu.reg.flag_z is True

    def test_dec_r_half_carry(self) -> None:
        cpu = self.make_cpu([0x05])
        cpu.reg.b = 0x10
        self.run(cpu)
        assert cpu.reg.flag_h is True

    def test_inc_hl(self) -> None:
        cpu = self.make_cpu([0x34])  # INC (HL)
        cpu.reg.hl = 0xC000
        cpu.memory.write_byte(0xC000, 0x50)
        self.run(cpu)
        assert cpu.memory.read_byte(0xC000) == 0x51

    def test_inc_r16(self) -> None:
        cpu = self.make_cpu([0x03])  # INC BC
        cpu.reg.bc = 0x1000
        self.run(cpu)
        assert cpu.reg.bc == 0x1001

    def test_dec_r16(self) -> None:
        cpu = self.make_cpu([0x0B])  # DEC BC
        cpu.reg.bc = 0x1000
        self.run(cpu)
        assert cpu.reg.bc == 0x0FFF


class TestADD16(CpuTestBase):
    def test_add_hl_bc(self) -> None:
        cpu = self.make_cpu([0x09])  # ADD HL, BC
        cpu.reg.hl = 0x1000
        cpu.reg.bc = 0x0234
        self.run(cpu)
        assert cpu.reg.hl == 0x1234

    def test_add_hl_carry(self) -> None:
        cpu = self.make_cpu([0x09])
        cpu.reg.hl = 0xFF00
        cpu.reg.bc = 0x0100
        self.run(cpu)
        assert cpu.reg.hl == 0x0000
        assert cpu.reg.flag_c is True

    def test_add_hl_half_carry(self) -> None:
        cpu = self.make_cpu([0x09])
        cpu.reg.hl = 0x0F00
        cpu.reg.bc = 0x0100
        self.run(cpu)
        assert cpu.reg.flag_h is True

    def test_add_sp_e_positive(self) -> None:
        cpu = self.make_cpu([0xE8, 0x05])  # ADD SP, 5
        cpu.reg.sp = 0xFFF8
        self.run(cpu)
        assert cpu.reg.sp == 0xFFFD

    def test_add_sp_e_negative(self) -> None:
        cpu = self.make_cpu([0xE8, 0xFC])  # ADD SP, -4
        cpu.reg.sp = 0xFFF8
        self.run(cpu)
        assert cpu.reg.sp == 0xFFF4

    def test_ld_hl_sp_e(self) -> None:
        cpu = self.make_cpu([0xF8, 0x05])  # LD HL, SP+5
        cpu.reg.sp = 0xFFF8
        self.run(cpu)
        assert cpu.reg.hl == 0xFFFD
        assert cpu.reg.flag_z is False  # always cleared


class TestRotates(CpuTestBase):
    def test_rlca(self) -> None:
        cpu = self.make_cpu([0x07])  # RLCA
        cpu.reg.a = 0x85
        self.run(cpu)
        assert cpu.reg.a == 0x0B
        assert cpu.reg.flag_c is True
        assert cpu.reg.flag_z is False  # always cleared

    def test_rrca(self) -> None:
        cpu = self.make_cpu([0x0F])  # RRCA
        cpu.reg.a = 0x3B
        self.run(cpu)
        assert cpu.reg.a == 0x9D
        assert cpu.reg.flag_c is True

    def test_rla(self) -> None:
        cpu = self.make_cpu([0x17])  # RLA
        cpu.reg.a = 0x95
        cpu.reg.f = 0x10  # carry = 1
        self.run(cpu)
        assert cpu.reg.a == 0x2B
        assert cpu.reg.flag_c is True

    def test_rra(self) -> None:
        cpu = self.make_cpu([0x1F])  # RRA
        cpu.reg.a = 0x81
        cpu.reg.f = 0x10  # carry = 1
        self.run(cpu)
        assert cpu.reg.a == 0xC0
        assert cpu.reg.flag_c is True


class TestJumps(CpuTestBase):
    def test_jp_nn(self) -> None:
        cpu = self.make_cpu([0xC3, 0x50, 0x01])  # JP $0150
        self.run(cpu)
        assert cpu.reg.pc == 0x0150

    def test_jr_e(self) -> None:
        cpu = self.make_cpu([0x18, 0x05])  # JR +5
        self.run(cpu)
        assert cpu.reg.pc == 0x0007  # 0x0002 + 5

    def test_jr_e_backward(self) -> None:
        prog = bytearray(5)
        prog[0] = 0x00  # NOP
        prog[1] = 0x00
        prog[2] = 0x00
        prog[3] = 0x18  # JR -5
        prog[4] = 0xFB  # -5
        cpu = self.make_cpu(list(prog))
        cpu.reg.pc = 3
        self.run(cpu)
        assert cpu.reg.pc == 0  # 3 + 2 + (-5) = 0

    def test_jr_nz_taken(self) -> None:
        cpu = self.make_cpu([0x20, 0x03])  # JR NZ, +3
        cpu.reg.f = 0x00  # Z=0
        self.run(cpu)
        assert cpu.reg.pc == 0x0005  # 2 + 3

    def test_jr_z_not_taken(self) -> None:
        cpu = self.make_cpu([0x28, 0x03])  # JR Z, +3
        cpu.reg.f = 0x00  # Z=0
        self.run(cpu)
        assert cpu.reg.pc == 0x0002  # not taken

    def test_jp_hl(self) -> None:
        cpu = self.make_cpu([0xE9])  # JP (HL)
        cpu.reg.hl = 0x0150
        self.run(cpu)
        assert cpu.reg.pc == 0x0150


class TestCALL_RET(CpuTestBase):
    def test_call_ret(self) -> None:
        # Create ROM with RET at 0x0150
        prog = bytearray(0x200)
        prog[0] = 0xCD; prog[1] = 0x50; prog[2] = 0x01  # CALL $0150
        prog[3] = 0x00  # NOP (return here)
        prog[0x150] = 0xC9  # RET
        cpu = self.make_cpu(list(prog))
        cpu.reg.sp = 0xFFFE
        self.run(cpu)
        assert cpu.reg.pc == 0x0150
        self.run(cpu)
        assert cpu.reg.pc == 0x0003

    def test_call_cc_taken(self) -> None:
        cpu = self.make_cpu([0xC4, 0x50, 0x01])  # CALL NZ, $0150
        cpu.reg.sp = 0xFFFE
        cpu.reg.f = 0x00  # Z=0 → taken
        self.run(cpu)
        assert cpu.reg.pc == 0x0150

    def test_call_cc_not_taken(self) -> None:
        cpu = self.make_cpu([0xCC, 0x50, 0x01])  # CALL Z, $0150
        cpu.reg.f = 0x00  # Z=0 → not taken
        self.run(cpu)
        assert cpu.reg.pc == 0x0003  # just consumed the addr

    def test_reti(self) -> None:
        prog = bytearray(0x200)
        prog[0] = 0xCD; prog[1] = 0x50; prog[2] = 0x01  # CALL $0150
        prog[3] = 0x00  # NOP (return here)
        prog[0x150] = 0xD9  # RETI
        cpu = self.make_cpu(list(prog))
        cpu.reg.sp = 0xFFFE
        cpu.ime = False
        self.run(cpu)  # CALL
        self.run(cpu)  # RETI
        assert cpu.ime is True
        assert cpu.reg.pc == 0x0003


class TestRST(CpuTestBase):
    def test_rst_00(self) -> None:
        cpu = self.make_cpu([0xC7])  # RST 0x00
        cpu.reg.sp = 0xFFFE
        self.run(cpu)
        assert cpu.reg.pc == 0x0000
        # Check return address on stack (PC after RST is 0x0001)
        assert cpu.memory.read_byte(0xFFFD) == 0x00  # high byte
        assert cpu.memory.read_byte(0xFFFC) == 0x01  # low byte


class TestDAA(CpuTestBase):
    def test_daa_after_add(self) -> None:
        cpu = self.make_cpu([0x27])  # DAA
        cpu.reg.a = 0x0A
        cpu.reg.f = 0x00
        self.run(cpu)
        assert cpu.reg.a == 0x10

    def test_daa_after_add_carry(self) -> None:
        cpu = self.make_cpu([0x27])
        cpu.reg.a = 0x99
        cpu.reg.f = 0x10  # C=1
        self.run(cpu)
        # DAA: C=1 => adj|=0x60. lower nibble=9, not >9, H=0 => no +6.
        # 0x99 + 0x60 = 0xF9, C stays set
        assert cpu.reg.a == 0xF9
        assert cpu.reg.flag_c is True

    def test_daa_after_sub(self) -> None:
        cpu = self.make_cpu([0x27])
        cpu.reg.a = 0x01
        cpu.reg.f = 0x40  # N=1
        self.run(cpu)
        assert cpu.reg.a == 0x01


class TestMisc(CpuTestBase):
    def test_cpl(self) -> None:
        cpu = self.make_cpu([0x2F])  # CPL
        cpu.reg.a = 0x35
        self.run(cpu)
        assert cpu.reg.a == 0xCA
        assert cpu.reg.flag_n is True
        assert cpu.reg.flag_h is True

    def test_ccf(self) -> None:
        cpu = self.make_cpu([0x3F])  # CCF
        cpu.reg.f = 0x10  # C=1
        self.run(cpu)
        assert cpu.reg.flag_c is False

    def test_scf(self) -> None:
        cpu = self.make_cpu([0x37])  # SCF
        cpu.reg.f = 0x00
        self.run(cpu)
        assert cpu.reg.flag_c is True
        assert cpu.reg.flag_n is False

    def test_di_ei(self) -> None:
        cpu = self.make_cpu([0xF3, 0xFB, 0x00])  # DI; EI; NOP
        cpu.ime = True
        self.run(cpu)
        assert cpu.ime is False
        self.run(cpu)
        assert cpu.ime is False  # EI delayed
        assert cpu.ei_delay is True
        self.run(cpu)  # NOP triggers EI
        assert cpu.ime is True
