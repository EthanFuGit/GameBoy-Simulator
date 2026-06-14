from pydantic import BaseModel, Field


class MemoryState(BaseModel):
    model_config = {"arbitrary_types_allowed": True}
    """Memory subsystem state for save/restore.

    Note: rom is not included in state — it's loaded from file.
    """
    vram: bytearray = Field(default_factory=lambda: bytearray(0x2000))
    wram: bytearray = Field(default_factory=lambda: bytearray(0x2000))
    oam: bytearray = Field(default_factory=lambda: bytearray(0xA0))
    io_regs: bytearray = Field(default_factory=lambda: bytearray(0x80))
    hram: bytearray = Field(
        default_factory=lambda: bytearray(0x7F)
    )  # 127 bytes (0xFF80-0xFFFE)
    ie_register: int = Field(default=0x00, ge=0x00, le=0xFF)
