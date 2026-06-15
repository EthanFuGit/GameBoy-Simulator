"""GBSystem — main clock-sync loop tying CPU/PPU/APU/Timer together.

DDD §5.1 — The clock sync system.
High-frequency paths use direct method calls, NOT EventBus (DDD §4.2 fix).
"""

from gb_simulator.core.apu import APU
from gb_simulator.core.cpu import CPU
from gb_simulator.core.event_bus import EventBus
from gb_simulator.core.input_handler import InputHandler
from gb_simulator.core.memory import Memory
from gb_simulator.core.ppu import PPU
from gb_simulator.core.timer import Timer
from gb_simulator.models.constants import CYCLES_PER_FRAME
from gb_simulator.models.enums import InterruptType


class GBSystem:
    """Game Boy system core — owns the main loop and all subsystems."""

    def __init__(self, mooneye_mode: bool = False) -> None:
        self.memory = Memory(mooneye_mode=mooneye_mode)
        self.timer = Timer(self.memory)
        self.memory.set_timer(self.timer)
        self.event_bus = EventBus()

        self.cpu: CPU = CPU(self.memory)
        self.ppu: PPU = PPU(self.memory)
        self.memory.set_ppu(self.ppu)
        self.apu: APU = APU()
        self.input_handler: InputHandler = InputHandler(self.memory)
        self.memory.set_input_handler(self.input_handler)

    def load_rom(self, filepath: str) -> None:
        """Load a .gb ROM file."""
        with open(filepath, "rb") as f:
            data = f.read()
        self.memory.load_rom(data)

    def run_frame(self) -> bool:
        """Execute one frame (exactly 70224 T-cycles).

        Returns:
            True if VBlank was triggered this frame (new frame ready to render).
        """
        cycles_this_frame: int = 0
        vblank_triggered: bool = False

        while cycles_this_frame < CYCLES_PER_FRAME:
            # Phase 1: Handle interrupts
            interrupt_cycles = self.cpu.handle_interrupts()
            if interrupt_cycles > 0:
                full_intr = self.cpu._last_total  # 20 T-cycles (5 M-cycles)
                # External cycles: remaining after internal stepping
                self.ppu.step(interrupt_cycles)
                self.apu.step(full_intr)
                self.timer.step(interrupt_cycles)
                self.memory.dma_step(interrupt_cycles)
                cycles_this_frame += full_intr
                continue

            # Phase 2: CPU executes one instruction.
            # After the interleaving fix, cpu.step() internally steps
            # DMA/Timer/PPU at each memory access point. It returns the
            # remaining external cycles that still need subsystem stepping.
            cpu_cycles = self.cpu.step()
            full_cpu_cycles = self.cpu._last_total

            # Phase 3: Step subsystems for the remaining external cycles.
            # DMA/Timer/PPU were already stepped for (full - cpu_cycles) cycles
            # during instruction execution via Memory.step_int().
            ppu_result = self.ppu.step(cpu_cycles)
            if ppu_result is not None and ppu_result.vblank_triggered:
                vblank_triggered = True
            self.apu.step(full_cpu_cycles)
            self.timer.step(cpu_cycles)
            self.memory.dma_step(cpu_cycles)

            # Phase 4: Check timer interrupt
            if self.timer.interrupt_pending:
                self.memory.set_interrupt_flag(InterruptType.TIMER)
                self.timer.interrupt_pending = False

            cycles_this_frame += full_cpu_cycles

        return vblank_triggered
