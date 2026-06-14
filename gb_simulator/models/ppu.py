from pydantic import BaseModel, Field

from gb_simulator.models.enums import PPUMode


class SpriteAttribute(BaseModel):
    """OAM sprite attribute (4 bytes)."""
    y_pos: int = Field(default=0, ge=0, le=255)
    x_pos: int = Field(default=0, ge=0, le=255)
    tile_index: int = Field(default=0, ge=0, le=255)
    flags: int = Field(default=0, ge=0, le=255)

    @property
    def priority(self) -> bool:
        return bool(self.flags & 0x80)

    @property
    def y_flip(self) -> bool:
        return bool(self.flags & 0x40)

    @property
    def x_flip(self) -> bool:
        return bool(self.flags & 0x20)

    @property
    def palette(self) -> int:
        return (self.flags >> 4) & 1


class PPUState(BaseModel):
    """PPU complete state."""
    mode: PPUMode = PPUMode.OAM_SCAN
    line: int = Field(default=0, ge=0, le=153)
    line_compare: int = Field(default=0, ge=0, le=153)
    cycle_counter: int = 0
    frame_ready: bool = False

    lcd_enabled: bool = True
    window_tilemap_area: bool = False
    window_enabled: bool = False
    bg_window_tiledata: bool = True
    bg_tilemap_area: bool = False
    obj_size: bool = False
    obj_enabled: bool = False
    bg_window_enabled: bool = True

    lyc_interrupt_enabled: bool = False
    mode2_interrupt_enabled: bool = False
    mode1_interrupt_enabled: bool = False
    mode0_interrupt_enabled: bool = False

    window_line_counter: int = 0
    stat_irq_line: bool = False
