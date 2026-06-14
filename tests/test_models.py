"""Tests for data models and constants (Task 00)."""

import pytest
from pydantic import ValidationError

from gb_simulator.models import (
    APUState,
    CPURegisters,
    CPUState,
    EventType,
    InterruptType,
    MBC3State,
    MemoryState,
    NoiseChannelState,
    PPUMode,
    PPUState,
    SquareChannelState,
    WaveChannelState,
)
from gb_simulator.models.constants import (
    CLOCK_SPEED,
    CYCLES_PER_FRAME,
    CYCLES_PER_SCANLINE,
    DMG_COLORS,
    DUTY_WAVEFORMS,
    NOISE_DIVISORS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TARGET_FPS,
    TIMER_FREQUENCIES,
    TOTAL_SCANLINES,
)


class TestConstants:
    def test_clock_speed(self) -> None:
        assert CLOCK_SPEED == 4_194_304

    def test_cycles_per_frame(self) -> None:
        assert CYCLES_PER_FRAME == 70_224
        assert CYCLES_PER_FRAME == TOTAL_SCANLINES * CYCLES_PER_SCANLINE

    def test_target_fps_calculation(self) -> None:
        expected = CLOCK_SPEED / CYCLES_PER_FRAME
        assert abs(TARGET_FPS - expected) < 0.001

    def test_dmg_colors_count(self) -> None:
        assert len(DMG_COLORS) == 4
        assert DMG_COLORS[0] == (0xE0, 0xF8, 0xD0)
        assert DMG_COLORS[3] == (0x08, 0x18, 0x20)

    def test_duty_waveforms(self) -> None:
        assert len(DUTY_WAVEFORMS) == 4
        assert len(DUTY_WAVEFORMS[0]) == 8

    def test_noise_divisors(self) -> None:
        assert len(NOISE_DIVISORS) == 8
        assert NOISE_DIVISORS == [8, 16, 32, 48, 64, 80, 96, 112]

    def test_timer_frequencies(self) -> None:
        assert TIMER_FREQUENCIES == [1024, 16, 64, 256]

    def test_screen_dimensions(self) -> None:
        assert SCREEN_WIDTH == 160
        assert SCREEN_HEIGHT == 144
        assert TOTAL_SCANLINES == 154


class TestInterruptType:
    def test_values(self) -> None:
        assert InterruptType.VBLANK == 0
        assert InterruptType.LCD_STAT == 1
        assert InterruptType.TIMER == 2
        assert InterruptType.SERIAL == 3
        assert InterruptType.JOYPAD == 4

    def test_bit_position(self) -> None:
        assert (1 << InterruptType.VBLANK) == 1
        assert (1 << InterruptType.TIMER) == 4


class TestPPUMode:
    def test_values(self) -> None:
        assert PPUMode.HBLANK == 0
        assert PPUMode.VBLANK == 1
        assert PPUMode.OAM_SCAN == 2
        assert PPUMode.DRAWING == 3


class TestCPURegisters:
    def test_defaults(self) -> None:
        regs = CPURegisters()
        assert regs.a == 0x01
        assert regs.f == 0xB0
        assert regs.b == 0x00
        assert regs.c == 0x13
        assert regs.d == 0x00
        assert regs.e == 0xD8
        assert regs.h == 0x01
        assert regs.l == 0x4D
        assert regs.pc == 0x0100
        assert regs.sp == 0xFFFE

    def test_16bit_combinations(self) -> None:
        regs = CPURegisters(a=0x12, f=0x34)
        assert regs.af == 0x1234

    def test_flags(self) -> None:
        regs = CPURegisters(f=0xF0)
        assert regs.flag_z is True
        assert regs.flag_n is True
        assert regs.flag_h is True
        assert regs.flag_c is True

    def test_no_flags(self) -> None:
        regs = CPURegisters(f=0x00)
        assert regs.flag_z is False
        assert regs.flag_c is False

    def test_validation_ge(self) -> None:
        with pytest.raises(ValidationError):
            CPURegisters(a=-1)

    def test_validation_le(self) -> None:
        with pytest.raises(ValidationError):
            CPURegisters(a=256)

    def test_pc_validation(self) -> None:
        with pytest.raises(ValidationError):
            CPURegisters(pc=0x10000)


class TestCPUState:
    def test_defaults(self) -> None:
        state = CPUState()
        assert state.ime is False
        assert state.halted is False
        assert state.ei_delay is False

    def test_registers_included(self) -> None:
        state = CPUState()
        assert isinstance(state.registers, CPURegisters)


class TestMemoryState:
    def test_defaults(self) -> None:
        state = MemoryState()
        assert len(state.vram) == 0x2000
        assert len(state.wram) == 0x2000
        assert len(state.oam) == 0xA0
        assert len(state.io_regs) == 0x80
        assert len(state.hram) == 0x7F  # P-10 fix: 127 bytes
        assert state.ie_register == 0

    def test_hram_size_is_127_not_128(self) -> None:
        """DDD P-10: HRAM is 127 bytes (0xFF80-0xFFFE)."""
        state = MemoryState()
        assert len(state.hram) == 127
        assert len(state.hram) != 128


class TestMBC3State:
    def test_defaults(self) -> None:
        state = MBC3State()
        assert state.rom_bank == 1
        assert state.ram_bank == 0
        assert state.ram_rtc_enabled is False
        assert state.rtc_s == 0

    def test_rom_bank_range(self) -> None:
        with pytest.raises(ValidationError):
            MBC3State(rom_bank=0)
        with pytest.raises(ValidationError):
            MBC3State(rom_bank=128)

    def test_rtc_range(self) -> None:
        with pytest.raises(ValidationError):
            MBC3State(rtc_s=60)
        with pytest.raises(ValidationError):
            MBC3State(rtc_m=60)
        with pytest.raises(ValidationError):
            MBC3State(rtc_h=24)


class TestPPUState:
    def test_defaults(self) -> None:
        state = PPUState()
        assert state.mode == PPUMode.OAM_SCAN
        assert state.line == 0
        assert state.lcd_enabled is True
        assert state.bg_window_enabled is True

    def test_line_range(self) -> None:
        with pytest.raises(ValidationError):
            PPUState(line=154)
        with pytest.raises(ValidationError):
            PPUState(line=-1)


class TestAPUState:
    def test_defaults(self) -> None:
        state = APUState()
        assert state.enabled is True
        assert state.so1_volume == 7
        assert state.so2_volume == 7
        assert isinstance(state.channel1, SquareChannelState)
        assert isinstance(state.channel3, WaveChannelState)
        assert isinstance(state.channel4, NoiseChannelState)

    def test_square_channel_defaults(self) -> None:
        ch = SquareChannelState()
        assert ch.enabled is False
        assert ch.dac_enabled is False

    def test_wave_channel_defaults(self) -> None:
        ch = WaveChannelState()
        assert len(ch.wave_ram) == 16
        assert ch.length_counter == 0

    def test_noise_channel_lfsr(self) -> None:
        ch = NoiseChannelState()
        assert ch.lfsr == 0x7FFF
        with pytest.raises(ValidationError):
            NoiseChannelState(lfsr=0x8000)


class TestEventType:
    def test_values(self) -> None:
        assert EventType.ROM_LOADED.value == "rom_loaded"
        assert EventType.SAVE_STATE.value == "save_state"
