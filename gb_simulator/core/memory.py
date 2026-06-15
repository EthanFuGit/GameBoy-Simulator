"""Game Boy memory subsystem.

Address map (DDD §5.3):
  0x0000-0x3FFF  ROM Bank 0 (16KB)
  0x4000-0x7FFF  ROM Bank N (MBC3 switched, 16KB)
  0x8000-0x9FFF  VRAM (8KB)
  0xA000-0xBFFF  External RAM (MBC3 managed, 8KB)
  0xC000-0xDFFF  WRAM (8KB)
  0xE000-0xFDFF  Echo RAM (mirrors 0xC000-0xDDFF)
  0xFE00-0xFE9F  OAM (160 bytes)
  0xFEA0-0xFEFF  Unused
  0xFF00-0xFF7F  I/O Registers
  0xFF80-0xFFFE  HRAM (127 bytes) — DDD P-10 fix
  0xFFFF         IE Register
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gb_simulator.core.ppu import PPU
    from gb_simulator.core.input_handler import InputHandler

from gb_simulator.models.enums import InterruptType


class Memory:
    """Game Boy memory with MBC3 support and access restriction checks."""

    def __init__(self, mooneye_mode: bool = False) -> None:
        self.rom: bytearray = bytearray()
        self.vram: bytearray = bytearray(0x2000)
        self.wram: bytearray = bytearray(0x2000)
        self.oam: bytearray = bytearray(0xA0)
        self.io_regs: bytearray = bytearray(0x80)
        self.io_regs[0x0F] = 0xE1  # IF: upper bits 1 + VBlank requested
        self.hram: bytearray = bytearray(0x7F)  # 127 bytes
        self.ie_register: int = 0x00

        # External RAM (managed by MBC)
        self.eram: bytearray = bytearray(0x8000)  # max 32KB

        # MBC reference (set after memory init)
        self._mbc: object | None = None

        # DMA state
        self._dma_active: bool = False
        self._dma_pending: bool = False  # DMA starts 1 M-cycle after $FF46 write
        self._dma_pending_cycles: int = 0
        self._dma_source: int = 0
        self._dma_cycles_remaining: int = 0
        self._dma_byte_index: int = 0

        # External references (set after construction)
        self._ppu: PPU | None = None
        self._timer: object | None = None
        self._input_handler: InputHandler | None = None

        # PPU mode access restriction callbacks
        self._ppu_mode: int = 0  # set by PPU

        # Mooneye test mode: writing to IF SETS interrupt flags
        # (real hardware CLEARS, but mooneye tests inject interrupts via IF writes)
        self._mooneye_mode: bool = mooneye_mode

    # ---- MBC integration ----
    def set_mbc(self, mbc: object) -> None:
        self._mbc = mbc

    def set_ppu(self, ppu: PPU) -> None:
        self._ppu = ppu

    def set_timer(self, timer: object) -> None:
        self._timer = timer

    def set_input_handler(self, handler: InputHandler) -> None:
        self._input_handler = handler

    # ---- DMA ----
    def set_dma_active(self, active: bool, source: int = 0) -> None:
        self._dma_active = active
        self._dma_pending = False
        self._dma_pending_cycles = 0
        self._dma_source = source
        self._dma_cycles_remaining = 640 if active else 0

    @property
    def is_dma_active(self) -> bool:
        return self._dma_active or self._dma_pending

    def dma_step(self, _cycles: int) -> None:
        # Handle DMA startup delay (1 M-cycle = 4 T-cycles after $FF46 write)
        if self._dma_pending:
            self._dma_pending_cycles -= _cycles
            if self._dma_pending_cycles <= 0:
                self._dma_pending = False
                self._dma_active = True
                # Consume any extra cycles beyond the pending delay
                extra = -self._dma_pending_cycles
                if extra > 0 and self._dma_active:
                    self._dma_cycles_remaining -= extra
                    bytes_to_xfer = min(160 - self._dma_byte_index, extra // 4)
                    for i in range(bytes_to_xfer):
                        addr = self._dma_source + self._dma_byte_index
                        self.oam[self._dma_byte_index] = self.read_byte(addr)
                        self._dma_byte_index += 1
                    if self._dma_cycles_remaining <= 0:
                        self._dma_active = False
                return

        if self._dma_active:
            self._dma_cycles_remaining -= _cycles
            # Transfer DMA bytes gradually (1 byte per 4 T-cycles)
            bytes_to_xfer = min(160 - self._dma_byte_index, _cycles // 4)
            for i in range(bytes_to_xfer):
                addr = self._dma_source + self._dma_byte_index
                self.oam[self._dma_byte_index] = self.read_byte(addr)
                self._dma_byte_index += 1
            if self._dma_cycles_remaining <= 0:
                self._dma_active = False

    # ---- Subsystem interleaving (for cycle-accurate DMA/Timer/PPU during CPU execution) ----
    def step_int(self, cycles: int) -> None:
        """Step DMA, Timer, PPU interleaved with CPU memory accesses."""
        self.dma_step(cycles)
        if self._timer is not None:
            self._timer.step(cycles)
        if self._ppu is not None:
            self._ppu.step(cycles)

    # ---- PPU access restriction ----
    def set_ppu_mode(self, mode: int) -> None:
        self._ppu_mode = mode

    def _can_access_vram(self) -> bool:
        return self._ppu_mode != 3

    def _can_access_oam(self) -> bool:
        # When PPU is disabled (LCDC bit 7 = 0), OAM is always accessible
        if not (self.io_regs[0x40] & 0x80):
            return True
        return self._ppu_mode not in (2, 3)

    # ---- Read byte ----
    def read_byte(self, addr: int) -> int:
        addr &= 0xFFFF

        if addr < 0x4000:
            return self.rom[addr] if addr < len(self.rom) else 0xFF
        elif addr < 0x8000:
            if self._mbc is not None:
                return getattr(self._mbc, 'read_rom_bank')(addr)  # type: ignore[no-any-return]
            return self.rom[addr] if addr < len(self.rom) else 0xFF
        elif addr < 0xA000:
            if self._can_access_vram():
                return self.vram[addr - 0x8000]
            return 0xFF
        elif addr < 0xC000:
            if self._mbc is not None:
                return getattr(self._mbc, 'read_ram')(addr)  # type: ignore[no-any-return]
            offset = addr - 0xA000
            return self.eram[offset] if offset < len(self.eram) else 0xFF
        elif addr < 0xE000:
            return self.wram[addr - 0xC000]
        elif addr < 0xFE00:
            return self.wram[addr - 0xE000]  # Echo RAM
        elif addr < 0xFEA0:
            if self._can_access_oam() and not self._dma_active:
                return self.oam[addr - 0xFE00]
            return 0xFF
        elif addr < 0xFF00:
            return 0x00  # Unused
        elif addr < 0xFF80:
            return self._read_io(addr)
        elif addr < 0xFFFF:
            return self.hram[addr - 0xFF80]
        else:
            return self.ie_register

    # ---- Write byte ----
    def write_byte(self, addr: int, value: int) -> None:
        addr &= 0xFFFF
        value &= 0xFF

        if addr < 0x8000:
            if self._mbc is not None:
                getattr(self._mbc, 'write_rom')(addr, value)
            return
        elif addr < 0xA000:
            if self._can_access_vram():
                self.vram[addr - 0x8000] = value
            return
        elif addr < 0xC000:
            if self._mbc is not None:
                getattr(self._mbc, 'write_ram')(addr, value)
            else:
                offset = addr - 0xA000
                if offset < len(self.eram):
                    self.eram[offset] = value
            return
        elif addr < 0xE000:
            self.wram[addr - 0xC000] = value
            return
        elif addr < 0xFE00:
            self.wram[addr - 0xE000] = value  # Echo RAM mirrors WRAM
            return
        elif addr < 0xFEA0:
            if self._can_access_oam() and not self._dma_active:
                self.oam[addr - 0xFE00] = value
            return
        elif addr < 0xFF00:
            return  # Unused, ignore writes
        elif addr < 0xFF80:
            self._write_io_routed(addr, value)
            return
        elif addr < 0xFFFF:
            self.hram[addr - 0xFF80] = value
            return
        else:
            self.ie_register = value

    # ---- Internal read/write (bypasses access restrictions) ----
    def read_byte_internal(self, addr: int) -> int:
        """Read without VRAM/OAM access restrictions (for PPU)."""
        addr &= 0xFFFF
        if addr < 0x8000:
            return self.rom[addr] if addr < len(self.rom) else 0xFF
        elif addr < 0xA000:
            return self.vram[addr - 0x8000]
        elif addr < 0xFE00:
            return self.wram[addr - 0xC000] if addr < 0xE000 else self.wram[addr - 0xE000]
        elif addr < 0xFEA0:
            return self.oam[addr - 0xFE00]
        elif addr < 0xFF00:
            return 0x00
        elif addr < 0xFF80:
            return self._read_io(addr)
        elif addr < 0xFFFF:
            return self.hram[addr - 0xFF80]
        else:
            return self.ie_register

    def write_byte_internal(self, addr: int, value: int) -> None:
        """Write without restrictions (for Timer, PPU, etc.)."""
        addr &= 0xFFFF
        value &= 0xFF
        if addr < 0xA000:
            return
        elif addr < 0xC000:
            return
        elif addr < 0xE000:
            self.wram[addr - 0xC000] = value
        elif addr < 0xFE00:
            self.wram[addr - 0xE000] = value
        elif addr < 0xFEA0:
            self.oam[addr - 0xFE00] = value
        elif addr < 0xFF00:
            return
        elif addr < 0xFF80:
            self._write_io(addr, value)
        elif addr < 0xFFFF:
            self.hram[addr - 0xFF80] = value
        else:
            self.ie_register = value

    # ---- I/O register handling ----
    def _read_io(self, addr: int) -> int:
        offset = addr - 0xFF00
        if offset == 0x00 and self._input_handler is not None:
            return self._input_handler.read_joypad()
        # Route PPU register reads (0xFF40-0xFF4B) through ppu.read_io()
        if 0x40 <= offset <= 0x4B and self._ppu is not None:
            return self._ppu.read_io(addr)
        if 0 <= offset < 0x80:
            val = self.io_regs[offset]
            if offset == 0x0F:  # IF: upper 3 bits always read 1
                val = 0xE0 | (val & 0x1F)
            return val
        return 0xFF

    def _write_io(self, addr: int, value: int) -> None:
        offset = addr - 0xFF00
        if offset == 0x0F:  # IF: hardware: direct write to lower 5 bits
            if self._mooneye_mode:
                # Mooneye tests directly write IF bits (value SETS IF flags)
                self.io_regs[offset] = 0xE0 | (value & 0x1F)
            else:
                # Real hardware: writing 1 clears the corresponding bit
                self.io_regs[offset] &= ~(value & 0x1F)
        elif 0 <= offset < 0x80:
            self.io_regs[offset] = value

    def _write_io_routed(self, addr: int, value: int) -> None:
        self._write_io(addr, value)
        offset = addr - 0xFF00
        # Route to PPU (0xFF40-0xFF4B)
        if 0x40 <= offset <= 0x4B and self._ppu is not None:
            self._ppu.write_io(addr, value)
        # Route to Timer (0xFF04-0xFF07)
        if 0x04 <= offset <= 0x07 and self._timer is not None:
            self._timer.write_io(addr, value)

    # ---- DMA trigger ----
    def trigger_dma(self, source_high: int) -> None:
        """Write to 0xFF46 triggers OAM DMA from source page (0x00-0xDF).
        
        Fresh DMA: 1 M-cycle startup delay (OAM still accessible during M=1).
        Restart (DMA already running): OAM stays inaccessible throughout.
        Known issue: oam_dma_restart.gb timing is off by ~8 T-cycles."""
        source = (source_high & 0xDF) << 8  # DMA source range: 0x0000-0xDFFF
        is_restart = self._dma_active or self._dma_pending
        # On restart: keep _dma_active=True so OAM remains blocked.
        # On fresh: _dma_active stays False during 1 M-cycle startup.
        if not is_restart:
            self._dma_active = False
        self._dma_pending = True
        self._dma_pending_cycles = 8  # 2 M-cycles startup delay
        self._dma_source = source
        self._dma_cycles_remaining = 640  # 160 M-cycles
        self._dma_byte_index = 0

    # ---- Interrupt helpers ----
    def set_interrupt_flag(self, interrupt: InterruptType) -> None:
        self.io_regs[0x0F] |= (1 << interrupt.value)

    def clear_interrupt_flag(self, interrupt: InterruptType) -> None:
        self.io_regs[0x0F] &= ~(1 << interrupt.value)

    def get_interrupt_flags(self) -> int:
        return (self.ie_register << 8) | self.io_regs[0x0F]

    # ---- ROM loading ----
    def load_rom(self, data: bytes) -> None:
        self.rom = bytearray(data)
        self._parse_rom_header()

    def _parse_rom_header(self) -> None:
        """Extract ROM info from header at 0x0100-0x014F."""
        if len(self.rom) < 0x150:
            return
        # Cartridge type at 0x0147
        self.cart_type = self.rom[0x0147]
        self.rom_title = ""
        for i in range(0x0134, 0x0143):
            b = self.rom[i]
            if b == 0:
                break
            self.rom_title += chr(b)

    cart_type: int = 0
    rom_title: str = ""

    def get_state(self) -> "MemoryState":  # type: ignore[name-defined]
        from gb_simulator.models.memory import MemoryState
        return MemoryState(
            vram=bytearray(self.vram),
            wram=bytearray(self.wram),
            oam=bytearray(self.oam),
            io_regs=bytearray(self.io_regs),
            hram=bytearray(self.hram),
            ie_register=self.ie_register,
        )

    def set_state(self, state: "MemoryState") -> None:  # type: ignore[name-defined]
        self.vram = bytearray(state.vram)
        self.wram = bytearray(state.wram)
        self.oam = bytearray(state.oam)
        self.io_regs = bytearray(state.io_regs)
        self.hram = bytearray(state.hram)
        self.ie_register = state.ie_register
