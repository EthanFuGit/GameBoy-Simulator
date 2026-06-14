"""APU (Audio Processing Unit) — 4-channel audio synthesis.

DDD §5.6
"""

from __future__ import annotations

from gb_simulator.models.apu import (
    APUState,
    NoiseChannelState,
    SquareChannelState,
    WaveChannelState,
)
from gb_simulator.models.constants import (
    CYCLES_PER_AUDIO_SAMPLE,
    DUTY_WAVEFORMS,
    FRAME_SEQUENCER_PERIOD,
    NOISE_DIVISORS,
)


class APU:
    """Game Boy APU — audio processing unit."""

    def __init__(self) -> None:
        self.state = APUState()
        self._audio_buffer: list[tuple[float, float]] = []

    def step(self, cycles: int) -> None:
        if not self.state.enabled:
            return
        for _ in range(cycles):
            self._tick()

    def _tick(self) -> None:
        self.state.frame_sequencer_timer += 1
        if self.state.frame_sequencer_timer >= FRAME_SEQUENCER_PERIOD:
            self.state.frame_sequencer_timer = 0
            self._clock_frame_sequencer()

        self._tick_ch1()
        self._tick_ch2()
        self._tick_ch3()
        self._tick_ch4()

        self.state.downsample_timer += 1
        if self.state.downsample_timer >= int(CYCLES_PER_AUDIO_SAMPLE):
            self.state.downsample_timer = 0
            self._generate_sample()

    def _clock_frame_sequencer(self) -> None:
        step = self.state.frame_sequencer_step
        if step % 2 == 0:
            self._clock_length_counters()
        if step in (2, 6):
            self._clock_sweep()
        if step == 7:
            self._clock_envelopes()
        self.state.frame_sequencer_step = (step + 1) % 8

    def _clock_length_counters(self) -> None:
        for state_attr in ("channel1", "channel2", "channel3", "channel4"):
            ch: SquareChannelState | WaveChannelState | NoiseChannelState = getattr(
                self.state, state_attr
            )
            if ch.length_enabled and ch.length_counter > 0:
                ch.length_counter -= 1
                if ch.length_counter == 0:
                    ch.enabled = False

    def _clock_sweep(self) -> None:
        ch = self.state.channel1
        if not ch.sweep_enabled or ch.sweep_period == 0:
            return
        ch.sweep_timer -= 1
        if ch.sweep_timer <= 0:
            ch.sweep_timer = ch.sweep_period if ch.sweep_period else 8
            nf = self._calc_sweep()
            if nf <= 2047 and ch.sweep_shift > 0:
                ch.frequency = nf
                ch.sweep_shadow_freq = nf
                if self._calc_sweep() > 2047:
                    ch.enabled = False

    def _calc_sweep(self) -> int:
        ch = self.state.channel1
        delta = ch.sweep_shadow_freq >> ch.sweep_shift
        if ch.sweep_direction:
            ch.sweep_negate_used = True
            return ch.sweep_shadow_freq - delta
        return ch.sweep_shadow_freq + delta

    def _clock_envelopes(self) -> None:
        for ch in (self.state.channel1, self.state.channel2, self.state.channel4):
            self._clock_one_envelope(ch)

    def _clock_one_envelope(self, ch: SquareChannelState | NoiseChannelState) -> None:
        if ch.envelope_period == 0:
            return
        ch.envelope_timer -= 1
        if ch.envelope_timer <= 0:
            ch.envelope_timer = ch.envelope_period
            if ch.envelope_direction and ch.volume < 15:
                ch.volume += 1
            elif not ch.envelope_direction and ch.volume > 0:
                ch.volume -= 1

    def _tick_ch1(self) -> None:
        ch = self.state.channel1
        ch.frequency_timer -= 1
        if ch.frequency_timer <= 0:
            ch.frequency_timer = (2048 - ch.frequency) * 4
            ch.duty_position = (ch.duty_position + 1) % 8

    def _tick_ch2(self) -> None:
        ch = self.state.channel2
        ch.frequency_timer -= 1
        if ch.frequency_timer <= 0:
            ch.frequency_timer = (2048 - ch.frequency) * 4
            ch.duty_position = (ch.duty_position + 1) % 8

    def _tick_ch3(self) -> None:
        ch = self.state.channel3
        ch.frequency_timer -= 1
        if ch.frequency_timer <= 0:
            ch.frequency_timer = (2048 - ch.frequency) * 2
            ch.position = (ch.position + 1) % 32

    def _tick_ch4(self) -> None:
        ch = self.state.channel4
        ch.frequency_timer -= 1
        if ch.frequency_timer <= 0:
            divisor = NOISE_DIVISORS[ch.divisor_code]
            ch.frequency_timer = divisor << ch.clock_shift
            xor_bit = (ch.lfsr & 1) ^ ((ch.lfsr >> 1) & 1)
            ch.lfsr = (ch.lfsr >> 1) | (xor_bit << 14)
            if ch.width_mode:
                ch.lfsr &= ~(1 << 6)
                ch.lfsr |= xor_bit << 6

    def _generate_sample(self) -> None:
        left: float = 0.0
        right: float = 0.0

        outputs = [
            self._ch_output(1), self._ch_output(2),
            self._ch_output(3), self._ch_output(4),
        ]

        nr51 = self.state.nr51
        for i, out in enumerate(outputs):
            if nr51 & (1 << (i + 4)):
                left += out
            if nr51 & (1 << i):
                right += out

        left *= self.state.so1_volume / 7.0 * 0.25
        right *= self.state.so2_volume / 7.0 * 0.25

        self._audio_buffer.append((max(-1.0, min(1.0, left)), max(-1.0, min(1.0, right))))

    def _ch_output(self, num: int) -> float:
        if num == 1:
            return self._sq_output(self.state.channel1)
        elif num == 2:
            return self._sq_output(self.state.channel2)
        elif num == 3:
            return self._wave_output(self.state.channel3)
        else:
            return self._noise_output(self.state.channel4)

    @staticmethod
    def _sq_output(ch: SquareChannelState) -> float:
        if not ch.enabled or not ch.dac_enabled:
            return 0.0
        wave = DUTY_WAVEFORMS[ch.duty][ch.duty_position]
        return (ch.volume * wave) / 15.0 * 2.0 - 1.0

    @staticmethod
    def _wave_output(ch: WaveChannelState) -> float:
        if not ch.enabled or not ch.dac_enabled:
            return 0.0
        byte_idx = ch.position // 2
        sample = ch.wave_ram[byte_idx]
        if ch.position % 2 == 0:
            sample = (sample >> 4) & 0x0F
        else:
            sample = sample & 0x0F
        shift = [4, 0, 1, 2][ch.output_level]
        return ((sample >> shift) / 15.0) * 2.0 - 1.0

    @staticmethod
    def _noise_output(ch: NoiseChannelState) -> float:
        if not ch.enabled or not ch.dac_enabled:
            return 0.0
        if ch.lfsr & 1:
            return 0.0
        return (ch.volume / 15.0) * 2.0 - 1.0

    def get_audio_buffer(self) -> list[tuple[float, float]]:
        buf = self._audio_buffer
        self._audio_buffer = []
        return buf

    def get_state(self) -> APUState:
        return self.state.model_copy(deep=True)

    def set_state(self, state: APUState) -> None:
        self.state = state.model_copy(deep=True)
