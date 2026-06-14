from pydantic import BaseModel, Field


class MBC3State(BaseModel):
    model_config = {"arbitrary_types_allowed": True}
    """MBC3 controller state."""
    rom_bank: int = Field(default=1, ge=1, le=127)
    ram_bank: int = Field(default=0, ge=0, le=3)
    ram_rtc_enabled: bool = False
    rtc_selected: bool = False
    rtc_register: int = Field(default=0x08, ge=0x08, le=0x0C)
    latch_pending: bool = False

    rtc_s: int = Field(default=0, ge=0, le=59)
    rtc_m: int = Field(default=0, ge=0, le=59)
    rtc_h: int = Field(default=0, ge=0, le=23)
    rtc_dl: int = Field(default=0, ge=0, le=255)
    rtc_dh: int = Field(default=0, ge=0, le=0xFF)

    latched_s: int = 0
    latched_m: int = 0
    latched_h: int = 0
    latched_dl: int = 0
    latched_dh: int = 0

    sram: bytearray = Field(default_factory=lambda: bytearray(0x8000))
