"""Game Boy hardware constants."""

# Master clock
CLOCK_SPEED: int = 4_194_304  # Hz (4.194304 MHz)
CYCLES_PER_FRAME: int = 70_224  # 154 scanlines × 456 T-cycles
TARGET_FPS: float = 59.7275  # CLOCK_SPEED / CYCLES_PER_FRAME
FRAME_TIME_MS: float = 16.742706  # 1000 / TARGET_FPS

# PPU
SCREEN_WIDTH: int = 160
SCREEN_HEIGHT: int = 144
TOTAL_SCANLINES: int = 154  # 144 visible + 10 VBlank
CYCLES_PER_SCANLINE: int = 456

# APU
AUDIO_SAMPLE_RATE: int = 44100
CYCLES_PER_AUDIO_SAMPLE: float = CLOCK_SPEED / AUDIO_SAMPLE_RATE  # ≈ 95.1
FRAME_SEQUENCER_PERIOD: int = 8192  # T-cycles (4194304 / 512 Hz)

# DMG green-tint palette (accurate RGB based on hardware measurements)
DMG_COLORS: dict[int, tuple[int, int, int]] = {
    0: (0xE0, 0xF8, 0xD0),  # lightest
    1: (0x88, 0xC0, 0x70),  # light gray
    2: (0x34, 0x68, 0x56),  # dark gray
    3: (0x08, 0x18, 0x20),  # darkest
}

# APU duty waveforms
DUTY_WAVEFORMS: list[list[int]] = [
    [0, 0, 0, 0, 0, 0, 0, 1],  # 12.5%
    [1, 0, 0, 0, 0, 0, 0, 1],  # 25%
    [1, 0, 0, 0, 0, 1, 1, 1],  # 50%
    [0, 1, 1, 1, 1, 1, 1, 0],  # 75%
]

# Noise channel divisor table
NOISE_DIVISORS: list[int] = [8, 16, 32, 48, 64, 80, 96, 112]

# Timer frequencies (T-cycles per increment) indexed by TAC bits 1-0
TIMER_FREQUENCIES: list[int] = [1024, 16, 64, 256]
