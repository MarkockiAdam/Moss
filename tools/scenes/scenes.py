"""Moss's pixel scenes: hand-composed 16-colour pixel art, drawn in code, as films the app plays.

usage: python3 tools/scenes/scenes.py assets/scenes [--only night] [--preview DIR]

Each scene is laid down like a pixel artist works: a fixed 16-colour palette, skies in ordered
(Bayer 8×8) dither between neighbouring colours, silhouettes in two or three depths, then the
details placed by hand and a small loop of motion. Output is the film format of
assets/onboarding/intro.png (see assets/onboarding/README.md): row 0 holds the palette as RGB
bytes 0–47 and the play mode at byte 48 (0 back and forth, 1 loop); then each 400 × 225 frame as
palette index × 17, XORed with the frame before. Pure Python + Pillow, deterministic.
Project artwork (Moss), no third-party sources."""
import argparse, math, os, random, sys, json
from PIL import Image

W, H = 400, 225
TAU = math.tau

def _bayer(k):
    m = [[0]]
    for _ in range(k):
        s = len(m); n = [[0] * (2 * s) for _ in range(2 * s)]
        for y in range(s):
            for x in range(s):
                v = m[y][x] * 4
                n[y][x], n[y][x + s], n[y + s][x], n[y + s][x + s] = v, v + 2, v + 3, v + 1
        m = n
    return [[(v + 0.5) / (len(m) ** 2) for v in r] for r in m]
B = _bayer(3)

def hn(x, y, s=0):
    """Hash noise in 0..1, stable per (x, y, seed)."""
    h = (int(x) * 374761393 + int(y) * 668265263 + s * 1442695041) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    return ((h ^ (h >> 16)) & 0xffff) / 65535

def hx(s):
    s = s.lstrip('#'); return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))

class C:
    """A canvas of palette indices."""
    def __init__(s, c=0, p=None): s.p = bytearray(p) if p is not None else bytearray([c]) * (W * H)
    def copy(s): return C(p=s.p)
    def put(s, x, y, c):
        x, y = int(x), int(y)
        if 0 <= x < W and 0 <= y < H: s.p[y * W + x] = c
    def get(s, x, y):
        x, y = min(max(int(x), 0), W - 1), min(max(int(y), 0), H - 1); return s.p[y * W + x]
    def rect(s, x0, y0, x1, y1, c):
        for y in range(max(0, int(y0)), min(H, int(y1))):
            for x in range(max(0, int(x0)), min(W, int(x1))): s.p[y * W + x] = c
    def dot(s, x, y, c, t):
        """c where the dither threshold lets it through: t is the share of pixels that take it."""
        x, y = int(x), int(y)
        if 0 <= x < W and 0 <= y < H and t > B[y & 7][x & 7]: s.p[y * W + x] = c
    def ramp(s, x, y, cols, t):
        """A dithered step along `cols` at t (0..1)."""
        t = min(max(t, 0.), 1.) * (len(cols) - 1); i = int(t)
        if i >= len(cols) - 1: s.put(x, y, cols[-1]); return
        s.put(x, y, cols[i + 1] if t - i > B[int(y) & 7][int(x) & 7] else cols[i])
    def vgrad(s, y0, y1, cols, x0=0, x1=W):
        for y in range(max(0, y0), min(H, y1)):
            t = (y - y0) / max(1, y1 - y0 - 1)
            for x in range(x0, x1): s.ramp(x, y, cols, t)

def ridge(seed, base, comps):
    r = random.Random(seed); ph = [r.random() * TAU for _ in comps]
    return [base + sum(a * math.sin(TAU * x / wl + p) for (a, wl), p in zip(comps, ph)) for x in range(W)]

def fill_below(c, h, col, rim=None, shade=None, depth=30):
    """Ground under the line `h`; `shade` dithers in towards `depth` px below it."""
    for x in range(W):
        top = int(round(h[x]))
        for y in range(max(0, top), H):
            if shade is not None and y - top > 2: c.ramp(x, y, [col, shade], min(1., (y - top) / depth))
            else: c.p[y * W + x] = col
        if rim is not None: c.put(x, top, rim)

def disc(c, cx, cy, r, col, mask=None):
    for y in range(int(cy - r) - 1, int(cy + r) + 2):
        for x in range(int(cx - r) - 1, int(cx + r) + 2):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r and (mask is None or mask(x, y)): c.put(x, y, col)

def halo(c, cx, cy, r0, r1, col, s=0.6, mask=None):
    for y in range(int(cy - r1), int(cy + r1) + 1):
        for x in range(int(cx - r1), int(cx + r1) + 1):
            d = math.hypot(x - cx, y - cy)
            if r0 <= d < r1 and (mask is None or mask(x, y)): c.dot(x, y, col, s * (1 - (d - r0) / (r1 - r0)))

def blob(c, cx, cy, r, cols, squash=1., rough=0., seed=0, light=(-0.55, -0.7, 0.45)):
    """A shaded ball (foliage, stones), lit from the upper left, its edge roughened for leaves."""
    lx, ly, lz = light; ln = math.sqrt(lx * lx + ly * ly + lz * lz); lx, ly, lz = lx / ln, ly / ln, lz / ln
    ry = r * squash
    for y in range(int(cy - ry) - 2, int(cy + ry) + 3):
        for x in range(int(cx - r) - 2, int(cx + r) + 3):
            nx, ny = (x - cx) / r, (y - cy) / ry
            d = nx * nx + ny * ny + rough * (hn(x, y, seed) - 0.5)
            if d <= 1:
                nz = math.sqrt(max(0., 1 - min(1., nx * nx + ny * ny)))
                l = nx * lx + ny * ly + nz * lz
                c.ramp(x, y, cols, (l + 0.15) / 1.1)

def line(c, x0, y0, x1, y1, w0, w1, col):
    n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    for i in range(n + 1):
        t = i / n; disc(c, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, (w0 + (w1 - w0) * t) / 2, col)

def sprite(c, rows, x, y, m):
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch in m: c.put(x + i, y + j, m[ch])

