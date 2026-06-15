"""Timer module — DIV divider and TIMA timer counter.

DDD §5.7
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gb_simulator.core.memory import Memory

from gb_simulator.models.constants import TIMER_FREQUENCIES
from gb_simulator.models.enums import InterruptType


class Timer:
    """Game Boy timer (DIV + TIMA)."""

    def __init__(self, memory: Memory) -> None:
        self.memory = memory
        self.div_counter: int = 0
        self.tima_counter: int = 0
        self.interrupt_pending: bool = False

    def step(self, cycles: int) -> None:
        """Advance timer by the given T-cycles.

        Called every CPU instruction by GBSystem.run_frame().
        """
        # DIV always increments at 256 Hz (every 256 T-cycles)
        self.div_counter += cycles
        while self.div_counter >= 256:
            self.div_counter -= 256
            div = self.memory.read_byte(0xFF04)
            self.memory.write_byte_internal(0xFF04, (div + 1) & 0xFF)

        # TIMA only when enabled (TAC bit 2)
        tac = self.memory.read_byte(0xFF07)
        if tac & 0x04:
            freq_divider = TIMER_FREQUENCIES[tac & 0x03]
            self.tima_counter += cycles
            while self.tima_counter >= freq_divider:
                self.tima_counter -= freq_divider
                tima = self.memory.read_byte(0xFF05)
                tima += 1
                if tima > 0xFF:
                    tma = self.memory.read_byte(0xFF06)
                    self.memory.write_byte_internal(0xFF05, tma)
                    self.memory.set_interrupt_flag(InterruptType.TIMER)
                    self.interrupt_pending = True
                else:
                    self.memory.write_byte_internal(0xFF05, tima)

    def write_io(self, addr: int, value: int) -> None:
        """Handle CPU writes to timer I/O registers."""
        offset = addr - 0xFF00
        if offset == 0x04:  # DIV
            self.write_div(value)
        elif offset == 0x07:  # TAC
            # Writing to TAC resets the internal TIMA counter
            self.tima_counter = 0

    def write_div(self, _value: int) -> None:
        """Writing any value to DIV resets it to 0."""
        self.memory.write_byte_internal(0xFF04, 0x00)
        self.div_counter = 0