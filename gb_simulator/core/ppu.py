"""PPU (Pixel Processing Unit) �?4-mode state machine and pixel rendering.

DDD §5.5 �?The PPU runs at 456 T-cycles per scanline, 154 scanlines per frame.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import NDArray

if TYPE_CHECKING:
    from gb_simulator.core.memory import Memory

from gb_simulator.models.constants import (
    CYCLES_PER_SCANLINE,
    DMG_COLORS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TOTAL_SCANLINES,
)
from gb_simulator.models.enums import InterruptType, PPUMode
from gb_simulator.models.ppu import PPUState, SpriteAttribute


class PPU:
    """Game Boy PPU �?pixel processing unit."""

    MAX_SPRITES_PER_LINE: int = 10

    def __init__(self, memory: Memory) -> None:
        self.memory = memory
        self.state = PPUState()

        self.framebuffer: NDArray[np.uint8] = np.zeros(
            (SCREEN_WIDTH, SCREEN_HEIGHT, 3), dtype=np.uint8
        )

        self._sprite_buffer: list[SpriteAttribute] = []
        self._ly: int = 0

        self._update_stat_mode()

    def step(self, cycles: int) -> PPUStepResult | None:
        vblank_triggered = False
        stat_irq = False

        while cycles > 0:
            step_cycles = min(cycles, CYCLES_PER_SCANLINE - self.state.cycle_counter)
            cycles -= step_cycles
            self.state.cycle_counter += step_cycles

            if self.state.cycle_counter >= CYCLES_PER_SCANLINE:
                result = self._next_scanline()
                if result:
                    if result.vblank_triggered:
                        vblank_triggered = True
                    if result.stat_irq:
                        stat_irq = True

        if stat_irq:
            self.memory.set_interrupt_flag(InterruptType.LCD_STAT)

        return PPUStepResult(vblank_triggered=vblank_triggered, stat_irq=stat_irq)

    def _next_scanline(self) -> PPUStepResult | None:
        self.state.cycle_counter -= CYCLES_PER_SCANLINE
        current_line = self.state.line

        vblank_triggered = False
        stat_irq = False

        # Complete OAM scan + render for the scanline that just finished
        if current_line < SCREEN_HEIGHT:
            self._oam_scan(current_line)
            self._render_scanline(current_line)

        # Advance to next line
        self.state.line += 1

        if self.state.line == SCREEN_HEIGHT:
            self.state.mode = PPUMode.VBLANK
            self.state.frame_ready = True
            vblank_triggered = True
            self.memory.set_interrupt_flag(InterruptType.VBLANK)
            if self.state.mode1_interrupt_enabled:
                stat_irq = True

        elif self.state.line >= TOTAL_SCANLINES:
            self.state.line = 0
            self.state.mode = PPUMode.OAM_SCAN
            self.state.frame_ready = False
            if self.state.mode2_interrupt_enabled:
                stat_irq = True
        elif self.state.line > SCREEN_HEIGHT:
            # Lines 145-153: remain in VBlank, do not change mode
            pass
        else:
            self.state.mode = PPUMode.OAM_SCAN
            if self.state.mode2_interrupt_enabled:
                stat_irq = True
                stat_irq = True

        self._ly = self.state.line
        self._update_ly_register()

        self._update_stat_mode()
        if self.state.line_compare == current_line:
            self._set_stat_flag(0x04, True)
            if self.state.lyc_interrupt_enabled:
                stat_irq = True
        else:
            self._set_stat_flag(0x04, False)

        self.memory.set_ppu_mode(int(self.state.mode))

        if vblank_triggered:
            return PPUStepResult(vblank_triggered=True, stat_irq=stat_irq)
        if stat_irq:
            return PPUStepResult(vblank_triggered=False, stat_irq=True)
        return None

    def _oam_scan(self, line: int) -> None:
        self._sprite_buffer = []
        sprite_height = 16 if self.state.obj_size else 8

        for i in range(40):
            addr = 0xFE00 + i * 4
            y_pos = self.memory.read_byte_internal(addr)
            x_pos = self.memory.read_byte_internal(addr + 1)
            tile_idx = self.memory.read_byte_internal(addr + 2)
            flags = self.memory.read_byte_internal(addr + 3)

            screen_y = y_pos - 16
            if screen_y <= line < screen_y + sprite_height:
                self._sprite_buffer.append(SpriteAttribute(
                    y_pos=y_pos, x_pos=x_pos, tile_index=tile_idx, flags=flags
                ))
                if len(self._sprite_buffer) >= self.MAX_SPRITES_PER_LINE:
                    break

        self._sprite_buffer.sort(key=lambda s: s.x_pos)

    def _render_scanline(self, line: int) -> None:
        if line >= SCREEN_HEIGHT:
            return

        bgp = self._decode_palette(self.memory.read_byte(0xFF47))
        obp0 = self._decode_palette(self.memory.read_byte(0xFF48))
        obp1 = self._decode_palette(self.memory.read_byte(0xFF49))

        bg_color_ids = [0] * SCREEN_WIDTH

        if self.state.bg_window_enabled:
            self._render_bg_line(line, bgp, bg_color_ids)

        if self.state.bg_window_enabled and self.state.window_enabled:
            self._render_window_line(line, bgp, bg_color_ids)

        if self.state.obj_enabled:
            self._render_sprites_line(line, obp0, obp1, bg_color_ids)

    def _render_bg_line(
        self, line: int, palette: list[int], bg_color_ids: list[int]
    ) -> None:
        scy = self.memory.read_byte(0xFF42)
        scx = self.memory.read_byte(0xFF43)

        tilemap_base = 0x9C00 if self.state.bg_tilemap_area else 0x9800
        use_unsigned = self.state.bg_window_tiledata

        y = (line + scy) & 0xFF
        tile_row = y // 8
        pixel_row = y % 8

        for x in range(SCREEN_WIDTH):
            scrolled_x = (x + scx) & 0xFF
            tile_col = scrolled_x // 8
            pixel_col = scrolled_x % 8

            tilemap_addr = tilemap_base + tile_row * 32 + tile_col
            tile_num = self.memory.read_byte_internal(tilemap_addr)

            if use_unsigned:
                tile_addr = 0x8000 + tile_num * 16
            else:
                signed = tile_num if tile_num < 128 else tile_num - 256
                tile_addr = 0x9000 + signed * 16

            byte1 = self.memory.read_byte_internal(tile_addr + pixel_row * 2)
            byte2 = self.memory.read_byte_internal(tile_addr + pixel_row * 2 + 1)

            bit = 7 - pixel_col
            color_id = ((byte2 >> bit) & 1) << 1 | ((byte1 >> bit) & 1)
            bg_color_ids[x] = color_id

            self.framebuffer[x, line] = DMG_COLORS[palette[color_id]]

    def _render_window_line(
        self, line: int, palette: list[int], bg_color_ids: list[int]
    ) -> None:
        wy = self.memory.read_byte(0xFF4A)
        wx = self.memory.read_byte(0xFF4B) - 7

        if line < wy or wx >= SCREEN_WIDTH:
            return

        tilemap_base = 0x9C00 if self.state.window_tilemap_area else 0x9800
        use_unsigned = self.state.bg_window_tiledata

        win_y = self.state.window_line_counter
        tile_row = win_y // 8
        pixel_row = win_y % 8

        rendered = False
        for x in range(max(0, wx), SCREEN_WIDTH):
            rendered = True
            win_x = x - wx
            tile_col = win_x // 8
            pixel_col = win_x % 8

            tilemap_addr = tilemap_base + tile_row * 32 + tile_col
            tile_num = self.memory.read_byte_internal(tilemap_addr)

            if use_unsigned:
                tile_addr = 0x8000 + tile_num * 16
            else:
                signed = tile_num if tile_num < 128 else tile_num - 256
                tile_addr = 0x9000 + signed * 16

            byte1 = self.memory.read_byte_internal(tile_addr + pixel_row * 2)
            byte2 = self.memory.read_byte_internal(tile_addr + pixel_row * 2 + 1)

            bit = 7 - pixel_col
            color_id = ((byte2 >> bit) & 1) << 1 | ((byte1 >> bit) & 1)
            bg_color_ids[x] = color_id

            self.framebuffer[x, line] = DMG_COLORS[palette[color_id]]

        if rendered:
            self.state.window_line_counter += 1

    def _render_sprites_line(
        self, line: int, obp0: list[int], obp1: list[int], bg_color_ids: list[int],
    ) -> None:
        sprite_height = 16 if self.state.obj_size else 8

        for sprite in reversed(self._sprite_buffer):
            sx = sprite.x_pos - 8
            sy = sprite.y_pos - 16

            if sx <= -8 or sx >= SCREEN_WIDTH:
                continue

            row = line - sy
            tile_idx = sprite.tile_index

            if self.state.obj_size:
                tile_idx &= 0xFE
                if sprite.y_flip:
                    row = sprite_height - 1 - row
                if row >= 8:
                    tile_idx += 1
                    row -= 8
            else:
                if sprite.y_flip:
                    row = 7 - row

            tile_addr = 0x8000 + tile_idx * 16 + row * 2
            byte1 = self.memory.read_byte_internal(tile_addr)
            byte2 = self.memory.read_byte_internal(tile_addr + 1)

            palette = obp1 if sprite.palette == 1 else obp0

            for pixel in range(8):
                px = sx + pixel
                if 0 <= px < SCREEN_WIDTH:
                    bit = 7 - pixel if not sprite.x_flip else pixel
                    color_id = ((byte2 >> bit) & 1) << 1 | ((byte1 >> bit) & 1)

                    if color_id == 0:
                        continue

                    if sprite.priority and bg_color_ids[px] != 0:
                        continue

                    self.framebuffer[px, line] = DMG_COLORS[palette[color_id]]

    @staticmethod
    def _decode_palette(byte: int) -> list[int]:
        return [
            byte & 0x03,
            (byte >> 2) & 0x03,
            (byte >> 4) & 0x03,
            (byte >> 6) & 0x03,
        ]

    def _set_stat_flag(self, bit: int, value: bool) -> None:
        stat = self.memory.read_byte(0xFF41)
        if value:
            stat |= bit
        else:
            stat &= ~bit
        self.memory.write_byte_internal(0xFF41, stat & 0xFF)

    def _update_stat_mode(self) -> None:
        stat = self.memory.read_byte(0xFF41)
        stat = (stat & 0xFC) | int(self.state.mode)
        self.memory.write_byte_internal(0xFF41, stat & 0xFF)

    def _update_ly_register(self) -> None:
        self.memory.write_byte_internal(0xFF44, self._ly & 0xFF)

    def write_lcdc(self, value: int) -> None:
        was_enabled = self.state.lcd_enabled
        self.state.lcd_enabled = bool(value & 0x80)

        if was_enabled and not self.state.lcd_enabled:
            self.state.line = 0
            self.state.mode = PPUMode.HBLANK
            self.state.cycle_counter = 0
            self.framebuffer[:] = DMG_COLORS[0]
            self._update_ly_register()

        if not was_enabled and self.state.lcd_enabled:
            self.state.mode = PPUMode.OAM_SCAN
            self.state.cycle_counter = 0
            self.state.line = 0
            self.state.window_line_counter = 0
            self.state.stat_irq_line = False
            self._update_ly_register()

        self.state.window_tilemap_area = bool(value & 0x40)
        self.state.window_enabled = bool(value & 0x20)
        self.state.bg_window_tiledata = bool(value & 0x10)
        self.state.bg_tilemap_area = bool(value & 0x08)
        self.state.obj_size = bool(value & 0x04)
        self.state.obj_enabled = bool(value & 0x02)
        self.state.bg_window_enabled = bool(value & 0x01)

    def write_io(self, addr: int, value: int) -> None:
        if addr == 0xFF40:
            self.write_lcdc(value)
        elif addr == 0xFF41:
            stat = self.memory.read_byte(0xFF41)
            value = (value & 0xF8) | (stat & 0x07)
            self.memory.write_byte_internal(0xFF41, value)
            self.state.lyc_interrupt_enabled = bool(value & 0x40)
            self.state.mode2_interrupt_enabled = bool(value & 0x20)
            self.state.mode1_interrupt_enabled = bool(value & 0x10)
            self.state.mode0_interrupt_enabled = bool(value & 0x08)
        elif addr == 0xFF45:
            self.state.line_compare = value & 0xFF
            self.memory.write_byte_internal(0xFF45, value & 0xFF)
        elif addr == 0xFF46:
            self.memory.trigger_dma(value)

    def read_io(self, addr: int) -> int:
        if addr == 0xFF44:
            return self._ly & 0xFF
        if addr == 0xFF41:
            # STAT: lower 3 bits are mode flags, upper bits from io_regs
            stat = self.memory.io_regs[0x41]
            return (stat & 0xF8) | (self.state.mode & 0x03) | 0x80  # bit 7 unused, reads 1
        return self.memory.io_regs[addr - 0xFF00]

    def get_framebuffer(self) -> NDArray[np.uint8]:
        return self.framebuffer

    def get_state(self) -> PPUState:
        return self.state.model_copy(deep=True)

    def set_state(self, state: PPUState) -> None:
        self.state = state.model_copy(deep=True)


class PPUStepResult:
    def __init__(self, vblank_triggered: bool, stat_irq: bool) -> None:
        self.vblank_triggered = vblank_triggered
        self.stat_irq = stat_irq
