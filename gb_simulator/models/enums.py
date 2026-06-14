from enum import Enum, IntEnum


class InterruptType(IntEnum):
    VBLANK = 0
    LCD_STAT = 1
    TIMER = 2
    SERIAL = 3
    JOYPAD = 4


class PPUMode(IntEnum):
    HBLANK = 0
    VBLANK = 1
    OAM_SCAN = 2
    DRAWING = 3


class EventType(Enum):
    ROM_LOADED = "rom_loaded"
    KEY_EVENT = "key_event"
    SAVE_STATE = "save_state"
    LOAD_STATE = "load_state"
    DEBUG_BREAKPOINT = "debug_breakpoint"
    EMULATOR_PAUSE = "emulator_pause"
    EMULATOR_RESUME = "emulator_resume"
