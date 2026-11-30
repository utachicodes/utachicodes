#!/usr/bin/env python3
"""Generate the pixel-art aquarium GIF used at the bottom of README.md.

Drawn on a small logical canvas (200x64) and scaled up with nearest-neighbour
so every pixel stays chunky. Water uses a 4x4 Bayer-dithered gradient with
moving caustics; the green grid is seeded from this repo's real git history.
"""

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "utachi-aquarium.gif"

W, H = 200, 64
SCALE = 4
FRAMES = 72
DURATION_MS = 65          # ~4.7s loop
CROSS_END = 54            # frame the shark exits left
REGROW_START = 55         # frame eaten commits start regrowing

# --------------------------------------------------------------------------- #
# Palette
# --------------------------------------------------------------------------- #
WATER = [(150, 226, 240), (96, 198, 220), (52, 160, 196), (28, 124, 166),
         (17, 92, 134), (11, 64, 101), (7, 44, 76), (5, 30, 55)]
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
SURFACE, SURFACE_HI = (150, 226, 240), (225, 250, 255)

SAND1, SAND2, SAND3 = (222, 190, 120), (205, 166, 98), (178, 138, 78)
KELP_D, KELP_M, KELP_L = (18, 72, 42), (34, 110, 58), (72, 158, 82)
CORAL1, CORAL2, CORAL3 = (214, 92, 110), (226, 132, 90), (160, 96, 180)

BUBBLE, BUBBLE_HI, BUBBLE_D = (200, 240, 255), (255, 255, 255), (130, 200, 230)

FISH = [
    ((240, 120, 40), (196, 72, 24), (255, 198, 96)),    # clownfish
    ((250, 210, 70), (214, 160, 40), (255, 240, 150)),  # yellow tang
    ((120, 200, 220), (70, 150, 180), (210, 245, 250)), # blue damsel
    ((232, 96, 140), (180, 56, 96), (255, 170, 200)),   # pink anthias
]

SH_OUT = (38, 50, 56)
SH_BACK, SH_TOP = (69, 90, 100), (55, 71, 79)
SH_SIDE, SH_BELLY = (120, 144, 156), (236, 239, 241)
SH_GILL, SH_EYE, SH_MOUTH = (84, 110, 122), (12, 16, 20), (22, 36, 42)
SH_TEETH = (255, 255, 255)

COMMIT = [(16, 72, 44), (0, 120, 56), (38, 178, 72), (64, 224, 104)]
EMPTY1, EMPTY2, GRID_LINE = (9, 52, 74), (11, 58, 80), (22, 84, 108)
FLASH = (210, 255, 220)

PALETTE = list(dict.fromkeys([
    *WATER, SURFACE, SURFACE_HI, SAND1, SAND2, SAND3,
    KELP_D, KELP_M, KELP_L, CORAL1, CORAL2, CORAL3,
    BUBBLE, BUBBLE_HI, BUBBLE_D, SH_OUT, SH_BACK, SH_TOP, SH_SIDE,
    SH_BELLY, SH_GILL, SH_EYE, SH_MOUTH, SH_TEETH,
    *COMMIT, EMPTY1, EMPTY2, GRID_LINE, FLASH,
    *[c for species in FISH for c in species], (0, 0, 0),
]))

# --------------------------------------------------------------------------- #
# Commit graph — one lit square per real commit
# --------------------------------------------------------------------------- #
COLS, ROWS = 24, 7
CELL, PITCH = 4, 5
GRID_X, GRID_Y = 40, 8
SHARK_SPEED = (W + 30 + 40) / CROSS_END


def commit_hashes():
    try:
        out = subprocess.check_output(
            ["git", "-C", str(ROOT), "log", "--reverse", "--format=%H"],
            text=True, stderr=subprocess.DEVNULL,
        )
        return [line.strip() for line in out.splitlines() if line.strip()]
    except Exception:
        return []


