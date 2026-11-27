#!/usr/bin/env python3
"""Generate BaviTown (Map024.json) for SonTinhMZ.

48x39 daytime town using tileset ID 8 (ToB: Outside / fsm_Town01).
Features: grass field, rivers (E-W + branch), fountain, shop, inn, south gate, trees.

RMMZ map data is a flat int array of length W*H*6:
  Layer 0 (idx 0..WH)     : ground tiles
  Layer 1 (WH..2WH)       : ground overlay
  Layer 2 (2WH..3WH)      : object base
  Layer 3 (3WH..4WH)      : object top
  Layer 4 (4WH..5WH)      : shadow bitmask
  Layer 5 (5WH..6WH)      : region IDs

Tile ID encoding:
  0-255   B tiles
  256-511 C tiles
  512-767 D tiles
  768-1023 E tiles
  1536-2047 A5 tiles (non-autotile, 128 tiles)
  2048+     A1 water/waterfall autotiles (kind*48 + shape)
  2816+     A2 ground autotiles (kind*48 + shape)
  4352+     A3 roof autotiles (kind*48 + shape, 16 shape variants)
  5888+     A4 wall autotiles
"""
import json
import os

W, H = 48, 39
LAYERS = 6
OUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'Map024.json')

# ---- Tile ID constants (shape 0 = fully-surrounded interior, valid standalone) ----
B = lambda n: n                    # 0..255
C = lambda n: 256 + n              # 0..255 -> 256..511
D = lambda n: 512 + n
E = lambda n: 768 + n
A5 = lambda n: 1536 + n            # non-autotile single tiles
A1 = lambda kind, shape=0: 2048 + kind * 48 + shape
A2 = lambda kind, shape=0: 2816 + kind * 48 + shape
A3 = lambda kind, shape=0: 4352 + kind * 48 + shape
A4 = lambda kind, shape=0: 5888 + kind * 48 + shape

# ---- Feature palette (identified from Map012/Map013 analysis + A2/B PNG inspection) ----
# Ground autotiles (A2 kinds):
GRASS       = A2(0, 0)      # kind 0 = green grass (confirmed: dominant on existing maps)
DIRT_PATH   = A2(16, 0)     # kind 16 = top-row of A2 page 2 = autumn/fall ground
STONE_PATH  = A2(24, 0)     # kind 24 = bottom-row of A2 page 2 = stone tiles
WATER       = A1(0, 0)      # A1 kind 0 = still water (first autotile)

# Tree block (B page position: col 0-1, rows 13-15 -> B ids 104,105,112,113,120,121)
# Confirmed heavy usage in Map010/011/012/013. This is a 2-wide x 3-tall tree.
TREE_TL = B(104); TREE_TR = B(105)
TREE_ML = B(112); TREE_MR = B(113)
TREE_BL = B(120); TREE_BR = B(121)

# NOTE: We do NOT synthesize buildings from A3(0,0)/A4(0,0) anymore — those render
# as a single small interior tile, not a proper building facade. Instead we use a
# real 6x7 house STAMP extracted from Map012 (cols 6-11, rows 12-18), which has
# properly-computed autotile shape values for roof, walls, and ground apron.
_SRC_MAP = os.path.join(os.path.dirname(__file__), '..', 'data', 'Map012.json')
def _extract_stamp(x0, y0, w, h):
    """Extract a (w x h) region from Map012 across all 6 layers."""
    with open(_SRC_MAP) as f:
        src = json.load(f)
    sW = src['width']; sD = src['data']; sH = src['height']
    sz = sW * sH
    stamp = [[0]*(w*h) for _ in range(6)]
    for li in range(6):
        for dy in range(h):
            for dx in range(w):
                stamp[li][dy*w + dx] = sD[li*sz + (y0+dy)*sW + (x0+dx)]
    return stamp, w, h

# House stamp: 6 wide × 7 tall (includes ground apron row at bottom)
HOUSE_STAMP, HOUSE_W, HOUSE_H = _extract_stamp(6, 12, 6, 7)

# B-page signs — identified by inspection of fsm_Town01_B.png row 0:
#   col 0 = ITEM (skipped: B+0 is ambiguous with "empty" on non-ground layers)
#   col 1 = BAR, col 2 = Café, col 3 = INN
SHOP_SIGN = B(1)    # BAR sign (acts as our shop)
INN_SIGN  = B(3)    # INN sign

# Door — D-page top row has arched doorways (2 tiles tall)
# D+1 (top half), D+9 (bottom half). Stored as tuple (top, bottom).
DOOR_TOP = D(1)
DOOR_BOT = D(9)

