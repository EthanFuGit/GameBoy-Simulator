# Task 06: PPU 渲染管线 — 背景、窗口、精灵 (Phase 3.2)

> 对应 DDD §5.5.2, §5.5.3, §5.5.5 (解决 P-06)
> 预估工期: 3 天

## 目标

实现 PPU 完整的逐像素渲染管线：背景图层、窗口图层和精灵图层的优先级合成。使用精确的 DMG 调色板 RGB 值。

## 前置依赖
- Task 05 (PPU 状态机)
- Task 03 (Memory 含 VRAM/OAM 访问)

## 任务清单

### 1. 调色板系统 (DDD §5.5.3)
- [ ] `DMG_COLORS[4]`: 精确 RGB 值 — (0xE0,0xF8,0xD0), (0x88,0xC0,0x70), (0x34,0x68,0x56), (0x08,0x18,0x20)
- [ ] `decode_palette(byte) -> list[int]`: 将 BGP/OBP0/OBP1 解码为 4 个颜色索引
  - Bit 1-0 → 颜色 0, Bit 3-2 → 颜色 1, Bit 5-4 → 颜色 2, Bit 7-6 → 颜色 3
- [ ] framebuffer: `numpy.zeros((160, 144, 3), dtype=np.uint8)`

### 2. 背景渲染 (`_render_bg_line`)
- [ ] 参数: SCY (0xFF42), SCX (0xFF43)
- [ ] Tilemap 地址: 0x9800 或 0x9C00 (由 BG Tile Map Area 决定)
- [ ] Tiledata 地址: 0x8000 或 0x8800 模式
  - **0x8800 模式**: tile index 作为有符号数 (0=0, 128=-128), 基址 0x9000
  - **0x8000 模式**: 无符号, 基址 0x8000
- [ ] 每个像素:
  - 计算 scrolled 坐标: y=(line+SCY)&0xFF, x=(px+SCX)&0xFF
  - 查 tilemap 获取 tile 编号
  - 从 tiledata 读 2 bytes (当前行)
  - 提取 2-bit 颜色编号: color_id = ((byte2>>bit)&1)<<1 | ((byte1>>bit)&1)
  - 写入 framebuffer[px, line] = DMG_COLORS[palette[color_id]]
- [ ] 同时填充 `bg_color_ids[160]` (用于精灵优先级判断)

### 3. 窗口渲染 (`_render_window_line`)
- [ ] 参数: WY (0xFF4A), WX (0xFF4B)
  - **注意**: WX 需偏移 -7 (写入 WX=7 表示窗口从 x=0 开始)
- [ ] 仅在 line >= WY 且 WX < 160 时渲染
- [ ] 使用独立的 window_line_counter (每渲染一行递增)
- [ ] Tilemap 选择: 0x9800 或 0x9C00 (由 Window Tile Map Area 决定)
- [ ] Tiledata 模式与背景相同
- [ ] 只渲染 WX 到屏幕右边缘的像素

### 4. 精灵渲染 (`_render_sprites_line`)
- [ ] 从 OAM Scan 阶段收集的 sprite_buffer 读取精灵列表
- [ ] **反向遍历** sprite_buffer (列表前面的精灵优先级更高)
- [ ] 精灵高度: 8 (LCD bit 2=0) 或 16 (LCD bit 2=1)
- [ ] Tile 地址: 始终在 0x8000-0x8FFF
  - 8×16 模式: tile_idx &= 0xFE (忽略最低位)
- [ ] X/Y 翻转: 根据 flags bit 5/6
- [ ] 透明度: color_id=0 不绘制
- [ ] **BG-over-OBJ 优先级** (DDD §5.5.5):
  - 精灵 flags bit 7 (priority) = 1 且 bg_color_ids[px] != 0 → 背景覆盖精灵
- [ ] 调色板选择: OBP0 (flags bit 4=0) 或 OBP1 (flags bit 4=1)

### 5. 完整渲染顺序 (`_render_scanline`)
```
1. 解码 BGP/OBP0/OBP1 调色板
2. 创建 bg_color_ids[160] 全为 0
3. 如果 bg_window_enabled:
   a. 渲染背景 (_render_bg_line)
   b. 如果 window_enabled: 渲染窗口 (_render_window_line)
4. 如果 obj_enabled: 渲染精灵 (_render_sprites_line)
```

## 验收标准
- [ ] dmg-acid2 测试 ROM 画面完全通过 (右上角图标正确)
- [ ] 背景滚动正确 (SCX/SCY 生效)
- [ ] 窗口从正确位置出现 (WX-7, WY)
- [ ] 精灵 X/Y 翻转正确
- [ ] 8×16 精灵模式正确
- [ ] BG-over-OBJ 优先级正确
- [ ] 透明度正确处理
- [ ] 每行最多 10 个精灵限制生效

## 注意事项
- WX < 7 时窗口部分在屏幕外，只渲染可见部分
- 0x8800 tiledata 模式下 tile_num 是有符号数
- Tile 数据是 2 bytes/行: byte1=低位, byte2=高位
- 精灵 OAM 中 X/Y 是屏幕坐标+偏移: Y-16, X-8
- 背景/窗口共用 tiledata 区域选择
- DMG 调色板中的颜色 0 是透明 (仅对于精灵)