def build_cells(hashes):
    cells, used = {}, set()
    for i, sha in enumerate(hashes):
        seed = int(sha[:8], 16)
        col, row = seed % COLS, (seed // COLS + i * 3) % ROWS
        for k in range(COLS * ROWS):
            cc, rr = (col + k * 7) % COLS, (row + k * 3) % ROWS
            if (cc, rr) not in used:
                col, row = cc, rr
                break
        used.add((col, row))
        level = 1 + (seed >> 4) % 3
        if i >= len(hashes) - 6:
            level = 3
        cells[(col, row)] = level
    return cells


def shark_x(t):
    return W + 30 - t * SHARK_SPEED


def shark_y(t):
    # a slow swell plus a quicker ripple, so it rises and dips as it cruises
    return 15 + round(3.2 * math.sin(t * 0.13 + 0.5) + 1.3 * math.sin(t * 0.27))


def eat_frame(col):
    cx = GRID_X + col * PITCH + CELL // 2
    return max(0, min(CROSS_END, int((W + 30 + 4 - cx) / SHARK_SPEED)))


def eaten_rows(col):
    """Rows the shark's body passes through at the moment it reaches a column."""
    sy = shark_y(eat_frame(col))
    top, bottom = sy + 4, sy + 13
    return {row for row in range(ROWS)
            if top <= GRID_Y + row * PITCH + CELL / 2 <= bottom}


def regrow_frame(col):
    return REGROW_START + (COLS - 1 - col) * 0.65


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def fill_triangle(d, p0, p1, p2, color):
    pts = sorted([p0, p1, p2], key=lambda p: p[1])
    for y in range(int(pts[0][1]), int(pts[2][1]) + 1):
        xs = []
        for (xa, ya), (xb, yb) in ((pts[0], pts[1]), (pts[1], pts[2]), (pts[0], pts[2])):
            if ya != yb and min(ya, yb) <= y <= max(ya, yb):
                xs.append(xa + (xb - xa) * (y - ya) / (yb - ya))
        if len(xs) >= 2:
            d.line([(int(math.floor(min(xs))), y), (int(math.ceil(max(xs))), y)], fill=color)


# --------------------------------------------------------------------------- #
# Layers
# --------------------------------------------------------------------------- #
def draw_water(img, t):
    px = img.load()
    for y in range(3, H):
        for x in range(W):
            base = (y / (H - 1)) * (len(WATER) - 1) * 0.95
            caustic = 0.9 * math.sin(x * 0.055 + t * 0.07 + 1.3 * math.sin(y * 0.08)) * math.exp(-y / 26)
            idx = max(0, min(len(WATER) - 1, base + caustic))
            lo, hi = int(idx), min(int(idx) + 1, len(WATER) - 1)
            mix = idx - lo
            px[x, y] = WATER[hi] if (BAYER[y % 4][x % 4] / 16.0) < mix else WATER[lo]

    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W - 1, 2), fill=SURFACE)
    for x in range(W):
        wave = round(1.5 * math.sin(x * 0.13 + t * 0.18) + 0.7 * math.sin(x * 0.31 + t * 0.11))
        top = max(0, 2 + wave)
        d.line([(x, 0), (x, top)], fill=SURFACE_HI)
        d.point((x, top), fill=(255, 255, 255))
        if (x + int(t)) % 9 < 3 and top > 0:
            d.point((x, top - 1), fill=SURFACE)