# Fountain — D-page has a round stone well at approx cols 9-11, rows 14-15.
# 3-wide × 2-tall stone fountain.
FOUNTAIN = {
    (0,0): D(128+14*8+1), (0,1): D(128+14*8+2), (0,2): D(128+14*8+3),
    (1,0): D(128+15*8+1), (1,1): D(128+15*8+2), (1,2): D(128+15*8+3),
}

# Bridge — B-page has 4-wide horizontal bridge at approx cols 8-11, row 8.
BRIDGE = [B(128+8*8+0), B(128+8*8+1), B(128+8*8+2), B(128+8*8+3)]  # B+192..195

# Gate pillars (B page middle-right: stone arches/pillars approx cols 12-14 rows 6-9)
# Two-pillar gate flanking a path.
GATE_PILLAR_TOP = B(128 + 6*8 + 4)    # col 12, row 6
GATE_PILLAR_BOT = B(128 + 7*8 + 4)    # col 12, row 7

# ---- Initialize layers ----
def empty_layer():
    return [0] * (W * H)

layer0 = empty_layer()  # ground
layer1 = empty_layer()  # ground overlay
layer2 = empty_layer()  # object base
layer3 = empty_layer()  # object top
layer4 = empty_layer()  # shadow (computed roughly)
layer5 = empty_layer()  # region IDs (all 0)

def idx(x, y):
    return y * W + x

def in_bounds(x, y):
    return 0 <= x < W and 0 <= y < H

def fill_rect(layer, x0, y0, w, h, tile):
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            if in_bounds(x, y):
                layer[idx(x, y)] = tile

def paint_tree(x, y):
    """Place a 2x3 tree with base at (x,y) (bottom-left corner)."""
    # Tree base (layer 2 = walkable-behind)
    if in_bounds(x, y):   layer2[idx(x, y)]     = TREE_BL
    if in_bounds(x+1, y): layer2[idx(x+1, y)]   = TREE_BR
    # Tree mid (layer 3 = above player)
    if in_bounds(x, y-1):   layer3[idx(x, y-1)]   = TREE_ML
    if in_bounds(x+1, y-1): layer3[idx(x+1, y-1)] = TREE_MR
    # Tree top (layer 3)
    if in_bounds(x, y-2):   layer3[idx(x, y-2)]   = TREE_TL
    if in_bounds(x+1, y-2): layer3[idx(x+1, y-2)] = TREE_TR

def paint_building(x, y, sign_tile):
    """Stamp the 6x7 HOUSE_STAMP at (x, y) top-left, overlay a sign on layer 2."""
    stamps = [layer0, layer1, layer2, layer3, layer4, layer5]
    for li in range(6):
        for dy in range(HOUSE_H):
            for dx in range(HOUSE_W):
                tx, ty = x + dx, y + dy
                if in_bounds(tx, ty):
                    src = HOUSE_STAMP[li][dy*HOUSE_W + dx]
                    if src != 0 or li == 0:  # preserve layer 0 even if 0, overwrite other layers only if non-zero
                        stamps[li][idx(tx, ty)] = src
    # Overlay sign at center-top (row 1, col ~2 of the stamp) on layer 2
    sign_x = x + HOUSE_W // 2 - 1
    sign_y = y + 1
    if in_bounds(sign_x, sign_y):
        layer2[idx(sign_x, sign_y)] = sign_tile

def paint_fountain(cx, cy):
    """Place 3x2 stone well centered horizontally at (cx, cy) — top row at cy-1, bottom at cy."""
    for dy in range(2):
        for dx in range(3):
            tile = FOUNTAIN[(dy, dx)]
            x, y = cx - 1 + dx, cy - 1 + dy
            if in_bounds(x, y):
                layer2[idx(x, y)] = tile

def paint_bridge(x0, y, length=4):
    """Place a horizontal 4-wide bridge at (x0, y) on layer 2, covering cols x0..x0+3."""
    for i, tile in enumerate(BRIDGE[:length]):
        if in_bounds(x0 + i, y):
            layer2[idx(x0 + i, y)] = tile

def paint_gate(cx, cy):
    """2-pillar gate at center cx, spanning cols cx-2..cx+2 on ground row cy."""
    # Left pillar (2 tiles tall)
    if in_bounds(cx - 2, cy - 1): layer2[idx(cx - 2, cy - 1)] = GATE_PILLAR_TOP
    if in_bounds(cx - 2, cy):     layer2[idx(cx - 2, cy)]     = GATE_PILLAR_BOT
    # Right pillar
    if in_bounds(cx + 2, cy - 1): layer2[idx(cx + 2, cy - 1)] = GATE_PILLAR_TOP
    if in_bounds(cx + 2, cy):     layer2[idx(cx + 2, cy)]     = GATE_PILLAR_BOT

