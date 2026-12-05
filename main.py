#!/usr/bin/env python3
"""Draw the Cutest Puppy.

A pure-standard-library program (zlib + struct only, no PIL, no network)
that procedurally draws one cute puppy portrait and writes it to
/output/entry.png.

The picture is painted entirely with code: a soft warm gradient sky, a
big-headed golden puppy with floppy ears, huge glossy eyes, a tiny nose,
blush cheeks, a little pink tongue and tiny paws. Everything is drawn
from shapes (ellipses, polygons, thick lines) on a 2x supersampled
canvas, then downsampled for smooth edges. The output is fully
deterministic: the same PNG bytes on every run.

Run:  python3 main.py
Writes: /output/entry.png  (768x768 PNG, well under 1 MiB)
"""

import math
import os
import struct
import zlib

# ------------------------------------------------------------------ canvas
W = H = 768            # final image size in pixels
SS = 2                 # supersampling factor for smooth edges
SW = SH = W * SS       # working canvas size

buf = bytearray(SW * SH * 3)


def _span(y, x0, x1, rgb):
    """Fill one opaque horizontal span of the working canvas."""
    if y < 0 or y >= SH:
        return
    if x0 < 0:
        x0 = 0
    if x1 >= SW:
        x1 = SW - 1
    if x1 < x0:
        return
    n = x1 - x0 + 1
    off = (y * SW + x0) * 3
    buf[off:off + n * 3] = rgb * n


def _set(xx, yy, r, g, b):
    off = (yy * SW + xx) * 3
    buf[off] = r
    buf[off + 1] = g
    buf[off + 2] = b


def _blend(xx, yy, r, g, b, a):
    """Alpha-blend one pixel (a in 0..1)."""
    off = (yy * SW + xx) * 3
    ia = 1.0 - a
    buf[off] = int(r * a + buf[off] * ia + 0.5)
    buf[off + 1] = int(g * a + buf[off + 1] * ia + 0.5)
    buf[off + 2] = int(b * a + buf[off + 2] * ia + 0.5)


# ------------------------------------------------------------------ shapes
def ellipse(cx, cy, rx, ry, color, rot=0.0, alpha=1.0):
    """Filled ellipse. Coordinates are in final-image space; rot in degrees."""
    rgb = bytes(color)
    cx2, cy2 = cx * SS, cy * SS
    rx2, ry2 = rx * SS, ry * SS
    if rot == 0.0 and alpha >= 1.0:
        # Fast path: per-row spans.
        y0 = max(0, int(math.floor(cy2 - ry2)))
        y1 = min(SH - 1, int(math.ceil(cy2 + ry2)))
        for yy in range(y0, y1 + 1):
            dy = (yy + 0.5 - cy2) / ry2
            if abs(dy) >= 1.0:
                continue
            dx = rx2 * math.sqrt(1.0 - dy * dy)
            _span(yy, int(math.ceil(cx2 - dx)), int(math.floor(cx2 + dx)), rgb)
        return
    # Rotated or translucent: per-pixel with a local-frame test.
    th = math.radians(rot)
    co, si = math.cos(th), math.sin(th)
    r = math.hypot(rx2, ry2)
    x0 = max(0, int(math.floor(cx2 - r)))
    x1 = min(SW - 1, int(math.ceil(cx2 + r)))
    y0 = max(0, int(math.floor(cy2 - r)))
    y1 = min(SH - 1, int(math.ceil(cy2 + r)))
    r0, g0, b0 = color
    irx, iry = 1.0 / rx2, 1.0 / ry2
    for yy in range(y0, y1 + 1):
        py = yy + 0.5 - cy2
        for xx in range(x0, x1 + 1):
            px = xx + 0.5 - cx2
            u = co * px + si * py
            v = -si * px + co * py
            if (u * irx) ** 2 + (v * iry) ** 2 <= 1.0:
                if alpha >= 1.0:
                    _set(xx, yy, r0, g0, b0)
                else:
                    _blend(xx, yy, r0, g0, b0, alpha)


def circle(cx, cy, r, color, alpha=1.0):
    ellipse(cx, cy, r, r, color, 0.0, alpha)


