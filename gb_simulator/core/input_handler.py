"""Input handler — Joypad input processing.

DDD §5.8 — Low-active: 0=pressed, 1=not pressed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gb_simulator.core.memory import Memory

from gb_simulator.models.enums import InterruptType

# Default keyboard mapping
KEYMAP: dict[int, tuple[str, int]] = {
    1073741903: ("direction", 0),   # RIGHT
    1073741904: ("direction", 1),   # LEFT
    1073741905: ("direction", 2),   # UP
    1073741906: ("direction", 3),   # DOWN
    122:         ("button", 0),     # Z = A
    120:         ("button", 1),     # X = B
    8:           ("button", 2),     # Backspace = Select
    13:          ("button", 3),     # Enter = Start
}


class InputHandler:
    """Joypad input handler."""

    def __init__(self, memory: Memory) -> None:
        self.memory = memory
        self.direction_state: int = 0x0F  # all not pressed
        self.button_state: int = 0x0F

    def handle_keydown(self, key: int) -> None:
        mapping = KEYMAP.get(key)
        if mapping is None:
            return
        group, bit = mapping
        if group == "direction":
            self.direction_state &= ~(1 << bit)
        else:
            self.button_state &= ~(1 << bit)
        self.memory.set_interrupt_flag(InterruptType.JOYPAD)

    def handle_keyup(self, key: int) -> None:
        mapping = KEYMAP.get(key)
        if mapping is None:
            return
        group, bit = mapping
        if group == "direction":
            self.direction_state |= (1 << bit)
        else:
            self.button_state |= (1 << bit)

    def read_joypad(self) -> int:
        p1 = self.memory.io_regs[0x00]
        result = p1 | 0xCF  # high 2 bits unused, low 4 default all 1

        if not (p1 & 0x20):  # button group selected
            result = (result & 0xF0) | self.button_state
        if not (p1 & 0x10):  # direction group selected
            result = (result & 0xF0) | self.direction_state

        return result & 0xFF
