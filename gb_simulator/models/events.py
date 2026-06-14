from pydantic import BaseModel

from gb_simulator.models.enums import EventType


class RomLoadedEvent(BaseModel):
    type: EventType = EventType.ROM_LOADED
    rom_title: str = ""
    rom_size: int = 0
    mbc_type: str = ""


class SaveStateEvent(BaseModel):
    type: EventType = EventType.SAVE_STATE
    slot: int = 0
    filepath: str = ""


class DebugBreakpointEvent(BaseModel):
    type: EventType = EventType.DEBUG_BREAKPOINT
    address: int = 0
    reason: str = ""