def glow(cx, cy, r, color, peak):
    """Soft radial glow: alpha falls from `peak` at the centre to 0 at r."""
    cx2, cy2, r2 = cx * SS, cy * SS, r * SS
    x0 = max(0, int(math.floor(cx2 - r2)))
    x1 = min(SW - 1, int(math.ceil(cx2 + r2)))
    y0 = max(0, int(math.floor(cy2 - r2)))
    y1 = min(SH - 1, int(math.ceil(cy2 + r2)))
    r0, g0, b0 = color
    for yy in range(y0, y1 + 1):
        py = (yy + 0.5 - cy2) / r2
        for xx in range(x0, x1 + 1):
            px = (xx + 0.5 - cx2) / r2
            d2 = px * px + py * py
            if d2 < 1.0:
                _blend(xx, yy, r0, g0, b0, peak * (1.0 - d2))


def polygon(points, color):
    """Filled polygon (scanline). Points are in final-image space."""
    pts = [(x * SS, y * SS) for x, y in points]
    rgb = bytes(color)
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(SH - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for yy in range(y0, y1 + 1):
        yc = yy + 0.5
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                t = (yc - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])), rgb)


def thick_line(x1, y1, x2, y2, w, color):
    """Line of width w (final-image space), round caps."""
    x1, y1, x2, y2 = x1 * SS, y1 * SS, x2 * SS, y2 * SS
    hw = w * SS / 2.0
    dx, dy = x2 - x1, y2 - y1
    seg2 = dx * dx + dy * dy
    x0 = max(0, int(math.floor(min(x1, x2) - hw)))
    x1b = min(SW - 1, int(math.ceil(max(x1, x2) + hw)))
    y0 = max(0, int(math.floor(min(y1, y2) - hw)))
    y1b = min(SH - 1, int(math.ceil(max(y1, y2) + hw)))
    r0, g0, b0 = color
    for yy in range(y0, y1b + 1):
        for xx in range(x0, x1b + 1):
            px, py = xx + 0.5 - x1, yy + 0.5 - y1
            if seg2 == 0:
                d2 = px * px + py * py
            else:
                t = (px * dx + py * dy) / seg2
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                qx, qy = px - t * dx, py - t * dy
                d2 = qx * qx + qy * qy
            if d2 <= hw * hw:
                _set(xx, yy, r0, g0, b0)


def arc(cx, cy, r, a0, a1, w, color):
    """Arc from angle a0 to a1 (degrees, y-down screen coords)."""
    steps = max(4, int(abs(a1 - a0) / 4) + 1)
    prev = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        p = (cx + r * math.cos(a), cy + r * math.sin(a))
        if prev is not None:
            thick_line(prev[0], prev[1], p[0], p[1], w, color)
        prev = p


def paw_print(cx, cy, s, color, alpha):
    """Tiny paw print: one pad plus three toes."""
    ellipse(cx, cy, 15 * s, 12 * s, color, alpha=alpha)
    for dx, dy, tr in ((-13, -15, 5.5), (0, -19, 5.5), (13, -15, 5.5)):
        circle(cx + dx * s, cy + dy * s, tr * s, color, alpha=alpha)


# ------------------------------------------------------------------ palette
CREAM = (250, 231, 196)     # muzzle, chest, paws
FUR = (233, 181, 112)       # golden puppy fur
FUR_DARK = (212, 156, 88)   # tuft, eyebrows
EAR = (158, 104, 60)        # floppy ears
EAR_INNER = (120, 76, 44)   # inner ear
PATCH = (178, 122, 72)      # eye patch
EYE_RING = (96, 62, 42)     # eye rim
EYE = (43, 28, 22)          # big dark eyes
NOSE = (62, 40, 32)         # nose
MOUTH = (96, 62, 42)        # mouth and toe lines
BLUSH = (245, 150, 148)     # cheek blush
TONGUE = (238, 128, 148)    # little tongue
TONGUE_LINE = (205, 95, 118)
BOW = (228, 92, 112)        # bow on the ear
BOW_DARK = (198, 68, 92)
WHITE = (255, 255, 255)
PAW_BG = (222, 170, 110)    # faint background paw prints


