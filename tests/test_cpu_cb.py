"""Tests for CPU CB-prefix instructions — Part 2."""

import pytest

from gb_simulator.core.cpu import CPU
from gb_simulator.core.memory import Memory


class CpuCbTestBase:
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


class TestCBRotates(CpuCbTestBase):
    def test_cb_rlc_b(self) -> None:
        cpu = self.make_cpu([0xCB, 0x00])  # RLC B
        cpu.reg.b = 0x85
        self.run(cpu)
        assert cpu.reg.b == 0x0B
        assert cpu.reg.flag_c is True

    def test_cb_rrc_b(self) -> None:
        cpu = self.make_cpu([0xCB, 0x08])  # RRC B
        cpu.reg.b = 0x3B
        self.run(cpu)
        assert cpu.reg.b == 0x9D
        assert cpu.reg.flag_c is True

    def test_cb_rl_b(self) -> None:
        cpu = self.make_cpu([0xCB, 0x10])  # RL B
        cpu.reg.b = 0x80
        cpu.reg.f = 0x00  # C=0
        self.run(cpu)
        assert cpu.reg.b == 0x00
        assert cpu.reg.flag_z is True
        assert cpu.reg.flag_c is True

    def test_cb_rr_b(self) -> None:
        cpu = self.make_cpu([0xCB, 0x18])  # RR B
        cpu.reg.b = 0x01
        cpu.reg.f = 0x00
        self.run(cpu)
        assert cpu.reg.b == 0x00
        assert cpu.reg.flag_z is True
        assert cpu.reg.flag_c is True

    def test_cb_sla(self) -> None:
        cpu = self.make_cpu([0xCB, 0x20])  # SLA B
        cpu.reg.b = 0x85
        self.run(cpu)
        assert cpu.reg.b == 0x0A
        assert cpu.reg.flag_c is True

    def test_cb_sra(self) -> None:
        cpu = self.make_cpu([0xCB, 0x28])  # SRA B
        cpu.reg.b = 0x8A
        self.run(cpu)
        assert cpu.reg.b == 0xC5
        assert cpu.reg.flag_c is False

    def test_cb_sra_positive(self) -> None:
        cpu = self.make_cpu([0xCB, 0x28])  # SRA B
        cpu.reg.b = 0x0A
        self.run(cpu)
        assert cpu.reg.b == 0x05

    def test_cb_swap(self) -> None:
        cpu = self.make_cpu([0xCB, 0x30])  # SWAP B
        cpu.reg.b = 0xA5
        self.run(cpu)
        assert cpu.reg.b == 0x5A
        assert cpu.reg.flag_z is False

    def test_cb_srl(self) -> None:
        cpu = self.make_cpu([0xCB, 0x38])  # SRL B
        cpu.reg.b = 0x8A
        self.run(cpu)
        assert cpu.reg.b == 0x45
        assert cpu.reg.flag_c is False

    def test_cb_rlc_hl(self) -> None:
        cpu = self.make_cpu([0xCB, 0x06])  # RLC (HL)
        cpu.reg.hl = 0xC000
        cpu.memory.write_byte(0xC000, 0x85)
        self.run(cpu)
        assert cpu.memory.read_byte(0xC000) == 0x0B
        assert cpu.reg.flag_c is True

    def test_cb_rlc_a(self) -> None:
        cpu = self.make_cpu([0xCB, 0x07])  # RLC A
        cpu.reg.a = 0x85
        self.run(cpu)
        assert cpu.reg.a == 0x0B


class TestCBBit(CpuCbTestBase):
    def test_cb_bit(self) -> None:
        cpu = self.make_cpu([0xCB, 0x78])  # BIT 7, B
        cpu.reg.b = 0x80
        self.run(cpu)
        assert cpu.reg.flag_z is False

    def test_cb_bit_zero(self) -> None:
        cpu = self.make_cpu([0xCB, 0x78])  # BIT 7, B
        cpu.reg.b = 0x7F
        self.run(cpu)
        assert cpu.reg.flag_z is True

    def test_cb_bit_h_set(self) -> None:
        cpu = self.make_cpu([0xCB, 0x40])  # BIT 0, B
        cpu.reg.b = 0x01
        self.run(cpu)
        assert cpu.reg.flag_h is True
        assert cpu.reg.flag_n is False

    def test_cb_bit_hl(self) -> None:
        cpu = self.make_cpu([0xCB, 0x46])  # BIT 0, (HL)
        cpu.reg.hl = 0xC000
        cpu.memory.write_byte(0xC000, 0x01)
        self.run(cpu)
        assert cpu.reg.flag_z is False


class TestCBRES(CpuCbTestBase):
    def test_cb_res(self) -> None:
        cpu = self.make_cpu([0xCB, 0x80])  # RES 0, B
        cpu.reg.b = 0xFF
        self.run(cpu)
        assert cpu.reg.b == 0xFE

    def test_cb_res7(self) -> None:
        cpu = self.make_cpu([0xCB, 0xB8])  # RES 7, B
        cpu.reg.b = 0xFF
        self.run(cpu)
        assert cpu.reg.b == 0x7F


class TestCBSET(CpuCbTestBase):
    def test_cb_set(self) -> None:
        cpu = self.make_cpu([0xCB, 0xC0])  # SET 0, B
        cpu.reg.b = 0x00
        self.run(cpu)
        assert cpu.reg.b == 0x01

    def test_cb_set7(self) -> None:
        cpu = self.make_cpu([0xCB, 0xF8])  # SET 7, B
        cpu.reg.b = 0x00
        self.run(cpu)
        assert cpu.reg.b == 0x80


class TestCBZFlag(CpuCbTestBase):
    def test_rlc_sets_z_when_zero(self) -> None:
        cpu = self.make_cpu([0xCB, 0x00])  # RLC B
        cpu.reg.b = 0x00
        self.run(cpu)
        assert cpu.reg.flag_z is True

    def test_sla_sets_z_when_zero(self) -> None:
        cpu = self.make_cpu([0xCB, 0x20])  # SLA B
        cpu.reg.b = 0x00
        self.run(cpu)
        assert cpu.reg.flag_z is True

    def test_cb_swap_sets_z(self) -> None:
        cpu = self.make_cpu([0xCB, 0x30])  # SWAP B
        cpu.reg.b = 0x00
        self.run(cpu)
        assert cpu.reg.flag_z is True