def draw_sand(d):
    base = H - 6
    for x in range(W):
        y0 = base + round(math.sin(x * 0.09) * 1.2 + math.sin(x * 0.23) * 0.5)
        d.line([(x, y0), (x, H - 1)], fill=SAND1 if (x // 3) % 2 else SAND2)
        if x % 11 == 0:
            d.point((x, min(y0 + 2, H - 1)), fill=SAND3)
    for x, y in ((14, H - 3), (38, H - 4), (67, H - 2), (98, H - 4), (131, H - 3), (172, H - 2)):
        d.point((x, y), fill=SAND3)


KELPS = [(10, 13, 0.0), (25, 18, 1.4), (39, 11, 2.8), (56, 16, 0.7), (75, 13, 3.4),
         (93, 19, 1.9), (113, 12, 0.2), (133, 17, 2.5), (153, 14, 3.9), (175, 16, 1.1), (189, 11, 2.1)]
CORALS = [(18, 10, CORAL1), (70, 8, CORAL2), (126, 11, CORAL3), (166, 9, CORAL1)]


def draw_flora(d, t):
    for cx, height, color in CORALS:
        y0 = H - 7
        d.line([(cx, y0), (cx, y0 - height)], fill=color)
        d.line([(cx, y0 - height + 2), (cx - 3, y0 - height - 1)], fill=color)
        d.line([(cx, y0 - height + 3), (cx + 3, y0 - height)], fill=color)
        d.line([(cx - 3, y0 - height - 1), (cx - 4, y0 - height - 3)], fill=color)
        d.line([(cx + 3, y0 - height), (cx + 4, y0 - height - 2)], fill=color)

    for bx, height, phase in KELPS:
        sway = 2.0 * math.sin(t * 0.09 + phase)
        for i in range(height):
            yy = H - 7 - i
            xx = bx + round(sway * (i / height) ** 1.5)
            d.point((xx, yy), fill=KELP_M if i % 4 else KELP_D)
            if i > 2:
                d.point((xx + 1, yy), fill=KELP_D)
        for leaf_height in (4, 8, 11):
            if leaf_height >= height:
                continue
            yy = H - 7 - leaf_height
            xx = bx + round(sway * (leaf_height / height) ** 1.5)
            side = 1 if int(phase * 2) % 2 == 0 else -1
            for k in range(1, 4):
                d.point((xx + side * k, yy - k), fill=KELP_L if k == 3 else KELP_M)


def draw_commits(d, t, cells):
    d.rectangle((GRID_X - 2, GRID_Y - 2,
                 GRID_X + COLS * PITCH, GRID_Y + ROWS * PITCH), outline=GRID_LINE)
    for col in range(COLS):
        for row in range(ROWS):
            x, y = GRID_X + col * PITCH, GRID_Y + row * PITCH
            d.rectangle((x, y, x + CELL - 1, y + CELL - 1),
                        fill=EMPTY1 if (col + row) % 2 else EMPTY2)

    for (col, row), level in cells.items():
        x, y = GRID_X + col * PITCH, GRID_Y + row * PITCH
        color = COMMIT[level]
        if row in eaten_rows(col):
            ef, rf = eat_frame(col), regrow_frame(col)
            if ef <= t < REGROW_START:
                if t - ef < 3:
                    d.point((x + 1, y + 1), fill=FLASH)
                    d.point((x + 3, y), fill=(255, 255, 255))
                    d.point((x, y + 3), fill=FLASH)
                continue
            if REGROW_START <= t < rf:
                continue
            if rf <= t < rf + 2:
                color = FLASH
        d.rectangle((x, y, x + CELL - 1, y + CELL - 1), fill=color)
        d.point((x, y), fill=COMMIT[min(level + 1, 3)])
        d.point((x + 3, y + 3), fill=COMMIT[max(level - 1, 0)])


BUBBLES = [(16, 46, 0.30), (30, 40, 0.44), (43, 50, 0.24), (58, 43, 0.38),
           (74, 48, 0.33), (90, 41, 0.47), (107, 50, 0.27), (124, 45, 0.42),
           (142, 49, 0.31), (161, 44, 0.39), (183, 48, 0.35)]


def draw_bubbles(d, t):
    for bx, by, speed in BUBBLES:
        yy = int((by - t * speed) % (H - 12) + 3)
        xx = bx + round(math.sin(t * 0.25 + by) * 1.5)
        d.point((xx, yy), fill=BUBBLE)
        d.point((xx + 1, yy), fill=BUBBLE)
        d.point((xx, yy - 1), fill=BUBBLE_HI)
        d.point((xx + 1, yy + 1), fill=BUBBLE_D)


FISHES = [(8, 14, 0.62, 0), (62, 11, 0.48, 1), (128, 15, 0.55, 2),
          (178, 12, 0.50, 3), (30, 44, 0.58, 2), (84, 47, 0.66, 0),
          (140, 45, 0.52, 1), (108, 35, 0.44, 3)]


def draw_fish(d, t):
    for start_x, fy, speed, kind in FISHES:
        main, dark, light = FISH[kind]
        x = int((start_x + t * speed) % (W + 26)) - 13
        wiggle = (t // 3 + kind) % 2
        for dy, (a, b) in {0: (3, 6), 1: (1, 7), 2: (0, 7), 3: (1, 6), 4: (3, 5)}.items():
            for dx in range(a, b + 1):
                color = light if dy <= 1 else main
                if dx in (a, b):
                    color = dark
                d.point((x + dx, fy + dy), fill=color)
        fill_triangle(d, (x + 2, fy + 1), (x - 2, fy - 1 + wiggle * 3), (x + 2, fy + 3), dark)
        d.line([(x + 3, fy - 1), (x + 5, fy)], fill=light)
        d.point((x + 6, fy + 1), fill=(0, 0, 0))
        if kind in (0, 3):
            d.line([(x + 4, fy), (x + 4, fy + 3)], fill=light)


def draw_shark(d, t):
    sx, sy = int(shark_x(t)), shark_y(t)
    if sx < -36 or sx > W + 2:
        return
    wag = round(math.sin(t * 0.34))

    spans = {3: (12, 21), 4: (9, 24), 5: (6, 26), 6: (4, 28), 7: (2, 29),
             8: (1, 30), 9: (0, 30), 10: (0, 29), 11: (2, 28), 12: (4, 26),
             13: (7, 23), 14: (10, 20), 15: (12, 18), 16: (13, 16), 17: (14, 15)}
    for y, (a, b) in spans.items():
        for x in range(a, b + 1):
            if x in (a, b):
                color = SH_OUT
            elif y <= 4:
                color = SH_TOP
            elif y <= 8:
                color = SH_BACK
            elif y <= 12:
                color = SH_SIDE
            else:
                color = SH_BACK
            d.point((sx + x, sy + y), fill=color)
    # dorsal fin
    for y, (a, b) in {0: (16, 17), 1: (15, 18), 2: (14, 19)}.items():
        for x in range(a, b + 1):
            d.point((sx + x, sy + y), fill=SH_TOP if x == a else SH_OUT)
    # tail (two lobes with a notch, gently swaying)
    fill_triangle(d, (sx + 28, sy + 8), (sx + 34, sy + 3 + wag), (sx + 34, sy + 9 + wag), SH_BACK)
    fill_triangle(d, (sx + 28, sy + 11), (sx + 34, sy + 12 + wag), (sx + 34, sy + 18 + wag), SH_BACK)
    fill_triangle(d, (sx + 28, sy + 8), (sx + 31, sy + 7), (sx + 31, sy + 12), SH_SIDE)
    # fins
    fill_triangle(d, (sx + 12, sy + 11), (sx + 19, sy + 11), (sx + 15, sy + 16), SH_BACK)
    fill_triangle(d, (sx + 15, sy + 14), (sx + 19, sy + 14), (sx + 17, sy + 17), SH_OUT)
    # gills, eye, nostril
    for gx in (7, 9, 11, 13):
        d.line([(sx + gx, sy + 7), (sx + gx, sy + 9)], fill=SH_GILL)
    d.rectangle((sx + 5, sy + 7, sx + 6, sy + 8), fill=SH_EYE)
    d.point((sx + 5, sy + 7), fill=SH_TEETH)
    d.point((sx + 2, sy + 9), fill=SH_OUT)
    # chomping mouth
    if (t % 8) < 4:
        fill_triangle(d, (sx, sy + 10), (sx + 8, sy + 10), (sx + 2, sy + 14), SH_MOUTH)
        for tx, ty in ((2, 11), (4, 11), (6, 11), (3, 13)):
            d.point((sx + tx, sy + ty), fill=SH_TEETH)
    else:
        d.line([(sx, sy + 11), (sx + 8, sy + 11)], fill=SH_MOUTH)


def make_frame(t, cells):
    img = Image.new("RGB", (W, H))
    draw_water(img, t)
    d = ImageDraw.Draw(img)
    draw_commits(d, t, cells)
    draw_fish(d, t)
    draw_bubbles(d, t)
    draw_shark(d, t)
    draw_sand(d)
    draw_flora(d, t)
    return img.resize((W * SCALE, H * SCALE), Image.Resampling.NEAREST)


def main():
    cells = build_cells(commit_hashes())
    palette_img = Image.new("P", (1, 1))
    flat = [v for color in PALETTE for v in color]
    palette_img.putpalette(flat + [0, 0, 0] * (256 - len(PALETTE)))

    frames = [make_frame(t, cells).quantize(palette=palette_img, dither=Image.Dither.NONE)
              for t in range(FRAMES)]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(OUT, save_all=True, append_images=frames[1:],
                   duration=DURATION_MS, loop=0, optimize=True, disposal=2)
    print(f"wrote {OUT} ({len(frames)} frames, {len(cells)} commits, {OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
