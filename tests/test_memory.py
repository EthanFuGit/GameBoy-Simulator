"""Tests for Memory module."""

import pytest

from gb_simulator.core.memory import Memory
from gb_simulator.models.enums import InterruptType


class TestMemoryAddressSpace:
    def test_wram_read_write(self) -> None:
        mem = Memory()
        mem.write_byte(0xC000, 0x42)
        assert mem.read_byte(0xC000) == 0x42

    def test_echo_ram_mirrors_wram(self) -> None:
        """Echo RAM (0xE000-0xFDFF) mirrors WRAM (0xC000-0xDDFF)."""
        mem = Memory()
        mem.write_byte(0xC000, 0xAB)
        assert mem.read_byte(0xE000) == 0xAB

        mem.write_byte(0xE100, 0xCD)
        assert mem.read_byte(0xC100) == 0xCD

    def test_hram_size(self) -> None:
        """DDD P-10: HRAM is 127 bytes at 0xFF80-0xFFFE."""
        mem = Memory()
        assert len(mem.hram) == 0x7F

    def test_hram_read_write(self) -> None:
        mem = Memory()
        mem.write_byte(0xFF80, 0x12)
        assert mem.read_byte(0xFF80) == 0x12
        mem.write_byte(0xFFFE, 0x34)
        assert mem.read_byte(0xFFFE) == 0x34

    def test_ie_register(self) -> None:
        mem = Memory()
        mem.write_byte(0xFFFF, 0x07)
        assert mem.read_byte(0xFFFF) == 0x07

    def test_unused_area(self) -> None:
        mem = Memory()
        assert mem.read_byte(0xFEA0) == 0x00

    def test_address_wrapping(self) -> None:
        mem = Memory()
        mem.write_byte(0xC000, 0x55)
        assert mem.read_byte(0x10000 + 0xC000) == 0x55


class TestMemoryVRAMAccess:
    def test_vram_write_when_allowed(self) -> None:
        mem = Memory()
        mem.set_ppu_mode(0)  # HBlank — VRAM accessible
        mem.write_byte(0x8000, 0x11)
        assert mem.read_byte(0x8000) == 0x11

    def test_vram_read_blocked_mode3(self) -> None:
        mem = Memory()
        mem.write_byte(0x8000, 0x11)
        mem.set_ppu_mode(3)  # Drawing — VRAM blocked
        assert mem.read_byte(0x8000) == 0xFF
        mem.write_byte(0x8000, 0x22)
        assert mem.read_byte_internal(0x8000) == 0x11  # unchanged


class TestMemoryOAMAccess:
    def test_oam_write_when_allowed(self) -> None:
        mem = Memory()
        mem.set_ppu_mode(0)  # HBlank — OAM accessible
        mem.write_byte(0xFE00, 0x33)
        assert mem.read_byte(0xFE00) == 0x33

    def test_oam_read_blocked_mode2(self) -> None:
        mem = Memory()
        mem.write_byte(0xFE00, 0x33)
        mem.set_ppu_mode(2)  # OAM Scan — OAM blocked
        assert mem.read_byte(0xFE00) == 0xFF


class TestMemoryDMA:
    def test_dma_transfer(self) -> None:
        mem = Memory()
        # Set up source data at 0x8000
        for i in range(160):
            mem.write_byte(0x8000 + i, i & 0xFF)
        mem.set_ppu_mode(0)

        mem.trigger_dma(0x80)
        for i in range(160):
            assert mem.oam[i] == (i & 0xFF)

    def test_dma_source_clamping(self) -> None:
        """DMA source high byte is clamped to 0x00-0xDF."""
        mem = Memory()
        mem.set_ppu_mode(0)
        mem.write_byte(0xC000, 0x77)
        mem.trigger_dma(0xC0)
        assert mem.oam[0] == 0x77


class TestMemoryInterrupts:
    def test_set_and_clear_interrupt(self) -> None:
        mem = Memory()
        mem.set_interrupt_flag(InterruptType.VBLANK)
        assert mem.io_regs[0x0F] & 0x01
        mem.clear_interrupt_flag(InterruptType.VBLANK)
        assert not (mem.io_regs[0x0F] & 0x01)

    def test_get_interrupt_flags(self) -> None:
        mem = Memory()
        mem.write_byte(0xFFFF, 0x05)  # IE = VBlank + Timer
        mem.set_interrupt_flag(InterruptType.VBLANK)
        assert mem.get_interrupt_flags() == (0x05 << 8) | 0x01


class TestMemoryROM:
    def test_load_rom(self) -> None:
        mem = Memory()
        rom_data = bytes([0] * 0x150)  # minimal size
        mem.load_rom(rom_data)
        assert len(mem.rom) == 0x150

    def test_read_rom_bank0(self) -> None:
        mem = Memory()
        rom_data = bytearray(0x4000)
        rom_data[0x0150] = 0xAB
        mem.load_rom(bytes(rom_data))
        assert mem.read_byte(0x0150) == 0xAB

    def test_read_beyond_rom(self) -> None:
        mem = Memory()
        rom_data = bytearray(0x4000)
        mem.load_rom(bytes(rom_data))
        assert mem.read_byte(0x4000) == 0xFF  # beyond ROM, no MBC


class TestMemoryState:
    def test_get_set_state(self) -> None:
        mem = Memory()
        mem.write_byte(0xC000, 0x99)
        mem.write_byte(0xFFFF, 0x03)
        state = mem.get_state()

        mem2 = Memory()
        mem2.set_state(state)
        assert mem2.read_byte(0xC000) == 0x99
        assert mem2.read_byte(0xFFFF) == 0x03