def draw():
    # Warm sky: cream melting into soft peach, top to bottom.
    top = (255, 238, 210)
    bot = (255, 213, 176)
    for yy in range(SH):
        t = yy / (SH - 1)
        r = int(top[0] + (bot[0] - top[0]) * t + 0.5)
        g = int(top[1] + (bot[1] - top[1]) * t + 0.5)
        b = int(top[2] + (bot[2] - top[2]) * t + 0.5)
        _span(yy, 0, SW - 1, bytes((r, g, b)))

    # Soft sun glow behind the puppy.
    glow(384, 340, 340, (255, 246, 214), 0.45)

    # Faint paw prints floating in the background.
    paw_print(92, 118, 1.0, PAW_BG, 0.30)
    paw_print(678, 122, 1.0, PAW_BG, 0.30)

    # Soft ground shadow.
    ellipse(384, 668, 215, 34, (196, 140, 92), alpha=0.30)

    # Body and cream chest.
    ellipse(384, 645, 175, 105, FUR)
    ellipse(384, 655, 105, 80, CREAM)

    # Tiny front paws with toe lines.
    ellipse(298, 700, 64, 32, CREAM)
    ellipse(470, 700, 64, 32, CREAM)
    for pcx in (298, 470):
        thick_line(pcx - 16, 688, pcx - 16, 708, 4, (200, 150, 100))
        thick_line(pcx + 16, 688, pcx + 16, 708, 4, (200, 150, 100))

    # Big round head.
    ellipse(384, 372, 216, 202, FUR)

    # Floppy ears overlapping the sides of the face, with inner ears.
    ellipse(186, 398, 66, 138, EAR, rot=16)
    ellipse(582, 398, 66, 138, EAR, rot=-16)
    ellipse(206, 408, 34, 96, EAR_INNER, rot=16)
    ellipse(562, 408, 34, 96, EAR_INNER, rot=-16)

    # (Head left clean on top: no tuft — spikes and bumps read as horns.)

    # Brown patch over the puppy's left eye.
    ellipse(472, 340, 82, 92, PATCH, rot=-14)

    # Cream muzzle.
    ellipse(384, 468, 122, 76, CREAM)

    # Huge glossy eyes with bright highlights.
    for ex in (300, 468):
        circle(ex, 348, 44, EYE_RING)
        circle(ex, 348, 37, EYE)
        circle(ex - 14, 332, 13, WHITE)
        circle(ex + 14, 362, 6, WHITE)

    # Gentle eyebrows.
    arc(300, 310, 55, 200, 340, 6, FUR_DARK)
    arc(468, 310, 55, 200, 340, 6, FUR_DARK)

    # Tiny dark nose, rounded, with a shine.
    polygon([(356, 424), (412, 424), (384, 458)], NOSE)
    circle(356, 424, 10, NOSE)
    circle(412, 424, 10, NOSE)
    circle(384, 458, 10, NOSE)
    ellipse(372, 432, 9, 5, WHITE, alpha=0.85)

    # Little "w" mouth.
    arc(360, 466, 25, 15, 165, 5, MOUTH)
    arc(408, 466, 25, 15, 165, 5, MOUTH)

    # Small pink tongue peeking out.
    ellipse(384, 508, 22, 26, TONGUE)
    thick_line(384, 492, 384, 524, 4, TONGUE_LINE)

    # Blush cheeks.
    ellipse(252, 448, 32, 19, BLUSH, alpha=0.50)
    ellipse(516, 448, 32, 19, BLUSH, alpha=0.50)

    # Little pink bow on the right ear.
    polygon([(578, 268), (540, 244), (540, 292)], BOW)
    polygon([(578, 268), (616, 244), (616, 292)], BOW)
    circle(578, 268, 10, BOW_DARK)


def downsample():
    """Average each 2x2 block of the working canvas into one output pixel."""
    out = bytearray(W * H * 3)
    for y in range(H):
        sy = y * SS
        for x in range(W):
            sx = x * SS
            o0 = (sy * SW + sx) * 3
            o1 = o0 + 3
            o2 = ((sy + 1) * SW + sx) * 3
            o3 = o2 + 3
            oo = (y * W + x) * 3
            out[oo] = (buf[o0] + buf[o1] + buf[o2] + buf[o3] + 2) // 4
            out[oo + 1] = (buf[o0 + 1] + buf[o1 + 1] + buf[o2 + 1] + buf[o3 + 1] + 2) // 4
            out[oo + 2] = (buf[o0 + 2] + buf[o1 + 2] + buf[o2 + 2] + buf[o3 + 2] + 2) // 4
    return out


def write_png(path, pixels):
    """Write RGB pixels as a PNG (filter 0 rows, zlib level 9)."""
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", comp)
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    write_png("/output/entry.png", downsample())


if __name__ == "__main__":
    main()
