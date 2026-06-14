"""Tests for GBSystem main loop."""

import pytest

from gb_simulator.core.gb_system import GBSystem
from gb_simulator.core.memory import Memory
from gb_simulator.models.constants import CYCLES_PER_FRAME


class TestGBSystem:
    def test_init(self) -> None:
        gb = GBSystem()
        assert gb.memory is not None
        assert gb.timer is not None
        assert gb.event_bus is not None
        assert gb.cpu is not None

    def test_run_frame_no_cpu(self) -> None:
        """Run a frame without CPU installed (dummy mode)."""
        gb = GBSystem()
        vblank = gb.run_frame()
        # Without CPU, just runs dummy cycles
        assert isinstance(vblank, bool)

    def test_run_frame_completes(self) -> None:
        """Verify run_frame completes under time limit."""
        import time
        gb = GBSystem()
        start = time.time()
        gb.run_frame()
        elapsed = time.time() - start
        # Should complete very quickly without CPU
        assert elapsed < 1.0

    def test_load_rom(self) -> None:
        gb = GBSystem()
        # Create a minimal valid ROM
        rom = bytearray(0x200)
        rom[0x0100:0x0104] = b"\x00\xC3\x50\x01"  # NOP; JP $0150
        rom[0x0134:0x0143] = b"TESTROM\x00"
        rom[0x0147] = 0x00  # ROM only
        rom[0x0150] = 0x76   # HALT

        import tempfile, os
        fd, path = tempfile.mkstemp(suffix=".gb")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(bytes(rom))
            gb.load_rom(path)
        finally:
            os.unlink(path)

        assert len(gb.memory.rom) > 0
        assert gb.memory.rom[0x0100] == 0x00
