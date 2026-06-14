"""Headless mooneye test ROM runner for game-boy-test-roms-v7.0.

Mooneye test ROMs signal completion by setting CPU registers to Fibonacci
numbers: B=3, C=5, D=8, E=13, H=21, L=34.  The runner checks registers
after each frame and declares PASS when they all match.

References:
- mooneye-test-suite: https://github.com/Gekkio/mooneye-test-suite
"""

import sys
import time
from pathlib import Path

from gb_simulator.core.gb_system import GBSystem

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MOONEYE_DIR = PROJECT_ROOT / "roms" / "mts-20240926"
MOONEYE_WP_DIR = PROJECT_ROOT / "roms" / "mts-20240926"

# Fibonacci register values that indicate test success
FIBONACCI = (3, 5, 8, 13, 21, 34)  # B, C, D, E, H, L

# Categories to skip (not automatic tests)
SKIP_CATEGORIES = frozenset({"utils", "manual-only", "madness"})

# CGB/SGB-only suffixes (DMG emulator will fail these)
CGB_SGB_SUFFIXES = ("-C", "-GS", "-S")


class MooneyeTestRunner:
    """Runs mooneye-style test ROMs headlessly.

    Checks CPU registers after each frame for the Fibonacci pass pattern.
    """

    MAX_FRAMES = 1200  # ~20 emulated seconds at ~60 fps

    def __init__(self, rom_path: str | Path) -> None:
        self.rom_path = Path(rom_path)
        self.serial_output: bytearray = bytearray()
        self._sb_value: int = 0
        self.gb = GBSystem(mooneye_mode=True)
        self._frame_count: int = 0

    def _hook_memory(self) -> None:
        """Monkey-patch memory.write_byte to capture serial output."""
        orig_write = self.gb.memory.write_byte

        def hooked_write(addr: int, value: int) -> None:
            addr &= 0xFFFF
            value &= 0xFF
            if addr == 0xFF01:
                self._sb_value = value
            elif addr == 0xFF02:
                if value & 0x81 == 0x81:
                    self.serial_output.append(self._sb_value)
                    value = 0x00
            return orig_write(addr, value)

        self.gb.memory.write_byte = hooked_write  # type: ignore[method-assign]

    def _check_registers(self) -> bool:
        """Return True if registers match the Fibonacci pass pattern."""
        reg = self.gb.cpu.reg
        return (reg.b, reg.c, reg.d, reg.e, reg.h, reg.l) == FIBONACCI

    def run(self, max_frames: int | None = None,
            wall_timeout: float | None = None) -> tuple[bool, int]:
        """Run the test ROM. Returns (finished, frames_run).

        finished=True means register check succeeded within max_frames.
        """
        if max_frames is None:
            max_frames = self.MAX_FRAMES

        self.gb.load_rom(str(self.rom_path))
        self._hook_memory()

        t_start = time.time()

        for frame in range(max_frames):
            self.gb.run_frame()
            self._frame_count = frame + 1

            if self._check_registers():
                return True, frame + 1

            if wall_timeout and (time.time() - t_start) > wall_timeout:
                break

        return False, self._frame_count

    def run_and_report(self, wall_timeout: float | None = None) -> tuple[bool, str]:
        """Run and return (passed, output string)."""
        finished, frames = self.run(wall_timeout=wall_timeout)
        passed = finished  # finished means registers matched Fibonacci at some point

        reg = self.gb.cpu.reg

        parts: list[str] = []
        if finished:
            parts.append(f"[PASS after {frames} frames]")
        else:
            parts.append(f"[TIMEOUT after {frames} frames]")

        parts.append(
            f"Got: B={reg.b:02X} C={reg.c:02X} D={reg.d:02X} "
            f"E={reg.e:02X} H={reg.h:02X} L={reg.l:02X}"
        )
        parts.append("Want: B=03 C=05 D=08 E=0D H=15 L=22")

        serial_str = self.serial_output.decode("utf-8", errors="replace").strip()
        if serial_str:
            # Show printable chars or hex for binary output
            if all(0x20 <= b < 0x7F or b in (0x0A, 0x0D) for b in self.serial_output):
                parts.append(f"Serial: {serial_str!r}")
            else:
                parts.append(f"Serial(hex): {self.serial_output.hex(' ')}")

        return passed, "\n".join(parts)


# ================================================================
# ROM discovery
# ================================================================

