"""Tests for MBC3 module."""

import pytest

from gb_simulator.core.mbc3 import MBC3


def _make_rom(size: int = 0x8000) -> bytes:
    rom = bytearray(size)
    rom[0x0147] = 0x13  # MBC3+RTC+RAM+Battery
    return bytes(rom)


class TestMBC3RomBank:
    def test_default_bank1(self) -> None:
        rom = bytearray(0x8000)
        rom[0x0000] = 0xAA  # bank 0
        rom[0x4000] = 0xBB  # bank 1
        mbc = MBC3(bytes(rom))
        assert mbc.read_rom_bank(0x4000) == 0xBB

    def test_switch_rom_bank(self) -> None:
        rom = bytearray(0x10000)  # 64KB = 4 banks
        rom[0x0000] = 0xAA
        rom[0x4000] = 0xBB  # bank 1
        rom[0x8000] = 0xCC  # bank 2
        mbc = MBC3(bytes(rom))
        mbc.write_rom(0x2000, 2)  # switch to bank 2
        assert mbc.state.rom_bank == 2
        assert mbc.read_rom_bank(0x4000) == 0xCC

    def test_bank0_maps_to_1(self) -> None:
        rom = bytearray(0x10000)
        rom[0x4000] = 0xBB  # bank 1
        rom[0x8000] = 0xCC  # bank 2
        mbc = MBC3(bytes(rom))
        mbc.write_rom(0x2000, 0)  # 0 → mapped to 1
        assert mbc.state.rom_bank == 1
        assert mbc.read_rom_bank(0x4000) == 0xBB  # reads from bank 1

    def test_bank_clamping_7bit(self) -> None:
        rom = bytearray(0x200000)  # large enough
        mbc = MBC3(bytes(rom))
        mbc.write_rom(0x2000, 0xFF)  # 255 → clamped to 127
        assert mbc.state.rom_bank == 127


class TestMBC3RamEnable:
    def test_default_disabled(self) -> None:
        mbc = MBC3(bytes(0x8000))
        assert mbc.state.ram_rtc_enabled is False

    def test_enable_with_0x0A(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)
        assert mbc.state.ram_rtc_enabled is True

    def test_disable_with_other_value(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)
        assert mbc.state.ram_rtc_enabled is True
        mbc.write_rom(0x0000, 0x00)
        assert mbc.state.ram_rtc_enabled is False

    def test_only_low_nibble_matters(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x1A)  # low nibble = A
        assert mbc.state.ram_rtc_enabled is True


class TestMBC3RamBank:
    def test_default_ram_bank0(self) -> None:
        mbc = MBC3(bytes(0x8000))
        assert mbc.state.ram_bank == 0

    def test_switch_ram_bank(self) -> None:
        mbc = MBC3(bytes(0x8000), ram_size=0x8000)  # 4 banks
        mbc.write_rom(0x0000, 0x0A)  # enable
        mbc.write_rom(0x4000, 0x02)  # select bank 2
        assert mbc.state.ram_bank == 2
        assert mbc.state.rtc_selected is False

    def test_ram_read_write(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)  # enable
        mbc.write_ram(0xA000, 0x42)
        assert mbc.read_ram(0xA000) == 0x42

    def test_ram_disabled_returns_0xFF(self) -> None:
        mbc = MBC3(bytes(0x8000))
        assert mbc.read_ram(0xA000) == 0xFF

    def test_ram_write_disabled(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_ram(0xA000, 0x42)
        # Not enabled, so state should not change
        mbc.write_rom(0x0000, 0x0A)
        assert mbc.read_ram(0xA000) == 0x00  # default


class TestMBC3RTC:
    def test_rtc_select(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)  # enable
        mbc.write_rom(0x4000, 0x08)  # select RTC seconds
        assert mbc.state.rtc_selected is True
        assert mbc.state.rtc_register == 0x08

    def test_rtc_read_seconds(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)
        mbc.write_rom(0x4000, 0x08)  # select seconds
        mbc.state.latched_s = 42
        assert mbc.read_ram(0xA000) == 42

    def test_rtc_write_seconds(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)
        mbc.write_rom(0x4000, 0x08)
        mbc.write_ram(0xA000, 30)
        assert mbc.state.rtc_s == 30

    def test_rtc_latch(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)
        mbc.state.rtc_s = 15
        mbc.write_rom(0x6000, 0x00)  # latch prep
        mbc.write_rom(0x6000, 0x01)  # latch execute
        assert mbc.state.latched_s == 15

    def test_rtc_latch_only_with_sequence(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)
        mbc.state.rtc_s = 15
        mbc.write_rom(0x6000, 0x01)  # without 0x00 first
        assert mbc.state.latched_s == 0  # not latched

    def test_rtc_tick(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)  # enable
        assert mbc.state.rtc_s == 0
        # Advance by exactly one RTC tick period
        mbc.update_rtc(4_194_304 // 128)  # 32768 T-cycles
        assert mbc.state.rtc_s == 1

    def test_rtc_rollover_minutes(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)
        mbc.state.rtc_s = 59
        mbc.update_rtc(4_194_304 // 128)  # one tick
        assert mbc.state.rtc_s == 0
        assert mbc.state.rtc_m == 1

    def test_rtc_halt(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)
        mbc.state.rtc_dh = 0x40  # HALT bit set
        mbc.state.rtc_s = 10
        mbc.update_rtc(4_194_304 // 128 * 10)  # 10 ticks
        assert mbc.state.rtc_s == 10  # unchanged

    def test_rtc_disabled(self) -> None:
        mbc = MBC3(bytes(0x8000))
        # RAM/RTC not enabled
        mbc.state.rtc_s = 10
        mbc.update_rtc(4_194_304 // 128 * 10)
        assert mbc.state.rtc_s == 10  # unchanged


class TestMBC3State:
    def test_get_set_state(self) -> None:
        mbc = MBC3(bytes(0x8000))
        mbc.write_rom(0x0000, 0x0A)
        mbc.write_rom(0x2000, 5)
        state = mbc.get_state()
        assert state.rom_bank == 5
        assert state.ram_rtc_enabled is True

        mbc2 = MBC3(bytes(0x8000))
        mbc2.set_state(state)
        assert mbc2.state.rom_bank == 5
        assert mbc2.state.ram_rtc_enabled is True
