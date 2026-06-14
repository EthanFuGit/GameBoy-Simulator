from pydantic import BaseModel, Field


class CPURegisters(BaseModel):
    """SM83 CPU registers with post-BIOS defaults."""
    a: int = Field(default=0x01, ge=0x00, le=0xFF)
    f: int = Field(default=0xB0, ge=0x00, le=0xFF)
    b: int = Field(default=0x00, ge=0x00, le=0xFF)
    c: int = Field(default=0x13, ge=0x00, le=0xFF)
    d: int = Field(default=0x00, ge=0x00, le=0xFF)
    e: int = Field(default=0xD8, ge=0x00, le=0xFF)
    h: int = Field(default=0x01, ge=0x00, le=0xFF)
    l: int = Field(default=0x4D, ge=0x00, le=0xFF)
    pc: int = Field(default=0x0100, ge=0x0000, le=0xFFFF)
    sp: int = Field(default=0xFFFE, ge=0x0000, le=0xFFFF)

    @property
    def af(self) -> int:
        return (self.a << 8) | self.f
    @af.setter
    def af(self, value: int) -> None:
        self.a = (value >> 8) & 0xFF
        self.f = value & 0xF0

    @property
    def bc(self) -> int:
        return (self.b << 8) | self.c
    @bc.setter
    def bc(self, value: int) -> None:
        self.b = (value >> 8) & 0xFF
        self.c = value & 0xFF

    @property
    def de(self) -> int:
        return (self.d << 8) | self.e
    @de.setter
    def de(self, value: int) -> None:
        self.d = (value >> 8) & 0xFF
        self.e = value & 0xFF

    @property
    def hl(self) -> int:
        return (self.h << 8) | self.l
    @hl.setter
    def hl(self, value: int) -> None:
        self.h = (value >> 8) & 0xFF
        self.l = value & 0xFF

    @property
    def flag_z(self) -> bool:
        return bool(self.f & 0x80)
    @property
    def flag_n(self) -> bool:
        return bool(self.f & 0x40)
    @property
    def flag_h(self) -> bool:
        return bool(self.f & 0x20)
    @property
    def flag_c(self) -> bool:
        return bool(self.f & 0x10)


class CPUState(BaseModel):
    """Full CPU state for save/restore."""
    registers: CPURegisters = Field(default_factory=CPURegisters)
    ime: bool = False
    halted: bool = False
    stopped: bool = False
    ei_delay: bool = False
    halt_bug: bool = False
