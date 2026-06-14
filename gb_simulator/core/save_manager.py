"""Save state and battery-backed SRAM management.

DDD FR-07
"""

from __future__ import annotations

import json
import gzip
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gb_simulator.core.gb_system import GBSystem


class SaveManager:
    """Manages save states and battery-backed SRAM."""

    def __init__(self, save_dir: str = "./saves") -> None:
        self._save_dir = Path(save_dir)
        self._save_dir.mkdir(parents=True, exist_ok=True)
        self._rom_stem: str = ""

    def set_rom(self, filepath: str) -> None:
        self._rom_stem = Path(filepath).stem

    @property
    def _rom_dir(self) -> Path:
        d = self._save_dir / self._rom_stem
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save_state(self, slot: int, gb: GBSystem) -> bool:
        try:
            state = {
                "version": "1.0",
                "cpu": gb.cpu.get_state().model_dump(mode="json"),
                "ppu": gb.ppu.get_state().model_dump(mode="json"),
                "apu": gb.apu.get_state().model_dump(mode="json"),
                "memory": gb.memory.get_state().model_dump(mode="json"),
            }
            data = json.dumps(state).encode("utf-8")
            compressed = gzip.compress(data)
            path = self._rom_dir / f"slot_{slot}.sav"
            path.write_bytes(compressed)
            return True
        except Exception:
            return False

    def load_state(self, slot: int, gb: GBSystem) -> bool:
        path = self._rom_dir / f"slot_{slot}.sav"
        if not path.exists():
            return False
        try:
            compressed = path.read_bytes()
            data = gzip.decompress(compressed)
            state = json.loads(data)
            if state.get("version") != "1.0":
                return False
            # Restore state by re-creating from dict
            if "cpu" in state:
                from gb_simulator.models.cpu import CPUState
                gb.cpu.set_state(CPUState(**state["cpu"]))
            if "ppu" in state:
                from gb_simulator.models.ppu import PPUState
                gb.ppu.set_state(PPUState(**state["ppu"]))
            if "apu" in state:
                from gb_simulator.models.apu import APUState
                gb.apu.set_state(APUState(**state["apu"]))
            if "memory" in state:
                from gb_simulator.models.memory import MemoryState
                gb.memory.set_state(MemoryState(**state["memory"]))
            return True
        except Exception:
            return False
