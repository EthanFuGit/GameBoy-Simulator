"""Pygame application layer — window, rendering, frame limiting.

DDD §5.1.3
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pygame

from gb_simulator.core.gb_system import GBSystem
from gb_simulator.core.save_manager import SaveManager
from gb_simulator.models.constants import SCREEN_HEIGHT, SCREEN_WIDTH, TARGET_FPS


class EmulatorApp:
    """Pygame-based Game Boy emulator application."""

    DEFAULT_SCALE: int = 3

    def __init__(self, scale: int = DEFAULT_SCALE, fullscreen: bool = False) -> None:
        # Audio pre-init MUST come before pygame.init() — DDD P-04
        pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=1024)
        pygame.init()

        self.scale = scale
        self.window_size = (SCREEN_WIDTH * scale, SCREEN_HEIGHT * scale)
        flags = pygame.SCALED
        if fullscreen:
            flags |= pygame.FULLSCREEN
        self.screen = pygame.display.set_mode(self.window_size, flags)
        pygame.display.set_caption("GB Simulator")

        self.clock = pygame.time.Clock()
        self.gb = GBSystem()
        self.save_manager = SaveManager()
        self.rom_path: str | None = None
        self.running = True
        self.paused = False

    def load_rom(self, filepath: str) -> None:
        self.gb.load_rom(filepath)
        self.rom_path = filepath
        title = self.gb.memory.rom_title or Path(filepath).stem
        pygame.display.set_caption(f"GB Simulator - {title}")
        self.save_manager.set_rom(filepath)

    def run(self) -> None:
        while self.running:
            self._handle_events()

            if not self.paused:
                vblank = self.gb.run_frame()
                if vblank:
                    self._render_frame()
                self._push_audio()

            self.clock.tick(int(TARGET_FPS))

        pygame.quit()

    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                self._on_keydown(event)
            elif event.type == pygame.KEYUP:
                self._on_keyup(event)

    def _on_keydown(self, event: pygame.event.Event) -> None:
        key = event.key
        # Emulator control keys
        if key == pygame.K_ESCAPE:
            self.running = False
        elif key == pygame.K_F5:
            self.save_manager.save_state(0, self.gb)
        elif key == pygame.K_F7:
            self.save_manager.load_state(0, self.gb)
        elif key == pygame.K_F11:
            pygame.display.toggle_fullscreen()
        elif key == pygame.K_SPACE:
            self.paused = not self.paused
        else:
            self.gb.input_handler.handle_keydown(key)

    def _on_keyup(self, event: pygame.event.Event) -> None:
        self.gb.input_handler.handle_keyup(event.key)

    def _render_frame(self) -> None:
        framebuffer = self.gb.ppu.get_framebuffer()
        # Swap axes: numpy is (width, height), pygame expects (width, height) too
        # make_surface needs (width, height, 3) which we already have
        surface = pygame.surfarray.make_surface(framebuffer.swapaxes(0, 1))
        scaled = pygame.transform.scale(surface, self.window_size)
        self.screen.blit(scaled, (0, 0))
        pygame.display.flip()

    def _push_audio(self) -> None:
        audio_buffer = self.gb.apu.get_audio_buffer()
        if len(audio_buffer) < 512:
            return

        # Convert to numpy stereo array
        arr = np.zeros((len(audio_buffer), 2), dtype=np.int16)
        for i, (left, right) in enumerate(audio_buffer):
            arr[i, 0] = int(max(-1.0, min(1.0, left)) * 32767)
            arr[i, 1] = int(max(-1.0, min(1.0, right)) * 32767)

        try:
            sound = pygame.sndarray.make_sound(arr)
            sound.play()
        except Exception:
            pass  # Audio can fail harmlessly


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="GB Simulator - Game Boy Emulator")
    parser.add_argument("rom", nargs="?", help="Path to .gb ROM file")
    parser.add_argument("--scale", type=int, default=3, help="Display scale factor")
    parser.add_argument("--fullscreen", action="store_true", help="Start in fullscreen")
    args = parser.parse_args()

    app = EmulatorApp(scale=args.scale, fullscreen=args.fullscreen)
    if args.rom:
        app.load_rom(args.rom)
    app.run()


if __name__ == "__main__":
    main()