def find_roms(base_dir: Path) -> list[Path]:
    """Find .gb ROM files recursively, excluding non-test categories."""
    all_roms = sorted(base_dir.rglob("*.gb"))
    all_roms = [
        p for p in all_roms
        if not set(p.relative_to(base_dir).parts) & SKIP_CATEGORIES
    ]
    all_roms.sort(key=str)
    return all_roms


def rom_rel_path(rom_path: Path, base_dir: Path) -> str:
    """Get a short relative path for display."""
    try:
        return str(rom_path.relative_to(base_dir))
    except ValueError:
        return str(rom_path)


def has_cgb_sgb_suffix(name: str) -> bool:
    """Check if a ROM name has a CGB/SGB-only suffix."""
    stem = Path(name).stem
    return any(stem.endswith(s) for s in CGB_SGB_SUFFIXES)


# ================================================================
# Main
# ================================================================

def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run mooneye test ROMs headlessly")
    parser.add_argument("--dir", type=str, default=None,
                        help="Directory containing mooneye ROMs")
    parser.add_argument("--suite", type=str, default="mooneye",
                        choices=["mooneye", "mooneye-wp", "both"],
                        help="Which test suite to run")
    parser.add_argument("--max", type=int, default=0,
                        help="Max ROMs to run (0 = all)")
    parser.add_argument("--rom", type=str, default=None,
                        help="Run a single ROM file")
    parser.add_argument("--frames", type=int, default=1200,
                        help="Max emulated frames per ROM (default: 1200)")
    parser.add_argument("--timeout", type=int, default=120,
                        help="Wall time timeout per ROM in seconds (0 = none)")
    parser.add_argument("--include-cgb", action="store_true",
                        help="Include CGB/SGB-only tests")
    args = parser.parse_args()

    # Determine directories
    if args.dir:
        dirs = [Path(args.dir)]
    elif args.suite == "mooneye":
        dirs = [MOONEYE_DIR]
    elif args.suite == "mooneye-wp":
        dirs = [MOONEYE_WP_DIR]
    else:
        dirs = [MOONEYE_DIR, MOONEYE_WP_DIR]

    # Collect ROMs
    if args.rom:
        roms = [Path(args.rom)]
        base_dir = MOONEYE_DIR
    else:
        all_roms: list[Path] = []
        for d in dirs:
            if d.exists():
                all_roms.extend(find_roms(d))
            else:
                print(f"Warning: directory not found: {d}")
        if not args.include_cgb:
            all_roms = [p for p in all_roms if not has_cgb_sgb_suffix(p.name)]
        if args.max > 0:
            all_roms = all_roms[:args.max]
        roms = all_roms
        base_dir = dirs[0]

    if not roms:
        print("No test ROMs found.")
        return 1

    suite_label = args.suite.replace("-wp", " (wilbertpol)") if args.suite != "both" else "both suites"
    cgb_label = " (+CGB/SGB)" if args.include_cgb else ""
    print(f"Found {len(roms)} mooneye test ROM(s) [{suite_label}{cgb_label}]")
    print("=" * 70)

    results: list[tuple[str, bool, str, float]] = []
    start_time = time.time()
    wall_to = args.timeout if args.timeout > 0 else None

    for i, rom_path in enumerate(roms):
        display = rom_rel_path(rom_path, base_dir)
        print(f"[{i+1}/{len(roms)}] {display} ... ", end="", flush=True)

        runner = MooneyeTestRunner(rom_path)
        runner.MAX_FRAMES = args.frames

        t0 = time.time()
        try:
            passed, output = runner.run_and_report(wall_timeout=wall_to)
            elapsed = time.time() - t0
            status = "PASS" if passed else "FAIL"
            print(f"{status} ({elapsed:.1f}s)")

            for line in output.strip().split("\n")[:4]:
                print(f"    {line.strip()}")

            results.append((display, passed, output, elapsed))
        except Exception as e:
            elapsed = time.time() - t0
            print(f"ERR ({elapsed:.1f}s): {e}")

    total_time = time.time() - start_time
    passed_count = sum(1 for _, p, _, _ in results if p)
    failed_count = len(results) - passed_count

    print(f"\n{'=' * 70}")
    print(
        f"Summary: {passed_count}/{len(results)} passed "
        f"({passed_count / max(len(results), 1) * 100:.1f}%) "
        f"in {total_time:.1f}s total"
    )

    if failed_count > 0:
        print("\n--- FAILURES ---")
        for name, _passed, output, elapsed in results:
            if not _passed:
                lines = [l.strip() for l in output.strip().split("\n") if l.strip()]
                print(f"\n  {name} ({elapsed:.1f}s):")
                for line in lines:
                    print(f"    {line}")

    return 0 if failed_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
