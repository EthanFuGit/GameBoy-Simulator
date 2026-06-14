from pydantic import BaseModel, Field


class SquareChannelState(BaseModel):
    model_config = {"arbitrary_types_allowed": True}
    """Square wave channel (CH1, CH2)."""
    enabled: bool = False
    dac_enabled: bool = False
    frequency: int = Field(default=0, ge=0, le=2047)
    frequency_timer: int = 0
    duty: int = Field(default=0, ge=0, le=3)
    duty_position: int = Field(default=0, ge=0, le=7)
    volume: int = Field(default=0, ge=0, le=15)
    volume_initial: int = Field(default=0, ge=0, le=15)
    envelope_direction: int = 0  # 0=decrease, 1=increase
    envelope_period: int = Field(default=0, ge=0, le=7)
    envelope_timer: int = 0
    length_counter: int = Field(default=0, ge=0, le=64)
    length_enabled: bool = False
    sweep_period: int = Field(default=0, ge=0, le=7)
    sweep_direction: int = 0  # 0=increase, 1=decrease
    sweep_shift: int = Field(default=0, ge=0, le=7)
    sweep_timer: int = 0
    sweep_enabled: bool = False
    sweep_shadow_freq: int = 0
    sweep_negate_used: bool = False


class WaveChannelState(BaseModel):
    model_config = {"arbitrary_types_allowed": True}
    """Wave channel (CH3)."""
    enabled: bool = False
    dac_enabled: bool = False
    frequency: int = Field(default=0, ge=0, le=2047)
    frequency_timer: int = 0
    position: int = Field(default=0, ge=0, le=31)
    output_level: int = Field(default=0, ge=0, le=3)
    length_counter: int = Field(default=0, ge=0, le=256)
    length_enabled: bool = False
    wave_ram: bytearray = Field(default_factory=lambda: bytearray(16))


class NoiseChannelState(BaseModel):
    model_config = {"arbitrary_types_allowed": True}
    """Noise channel (CH4)."""
    enabled: bool = False
    dac_enabled: bool = False
    lfsr: int = Field(default=0x7FFF, ge=0, le=0x7FFF)
    width_mode: bool = False
    clock_shift: int = Field(default=0, ge=0, le=15)
    divisor_code: int = Field(default=0, ge=0, le=7)
    frequency_timer: int = 0
    volume: int = Field(default=0, ge=0, le=15)
    volume_initial: int = Field(default=0, ge=0, le=15)
    envelope_direction: int = 0
    envelope_period: int = Field(default=0, ge=0, le=7)
    envelope_timer: int = 0
    length_counter: int = Field(default=0, ge=0, le=64)
    length_enabled: bool = False


class APUState(BaseModel):
    model_config = {"arbitrary_types_allowed": True}
    """APU complete state."""
    enabled: bool = True
    channel1: SquareChannelState = Field(default_factory=SquareChannelState)
    channel2: SquareChannelState = Field(default_factory=SquareChannelState)
    channel3: WaveChannelState = Field(default_factory=WaveChannelState)
    channel4: NoiseChannelState = Field(default_factory=NoiseChannelState)
    so1_volume: int = Field(default=7, ge=0, le=7)
    so2_volume: int = Field(default=7, ge=0, le=7)
    nr51: int = Field(default=0xFF, ge=0x00, le=0xFF)
    frame_sequencer_step: int = Field(default=0, ge=0, le=7)
    frame_sequencer_timer: int = 0
    downsample_timer: int = 0
