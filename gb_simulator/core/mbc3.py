"""MBC3 Memory Bank Controller with RTC support.

DDD §5.4
"""

from __future__ import annotations

from gb_simulator.models.mbc3 import MBC3State


class MBC3:
    """MBC3 controller: ROM/RAM bank switching and Real-Time Clock."""

    RTC_TICK_RATE: int = 128  # RTC ticks at 128 Hz (subdivided from CPU clock)

    def __init__(
        self,
        rom_data: bytes,
        ram_size: int = 0x2000,
        has_battery: bool = False,
        has_rtc: bool = True,
    ) -> None:
        self.state = MBC3State()
        self.rom: bytearray = bytearray(rom_data)
        self.ram_size: int = ram_size
        self.has_battery: bool = has_battery
        self.has_rtc: bool = has_rtc

        # RTC internal counter (sub-Hz precision)
        self._rtc_counter: int = 0

    # ---- ROM bank area reads ----
    def read_rom_bank(self, addr: int) -> int:
        """Read from switchable ROM bank area (0x4000-0x7FFF)."""
        bank = self.state.rom_bank
        offset = (bank * 0x4000) + (addr - 0x4000)
        if offset < len(self.rom):
            return self.rom[offset]
        return 0xFF

    # ---- RAM area reads (0xA000-0xBFFF) ----
    def read_ram(self, addr: int) -> int:
        """Read from external RAM or RTC register."""
        if not self.state.ram_rtc_enabled:
            return 0xFF

        if self.state.rtc_selected:
            return self._read_rtc()

        offset = (self.state.ram_bank * 0x2000) + (addr - 0xA000)
        if offset < len(self.state.sram):
            return self.state.sram[offset]
        return 0xFF

    def _read_rtc(self) -> int:
        """Read the currently latched RTC register value."""
        reg = self.state.rtc_register
        if reg == 0x08:
            return self.state.latched_s
        elif reg == 0x09:
            return self.state.latched_m
        elif reg == 0x0A:
            return self.state.latched_h
        elif reg == 0x0B:
            return self.state.latched_dl
        elif reg == 0x0C:
            return self.state.latched_dh
        return 0xFF

    # ---- ROM/RAM control writes ----
    def write_rom(self, addr: int, value: int) -> None:
        """Handle writes to ROM area (bank switching)."""
        value &= 0xFF

        if addr < 0x2000:
            # RAM/RTC enable
            self.state.ram_rtc_enabled = (value & 0x0F) == 0x0A
        elif addr < 0x4000:
            # ROM bank select (7 bits, 0 → 1)
            bank = value & 0x7F
            if bank == 0:
                bank = 1
            self.state.rom_bank = bank
        elif addr < 0x6000:
            # RAM bank / RTC register select
            if 0x00 <= value <= 0x03:
                self.state.rtc_selected = False
                self.state.ram_bank = value
            elif 0x08 <= value <= 0x0C:
                if self.has_rtc:
                    self.state.rtc_selected = True
                    self.state.rtc_register = value
        elif addr < 0x8000:
            # Latch clock data
            if value == 0x00:
                self.state.latch_pending = True
            elif value == 0x01 and self.state.latch_pending:
                self._latch_rtc()
                self.state.latch_pending = False
            else:
                self.state.latch_pending = False

    def write_ram(self, addr: int, value: int) -> None:
        """Write to external RAM or RTC register."""
        if not self.state.ram_rtc_enabled:
            return

        if self.state.rtc_selected:
            self._write_rtc(value)
            return

        offset = (self.state.ram_bank * 0x2000) + (addr - 0xA000)
        if offset < len(self.state.sram):
            self.state.sram[offset] = value & 0xFF

    def _write_rtc(self, value: int) -> None:
        """Write to the currently selected RTC register."""
        reg = self.state.rtc_register
        value &= 0xFF
        if reg == 0x08:
            self.state.rtc_s = value % 60
            self.state.latched_s = self.state.rtc_s
        elif reg == 0x09:
            self.state.rtc_m = value % 60
            self.state.latched_m = self.state.rtc_m
        elif reg == 0x0A:
            self.state.rtc_h = value % 24
            self.state.latched_h = self.state.rtc_h
        elif reg == 0x0B:
            self.state.rtc_dl = value
            self.state.latched_dl = value
        elif reg == 0x0C:
            self.state.rtc_dh = value
            self.state.latched_dh = value

    def _latch_rtc(self) -> None:
        """Latch current RTC values into latched registers."""
        self.state.latched_s = self.state.rtc_s
        self.state.latched_m = self.state.rtc_m
        self.state.latched_h = self.state.rtc_h
        self.state.latched_dl = self.state.rtc_dl
        self.state.latched_dh = self.state.rtc_dh

    # ---- RTC tick (called each T-cycle by the main loop via Memory) ----
    def update_rtc(self, cycles: int) -> None:
        """Advance RTC by the given number of T-cycles.

        RTC ticks at 128 Hz. The CPU clock divider is adjusted from
        4,194,304 Hz down.
        """
        if not self.has_rtc or not self.state.ram_rtc_enabled:
            return

        # HALT flag: when set, RTC does not advance
        if self.state.rtc_dh & 0x40:
            return

        self._rtc_counter += cycles
        # RTC tick period = CLOCK_SPEED / RTC_TICK_RATE = 4194304 / 128 = 32768 T-cycles
        rtc_period = 4_194_304 // self.RTC_TICK_RATE  # 32768
        while self._rtc_counter >= rtc_period:
            self._rtc_counter -= rtc_period
            self._tick_rtc()

    def _tick_rtc(self) -> None:
        """Increment RTC by one tick (1/128 second)."""
        self.state.rtc_s += 1
        if self.state.rtc_s >= 60:
            self.state.rtc_s = 0
            self.state.rtc_m += 1
            if self.state.rtc_m >= 60:
                self.state.rtc_m = 0
                self.state.rtc_h += 1
                if self.state.rtc_h >= 24:
                    self.state.rtc_h = 0
                    days = self.state.rtc_dl | ((self.state.rtc_dh & 0x01) << 8)
                    days += 1
                    if days >= 512:
                        self.state.rtc_dh |= 0x80  # Day counter carry
                        days &= 0x1FF
                    self.state.rtc_dl = days & 0xFF
                    self.state.rtc_dh = (self.state.rtc_dh & 0xFE) | ((days >> 8) & 0x01)

    # ---- Save/Load SRAM ----
    def get_sram_bytes(self) -> bytes:
        return bytes(self.state.sram)

    def set_sram_bytes(self, data: bytes) -> None:
        self.state.sram = bytearray(data[:0x8000])

    def get_state(self) -> MBC3State:
        return self.state.model_copy(deep=True)

    def set_state(self, state: MBC3State) -> None:
        self.state = state.model_copy(deep=True)