# ---- PAINT THE MAP ----

# 1. Grass everywhere (ground layer)
fill_rect(layer0, 0, 0, W, H, GRASS)

# 2. River: horizontal strip along bottom-mid area, rows 33-34 (2 tiles thin, so the
#    4-wide bridge can cover both water rows). Plus a narrow north branch.
fill_rect(layer0, 0, 33, W, 2, WATER)           # main E-W river (2 tiles tall)
fill_rect(layer0, 4, 22, 4, 11, WATER)          # north branch flowing down into main river

# 3. Main road (dirt path) running N-S down the middle (cols 22-25), layer 1
#    Road continues through where bridge will be, and past the gate to map edge.
fill_rect(layer1, 22, 0, 4, 33, DIRT_PATH)      # up to but not over river row
fill_rect(layer1, 22, 35, 4, 4, DIRT_PATH)      # south of river (past bridge)
# East-West street through town square (row 20-21, cols 8-40)
fill_rect(layer1, 10, 20, 30, 2, DIRT_PATH)

# 4. Town square at fountain — stone path (5x5 square centered on fountain)
fill_rect(layer1, 21, 18, 5, 5, STONE_PATH)

# 5. Fountain at center of town square (col 23, row 20)
paint_fountain(23, 20)

# 6. SHOP (left side): stamp a 6x7 house at (col 8, row 5) — overlays BAR sign
paint_building(8, 5, SHOP_SIGN)

# 7. INN (right side): stamp a 6x7 house at (col 30, row 7) — overlays INN sign
paint_building(30, 7, INN_SIGN)

# 8. BRIDGE — covers the river on both water rows (33 and 34) for cols 22-25
paint_bridge(22, 33, length=4)
paint_bridge(22, 34, length=4)

# 9. SOUTH GATE — just south of the bridge, so players enter town through the gate,
#    cross the bridge, and arrive in town. Place at row 36-37.
paint_gate(23, 37)

# 9. TREE BORDER — scattered trees around the perimeter (not on road/water/buildings)
def is_occupied(x, y):
    # Don't plant trees where other things are.
    if layer0[idx(x, y)] != GRASS:
        return True
    if layer1[idx(x, y)] != 0:
        return True
    if layer2[idx(x, y)] != 0:
        return True
    if layer3[idx(x, y)] != 0:
        return True
    return False

tree_positions = []
# North wall — pairs of trees
for x in range(2, W - 2, 5):
    tree_positions.append((x, 3))
# East side
for y in range(5, 30, 5):
    tree_positions.append((W - 3, y))
# Around shop (west side accents)
tree_positions += [(3, 8), (3, 13), (5, 16)]
# Around inn
tree_positions += [(38, 5), (40, 10), (39, 15)]
# Around fountain square (decorative)
tree_positions += [(17, 23), (29, 23), (19, 17), (28, 17)]

for (tx, ty) in tree_positions:
    # Only plant if the 2x3 footprint (and top clearance) is free
    footprint = [(tx, ty), (tx+1, ty), (tx, ty-1), (tx+1, ty-1), (tx, ty-2), (tx+1, ty-2)]
    if all(in_bounds(x, y) and not is_occupied(x, y) for x, y in footprint):
        paint_tree(tx, ty)

# ---- Pack map ----
data = layer0 + layer1 + layer2 + layer3 + layer4 + layer5
assert len(data) == W * H * LAYERS, f"data length {len(data)} != {W*H*LAYERS}"

map_obj = {
    "autoplayBgm": True,
    "autoplayBgs": False,
    "battleback1Name": "",
    "battleback2Name": "",
    "bgm": {"name": "Town1", "pan": 0, "pitch": 100, "volume": 90},
    "bgs": {"name": "", "pan": 0, "pitch": 100, "volume": 90},
    "disableDashing": False,
    "displayName": "BaviTown",
    "encounterList": [],
    "encounterStep": 30,
    "height": H,
    "note": "",
    "parallaxLoopX": False,
    "parallaxLoopY": False,
    "parallaxName": "",
    "parallaxShow": False,
    "parallaxSx": 0,
    "parallaxSy": 0,
    "scrollType": 0,
    "specifyBattleback": False,
    "tilesetId": 8,
    "width": W,
    "data": data,
    "events": [None],   # index 0 reserved; no events yet
}

with open(OUT, 'w') as f:
    json.dump(map_obj, f, separators=(',', ':'))
    # No trailing newline to match existing map files (they have \ No newline at end of file)

print(f"Wrote {OUT}")
print(f"  size: {W}x{H}, data length: {len(data)}")
print(f"  tilesetId: 8 (ToB: Outside / fsm_Town01)")
print(f"  features: shop, inn, fountain, south gate, river, tree border")
