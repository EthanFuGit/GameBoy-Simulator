"""Tests for Timer module."""

import pytest

from gb_simulator.core.memory import Memory
from gb_simulator.core.timer import Timer


class TestTimerDIV:
    def test_div_increments(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        initial = mem.read_byte(0xFF04)
        tim.step(256)
        assert mem.read_byte(0xFF04) == ((initial + 1) & 0xFF)

    def test_div_increments_multiple(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        initial = mem.read_byte(0xFF04)
        tim.step(256 * 5)
        assert mem.read_byte(0xFF04) == ((initial + 5) & 0xFF)

    def test_div_does_not_overflow_wrap(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        # Set DIV close to overflow
        mem.write_byte_internal(0xFF04, 0xFE)
        tim.step(256 * 3)
        # 0xFE + 1 = 0xFF, +1 = 0x00, +1 = 0x01
        assert mem.read_byte(0xFF04) == 0x01

    def test_write_div_resets(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        tim.step(256 * 10)
        assert mem.read_byte(0xFF04) != 0
        tim.write_div(0x42)  # any value
        assert mem.read_byte(0xFF04) == 0x00

    def test_div_with_partial_cycles(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        initial = mem.read_byte(0xFF04)
        tim.step(100)  # less than 256
        assert mem.read_byte(0xFF04) == initial  # unchanged
        tim.step(156)  # total 256
        assert mem.read_byte(0xFF04) == ((initial + 1) & 0xFF)


class TestTimerTIMA:
    def test_tima_disabled_when_tac_bit2_clear(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        mem.write_byte_internal(0xFF05, 0x00)
        mem.write_byte_internal(0xFF07, 0x00)  # disabled
        tim.step(1024 * 10)
        assert mem.read_byte(0xFF05) == 0x00

    def test_tima_increments_freq_00(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        mem.write_byte_internal(0xFF05, 0x00)
        mem.write_byte_internal(0xFF07, 0x04)  # enable, freq 00 = 4096 Hz
        tim.step(1024)
        assert mem.read_byte(0xFF05) == 0x01

    def test_tima_increments_freq_11(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        mem.write_byte_internal(0xFF05, 0x00)
        mem.write_byte_internal(0xFF07, 0x07)  # enable, freq 11 = 16384 Hz
        tim.step(256)
        assert mem.read_byte(0xFF05) == 0x01

    def test_tima_overflow_reloads_tma(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        mem.write_byte_internal(0xFF05, 0xFF)
        mem.write_byte_internal(0xFF06, 0x42)  # TMA
        mem.write_byte_internal(0xFF07, 0x04)  # enable
        tim.step(1024)
        assert mem.read_byte(0xFF05) == 0x42
        assert tim.interrupt_pending is True

    def test_tima_overflow_triggers_interrupt_pending(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        mem.write_byte_internal(0xFF05, 0xFF)
        mem.write_byte_internal(0xFF07, 0x04)
        assert tim.interrupt_pending is False
        tim.step(1024)
        assert tim.interrupt_pending is True

    def test_interrupt_pending_cleared_after_check(self) -> None:
        mem = Memory()
        tim = Timer(mem)
        mem.write_byte_internal(0xFF05, 0xFF)
        mem.write_byte_internal(0xFF07, 0x04)
        tim.step(1024)
        assert tim.interrupt_pending is True
        tim.interrupt_pending = False
        assert tim.interrupt_pending is False