def pine(c, x, base, h, dark, light, snow=None, trunk=None):
    """A fir in tiers: lit on its left, snow along each tier's edge."""
    n = max(3, h // 8)
    for y in range(int(base - h), int(base - 2)):
        rel = (y - (base - h)) / h
        tier = (rel * n) % 1
        hw = (0.6 + rel * h * 0.30) * (0.55 + 0.45 * tier)
        for xx in range(int(x - hw), int(x + hw) + 1):
            col = light if xx < x else dark
            if snow is not None and tier > 0.78 and abs(xx - x) > hw * 0.25: col = snow
            c.put(xx, y, col)
    if trunk is not None: c.rect(x - 1, base - 3, x + 1, base, trunk)

def cloud(c, cx, cy, w, h, top, bottom):
    for y in range(int(cy - h), int(cy + h) + 1):
        for x in range(int(cx - w), int(cx + w) + 1):
            d = ((x - cx) / w) ** 2 + ((y - cy) / h) ** 2 + 0.25 * (hn(x // 3, y, 9) - 0.5)
            if d <= 1: c.put(x, y, top if y < cy + h * 0.25 else bottom)

def tiled(f, n, y0, period, x0, m_shift=97):
    """Positions of a particle falling through stacked tiles of `period` px; loops in n frames."""
    y = (y0 + f * period / n) % period
    return [((x0 + m * m_shift) % W, y + m * period - period * 0.5) for m in range(int(H / period) + 2)]

# ---- the scenes

def sakura(N=48):
    pal = ['#fdf1ea', '#f8dfe3', '#efc6d4', '#9aa0c4', '#c3c7e0', '#f4f5fb', '#a9c991', '#86ad73',
           '#628b59', '#5b3c42', '#e48aa8', '#f3a9c0', '#fcd6e1', '#3f6148', '#c86f8f', '#fff8ef']
    c = C(); c.vgrad(0, 160, [2, 1, 0])
    halo(c, 112, 64, 13, 34, 15, 0.55); disc(c, 112, 64, 12, 15)
    # Fuji: concave slopes, the lit face to the sun
    for x in range(W):
        dx = max(0, abs(x - 160) - 5)
        top = 76 + 75 * (1 - math.exp(-dx / 70))
        cap = 90 + 3 * math.sin(x * 0.45) + 2 * math.sin(x * 1.3)
        for y in range(int(top), 160):
            if y < cap: c.ramp(x, y, [5, 4], 0. if x < 160 else 0.55)
            else: c.ramp(x, y, [4, 3], 0.25 if x < 160 else 0.85)
    far = ridge(1, 146, [(5, 180), (3, 70)]); fill_below(c, far, 6, shade=7, depth=40)
    r = random.Random(3)
    for x in (34, 62, 212, 236, 250):
        y = far[x] - 4; line(c, x, far[x] + 1, x, y, 2, 1, 9)
        for _ in range(3): blob(c, x + r.uniform(-4, 4), y - r.uniform(2, 6), r.uniform(4, 6), [14, 10, 11, 12], rough=0.5, seed=x)
    mid = ridge(2, 166, [(6, 220), (3, 90)]); fill_below(c, mid, 7, shade=8, depth=40)
    fore = ridge(3, 194, [(3, 160), (2, 60)]); fill_below(c, fore, 8, shade=13, depth=30)
    for _ in range(140):
        x = r.randrange(W); y = r.randrange(int(fore[x]) + 2, H)
        c.put(x, y, 7); c.put(x, y - 1, 7 if r.random() < 0.5 else 8)
    # the old cherry on the right
    line(c, 332, 226, 322, 150, 10, 6, 9)
    for b in [(322, 156, 290, 118, 5, 3), (324, 150, 356, 112, 5, 3), (322, 140, 318, 100, 4, 2), (300, 132, 268, 120, 3, 2), (340, 136, 378, 128, 3, 2)]:
        line(c, *b, 9)
    for (x, y, rr) in [(258, 106, 12), (300, 104, 22), (276, 118, 16), (334, 92, 24), (362, 112, 20), (316, 126, 18), (350, 132, 16), (384, 98, 16)]:
        blob(c, x, y, rr, [14, 10, 11, 12], rough=0.35, seed=x + y)
    for _ in range(160):
        x = r.randrange(236, W); y = r.randrange(198, H); c.put(x, y, r.choice([12, 11, 12, 15]))
    petals = [(int(W * (1 - r.random() ** 1.6)), r.uniform(0, 130), r.uniform(2, 5), r.random(), r.choice([1, 2]), r.choice([12, 12, 11, 15]), r.randrange(3)) for _ in range(46)]
    shapes = [[(0, 0), (1, 0)], [(0, 0), (0, 1)], [(0, 0), (1, 1)]]
    frames = []
    for f in range(N):
        d = c.copy()
        for i, (x0, y0, a, ph, k, col, s0) in enumerate(petals):
            sway = a * math.sin(TAU * (f / N * k + ph))
            for (x, y) in tiled(f, N, y0, 130, x0):
                for (ox, oy) in shapes[(f // 3 + s0) % 3]: d.put(x + sway + ox, y + oy, col)
        frames.append(d)
    return pal, frames, 1

def night(N=48):
    pal = ['#080c24', '#10183d', '#1c2656', '#2c3470', '#4a4486', '#f6e7a8', '#c9bf8a', '#ffffff',
           '#8f9ad0', '#161d42', '#0f1430', '#070a1a', '#e9f58a', '#8ea64a', '#f2b25c', '#3b4a8a']
    c = C(); c.vgrad(0, 170, [0, 1, 2, 3, 4])
    halo(c, 300, 46, 12, 40, 3, 0.5); halo(c, 300, 46, 12, 22, 4, 0.45)
    disc(c, 300, 46, 12, 5)
    for (dx, dy, rr) in [(-4, -3, 2), (3, 3, 2.2), (-1, 6, 1), (5, -5, 1.2), (-6, 3, 1)]: disc(c, 300 + dx, 46 + dy, rr, 6)
    for y in range(34, 59):
        for x in range(288, 313):
            if (x - 300) ** 2 + (y - 46) ** 2 <= 144 and (x - 300) / 12 > 0.55: c.dot(x, y, 6, 0.6)
    far = ridge(11, 150, [(9, 170), (4, 60)])
    r = random.Random(17)
    stars = []
    for _ in range(170):
        x = r.randrange(W); y = int(150 * r.random() ** 1.3)
        if math.hypot(x - 300, y - 46) < 22 or y >= far[x] - 2: continue
        stars.append((x, y, 0 if r.random() < 0.72 else (1 if r.random() < 0.85 else 2), r.random(), r.choice([1, 2, 3])))
    fill_below(c, far, 9, rim=15)
    near = ridge(12, 176, [(8, 240), (3, 80)]); fill_below(c, near, 10, rim=15)
    for x, h in [(28, 24), (40, 18), (51, 30), (63, 16), (346, 22), (358, 32), (371, 20), (386, 27)]:
        pine(c, x, near[x] + 2, h, 11, 11)
    # the cottage, its windows lit
    gx = 100; g = int(near[gx]) + 2
    c.rect(gx - 13, g - 14, gx + 14, g + 2, 11)
    for y in range(g - 26, g - 13):
        hw = (y - (g - 26)) * 1.3
        c.rect(gx - hw, y, gx + hw + 1, y + 1, 11)
    c.rect(gx + 6, g - 28, gx + 10, g - 18, 11)
    c.rect(gx - 8, g - 9, gx - 4, g - 4, 14); c.rect(gx + 4, g - 9, gx + 8, g - 4, 14)
    fore = ridge(13, 204, [(3, 150), (2, 50)]); fill_below(c, fore, 11)
    flies = [(r.uniform(20, 380), r.uniform(182, 214), r.uniform(4, 12), r.uniform(2, 6), r.choice([1, 2]), r.choice([1, 2]), r.random(), r.random(), r.choice([1, 2, 3]), r.random()) for _ in range(16)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for (x, y, kind, ph, k) in stars:
            s = math.sin(TAU * (t * k + ph))
            if kind == 0:
                if s > -0.5: d.put(x, y, 8)
            elif kind == 1: d.put(x, y, 7 if s > -0.3 else 8)
            else:
                d.put(x, y, 7)
                if s > -0.2:
                    for (ox, oy) in ((1, 0), (-1, 0), (0, 1), (0, -1)): d.put(x + ox, y + oy, 8 if s < 0.5 else 7)
                if s > 0.6:
                    for (ox, oy) in ((2, 0), (-2, 0), (0, 2), (0, -2)): d.put(x + ox, y + oy, 8)
        if 6 <= f <= 13:
            u = (f - 6) / 7; hx_, hy = 40 + u * 130, 18 + u * 38
            for i in range(12):
                x, y = hx_ - i * 1.7, hy - i * 0.5
                if y < far[int(min(max(x, 0), W - 1))] - 2: d.put(x, y, 7 if i < 3 else 8)
        for (cx, cy, ax, ay, k1, k2, p1, p2, k3, p3) in flies:
            x = cx + ax * math.sin(TAU * (t * k1 + p1)); y = cy + ay * math.sin(TAU * (t * k2 + p2))
            s = math.sin(TAU * (t * k3 + p3))
            if s > 0.1:
                for (ox, oy) in ((1, 0), (-1, 0), (0, 1), (0, -1)): d.put(x + ox, y + oy, 13)
                d.put(x, y, 12)
            elif s > -0.4: d.put(x, y, 13)
        frames.append(d)
    return pal, frames, 1

def shore(N=48):
    pal = ['#5d5296', '#a3628f', '#e07f80', '#f5a77e', '#fdd08f', '#fff0bf', '#2f6f7f', '#3f8f96',
           '#6db3ad', '#eef6ee', '#e9c89a', '#cfa577', '#a77d5b', '#3a2f45', '#574763', '#f7b6a0']
    HZ, SH = 118, 172
    c = C(); c.vgrad(0, HZ, [0, 1, 2, 3, 4])
    for (x, y, w, h, top, bot) in [(80, 34, 46, 3, 1, 2), (290, 26, 60, 4, 1, 2), (180, 58, 70, 3, 2, 15), (340, 72, 40, 3, 15, 3), (60, 86, 50, 2, 15, 3)]:
        cloud(c, x, y, w, h, top, bot)
    sky = lambda x, y: y < HZ
    halo(c, 200, HZ, 20, 44, 4, 0.6, sky); halo(c, 200, HZ, 20, 30, 5, 0.35, sky)
    disc(c, 200, HZ, 20, 5, sky)
    c.vgrad(HZ, SH + 8, [8, 7, 6])
    c.rect(0, HZ, W, HZ + 1, 4)
    r = random.Random(23)
    rocks = [(28, 192, 20, 0.7), (58, 200, 12, 0.7), (12, 172, 14, 0.8), (90, 206, 7, 0.7)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for y in range(HZ + 1, SH + 8):
            dep = (y - HZ) / (SH - HZ)
            sh = round(3 * math.sin(TAU * t + y * 0.3))
            seg = 3 + int(dep * 8)
            for x in range(W):
                if hn((x + sh) // seg, y, 5) > 0.82: d.put(x, y, 9 if dep > 0.8 else 8)
            w = 20 * (1 - 0.4 * dep) + 2
            sh2 = round(2 * math.sin(TAU * t * 2 + y * 0.5))
            for x in range(int(200 - w), int(200 + w)):
                if hn((x + sh2) // 2, y, 9) > 0.45 + 0.4 * abs(x - 200) / w: d.put(x, y, 5 if dep < 0.35 else 4)
        swash = 5 * math.sin(TAU * t)
        for x in range(W):
            ys = SH + 2 * math.sin(x / 60 + 1) + swash
            for y in range(int(ys), H):
                if y < ys + 2: col = 9
                elif y < SH + 10: col = 12
                else: col = None
                if col is not None: d.put(x, y, col)
                else: d.ramp(x, y, [11, 10], (y - SH - 10) / 30)
            if swash < 0: d.dot(x, SH + 6, 9, 0.35)
        for (x, y, rr, sq) in rocks: blob(d, x, y, rr, [13, 14], squash=sq, rough=0.2, seed=x)
        # the palm, its fronds stirring
        for i in range(40):
            s = i / 39; line(d, 360 - 22 * s ** 1.5, 226 - 106 * s, 360 - 22 * s ** 1.5, 226 - 106 * s, 5 - 2 * s, 5 - 2 * s, 13)
        for a0 in (-2.9, -2.3, -1.6, -0.9, -0.3, 0.3):
            a = a0 + 0.06 * math.sin(TAU * t + a0)
            L = 36
            for j in range(L):
                u = j / L; x = 338 + math.cos(a) * L * u; y = 120 + math.sin(a) * L * u + 16 * u * u
                d.put(x, y, 13); d.put(x, y + 1, 13)
                if j % 3 == 0 and j > 4: d.put(x, y + 2, 13); d.put(x, y + 3, 13) if u > 0.5 else None
        frames.append(d)
    return pal, frames, 1

def snow(N=48):
    pal = ['#3d4f86', '#5f74a8', '#8fa3cc', '#c3cfe6', '#f3f6fc', '#d4ddef', '#a9b8d6', '#24393f',
           '#3e5a57', '#5c4035', '#7d5a45', '#f7c66a', '#ffe7a8', '#9aa6bd', '#ffffff', '#6b7896']
    c = C(); c.vgrad(0, 140, [0, 1, 2, 3])
    rr = random.Random(5); ph = [rr.random() * TAU for _ in range(3)]
    for x in range(W):
        top = 118 - 30 * abs(math.sin(x / 48 + ph[0])) ** 0.8 * (0.65 + 0.35 * math.sin(x / 110 + ph[1]))
        for y in range(int(top), 140):
            cap = y - top < 6 + 2 * math.sin(x * 0.13)
            c.put(x, y, 5 if cap else 15)
    h1 = ridge(21, 140, [(7, 200), (3, 70)]); fill_below(c, h1, 6, rim=5)
    r = random.Random(9)
    for _ in range(26):
        x = r.randrange(W); pine(c, x, h1[x] + 3, r.randrange(9, 16), 8, 6)
    h2 = ridge(22, 160, [(6, 260), (3, 90)]); fill_below(c, h2, 5, rim=4)
    for _ in range(12):
        x = r.choice([r.randrange(0, 200), r.randrange(310, W)]); pine(c, x, h2[x] + 4, r.randrange(18, 30), 7, 8, snow=4, trunk=9)
    g = ridge(23, 184, [(3, 300), (2, 80)])
    for x in range(W):
        for y in range(int(g[x]), H): c.ramp(x, y, [4, 5], 0.45 * (math.sin(x / 37) + 1) / 2 + 0.1 * (y > 210))
    # the cabin
    c.rect(238, 160, 293, 187, 10)
    for y in range(162, 187, 4): c.rect(238, y, 293, y + 1, 9)
    c.rect(258, 172, 267, 187, 9)
    warm = lambda x, y: c.get(x, y) in (4, 5, 6)
    halo(c, 248, 171, 4, 18, 12, 0.4, warm); halo(c, 279, 171, 4, 18, 12, 0.4, warm)
    for (x0, y0) in ((243, 167), (274, 167)):
        c.rect(x0, y0, x0 + 11, y0 + 9, 11); c.rect(x0 + 5, y0, x0 + 6, y0 + 9, 9); c.rect(x0, y0 + 4, x0 + 11, y0 + 5, 9)
    c.rect(280, 138, 287, 156, 9); c.rect(279, 136, 288, 139, 4)
    for y in range(141, 163):
        hw = (y - 141) / 22 * 34
        c.rect(266 - hw, y, 266 + hw + 1, y + 1, 4 if y < 160 else 5)
    c.rect(231, 162, 301, 164, 9)
    for x in range(232, 300): c.dot(x, 164, 6, 0.5)
    pine(c, 22, 214, 72, 7, 8, snow=4, trunk=9); pine(c, 48, 206, 54, 7, 8, snow=4, trunk=9)
    pine(c, 382, 220, 84, 7, 8, snow=4, trunk=9); pine(c, 356, 212, 46, 7, 8, snow=4, trunk=9)
    far = [(r.randrange(W), r.uniform(0, 75), r.uniform(0.5, 1.5), r.random()) for _ in range(110)]
    near = [(r.randrange(W), r.uniform(0, 225), r.uniform(1.5, 3.5), r.random()) for _ in range(34)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for i in range(6):
            a = (t + i / 6) % 1
            x = 283 + a * 18 + 2 * math.sin(TAU * (a * 1.5 + i * 0.3)); y = 134 - a * 62; rad = 1.5 + a * 5
            for yy in range(int(y - rad), int(y + rad) + 1):
                for xx in range(int(x - rad), int(x + rad) + 1):
                    if (xx - x) ** 2 + (yy - y) ** 2 <= rad * rad: d.dot(xx, yy, 13, 0.8 * (1 - a) ** 0.7)
        for (x0, y0, a, ph) in far:
            for (x, y) in tiled(f, N, y0, 75, x0): d.put(x + a * math.sin(TAU * (t + ph)), y, 5)
        for (x0, y0, a, ph) in near:
            for (x, y) in tiled(f, N, y0, 225, x0, 131):
                x += a * math.sin(TAU * (t * 2 + ph))
                d.put(x, y, 14); d.put(x + 1, y, 14); d.put(x, y + 1, 14); d.put(x + 1, y + 1, 5)
        frames.append(d)
    return pal, frames, 1

def autumn(N=48):
    pal = ['#c7d3d0', '#e3dcc4', '#f3e6c6', '#8e3424', '#c2562e', '#e08a3a', '#eec05a', '#4a2c32',
           '#6d4441', '#9a6b4f', '#b98a5a', '#7a4d3a', '#a8a07a', '#8c8a6c', '#5b3b45', '#fff3d6']
    c = C(); c.vgrad(0, 180, [0, 1, 2])
    r = random.Random(31)
    for _ in range(16):
        x = r.randrange(W); c.rect(x, 40, x + r.choice([2, 3]), 182, 13)
    for _ in range(26): blob(c, r.randrange(W), r.uniform(20, 95), r.uniform(9, 16), [13, 12], rough=0.5, seed=r.randrange(999))
    for y in range(0, 180):
        for x in range(W):
            if (x - y * 0.6) % 92 < 20 and c.get(x, y) in (0, 1, 2, 12): c.dot(x, y, 15, 0.28)
    for x in range(W):
        for y in range(178, H):
            px_ = 200 + 22 * math.sin(y / 14); w = (y - 178) * 1.7 + 4
            if abs(x - px_) < w: c.ramp(x, y, [10, 9], 0.3 + 0.4 * hn(x // 2, y, 4)); continue
            v = hn(x // 2, y // 2, 3)
            c.put(x, y, 4 if v > 0.78 else 5 if v > 0.64 else 10 if v > 0.52 else 3 if v > 0.47 else 11)
    for (x, w) in ((58, 11), (150, 7), (292, 9), (364, 13)):
        for xx in range(x, x + w):
            col = 9 if xx < x + 2 else 7 if xx >= x + w - 2 else 8
            c.rect(xx, 0, xx + 1, 184 + (xx - x) % 2, col)
        line(c, x + w // 2, 80, x + w // 2 - 26, 40, 4, 2, 8); line(c, x + w // 2, 70, x + w // 2 + 24, 34, 4, 2, 8)
    for _ in range(36):
        blob(c, r.randrange(-10, W + 10), r.uniform(-10, 95), r.uniform(14, 30), [3, 4, 5, 6], rough=0.45, seed=r.randrange(999))
    leaves = [(r.randrange(W), r.uniform(0, 160), r.uniform(3, 7), r.random(), r.choice([4, 5, 6, 3, 5]), r.randrange(3)) for _ in range(44)]
    shapes = [[(0, 0), (1, 0), (1, 1)], [(0, 0), (0, 1), (1, 1)], [(0, 0), (1, 0), (0, 1), (1, 1)]]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for (x0, y0, a, ph, col, s0) in leaves:
            sway = a * math.sin(TAU * (t * 2 + ph))
            for (x, y) in tiled(f, N, y0, 160, x0):
                for (ox, oy) in shapes[(f // 2 + s0) % 3]: d.put(x + sway + ox, y + oy, col)
        frames.append(d)
    return pal, frames, 1

def dunes(N=48):
    pal = ['#3f3570', '#6a4c8a', '#b2668a', '#e68e7f', '#f6bd88', '#ffe2a6', '#f0c07e', '#d99a5e',
           '#b8723f', '#8a4f3a', '#5e3a45', '#7c4c5c', '#2c2238', '#fff3d0', '#c9835a', '#4d3a5e']
    HZ = 120
    c = C(); c.vgrad(0, HZ + 6, [0, 1, 2, 3, 4])
    halo(c, 285, 110, 15, 40, 4, 0.5); halo(c, 285, 110, 15, 26, 5, 0.35); disc(c, 285, 110, 15, 5)
    m = ridge(71, 110, [(6, 90), (3, 40)]); fill_below(c, m, 15)
    def dune(base, A, wl, seed, lit, shade, rip=None):
        rr = random.Random(seed); p = rr.random() * TAU
        h = [base - A * (1 - abs(math.sin(TAU * x / wl + p))) ** 1.5 for x in range(W + 1)]
        for x in range(W):
            for y in range(int(h[x]), H):
                xs = min(W - 1, max(0, int(x - (y - h[x]) * 0.7)))
                cc = lit if h[xs + 1] >= h[xs] else shade
                if rip is not None and cc == lit and int(y - h[x] + 3 * math.sin(x / 9)) % 6 == 0 and y > h[x] + 2: cc = rip
                c.put(x, y, cc)
        return h
    dune(126, 8, 140, 1, 11, 10)
    dune(144, 14, 160, 2, 14, 9)
    mid = dune(170, 18, 210, 3, 7, 8, rip=14)
    dune(205, 20, 260, 4, 6, 7, rip=7)
    cactus = ["..x....", "..x....", "..x..x.", "x.x..x.", "x.x..x.", "x.xxxx.", "xxx....", "..x....", "..x....", "..x....", "..x....", "..x...."]
    for (x, s) in ((80, 2), (330, 1)):
        base = int(mid[x]) - len(cactus) * s + 2
        for j, row in enumerate(cactus):
            for i, ch in enumerate(row):
                if ch == 'x': c.rect(x + i * s, base + j * s, x + i * s + s, base + j * s + s, 12)
    r = random.Random(41)
    stars = [(r.randrange(W), r.randrange(0, 46), r.random()) for _ in range(26)]
    up = ["x.....x", ".x...x.", "..xxx.."]; down = ["..xxx..", ".x...x.", "x.....x"]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for y in range(HZ - 12, HZ + 8):
            dx = round(1.0 * math.sin(TAU * t * 3 + y * 0.9))
            if dx: d.p[y * W:(y + 1) * W] = bytes(c.get(x - dx, y) for x in range(W))
        for (x, y, ph) in stars:
            if math.sin(TAU * (t * 2 + ph)) > -0.3: d.put(x, y, 13)
        hx_, hy = 190 + 60 * math.cos(TAU * t), 58 + 12 * math.sin(TAU * t)
        sprite(d, up if (f // 3) % 2 else down, int(hx_), int(hy), {'x': 12})
        frames.append(d)
    return pal, frames, 1

def rain(N=48):
    pal = ['#2a2430', '#3c3342', '#4f4252', '#5b4033', '#7c5a40', '#a07a52', '#3b4a63', '#566782',
           '#7b8ca6', '#b6c4d6', '#f2c46d', '#ffe6a8', '#a3483f', '#4f7a5c', '#4a6292', '#d9a14f']
    c = C(1)
    for y in range(H):
        for x in range(W): c.ramp(x, y, [0, 1, 2], 0.85 - math.hypot((x - 200) / 1.6, y - 100) / 190)
    # the window and the town beyond it
    X0, Y0, X1, Y1 = 122, 28, 278, 170
    c.rect(X0 - 6, Y0 - 6, X1 + 6, Y1 + 2, 3)
    c.vgrad(Y0, Y1, [6, 7, 8], X0, X1)
    r = random.Random(51)
    for layer, col, (lo, hi) in ((0, 7, (50, 100)), (1, 6, (24, 72))):
        x = X0
        while x < X1:
            w = r.randrange(10, 26); h = r.randrange(lo, hi)
            c.rect(x, Y1 - h, min(X1, x + w), Y1, col)
            if layer:
                for yy in range(Y1 - h + 4, Y1 - 3, 5):
                    for xx in range(x + 2, min(X1, x + w) - 2, 4):
                        if r.random() < 0.22: c.rect(xx, yy, xx + 1, yy + 2, r.choice([15, 10]))
            x += w + r.randrange(0, 4)
    c.rect(199, Y0, 202, Y1, 4); c.rect(X0, 98, X1, 101, 4)
    c.rect(X0 - 6, Y0 - 6, X1 + 6, Y0 - 5, 5); c.rect(X0 - 6, Y0 - 6, X0 - 5, Y1 + 2, 5)
    c.rect(X0 - 12, Y1 + 1, X1 + 12, Y1 + 8, 4); c.rect(X0 - 12, Y1 + 1, X1 + 12, Y1 + 2, 5)
    # the shelves
    for (sx0, sx1) in ((0, 104), (296, W)):
        c.rect(sx0, 0, sx1, 186, 0)
        top = 0
        for board in (36, 76, 116, 156):
            x = sx0 + 2
            while x < sx1 - 3:
                bw = r.randrange(3, 8); bh = r.randrange(board - top - 14, board - top - 3)
                if r.random() < 0.08: x += r.randrange(3, 8); continue
                col = r.choice([12, 13, 14, 15, 3, 5, 2, 12, 14])
                c.rect(x, board - bh, min(sx1 - 2, x + bw), board, col)
                if r.random() < 0.5: c.rect(x, board - bh + 3, min(sx1 - 2, x + bw), board - bh + 4, 15 if col != 15 else 3)
                c.rect(x + bw - 1, board - bh, x + bw, board, 0)
                x += bw
            c.rect(sx0, board, sx1, board + 3, 4); c.rect(sx0, board, sx1, board + 1, 5)
            top = board + 3
        c.rect(sx1 - 3 if sx0 == 0 else sx0, 0, sx1 if sx0 == 0 else sx0 + 3, 186, 3)
    # the desk, the lamp, a book, a mug
    c.rect(0, 186, W, H, 4); c.rect(0, 186, W, 188, 5)
    for y in range(200, H):
        for x in range(W): c.dot(x, y, 3, (y - 200) / 40)
    lit = lambda x, y: True
    halo(c, 300, 146, 8, 30, 15, 0.22)
    for y in range(186, 200):
        hw = 30 + (y - 186) * 1.5
        for x in range(int(300 - hw), int(300 + hw)): c.dot(x, y, 15, 0.45 * (1 - abs(x - 300) / hw))
    line(c, 318, 184, 304, 150, 2, 2, 3)
    c.rect(310, 183, 328, 187, 3); c.rect(310, 183, 328, 184, 5)
    for y in range(138, 152):
        hw = 5 + (y - 138) * 0.6
        c.rect(300 - hw, y, 300 + hw, y + 1, 10)
    c.rect(293, 151, 307, 153, 11)
    c.rect(150, 182, 198, 188, 9); c.rect(173, 181, 175, 188, 2)
    for y in (183, 185): c.rect(153, y, 170, y + 1, 8); c.rect(178, y, 195, y + 1, 8)
    c.rect(246, 175, 255, 187, 14); c.rect(246, 175, 255, 176, 9); c.rect(255, 178, 258, 184, 14)
    win = lambda x, y: X0 <= x < X1 and Y0 <= y < Y1 and not (199 <= x < 202) and not (98 <= y < 101)
    drops = [(r.randrange(X0, X1), r.uniform(0, 150), r.choice([8, 9])) for _ in range(110)]
    runs = [(r.randrange(X0 + 4, X1 - 4), r.random()) for _ in range(7)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for (x0, y0, col) in drops:
            y = (y0 + f * 150 * 3 / N) % 150
            for m in range(2):
                yy = Y0 - 10 + y + m * 150
                for i in range(4):
                    x, y2 = x0 - (yy + i) * 0.25 + 30, yy + i
                    if win(int(x), int(y2)): d.put(x, y2, col)
        for (x, off) in runs:
            y = Y0 + ((t + off) % 1) * (Y1 - Y0)
            for i in range(7):
                if win(x, int(y - i)): d.put(x, y - i, 8)
            for (ox, oy) in ((0, 0), (1, 0), (0, 1), (1, 1)):
                if win(x + ox, int(y + oy)): d.put(x + ox, y + oy, 9)
        for i in range(3):
            a = (t * 2 + i / 3) % 1
            x, y = 250 + 2 * math.sin(TAU * (a + i * 0.3)), 172 - a * 22
            d.dot(x, y, 9, 0.9 * (1 - a)); d.dot(x + 1, y, 9, 0.7 * (1 - a))
        frames.append(d)
    return pal, frames, 1

def lake(N=48):
    pal = ['#8d9cc8', '#c2acc8', '#efc0b6', '#fbdcc0', '#6e7aa6', '#8f98bf', '#e8ecf6', '#4f5d82',
           '#2f4a4a', '#426459', '#dfe2ec', '#5c78a6', '#8fa9cf', '#c8d3ea', '#3b4566', '#fff1d8']
    SH = 128
    c = C(); c.vgrad(0, SH, [0, 1, 2, 3])
    halo(c, 134, 98, 7, 22, 15, 0.55); disc(c, 134, 98, 7, 15)
    peaks = [(40, 64, 0.9), (112, 54, 1.0), (186, 46, 0.85), (262, 60, 1.05), (334, 50, 0.9), (398, 66, 1.0)]
    for x in range(W):
        best = min(peaks, key=lambda p: p[1] + abs(x - p[0]) * p[2])
        top = best[1] + abs(x - best[0]) * best[2] + 1.5 * math.sin(x * 0.9)
        for y in range(int(top), 122):
            lit = x < best[0]
            if y < best[1] + 13 + 3 * math.sin(x * 0.6): c.put(x, y, 6 if lit else 10)
            else: c.ramp(x, y, [5, 4] if lit else [4, 14], (y - top) / 60)
    near = ridge(41, 116, [(7, 150), (4, 60)]);
    for x in range(W):
        for y in range(int(near[x]), SH): c.put(x, y, 7)
    r = random.Random(61)
    x = 0
    while x < W:
        pine(c, x, SH + 1, r.randrange(7, 19), 8, 9); x += r.randrange(3, 7)
    c.rect(0, SH - 2, W, SH + 1, 8)
    tone = {0: 12, 1: 12, 2: 13, 3: 13, 15: 6, 4: 11, 5: 12, 6: 13, 7: 11, 8: 14, 9: 14, 10: 13, 14: 14, 11: 11, 12: 12, 13: 13}
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for y in range(SH + 1, H):
            amp = 0.5 + (y - SH) / 38
            dx = round(amp * math.sin(y * 0.45 + TAU * t))
            sy = 2 * SH - y
            for x in range(W):
                col = tone[c.get(x + dx, max(0, sy))]
                if y > 186 and (y - 186) / 39 * 0.6 > B[y & 7][x & 7]: col = 11 if col != 14 else 14
                d.p[y * W + x] = col
            sh = round(3 * math.sin(TAU * t + y * 0.2))
            for x in range(W):
                if hn((x + sh) // 6, y, 8) > 0.93: d.put(x, y, 13)
        for (x, y, rr) in ((40, 212, 22), (74, 220, 12)): blob(d, x, y, rr, [14, 7, 5], squash=0.55, rough=0.15, seed=x)
        for y in range(106, 142):
            for x in range(W):
                k = (0.3 + 0.22 * math.sin(TAU * (x / W * 2 - t))) * (1 - abs(y - 124) / 18)
                if k > 0: d.dot(x, y, 10, k)
        frames.append(d)
    return pal, frames, 1

def lavender(N=48):
    pal = ['#a9c8e6', '#cfe0ee', '#f7efcf', '#fff6d9', '#9fb3a0', '#7f9f86', '#5d7d66', '#c8b3e6',
           '#a58bd4', '#7d62b4', '#5a458a', '#9fb07a', '#7a8c5c', '#e8dcc4', '#b86a4f', '#2f2a22']
    HZ, VX, VY = 104, 200, 92
    c = C(); c.vgrad(0, HZ, [0, 1, 2])
    halo(c, 88, 58, 11, 26, 3, 0.5); disc(c, 88, 58, 11, 3)
    for (x, y, w, h) in ((250, 30, 34, 6), (330, 50, 22, 4), (150, 22, 20, 3)): cloud(c, x, y, w, h, 3, 1)
    hills = ridge(51, 98, [(4, 160), (2, 60)])
    for x in range(W):
        for y in range(int(hills[x]), HZ + 2): c.put(x, y, 4)
    c.rect(292, 88, 313, 100, 13);
    for y in range(78, 89):
        hw = (y - 78) * 1.2; c.rect(302 - hw, y, 303 + hw, y + 1, 14)
    c.rect(297, 92, 300, 95, 15); c.rect(305, 92, 308, 95, 15)
    blob(c, 324, 92, 8, [6, 5], rough=0.4, seed=1); blob(c, 333, 95, 6, [6, 5], rough=0.4, seed=2)
    for x in (268, 276, 282):
        for y in range(72, 100):
            hw = 2.6 * math.sin(math.pi * (y - 72) / 28) ** 0.8
            c.rect(x - hw, y, x + hw + 1, y + 1, 6 if y > 84 else 5)
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for y in range(HZ, H):
            dep = y - VY; n = (y - HZ) / (H - HZ)
            for x in range(W):
                u = (x - VX) / dep + 0.035 * math.sin(TAU * t + y * 0.15) * n * n
                s = u * 3.2; fr = s - math.floor(s)
                fr += 0.1 * (hn(x, y, 2) - 0.5) * n
                if fr < 0.6:
                    k = 1 - abs(fr - 0.3) / 0.3
                    d.ramp(x, y, [10, 9, 8, 7], 0.15 + 0.6 * k * (0.5 + 0.5 * n) + (1 - n) * 0.35)
                    if n > 0.5 and hn(x, y // 2, 6) > 0.9: d.put(x, y, 7)
                else: d.put(x, y, 12 if fr > 0.9 or fr < 0.64 else 11)
        bx, by = 150 + 90 * math.sin(TAU * t), 150 + 14 * math.sin(TAU * 2 * t)
        sprite(d, ["xx", "oo", "xx"] if True else [], int(bx), int(by), {'x': 3, 'o': 15})
        d.put(bx, by - 1, 1 if f % 2 else 2); d.put(bx + 1, by - 1, 2 if f % 2 else 1)
        wx, wy = 280 + 40 * math.cos(TAU * t), 130 + 10 * math.sin(TAU * 3 * t)
        sprite(d, ["x.x", ".o.", "x.x"] if f % 4 < 2 else [".x.", ".o.", ".x."], int(wx), int(wy), {'x': 3, 'o': 15})
        frames.append(d)
    return pal, frames, 1

def zen(N=96):
    pal = ['#1f4f4f', '#2c6b64', '#3f8a7a', '#6fb3a0', '#a9d6c4', '#8a8a80', '#b3b0a3', '#d6d2c2',
           '#4f7a3a', '#6fa04a', '#f0a6b8', '#e8562e', '#fbf3e6', '#2a2a2a', '#8fc06a', '#5e8f3c']
    CX, CY, RX, RY = 200, 112, 172, 94
    def inside(x, y):
        a = math.atan2(y - CY, x - CX)
        return abs((x - CX) / RX) ** 2.6 + abs((y - CY) / RY) ** 2.6 + 0.05 * math.sin(a * 7) < 1
    c = C(14)
    for y in range(H):
        for x in range(W):
            if hn(x // 3, y // 3, 1) > 0.74: c.put(x, y, 15)
            if inside(x, y):
                e = abs((x - CX) / RX) ** 2.6 + abs((y - CY) / RY) ** 2.6
                c.ramp(x, y, [2, 1, 0], (1 - e) * 1.5)
                v = math.sin(x * 0.09 + math.sin(y * 0.07) * 2) + math.sin(y * 0.11 + math.sin(x * 0.05) * 2)
                if 1.62 < v < 1.75: c.put(x, y, 2)
    r = random.Random(71)
    a = 0.
    while a < TAU:
        rx, ry = RX * 1.01, RY * 1.02
        k = (abs(math.cos(a)) ** 2.6 + abs(math.sin(a)) ** 2.6) ** (-1 / 2.6)
        blob(c, CX + rx * k * math.cos(a), CY + ry * k * math.sin(a), r.uniform(7, 13), [5, 6, 7], squash=0.8, rough=0.15, seed=int(a * 100))
        a += r.uniform(0.12, 0.2)
    pads = [(108, 70, 13), (292, 150, 15), (150, 160, 10), (320, 74, 11), (244, 92, 8), (78, 132, 9)]
    over = C(255)
    for i, (px_, py, pr) in enumerate(pads):
        na = r.uniform(0, TAU)
        for y in range(int(py - pr), int(py + pr) + 1):
            for x in range(int(px_ - pr), int(px_ + pr) + 1):
                d = math.hypot(x - px_, y - py)
                if d > pr: continue
                ang = math.atan2(y - py, x - px_)
                if abs((ang - na + math.pi) % TAU - math.pi) < 0.28 and d > 1: continue
                col = 8 if (d > pr - 1.2 and (x - px_) + (y - py) > 0) else 9
                if d > 2 and abs((ang * 7 / TAU * 1) % 1 - 0.5) < 0.05: col = 8
                over.put(x, y, col)
        if i in (1, 3):
            for (ox, oy) in ((-2, -1), (2, -1), (0, -3), (-1, 1), (1, 1)): disc(over, px_ - 3 + ox, py - 3 + oy, 1.6, 10)
            over.put(px_ - 3, py - 3, 12)
    fish = [(70, 38, 1, 0.0, [12, 11, 11, 12, 11, 11, 11, 11]), (54, 30, -1, 0.4, [11, 11, 12, 13, 11, 12, 11, 11]),
            (96, 50, 1, 0.55, [12, 12, 11, 12, 12, 12, 13, 12]), (40, 22, -1, 0.8, [11, 13, 11, 11, 12, 11, 11, 11])]
    centers = [(200, 112), (230, 104), (170, 118), (150, 96)]
    rad = [4.2, 4.6, 4.4, 3.8, 3.2, 2.5, 1.8, 1.2]
    rip = [(130, 104), (260, 128), (210, 70)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for (fx, fy, dirn, off, pat), (cx, cy) in zip(fish, centers):
            th0 = TAU * (t + off) * dirn
            pts = []
            for i in range(8):
                th = th0 - dirn * i * 0.08 * 70 / fx
                pts.append((cx + fx * math.cos(th), cy + fy * math.sin(th)))
            for i in reversed(range(8)): disc(d, pts[i][0], pts[i][1], rad[i], pat[i])
            tx, ty = pts[7]; px2, py2 = pts[6]
            nx, ny = tx - px2, ty - py2; L = math.hypot(nx, ny) or 1; nx, ny = nx / L, ny / L
            flap = math.sin(TAU * t * 12 + off * 9)
            for s in (-1, 1):
                d.put(tx + nx * 2 - ny * s * (1.5 + flap), ty + ny * 2 + nx * s * (1.5 + flap), pat[0])
            (hx_, hy), (sx, sy) = pts[0], pts[1]
            nx, ny = hx_ - sx, hy - sy; L = math.hypot(nx, ny) or 1; nx, ny = nx / L, ny / L
            for s in (-1, 1): d.put(sx - ny * s * 3.5, sy + nx * s * 3.5, 12)
        for k, (rx_, ry_) in enumerate(rip):
            a = (t * 3 + k / 3) % 1; R = 2 + a * 24
            for y in range(int(ry_ - R) - 1, int(ry_ + R) + 2):
                for x in range(int(rx_ - R * 1.4) - 1, int(rx_ + R * 1.4) + 2):
                    if abs(math.hypot((x - rx_) / 1.4, y - ry_) - R) < 0.6 and d.get(x, y) in (0, 1, 2):
                        d.dot(x, y, 4 if a < 0.35 else 3, 1.1 * (1 - a))
        for i, v in enumerate(over.p):
            if v != 255: d.p[i] = v
        frames.append(d)
    return pal, frames, 1

def aurora(N=48):
    pal = ['#03060f', '#07102a', '#0c1a3a', '#12284a', '#1f7a6a', '#2fbf8a', '#8af0b8', '#a04a9a',
           '#5a2f7a', '#ffffff', '#7f8fb8', '#dfe8f4', '#a8b8d4', '#6b7fa6', '#0a1322', '#1a2a3a']
    c = C(); c.vgrad(0, 172, [0, 1, 2, 3])
    far = ridge(61, 152, [(10, 120), (5, 50)])
    r = random.Random(81)
    stars = []
    for _ in range(160):
        x = r.randrange(W); y = int(150 * r.random() ** 1.2)
        if y < far[x] - 2: stars.append((x, y, r.random() < 0.2, r.random()))
    for (x, y, big, ph) in stars: c.put(x, y, 9 if big else 10)
    for x in range(W):
        for y in range(int(far[x]), H): c.put(x, y, 15 if y - far[x] > 3 else 13)
    g = ridge(62, 180, [(5, 240), (3, 90)])
    for x in range(W):
        for y in range(int(g[x]), H): c.ramp(x, y, [11, 12, 13], (y - g[x]) / 40)
    for _ in range(9):
        x0 = r.randrange(W)
        for _ in range(r.randrange(2, 6)):
            x = x0 + r.randrange(-14, 14); pine(c, x, g[min(max(x, 0), W - 1)] + 4, r.randrange(12, 40), 14, 14)
    curtains = [(92, 16, 1.0, 0.3, 38, True), (64, 10, 1.6, 2.1, 26, False)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for x in range(W):
            ray = 0.45 + 0.3 * math.sin(TAU * x / 9.1 + 1.3 * math.sin(TAU * (x / W * 2 + t))) + 0.2 * math.sin(TAU * x / 23.7 - TAU * t)
            for (base, A, k1, ph, hgt, mag) in curtains:
                yb = base + A * math.sin(TAU * x / W * k1 + ph + TAU * t) + 4 * math.sin(TAU * x / W * k1 * 3.1 + ph * 2 - TAU * t * 2)
                for dd in range(hgt):
                    y = int(yb) - dd
                    if y < 0 or y >= far[x] - 1: continue
                    I = ray * math.exp(-dd / (hgt * 0.45)) * (1.3 if dd < 2 else 1.)
                    lvl = I * 3.2 + (B[y & 7][x & 7] - 0.5) * 0.9
                    if lvl > 2.5: d.put(x, y, 6)
                    elif lvl > 1.6: d.put(x, y, 5)
                    elif lvl > 0.9: d.put(x, y, 4)
                    elif mag and dd > hgt * 0.5: d.dot(x, y, 8, 0.5 * I / 0.3)
        for (x, y, big, ph) in stars:
            if big and d.get(x, y) in (0, 1, 2, 3, 9, 10): d.put(x, y, 9 if math.sin(TAU * (t * 2 + ph)) > -0.4 else 10)
        frames.append(d)
    return pal, frames, 1

SCENES = {'sakura': sakura, 'night': night, 'shore': shore, 'snow': snow, 'autumn': autumn, 'dunes': dunes,
          'rain': rain, 'lake': lake, 'lavender': lavender, 'zen': zen, 'aurora': aurora}

def encode(pal, frames, mode, path):
    assert len(pal) == 16
    head = bytearray(W)
    for i, s in enumerate(pal): head[i * 3:i * 3 + 3] = bytes(hx(s))
    head[48] = mode
    out = bytearray(head); prev = bytearray(W * H)
    for f in frames:
        assert max(f.p) < 16
        out += bytes(((a ^ b) * 17) for a, b in zip(f.p, prev)); prev = f.p
    Image.frombytes('L', (W, 1 + len(frames) * H), bytes(out)).save(path, optimize=True)

def preview(name, pal, frames, out):
    flat = [v for s in pal for v in hx(s)]
    ims = []
    for f in frames:
        im = Image.frombytes('P', (W, H), bytes(f.p)); im.putpalette(flat); ims.append(im)
    ims[0].save(os.path.join(out, name + '.gif'), save_all=True, append_images=ims[1:], duration=83, loop=0, disposal=1)
    ims[0].convert('RGB').resize((W * 2, H * 2), Image.NEAREST).save(os.path.join(out, name + '.png'))

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('out'); ap.add_argument('--only', action='append'); ap.add_argument('--preview')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.preview: os.makedirs(a.preview, exist_ok=True)
    for name, fn in SCENES.items():
        if a.only and name not in a.only: continue
        pal, frames, mode = fn()
        path = os.path.join(a.out, name + '.png')
        encode(pal, frames, mode, path)
        changed = sum(sum(1 for x, y in zip(frames[i].p, frames[i - 1].p) if x != y) for i in range(1, len(frames))) // max(1, len(frames) - 1)
        print(json.dumps({'scene': name, 'frames': len(frames), 'bytes': os.path.getsize(path), 'changed_per_frame': changed}))
        if a.preview: preview(name, pal, frames, a.preview)
