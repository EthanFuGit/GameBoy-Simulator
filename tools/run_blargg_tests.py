"""Headless blargg test ROM runner for game-boy-test-roms-v7.0.

Blargg test ROMs output results via the serial port (SB at 0xFF01 / SC at 0xFF02).
This runner captures serial output and reports pass/fail for each test ROM.
"""

import sys
import time
from pathlib import Path

from gb_simulator.core.gb_system import GBSystem

# Project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BLARGG_DIR = PROJECT_ROOT / "roms" / "game-boy-test-roms-v7.0" / "blargg"


class BlarggTestRunner:
    """Runs blargg-style test ROMs headlessly and captures serial output."""

    MAX_FRAMES = 5000  # ~10 seconds emulated time
    WALL_TIMEOUT = 30  # seconds per ROM

    def __init__(self, rom_path: str | Path):
        self.rom_path = Path(rom_path)
        self.serial_output: bytearray = bytearray()
        self._sb_value: int = 0
        self.gb = GBSystem()

    def _hook_memory(self) -> None:
        """Monkey-patch memory to intercept serial writes."""
        orig_write = self.gb.memory.write_byte

        def hooked_write(addr: int, value: int) -> None:
            addr &= 0xFFFF
            value &= 0xFF
            if addr == 0xFF01:  # SB - serial data
                self._sb_value = value
            elif addr == 0xFF02:  # SC - serial control
                if value & 0x81 == 0x81:  # Transfer start + internal clock
                    self.serial_output.append(self._sb_value)
                    value = 0x00  # Clear transfer flag to signal completion
            return orig_write(addr, value)

        self.gb.memory.write_byte = hooked_write  # type: ignore[method-assign]

    def _check_eram(self) -> str:
        """Check cart RAM for test results (used by MBC1+RAM ROMs)."""
        eram = self.gb.memory.eram
        text_bytes = bytearray()
        for b in eram:
            if 0x20 <= b < 0x7F or b in (0x0A, 0x0D):
                text_bytes.append(b)
        return text_bytes.decode('ascii', errors='replace')

    def run(self, max_frames: int | None = None) -> str:
        """Run the test ROM headlessly and return serial output as string."""
        if max_frames is None:
            max_frames = self.MAX_FRAMES

        self.gb.load_rom(str(self.rom_path))
        self._hook_memory()

        for frame in range(max_frames):
            self.gb.run_frame()

            # Check serial output
            if len(self.serial_output) > 0:
                txt = self.serial_output.decode("utf-8", errors="replace")
                if "Passed" in txt or "Failed" in txt:
                    break

            # Also check cart RAM every 60 frames (for MBC1+RAM ROMs)
            if frame > 60 and frame % 60 == 0:
                eram_text = self._check_eram()
                if "Failed" in eram_text or "Passed" in eram_text:
                    break

        return self.serial_output.decode("utf-8", errors="replace")

    def run_and_report(self) -> tuple[bool, str]:
        """Run and return (passed, output)."""
        output = self.run()
        passed = False
        
        # If no serial output, check cart RAM (for MBC1+RAM ROMs)
        if not output.strip():
            eram = self.gb.memory.eram
            # Find printable text in cart RAM
            text_bytes = bytearray()
            for b in eram:
                if 0x20 <= b < 0x7F or b in (0x0A, 0x0D):
                    text_bytes.append(b)
            eram_text = text_bytes.decode('ascii', errors='replace').strip()
            if eram_text:
                output = eram_text
        
        # Check for canonical "Passed" on its own line
        for line in reversed(output.strip().split("\n")):
            line = line.strip()
            if line == "Passed":
                passed = True
                break
            elif line == "Failed":
                break
        return passed, output


def find_roms(base_dir: Path, *, max_roms: int | None = None) -> list[Path]:
    """Find .gb ROM files recursively. Prioritizes individual tests over combined ones."""
    all_roms = sorted(base_dir.rglob("*.gb"))
    # Sort: smaller ROMs first (individual tests), then larger (combined suites)
    all_roms.sort(key=lambda p: (p.stat().st_size, str(p)))
    if max_roms:
        all_roms = all_roms[:max_roms]
    return all_roms


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Run blargg test ROMs")
    parser.add_argument("--dir", type=str, default=str(BLARGG_DIR),
                        help="Directory containing blargg ROMs")
    parser.add_argument("--max", type=int, default=0,
                        help="Max ROMs to run (0 = all)")
    parser.add_argument("--rom", type=str, default=None,
                        help="Run a single ROM file")
    parser.add_argument("--timeout", type=int, default=30,
                        help="Wall time timeout per ROM (seconds)")
    args = parser.parse_args()

    base_dir = Path(args.dir)
    if not base_dir.exists():
        print(f"Directory not found: {base_dir}")
        sys.exit(1)

    if args.rom:
        roms = [Path(args.rom)]
    else:
        roms = find_roms(base_dir, max_roms=args.max if args.max > 0 else None)

    print(f"Found {len(roms)} blargg test ROM(s)")
    print("=" * 70)

    results: list[tuple[str, bool, str, float]] = []
    start_time = time.time()

    for i, rom_path in enumerate(roms):
        try:
            rel = rom_path.relative_to(base_dir)
        except ValueError:
            rel = rom_path

        print(f"[{i+1}/{len(roms)}] {rel} ... ", end="", flush=True)

        runner = BlarggTestRunner(rom_path)
        runner.WALL_TIMEOUT = args.timeout

        t0 = time.time()
        try:
            passed, output = runner.run_and_report()
            elapsed = time.time() - t0
            status = "PASS" if passed else "FAIL"
            print(f"{status} ({elapsed:.1f}s)")

            if not passed:
                truncated = output.strip()[-400:] if len(output) > 400 else output.strip()
                print(f"    Output: {truncated!r}")
            else:
                lines = [l.strip() for l in output.strip().split("\n") if l.strip()]
                last = lines[-1] if lines else "(empty)"
                print(f"    {last}")

            results.append((str(rel), passed, output, elapsed))

        except Exception as e:
            elapsed = time.time() - t0
            print(f"ERR ({elapsed:.1f}s): {e}")

    total_time = time.time() - start_time

    # Summary
    passed_count = sum(1 for _, p, _, _ in results if p)
    failed_count = len(results) - passed_count
    print(f"\n{'=' * 70}")
    print(f"Summary: {passed_count} passed, {failed_count} failed out of {len(results)} ({total_time:.1f}s total)")

    if failed_count > 0:
        print("\n--- FAILURES ---")
        for name, passed, output, elapsed in results:
            if not passed:
                lines = [l.strip() for l in output.strip().split("\n") if l.strip()]
                last_lines = lines[-6:] if len(lines) > 6 else lines
                print(f"\n  {name} ({elapsed:.1f}s):")
                for line in last_lines:
                    print(f"    {line}")

    return 0 if failed_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
