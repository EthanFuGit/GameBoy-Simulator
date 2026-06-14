import os
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
import pygame
pygame.init()

from gb_simulator.core.gb_system import GBSystem
from gb_simulator.models.constants import DMG_COLORS

gb = GBSystem()
gb.load_rom('roms/Space Invaders (Japan).gb')
print(f'ROM: {gb.memory.rom_title}, size={len(gb.memory.rom)}, MBC={gb.memory.cart_type:02X}')

for f in range(200):
    gb.run_frame()

fb = gb.ppu.get_framebuffer()
print(f'PC: 0x{gb.cpu.reg.pc:04X}  LY: {gb.ppu.state.line}')
print(f'LCD: {gb.ppu.state.lcd_enabled}  BG: {gb.ppu.state.bg_window_enabled}')
print(f'OBJ: {gb.ppu.state.obj_enabled}')

counts = {0: 0, 1: 0, 2: 0, 3: 0}
other = 0
for y in range(144):
    for x in range(160):
        px = tuple(fb[x, y])
        found = False
        for k, v in DMG_COLORS.items():
            if px == v:
                counts[k] += 1
                found = True
                break
        if not found:
            other += 1

print(f'white={counts[0]} light={counts[1]} dark={counts[2]} darkest={counts[3]} other={other}')

for y in range(0, 32):
    row = ''
    for x in range(0, 160):
        r, g, b = fb[x, y]
        if (r, g, b) == DMG_COLORS[0]: row += ' '
        elif (r, g, b) == DMG_COLORS[1]: row += '.'
        elif (r, g, b) == DMG_COLORS[2]: row += '*'
        elif (r, g, b) == DMG_COLORS[3]: row += '#'
        else: row += '?'
    print(row)
pygame.quit()
