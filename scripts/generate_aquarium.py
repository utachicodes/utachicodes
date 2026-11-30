#!/usr/bin/env python3
"""Generate the pixel-art aquarium GIF used at the bottom of README.md.

Everything is drawn on a tiny logical canvas (160x50) and scaled up with a
nearest-neighbour filter, so every "pixel" stays chunky and crisp.

The little green grid is seeded from this repo's real git history: each commit
gets one square, and the shark swims through and eats the middle rows.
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

W, H = 160, 50          # logical pixels
SCALE = 4               # each logical pixel becomes 4x4 screen pixels
FRAMES = 64
DURATION_MS = 70        # ~4.5s loop

CROSS_END = 46          # frame where the shark exits on the left
REGROW_START = 47       # frame where eaten commits start growing back

# --------------------------------------------------------------------------- #
# Palette (kept fixed so the GIF doesn't flicker between frames)
# --------------------------------------------------------------------------- #
SURFACE = (127, 216, 232)
SURFACE_HI = (198, 244, 250)
W1, W2, W3, W4 = (26, 127, 160), (18, 107, 138), (13, 86, 115), (10, 66, 92)
SHIMMER = (120, 205, 220)

SAND, SAND_D, PEBBLE = (217, 181, 107), (193, 154, 86), (150, 120, 70)
REED_D, REED_M, REED_L, CATTAIL = (27, 94, 32), (46, 125, 50), (76, 175, 80), (109, 76, 40)

BUBBLE, BUBBLE_HI = (179, 229, 252), (227, 242, 253)

FISHES = [
    ((245, 124, 0), (230, 81, 0)),      # orange
    ((253, 216, 53), (245, 166, 35)),   # yellow
    ((236, 64, 110), (200, 40, 80)),    # pink
]

SH_OUT, SH_BACK, SH_SIDE, SH_BELLY = (55, 71, 79), (96, 125, 139), (176, 190, 197), (236, 239, 241)
SH_EYE, SH_MOUTH, SH_TEETH, SH_GILL = (17, 17, 17), (26, 44, 51), (255, 255, 255), (69, 90, 100)

COMMIT = [(14, 68, 41), (0, 109, 50), (38, 166, 65), (57, 211, 83)]
COMMIT_EMPTY = (8, 52, 70)
COMMIT_FLASH = (183, 247, 194)

PALETTE = list(dict.fromkeys([
    SURFACE, SURFACE_HI, W1, W2, W3, W4, SHIMMER,
    SAND, SAND_D, PEBBLE, REED_D, REED_M, REED_L, CATTAIL,
    BUBBLE, BUBBLE_HI, SH_OUT, SH_BACK, SH_SIDE, SH_BELLY,
    SH_EYE, SH_MOUTH, SH_TEETH, SH_GILL, COMMIT_FLASH, COMMIT_EMPTY,
    *COMMIT, *[c for f in FISHES for c in f], (0, 0, 0),
]))

# --------------------------------------------------------------------------- #
# Commit graph: one lit square per real commit from `git log`
# --------------------------------------------------------------------------- #
COLS, ROWS = 22, 6
CELL, PITCH = 4, 5
GRID_X, GRID_Y = 25, 7
EATEN_ROWS = {2, 3, 4}              # rows the shark swims through

SHARK_SPEED = (W + 20 + 30) / CROSS_END


def commit_hashes():
    try:
        out = subprocess.check_output(
            ["git", "-C", str(ROOT), "log", "--reverse", "--format=%H"],
            text=True, stderr=subprocess.DEVNULL,
        )
        return [line.strip() for line in out.splitlines() if line.strip()]
    except Exception:
        return []  # still renders if git isn't available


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
        if i >= len(hashes) - 6:     # recent commits glow brighter
            level = 3
        cells[(col, row)] = level
    return cells


def shark_x(t):
    return W + 20 - t * SHARK_SPEED


def eat_frame(col):
    cx = GRID_X + col * PITCH + CELL // 2
    return max(0, min(CROSS_END, int((W + 20 + 4 - cx) / SHARK_SPEED)))


def regrow_frame(col):
    return REGROW_START + (COLS - 1 - col) * 0.6


# --------------------------------------------------------------------------- #
# Drawing helpers
# --------------------------------------------------------------------------- #
def fill_triangle(draw, p0, p1, p2, color):
    pts = sorted([p0, p1, p2], key=lambda p: p[1])
    for y in range(int(pts[0][1]), int(pts[2][1]) + 1):
        xs = []
        for (xa, ya), (xb, yb) in ((pts[0], pts[1]), (pts[1], pts[2]), (pts[0], pts[2])):
            if ya != yb and min(ya, yb) <= y <= max(ya, yb):
                xs.append(xa + (xb - xa) * (y - ya) / (yb - ya))
        if len(xs) >= 2:
            draw.line([(int(math.floor(min(xs))), y), (int(math.ceil(max(xs))), y)], fill=color)


def draw_water(d, t):
    for y, color in enumerate([SURFACE] * 4 + [W1] * 10 + [W2] * 12 + [W3] * 12 + [W4] * 12):
        d.line([(0, y), (W - 1, y)], fill=color)
    # wavy surface
    for x in range(W):
        wave = round(1.2 * math.sin(x * 0.18 + t * 0.22))
        d.point((x, 3 + wave), fill=SURFACE_HI)
        d.point((x, 2 + wave), fill=SURFACE)
    # drifting light shimmer
    for i in range(20):
        yy = 6 + (i * 7) % 38
        xx = (i * 29 + int(t * 1.6)) % (W + 16) - 8
        d.line([(xx, yy), (xx + 3, yy)], fill=SHIMMER)


def draw_sand(d, t):
    top = H - 5
    for x in range(W):
        y0 = top + round(math.sin(x * 0.12) * 0.8)
        d.line([(x, y0), (x, H - 1)], fill=SAND)
        if x % 11 == 0:
            d.point((x, y0 + 2), fill=SAND_D)
    for x, y in ((12, H - 3), (47, H - 4), (83, H - 2), (119, H - 4), (148, H - 3)):
        d.point((x, y), fill=PEBBLE)


REEDS = [(8, 11, 0.0), (19, 8, 1.7), (31, 13, 3.1), (44, 9, 0.6), (58, 12, 2.4),
         (72, 7, 4.0), (94, 14, 1.2), (110, 10, 2.9), (128, 12, 0.3), (147, 9, 3.7)]


def draw_reeds(d, t):
    for bx, height, phase in REEDS:
        sway = 1.5 * math.sin(t * 0.12 + phase)
        for i in range(height):
            ry = H - 6 - i
            rx = bx + round(sway * (i / height) ** 1.6)
            d.point((rx, ry), fill=REED_M if i % 3 else REED_D)
            if i > 1:
                d.point((rx + 1, ry), fill=REED_D)
        for lh in (3, 6):
            if lh >= height:
                continue
            ly = H - 6 - lh
            lx = bx + round(sway * (lh / height) ** 1.6)
            d.line([(lx, ly), (lx + 2, ly - 1)], fill=REED_L)
            d.line([(lx, ly), (lx - 2, ly - 1)], fill=REED_L)
        if height >= 11:
            tipx = bx + round(sway)
            d.rectangle((tipx, H - 6 - height - 2, tipx, H - 6 - height), fill=CATTAIL)


BUBBLES = [(14, 40, 0.28), (27, 34, 0.42), (39, 44, 0.22), (52, 38, 0.36),
           (67, 42, 0.3), (88, 36, 0.45), (103, 43, 0.25), (118, 39, 0.4), (139, 41, 0.33)]


def draw_bubbles(d, t):
    for bx, by, speed in BUBBLES:
        yy = (by - t * speed) % (H - 10) + 4
        xx = bx + round(math.sin(t * 0.3 + by) * 1.2)
        d.point((xx, int(yy)), fill=BUBBLE)
        d.point((xx + 1, int(yy)), fill=BUBBLE_HI)
        d.point((xx, int(yy) - 1), fill=BUBBLE_HI)


FISHES_POS = [(10, 12, 0.55, 0), (70, 10, 0.42, 1), (130, 14, 0.5, 2),
              (35, 38, 0.48, 1), (105, 40, 0.6, 0)]


def draw_fish(d, t):
    for start_x, fy, speed, kind in FISHES_POS:
        color, dark = FISHES[kind]
        x = int((start_x + t * speed) % (W + 24)) - 12
        wiggle = (t // 3) % 2
        d.rectangle((x + 2, fy, x + 5, fy + 3), fill=color)
        d.point((x + 3, fy - 1), fill=dark)
        d.point((x + 4, fy - 1), fill=dark)
        fill_triangle(d, (x + 2, fy + 1), (x - 1, fy - 1 + wiggle * 3), (x + 2, fy + 3), dark)
        d.point((x + 5, fy + 1), fill=SH_EYE)
        if kind == 1:
            d.point((x + 3, fy + 2), fill=dark)


def draw_commits(d, t, cells):
    # empty cells make the grid read as a commit graph even where there's no activity
    for col in range(COLS):
        for row in range(ROWS):
            x, y = GRID_X + col * PITCH, GRID_Y + row * PITCH
            d.rectangle((x, y, x + CELL - 1, y + CELL - 1), fill=COMMIT_EMPTY)
    for (col, row), level in cells.items():
        x0 = GRID_X + col * PITCH
        y0 = GRID_Y + row * PITCH
        color = COMMIT[level]
        if row in EATEN_ROWS:
            ef, rf = eat_frame(col), regrow_frame(col)
            if ef <= t < REGROW_START:
                if t - ef < 3:  # little "chomp" sparkle
                    cx, cy = x0 + 1, y0 + 1
                    d.point((cx, cy), fill=COMMIT_FLASH)
                    d.point((cx + 2, cy - 1), fill=(255, 255, 255))
                    d.point((cx - 1, cy + 2), fill=COMMIT_FLASH)
                continue
            if REGROW_START <= t < rf:
                continue
            if rf <= t < rf + 2:
                color = COMMIT_FLASH
        d.rectangle((x0, y0, x0 + CELL - 1, y0 + CELL - 1), fill=color)
        d.point((x0 + 1, y0 + 1), fill=COMMIT[min(level + 1, 3)])


def draw_shark(d, t):
    sx, sy = int(shark_x(t)), 15
    if sx < -28 or sx > W + 2:
        return
    spans = {3: (8, 18), 4: (5, 20), 5: (3, 21), 6: (1, 22), 7: (0, 22),
             8: (0, 21), 9: (2, 20), 10: (4, 18), 11: (7, 15)}
    for y, (a, b) in spans.items():
        for x in range(a, b + 1):
            if x in (a, b):
                color = SH_OUT
            elif y <= 5:
                color = SH_BACK
            elif y <= 7:
                color = SH_SIDE
            elif y <= 10:
                color = SH_BELLY
            else:
                color = SH_SIDE
            d.point((sx + x, sy + y), fill=color)
    for y, (a, b) in {0: (13, 13), 1: (12, 14), 2: (11, 15)}.items():
        for x in range(a, b + 1):
            d.point((sx + x, sy + y), fill=SH_BACK if x == a else SH_OUT)
    fill_triangle(d, (sx + 21, sy + 5), (sx + 26, sy + 0), (sx + 26, sy + 6), SH_BACK)
    fill_triangle(d, (sx + 21, sy + 9), (sx + 26, sy + 8), (sx + 26, sy + 13), SH_BACK)
    fill_triangle(d, (sx + 21, sy + 5), (sx + 24, sy + 4), (sx + 24, sy + 10), SH_SIDE)
    fill_triangle(d, (sx + 9, sy + 9), (sx + 14, sy + 9), (sx + 11, sy + 13), SH_SIDE)
    for gx in (6, 7, 8):
        d.line([(sx + gx, sy + 5), (sx + gx, sy + 7)], fill=SH_GILL)
    d.point((sx + 4, sy + 5), fill=SH_EYE)
    d.point((sx + 5, sy + 4), fill=SH_TEETH)
    if (t % 8) < 4:
        fill_triangle(d, (sx + 0, sy + 7), (sx + 6, sy + 7), (sx + 2, sy + 10), SH_MOUTH)
        d.point((sx + 2, sy + 8), fill=SH_TEETH)
        d.point((sx + 4, sy + 8), fill=SH_TEETH)
        d.point((sx + 3, sy + 9), fill=SH_TEETH)
    else:
        d.line([(sx + 0, sy + 8), (sx + 6, sy + 8)], fill=SH_MOUTH)


def make_frame(t, cells):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    draw_water(d, t)
    draw_commits(d, t, cells)
    draw_fish(d, t)
    draw_bubbles(d, t)
    draw_shark(d, t)
    draw_sand(d, t)
    draw_reeds(d, t)
    return img.resize((W * SCALE, H * SCALE), Image.Resampling.NEAREST)


def main():
    cells = build_cells(commit_hashes())
    palette_img = Image.new("P", (1, 1))
    flat = [v for color in PALETTE for v in color]
    palette_img.putpalette(flat + [0, 0, 0] * (256 - len(PALETTE)))

    frames = [make_frame(t, cells).quantize(palette=palette_img, dither=Image.Dither.NONE)
              for t in range(FRAMES)]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        OUT, save_all=True, append_images=frames[1:], duration=DURATION_MS,
        loop=0, optimize=True, disposal=2,
    )
    print(f"wrote {OUT} ({len(frames)} frames, {len(cells)} commits, {OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
