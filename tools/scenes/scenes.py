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

# ---- the cities

CLEAR = 255

def layer():
    """A canvas to draw over a scene's moving parts: CLEAR where it lets them show."""
    return C(CLEAR)

def over(d, fg):
    """`fg`'s drawn pixels on `d`."""
    idx = getattr(fg, 'idx', None)
    if idx is None: idx = fg.idx = [i for i, v in enumerate(fg.p) if v != CLEAR]
    p, q = d.p, fg.p
    for i in idx: p[i] = q[i]

def lit_windows(c, x0, y0, x1, y1, r, cols, share, sx=3, sy=4, w=1, h=2):
    for y in range(int(y0), int(y1) - h + 1, sy):
        for x in range(int(x0), int(x1) - w + 1, sx):
            if r.random() < share: c.rect(x, y, x + w, y + h, r.choice(cols))

def shaded(c, x0, y0, x1, y1, cols, lo=0.15, hi=0.85):
    """A wall lit from the left: `cols` from light to dark across it."""
    for y in range(int(y0), int(y1)):
        for x in range(int(x0), int(x1)):
            c.ramp(x, y, cols, lo + (hi - lo) * (x - x0) / max(1, x1 - x0 - 1))

def periodic(x, comps):
    """Noise in -1..1 that repeats every W px across: integer frequencies only, so it can slide without a seam."""
    return sum(a * math.sin(TAU * (k * x / W) + p) for a, k, p in comps) / sum(a for a, _, _ in comps)

def krakow(N=48):
    """Kraków's Main Square on a winter evening: St Mary's two unequal towers, the Cloth Hall's
    arcades lit, lamps, snow falling and pigeons wheeling over the square."""
    pal = ['#27264a', '#433a68', '#7d5a80', '#d99a7e', '#4e2427', '#82362f', '#b25440', '#e6d3ae',
           '#b09c80', '#25222f', '#55806f', '#ffd27a', '#f0a24c', '#f3f0f6', '#a7a5c4', '#fff3c8']
    c = C(); c.vgrad(0, 168, [0, 1, 2, 3])
    r = random.Random(81)
    for _ in range(40):
        x, y = r.randrange(W), int(70 * r.random() ** 1.5)
        c.put(x, y, 14)
    # the old town's roofs beyond the square
    x = 0
    while x < W:
        w = r.randrange(14, 32); h = r.randrange(142, 158)
        c.rect(x, h, x + w, 192, 9)
        for k in range(1, min(8, w // 2)): c.rect(x + k, h - k, x + w - k, h - k + 1, 9)
        if r.random() < 0.6: c.rect(x + w // 2 + 2, h - 11, x + w // 2 + 4, h - 4, 9)
        lit_windows(c, x + 2, h + 4, x + w - 2, 186, r, [12, 11], 0.12, 4, 6, 1, 2)
        x += w
    # St Mary's: the nave and the gable between the towers
    shaded(c, 50, 100, 98, 192, [6, 5, 4])
    for y in range(84, 101):
        hw = (y - 84) * 1.45
        for xx in range(int(74 - hw), int(74 + hw) + 1): c.ramp(xx, y, [6, 5, 4], 0.15 + 0.7 * (xx - 50) / 48)
    for y in range(108, 152):
        hw = 10 * min(1., ((y - 106) / 14) ** 0.55)
        for xx in range(int(74 - hw), int(74 + hw) + 1): c.put(xx, y, 12 if hn(xx, y, 4) > 0.18 else 11)
    for xx in (69, 74, 79): c.rect(xx, 116, xx + 1, 152, 4)
    c.rect(64, 132, 85, 133, 4)
    for y in range(164, 192):
        hw = 7 * min(1., ((y - 162) / 6) ** 0.5)
        c.rect(74 - hw, y, 74 + hw + 1, y + 1, 9)
    # the tall north tower with its spire, eight turrets and gilded crown
    shaded(c, 22, 44, 50, 192, [6, 5, 4])
    for y in range(52, 192, 6):
        for xx in range(22, 50):
            if hn(xx, y, 3) < 0.35: c.put(xx, y, 4)
    c.rect(22, 44, 50, 47, 7); c.rect(22, 46, 50, 47, 8)
    for y in range(10, 44):
        hw = 12.5 * (y - 8) / 36
        for xx in range(int(36 - hw), int(36 + hw) + 1): c.put(xx, y, 10 if xx < 36 else 9)
    for (tx, top) in ((23, 28), (49, 28), (29, 33), (43, 33)):
        for y in range(top, 44):
            hw = 2.2 * (y - top) / (44 - top)
            for xx in range(int(tx - hw), int(tx + hw) + 1): c.put(xx, y, 10 if xx <= tx else 9)
        c.put(tx, top - 1, 15)
    c.rect(31, 19, 42, 22, 11); c.rect(31, 21, 42, 22, 12)
    for xx in range(31, 42, 2): c.put(xx, 18, 15)
    disc(c, 36, 8, 1.6, 15); c.rect(36, 2, 37, 7, 11); c.rect(34, 4, 39, 5, 11)
    c.rect(32, 56, 40, 66, 9); c.rect(33, 57, 39, 65, 11); c.rect(36, 57, 37, 65, 4)   # the trumpeter's window
    for (wx, wy) in ((27, 84), (41, 84), (27, 118), (41, 118), (34, 150)):
        c.rect(wx, wy, wx + 3, wy + 10, 9); c.put(wx + 1, wy - 1, 9)
    # the short south tower with its Renaissance dome and lantern
    shaded(c, 96, 74, 122, 192, [6, 5, 4])
    c.rect(96, 72, 122, 75, 7); c.rect(96, 74, 122, 75, 8)
    c.rect(100, 66, 118, 72, 9); c.rect(100, 66, 109, 72, 10)
    for y in range(57, 67):
        hw = 9 * math.sqrt(max(0., 1 - ((66 - y) / 9.5) ** 2))
        for xx in range(int(109 - hw), int(109 + hw) + 1): c.put(xx, y, 10 if xx < 109 else 9)
    c.rect(106, 49, 112, 57, 9); c.rect(107, 50, 109, 56, 11)
    for y in range(45, 50):
        hw = 3 * math.sqrt(max(0., 1 - ((49 - y) / 4.) ** 2)); c.rect(109 - hw, y, 109 + hw + 1, y + 1, 10)
    c.rect(109, 38, 110, 45, 11); disc(c, 109.5, 38, 1.2, 15)
    for (wx, wy) in ((101, 96), (113, 96), (107, 130)): c.rect(wx, wy, wx + 3, wy + 10, 9)
    # the Cloth Hall: arcades, a row of windows, its attic parapet of scallops and masks
    X0, X1 = 168, 398
    for y in range(130, 192):
        for xx in range(X0, X1): c.ramp(xx, y, [7, 8], 0.1 + 0.8 * (y - 130) / 62)
    c.rect(X0, 130, X1, 132, 8)
    for xx in range(X0 + 2, X1 - 6, 10):
        disc(c, xx + 4, 124, 4, 7, mask=lambda a, b: b <= 124)
        c.rect(xx, 124, xx + 9, 130, 7); c.put(xx + 4, 126, 8); c.put(xx + 4, 127, 8)
    for xx in range(X0 + 4, X1, 32): c.rect(xx, 110, xx + 1, 121, 8); c.put(xx, 109, 15)
    for xx in range(X0 + 8, X1 - 6, 16):
        c.rect(xx, 140, xx + 4, 152, 9); c.rect(xx + 1, 141, xx + 3, 151, 12)
    for xx in range(X0 + 3, X1 - 12, 16):
        if 268 < xx + 6 < 296: continue
        disc(c, xx + 6, 168, 6, 9, mask=lambda a, b: b <= 168); c.rect(xx, 168, xx + 13, 192, 9)
        c.rect(xx + 2, 172, xx + 11, 192, 12); c.rect(xx + 2, 172, xx + 11, 174, 11)
    disc(c, 282, 160, 11, 9, mask=lambda a, b: b <= 160); c.rect(271, 160, 294, 192, 9)
    c.rect(274, 164, 291, 192, 12); c.rect(274, 164, 291, 167, 11)
    # the square, snow on its cobbles
    c.vgrad(190, H, [14, 13])
    for y in range(190, H):
        for xx in range(W):
            if hn(xx // 3, y, 8) < 0.06: c.put(xx, y, 14)
    lamps = [132, 150, 222, 330, 386]
    for lx in lamps:
        for y in range(193, 206):
            hw = 16 * (1 - (y - 193) / 13) ** 0.5 + 4
            for xx in range(int(lx - hw), int(lx + hw) + 1): c.dot(xx, y + 2, 15, 0.5 * (1 - abs(xx - lx) / hw))
        halo(c, lx, 166, 3, 11, 11, 0.4)
        c.rect(lx, 167, lx + 1, 194, 9); c.rect(lx - 1, 192, lx + 2, 194, 9)
        c.rect(lx - 1, 163, lx + 2, 168, 11); c.put(lx, 162, 9)
    for _ in range(14):
        px_ = r.randrange(10, 390); py = r.randrange(196, 218); h = 6 + (py - 196) // 6
        c.rect(px_, py - h, px_ + 2, py, 9); c.put(px_ + r.choice([0, 1]), py - h - 1, 9)
    flakes = [(r.uniform(0, W), r.uniform(0, H), r.choice([1, 1, 2]), r.uniform(1, 4), r.random()) for _ in range(150)]
    birds = [(r.uniform(-30, 30), r.uniform(-10, 10), r.random()) for _ in range(9)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for (bx, by, ph) in birds:
            x = 250 + 110 * math.cos(TAU * t) + bx; y = 70 + 24 * math.sin(TAU * t) + by
            up = math.sin(TAU * (t * 8 + ph)) > 0
            d.put(x, y, 9); d.put(x - 1, y - 1 if up else y + 1, 9); d.put(x + 1, y - 1 if up else y + 1, 9)
        for (x0, y0, k, amp, ph) in flakes:
            y = (y0 + f * (H + 10) * k / N) % (H + 10) - 5
            x = x0 + amp * math.sin(TAU * (t * k + ph))
            d.put(x, y, 13)
            if k == 2: d.put(x + 1, y, 13); d.put(x, y + 1, 14)
        if (f // 3) % 5 == 2: d.rect(33, 57, 39, 65, 12)
        frames.append(d)
    return pal, frames, 1

def paris(N=48):
    """Paris at the blue hour: the Eiffel Tower lit gold and sparkling, its beacon sweeping, the
    Invalides' dome beyond, zinc roofs and chimney pots in front, smoke rising."""
    pal = ['#1d2758', '#353f7e', '#715a98', '#cf7f9c', '#f4b99a', '#5a3a2c', '#d79c4a', '#fff3c6',
           '#262d4a', '#505c86', '#7d6f78', '#b9a39a', '#ffcc72', '#1a1c30', '#93a0c8', '#a95a44']
    c = C(); c.vgrad(0, 176, [0, 1, 2, 3, 4])
    r = random.Random(91)
    stars = [(r.randrange(W), int(60 * r.random() ** 1.4), r.random()) for _ in range(30)]
    # the city beyond: blocks and the Invalides' gilded dome
    x = 0
    while x < W:
        w = r.randrange(8, 26); h = r.randrange(152, 166)
        c.rect(x, h, x + w, 200, 8); x += w
    c.rect(112, 146, 128, 156, 8); c.rect(108, 152, 132, 160, 8)
    for y in range(137, 147):
        hw = 7 * math.sqrt(max(0., 1 - ((146 - y) / 9.5) ** 2))
        for xx in range(int(120 - hw), int(120 + hw) + 1): c.put(xx, y, 6 if xx < 121 else 5)
    c.rect(119, 130, 122, 137, 6); c.rect(120, 124, 121, 130, 6)
    # the tower: legs, arches, three floors, lattice catching the light
    cx, base, top = 262, 178, 16
    Ht = base - top
    hwf = lambda y: 1.5 + 52 * (1 - (base - y) / Ht) ** 2.8
    p1, p2, p3 = base - int(Ht * 0.2), base - int(Ht * 0.4), base - int(Ht * 0.87)
    for y in range(top, base):
        w = hwf(y)
        for xx in range(int(cx - w), int(cx + w) + 1):
            dx = abs(xx - cx)
            if y > p1 + 3:
                inner = w - (8 + (y - p1) * 0.22)
                if dx < inner and y > p1 + 6 + 22 * (dx / max(inner, 1)) ** 2: continue
            elif p2 + 3 < y < p1 - 1:
                inner = w - (4 + (y - p2) * 0.15)
                if dx < inner: continue
            edge = dx > w - 1.4
            if edge or (xx + y) % 4 == 0 or (xx - y) % 4 == 0: c.put(xx, y, 6 if xx <= cx or hn(xx, y, 5) < 0.55 else 5)
            else: c.dot(xx, y, 5, 0.5)
    for (py, extra, th) in ((p1, 4, 4), (p2, 3, 3), (p3, 2, 3)):
        w = hwf(py) + extra
        c.rect(cx - w, py - 1, cx + w + 1, py + th - 1, 6); c.rect(cx - w, py + th - 2, cx + w + 1, py + th - 1, 5)
        for xx in range(int(cx - w) + 1, int(cx + w), 3): c.put(xx, py, 12)
    c.rect(cx, top - 10, cx + 1, top, 5); c.put(cx, top - 11, 15)
    halo(c, cx, p1, 6, 40, 6, 0.14, mask=lambda a, b: c.get(a, b) <= 4)
    lattice = [(xx, y) for y in range(top, base) for xx in range(int(cx - hwf(y)), int(cx + hwf(y)) + 1) if c.get(xx, y) == 6]
    # houses across the street: Haussmann fronts, mansards, lit windows
    x = -4
    while x < W:
        w = r.randrange(34, 56); h = r.randrange(168, 178)
        shaded(c, x, h + 5, x + w, 205, [11, 10], 0.1, 0.9)
        c.rect(x, h, x + w, h + 5, 9); c.rect(x, h, x + w, h + 1, 14)
        lit_windows(c, x + 3, h + 9, x + w - 3, 200, r, [12, 12, 7], 0.42, 5, 7, 2, 3)
        c.rect(x + w - 1, h, x + w, 205, 8)
        x += w
    # our roofs: zinc slopes with seams, dormers and chimney stacks with their pots
    def roof(x0, x1, ridge_y):
        for y in range(ridge_y, H):
            for xx in range(x0, x1):
                if (xx - x0) % 7 == 0: c.put(xx, y, 14 if y < ridge_y + 6 else 9)
                else: c.ramp(xx, y, [9, 8, 13], (y - ridge_y) / 34)
        c.rect(x0, ridge_y, x1, ridge_y + 1, 14)
    roof(0, 220, 196); roof(220, W, 204)
    for (dx_, dy) in ((60, 200), (140, 202), (270, 208), (350, 210)):
        c.rect(dx_ - 6, dy, dx_ + 7, dy + 12, 10); c.rect(dx_ - 4, dy + 3, dx_ + 5, dy + 12, 12); c.rect(dx_, dy + 3, dx_ + 1, dy + 12, 10)
        for k in range(6): c.rect(dx_ - 6 + k, dy - k, dx_ + 7 - k, dy - k + 1, 9)
    pots = []
    for (sx, sw, sy) in ((26, 22, 180), (176, 18, 184), (300, 26, 188)):
        shaded(c, sx, sy, sx + sw, 206, [11, 10])
        c.rect(sx - 1, sy, sx + sw + 1, sy + 2, 11)
        for k in range(sx + 1, sx + sw - 2, 4):
            c.rect(k, sy - 5, k + 3, sy, 15); c.rect(k, sy - 5, k + 1, sy, 6); pots.append((k + 1, sy - 6))
    smoke = [(px_, py, r.random(), r.choice([1, 2])) for (px_, py) in pots if r.random() < 0.6]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for (x, y, ph) in stars: d.put(x, y, 7 if math.sin(TAU * (t * 2 + ph)) > 0.3 else 14)
        # the beacon: a beam turning about the top, long when it points across the view
        a = TAU * t; reach = 30 + 150 * abs(math.cos(a)); side = 1 if math.cos(a) > 0 else -1
        for i in range(3, int(reach)):
            x = cx + side * i; y = top - 5 - i * 0.05; spread = 0.6 + i * 0.035; fade = 1 - i / reach
            for j in range(-int(spread) - 1, int(spread) + 2):
                if d.get(x, y + j) > 4: continue
                k = 1 - abs(j) / (spread + 1.2)
                if k > 0: d.dot(x, y + j, 7 if k * fade > 0.55 else 14, min(1., 1.4 * k * fade + 0.1))
        rf = random.Random(f)
        for _ in range(46):
            x, y = lattice[rf.randrange(len(lattice))]
            d.put(x, y, 7)
            if rf.random() < 0.3: d.put(x + 1, y, 12); d.put(x - 1, y, 12)
        for (px_, py, ph, k) in smoke:
            for m in range(6):
                u = ((t * k + ph + m / 6) % 1)
                x = px_ + 6 * u + 1.5 * math.sin(TAU * (u * 2 + ph)); y = py - u * 30
                d.dot(x, y, 14, 0.8 * (1 - u)); d.dot(x + 1, y, 14, 0.6 * (1 - u))
        frames.append(d)
    return pal, frames, 1

def tokyo(N=48):
    """Tokyo at dusk: Fuji far off in the haze, Tokyo Tower glowing orange over the towers, signs
    blinking, and a commuter train running past on its viaduct."""
    pal = ['#0f1736', '#22285a', '#4a3878', '#b0587a', '#ef9468', '#5d4a7c', '#dcc9e4', '#1b1f46',
           '#0b0f26', '#86d0ee', '#ffd27a', '#ff5a36', '#fff1e2', '#ff4fa3', '#cfd6e2', '#38c46a']
    c = C(); c.vgrad(0, 170, [0, 1, 2, 3, 4])
    r = random.Random(101)
    for _ in range(25): c.put(r.randrange(W), int(50 * r.random() ** 1.5), 14)
    # Fuji, in the haze beyond the city
    for y in range(92, 170):
        hw = 4 + 0.95 * (y - 92) ** 1.17
        for xx in range(int(112 - hw), int(112 + hw) + 1):
            edge = 116 + 6 * hn(xx // 3, 0, 7) + 4 * math.sin(xx * 0.3)
            col = 6 if y < edge else 5
            if col == 6 and xx > 112 + hw * 0.35: col = 6 if hn(xx, y, 2) < 0.6 else 5
            c.put(xx, y, col)
    for y in range(140, 170):
        for xx in range(W):
            if c.get(xx, y) == 5: c.dot(xx, y, 3, (y - 140) / 40)
    # the far city
    x = 0
    while x < W:
        w = r.randrange(8, 24); h = r.randrange(112, 160) if r.random() < 0.6 else r.randrange(140, 168)
        c.rect(x, h, x + w, 200, 7)
        lit_windows(c, x + 1, h + 3, x + w - 1, 196, r, [9, 10, 14], 0.22, 3, 4, 1, 1)
        if h < 130 and r.random() < 0.7: c.put(x + w // 2, h - 1, 11); c.rect(x + w // 2, h - 4, x + w // 2 + 1, h, 7)
        x += w
    # Tokyo Tower
    cx, base, top = 300, 186, 40
    Ht = base - top
    hwf = lambda y: 1 + 30 * (1 - (base - y) / Ht) ** 1.9
    d1, d2 = base - int(Ht * 0.42), base - int(Ht * 0.72)
    for y in range(top, base):
        w = hwf(y); band = int((base - y) / Ht * 9) % 2
        for xx in range(int(cx - w), int(cx + w) + 1):
            dx = abs(xx - cx)
            if y > base - 22 and dx < w - (6 + (y - (base - 22)) * 0.15) and y > base - 22 + 14 * (dx / max(w, 1)) ** 2: continue
            if dx > w - 1.3 or (xx + y) % 3 == 0 or (xx - y) % 3 == 0: c.put(xx, y, 12 if band and y < d1 else 11)
            else: c.dot(xx, y, 8, 0.6)
    for (dy, ex, th) in ((d1, 5, 7), (d2, 3, 5)):
        w = hwf(dy) + ex
        c.rect(cx - w, dy - th, cx + w + 1, dy, 12); c.rect(cx - w + 1, dy - th + 2, cx + w, dy - 2, 10)
    c.rect(cx, top - 22, cx + 1, top, 12); c.rect(cx - 1, top - 6, cx + 2, top, 11)
    # the near blocks, their signs
    x = -3; signs = []
    while x < W:
        w = r.randrange(16, 40); h = r.randrange(150, 182)
        c.rect(x, h, x + w, H, 8)
        lit_windows(c, x + 2, h + 3, x + w - 2, 200, r, [9, 10], 0.3, 4, 5, 2, 2)
        if r.random() < 0.55:
            sx = x + r.randrange(2, max(3, w - 6)); sh = r.randrange(14, 26); col = r.choice([13, 9, 10, 13])
            c.rect(sx - 1, h + 2, sx + 5, h + 4 + sh, 8); c.rect(sx, h + 3, sx + 4, h + 3 + sh, col)
            for yy in range(h + 5, h + 2 + sh, 4): c.rect(sx + 1, yy, sx + 3, yy + 2, 12 if col != 10 else 11)
            signs.append((sx, h + 3, sh, col, r.random()))
        x += w
    # the viaduct and the street below
    c.rect(0, 198, W, 206, 7); c.rect(0, 198, W, 199, 14); c.rect(0, 205, W, 206, 8)
    for px_ in range(14, W, 46): c.rect(px_, 206, px_ + 6, H, 7); c.rect(px_, 206, px_ + 1, H, 1)
    c.rect(0, 186, W, 187, 7)
    for px_ in range(4, W, 23): c.rect(px_, 186, px_ + 1, 198, 7)
    roof_lights = [(xx, y) for y in range(100, 190) for xx in range(W) if c.get(xx, y) == 11 and abs(xx - cx) > 40]
    cars = [(r.uniform(0, W), r.choice([-1, 1]), r.choice([1, 2])) for _ in range(9)]
    frames = []
    TL = 170
    for f in range(N):
        d = c.copy(); t = f / N
        if math.sin(TAU * t * 2) < 0:
            for (xx, y) in roof_lights: d.put(xx, y, 7)
        for (sx, sy, sh, col, ph) in signs:
            if math.sin(TAU * (t * 3 + ph)) < -0.6: d.rect(sx, sy, sx + 4, sy + sh, 8)
        x0 = -TL - 20 + t * (W + 2 * TL + 40)
        for xx in range(int(x0), int(x0 + TL)):
            if 0 <= xx < W:
                d.rect(xx, 188, xx + 1, 198, 14); d.put(xx, 197, 7)
                car = (xx - int(x0)) % 34
                if car in (0, 33): d.rect(xx, 188, xx + 1, 198, 7); continue
                d.put(xx, 193, 15); d.put(xx, 194, 15)
                if car > 2 and car % 5: d.rect(xx, 189, xx + 1, 192, 10)
        for (x00, dirn, k) in cars:
            x = (x00 + dirn * f * W * k / N) % W
            d.put(x, 220, 10 if dirn > 0 else 11); d.put(x + 1, 220, 10 if dirn > 0 else 11)
        frames.append(d)
    return pal, frames, 1

def newyork(N=48):
    """Manhattan at night from the Brooklyn shore: the Empire State, the Chrysler's crown and One
    World Trade over the East River, the Brooklyn Bridge's granite tower and cables in front, cars crossing."""
    pal = ['#060a1c', '#111939', '#1e2a58', '#3d3f7c', '#0c1230', '#182046', '#ffd27a', '#c8d4ff',
           '#6e6480', '#a99db5', '#4e4870', '#0a0f28', '#3a5aa8', '#ffe8a6', '#ff6a5a', '#b7c3e3']
    c = C(); c.vgrad(0, 160, [0, 1, 2, 3])
    r = random.Random(111)
    stars = [(r.randrange(W), int(50 * r.random() ** 1.4), r.random()) for _ in range(28)]
    WL = 160
    # the skyline across the river
    x = 0
    while x < W:
        w = r.randrange(7, 20); h = r.randrange(104, 150) if r.random() < 0.7 else r.randrange(128, 156)
        c.rect(x, h, x + w, WL, 4 if r.random() < 0.6 else 5)
        lit_windows(c, x + 1, h + 2, x + w - 1, WL - 1, r, [6, 7, 6], 0.24, 2, 3, 1, 1)
        x += w
    def tower(x0, x1, y0, col=5, share=0.35):
        c.rect(x0, y0, x1, WL, col); lit_windows(c, x0 + 1, y0 + 2, x1 - 1, WL - 1, r, [6, 7], share, 2, 3, 1, 1)
    # One World Trade Center: a tapering obelisk and its spire
    for y in range(52, WL):
        hw = 3 + 8 * (y - 52) / (WL - 52)
        for xx in range(int(64 - hw), int(64 + hw) + 1):
            c.put(xx, y, 15 if (xx + y) % 9 == 0 and r.random() < 0.6 else (5 if xx < 64 else 4))
    c.rect(64, 24, 65, 52, 15); c.put(64, 23, 14)
    # the Empire State: setbacks, its lit crown and mast
    E = 236
    tower(E - 18, E + 19, 122); tower(E - 13, E + 14, 98); tower(E - 9, E + 10, 62, 5, 0.45)
    c.rect(E - 6, 54, E + 7, 62, 7); c.rect(E - 4, 47, E + 5, 54, 7); c.rect(E - 2, 34, E + 3, 47, 15)
    for y in range(54, 62, 2): c.rect(E - 6, y, E + 7, y + 1, 9)
    c.rect(E, 18, E + 1, 34, 15)
    # the Chrysler: its crown of stacked arches, triangle windows lit
    K = 304
    tower(K - 8, K + 9, 74, 5, 0.4)
    for i, (rr, y0) in enumerate(((8, 74), (6.5, 66), (5, 59), (3.6, 53), (2.4, 48))):
        disc(c, K + 0.5, y0, rr, 15, mask=lambda a, b, y0=y0: b <= y0)
        for k in range(-2, 3): c.put(K + k * (rr / 2.5), y0 - rr * 0.55, 7)
        c.put(K, y0 - rr + 1, 0); c.put(K + 1, y0 - rr + 1, 0)
    c.rect(K, 26, K + 1, 46, 15)
    for y in range(36, 46): c.put(K - 1 + (1 if y < 41 else 0), y, 15)
    # the river
    c.vgrad(WL, H, [1, 11])
    reflect = [(xx, (WL - y) ) for y in range(60, WL) for xx in range(W) if c.get(xx, y) in (6, 7, 15) and (xx % 2 == 0)]
    # the Brooklyn Bridge: granite tower with two pointed arches, deck, cables
    BX0, BX1, BT = 92, 150, 66
    shaded(c, BX0, BT, BX1, H, [9, 8, 10])
    c.rect(BX0 - 2, BT - 3, BX1 + 2, BT, 9); c.rect(BX0 - 2, BT - 1, BX1 + 2, BT, 8)
    c.rect(BX0 - 1, BT + 14, BX1 + 1, BT + 16, 8)
    for (ax, aw) in ((98, 16), (128, 16)):
        for y in range(96, 186):
            hw = aw / 2 * min(1., ((y - 92) / 12) ** 0.55)
            for xx in range(int(ax + aw / 2 - hw), int(ax + aw / 2 + hw) + 1): c.put(xx, y, 0 if y < 176 else 11)
        c.rect(ax + aw // 2 - 1, 98, ax + aw // 2 + 1, 110, 0)
    c.rect(0, 176, W, 184, 10); c.rect(0, 176, W, 177, 9); c.rect(0, 183, W, 184, 0)
    for xx in range(0, W, 6): c.rect(xx, 184, xx + 1, 188, 8)
    c.rect(BX0, 176, BX1, 184, 8)
    def cable(xa, ya, xb, yb, sag):
        pts = []
        for i in range(0, 1001):
            u = i / 1000; x = xa + (xb - xa) * u; y = ya + (yb - ya) * u + sag * 4 * u * (1 - u)
            pts.append((x, y))
        return pts
    right = cable(BX1 - 2, BT + 2, 560, BT + 2, 210)
    left = cable(BX0 + 2, BT + 2, -120, 150, 30)
    for (x, y) in right + left:
        if y < 176: c.put(x, y, 10); c.put(x, y + 1, 10)
    for (pts, step) in ((right, 7), (left, 7)):
        seen = set()
        for (x, y) in pts:
            xi = int(x)
            if xi % step == 0 and xi not in seen and 0 <= xi < W and y < 176 and not (BX0 <= xi < BX1):
                seen.add(xi)
                for yy in range(int(y) + 2, 176): c.dot(xi, yy, 10, 0.75)
    for k in range(1, 7):
        for (x0_, sgn) in ((BX1, 1), (BX0, -1)):
            xe = x0_ + sgn * k * 22
            n = 60
            for i in range(n):
                u = i / n; x = x0_ + (xe - x0_) * u; y = BT + 4 + (176 - BT - 4) * u
                if not (BX0 <= x < BX1): c.dot(x, y, 10, 0.6)
    frames = []
    cars = [(r.uniform(0, W), r.choice([-1, 1]), r.choice([2, 3])) for _ in range(12)]
    for f in range(N):
        d = c.copy(); t = f / N
        for (x, y, ph) in stars: d.put(x, y, 15 if math.sin(TAU * (t * 2 + ph)) > -0.2 else 2)
        rf = random.Random(f // 2)
        for (xx, depth) in reflect:
            yy = WL + depth * 0.5 + rf.uniform(0, 2)
            if yy < 176 or yy >= 188:
                if rf.random() < 0.35: d.put(xx + rf.choice([-1, 0, 1]), yy, 12 if depth > 30 else 6)
        for y in range(188, H, 2):
            for xx in range(W):
                if hn(xx // 6, y, f % 12 + 40) < 0.04: d.put(xx, y, 12)
        for k in range(3): d.rect(E - 6, 54 + k * 2, E + 7, 55 + k * 2, 14 if (f // 8 + k) % 3 == 0 else 7)
        for (x00, dirn, k) in cars:
            x = (x00 + dirn * f * W * k / N) % W
            if BX0 <= x < BX1: continue
            col = 13 if dirn > 0 else 14
            d.put(x, 180, col); d.put(x + 1, 180, col)
        frames.append(d)
    return pal, frames, 1

def sanfrancisco(N=48):
    """The Golden Gate at golden hour: the near tower in International Orange, the far one sinking
    into the fog that rolls in under the deck, the Marin hills and the sun going down behind them."""
    pal = ['#5b78ad', '#8ea6cc', '#e7c3a6', '#ffb36e', '#7a6e8e', '#4a4e66', '#8c2a1c', '#c9432a',
           '#ee7a4e', '#f6f2ee', '#d4cfdb', '#25415f', '#46709a', '#ffd99a', '#2e2f45', '#fff2c8']
    c = C(); c.vgrad(0, 150, [0, 1, 2, 3])
    r = random.Random(121)
    SX, SY = 334, 122
    halo(c, SX, SY, 9, 46, 3, 0.55); halo(c, SX, SY, 9, 20, 13, 0.6)
    disc(c, SX, SY, 9, 15)
    far = [146 - max(0, x - 150) * 0.13 + 5 * math.sin(x / 23) + 3 * math.sin(x / 9 + 1) for x in range(W)]
    near = [154 - max(0, x - 200) * 0.16 + 4 * math.sin(x / 17 + 2) for x in range(W)]
    fill_below(c, far, 4); fill_below(c, near, 5)
    for x in range(250, W):
        for y in range(int(far[x]), int(far[x]) + 3): c.dot(x, y, 3, 0.35)
    c.vgrad(158, H, [12, 11])
    for x in range(W):
        if near[x] < 158:
            for y in range(int(near[x]), 158): c.put(x, y, 5)
    # the far tower, small, and the deck running to it
    FX, FT, FB = 304, 80, 160
    fg = layer()
    def gg_tower(cv, x, top, bottom, leg, gap, struts, dark, lit):
        for (lx0) in (x - gap // 2 - leg, x + (gap + 1) // 2):
            for y in range(top, bottom):
                for xx in range(lx0, lx0 + leg): cv.put(xx, y, lit if xx == lx0 else dark)
            for k in range(1, 4): cv.rect(lx0 + k * leg // 6, top - k * 2, lx0 + leg - k * leg // 6, top - k * 2 + 2, dark)
        for s in struts: cv.rect(x - gap // 2, s, x + (gap + 1) // 2, s + max(1, leg // 2), dark); cv.rect(x - gap // 2, s, x + (gap + 1) // 2, s + 1, lit)
    gg_tower(c, FX, FT, FB, 3, 6, [FT + 6, FT + 20, FT + 34], 6, 7)
    for x in range(110, W):
        y = 132 + (x - 110) * 0.055
        c.rect(x, y, x + 1, y + 2.5 - (x - 110) / 200, 6); c.put(x, y, 7)
    # the near tower, the deck, the cables: drawn over the fog
    NX, NT, NB = 92, 12, 206
    gg_tower(fg, NX, NT, NB, 9, 14, [26, 50, 74, 98, 122], 7, 8)
    for y in range(NT, NB):
        fg.put(NX - 7 - 9 + 8, y, 6); fg.put(NX + 7 + 8, y, 6)
    fg.rect(NX - 24, 196, NX + 25, H, 14); fg.rect(NX - 24, 196, NX + 25, 197, 5)
    for x in range(0, 112):
        y = 128 + (x - 0) * 0.035
        fg.rect(x, y, x + 1, y + 5, 7); fg.put(x, y, 8); fg.put(x, y + 4, 6)
        if x % 4 == 0: fg.put(x, y - 1, 6)
    def sag(xa, ya, xb, yb, s, n=1400):
        return [(xa + (xb - xa) * i / n, ya + (yb - ya) * i / n + s * 4 * (i / n) * (1 - i / n)) for i in range(n + 1)]
    main = sag(NX + 12, NT + 4, FX + 4, FT + 2, 62)
    side = sag(NX - 12, NT + 4, -60, 118, 18)
    beyond = sag(FX + 4, FT + 2, 520, 128, 14)
    for (x, y) in main + side: fg.put(x, y, 7); fg.put(x, y + 1, 6)
    for (x, y) in beyond: c.put(x, y, 6)
    for (pts, deck0, slope, cv) in ((main, 128, 0.055, fg), (side, 128, 0.035, fg), (beyond, 132, 0.055, c)):
        done = set()
        for (x, y) in pts:
            xi = int(x)
            if xi % 5 or xi in done or not (0 <= xi < W) or abs(xi - NX) < 18: continue
            done.add(xi)
            dy = (132 + (xi - 110) * 0.055) if xi >= 110 else 128 + xi * 0.035
            for yy in range(int(y) + 2, int(dy)):
                if cv is fg: cv.put(xi, yy, 6)
                else: cv.dot(xi, yy, 6, 0.7)
    fog_c = [(1, 4, 0.3), (0.6, 8, 1.7), (0.35, 16, 4.1), (0.2, 4, 2.2)]
    fog_d = [(1, 8, 0.9), (0.5, 12, 2.5)]
    glints = [(r.uniform(SX - 40, SX + 40), r.uniform(162, 222), r.random()) for _ in range(90)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N; shift = t * W / 4
        for (x, y, ph) in glints:
            spread = (y - 158) * 0.35
            xx = SX + (x - SX) * (0.3 + spread / 40)
            if math.sin(TAU * (t * 3 + ph)) > 0.2: d.put(xx, y, 13); d.put(xx + 1, y, 13)
        for y in range(108, 196):
            band = math.exp(-((y - 150) / 17) ** 2)
            for x in range(W):
                n = 0.5 + 0.5 * periodic(x + shift, fog_c) * 0.8 + 0.2 * periodic(x * 0.5 + y * 3 + shift, fog_d)
                a = band * (0.35 + 0.9 * n) - 0.28 - (0.25 if x < 60 else 0)
                if a > 0: d.dot(x, y, 9 if y < 152 - 10 * n else 10, min(1., a * 1.6))
        over(d, fg)
        frames.append(d)
    return pal, frames, 1

def london(N=48):
    """Westminster on a drizzly evening: the Elizabeth Tower and the Houses of Parliament lit gold
    over the Thames, the London Eye turning behind them, a red bus crossing Westminster Bridge."""
    pal = ['#232c4a', '#3e4a72', '#7c7898', '#d79e86', '#171b2c', '#2f3246', '#7d5e3e', '#d1a35a',
           '#fff0c2', '#c8302c', '#e6eaf4', '#6aa0e0', '#1a2240', '#34466e', '#f6c66a', '#6e1c1c']
    WL = 172
    c = C(); c.vgrad(0, WL, [0, 1, 2, 3])
    r = random.Random(131)
    # the far bank and the Shard
    x = 0
    while x < W:
        w = r.randrange(8, 22); h = r.randrange(148, 162)
        c.rect(x, h, x + w, WL, 5); lit_windows(c, x + 1, h + 2, x + w - 1, WL - 1, r, [14], 0.12, 3, 4, 1, 1); x += w
    for y in range(74, 162):
        hw = (y - 74) * 0.12
        for xx in range(int(360 - hw), int(360 + hw) + 1): c.put(xx, y, 5 if xx < 360 else 4)
        if y % 5 == 0 and r.random() < 0.5: c.put(360 + r.randrange(-int(hw) - 1, int(hw) + 1), y, 14)
    sky = bytes(c.p)   # where the Eye may show
    # the Houses of Parliament: a long gold front of bays and pinnacles
    X0, X1, TOP = 70, 240, 140
    shaded(c, X0, TOP, X1, WL, [7, 6], 0.1, 0.6)
    for xx in range(X0, X1, 5):
        c.rect(xx, TOP, xx + 1, WL, 6); c.rect(xx, TOP - 6, xx + 1, TOP, 7); c.put(xx, TOP - 7, 8)
    c.rect(X0, TOP, X1, TOP + 1, 8)
    for yy in (146, 156):
        for xx in range(X0 + 2, X1 - 2, 5): c.rect(xx, yy, xx + 2, yy + 6, 14 if r.random() < 0.7 else 6)
    def tower(x0, x1, top, body=7):
        shaded(c, x0, top, x1, WL, [body, 6], 0.1, 0.7)
        c.rect(x0, top, x1, top + 1, 8)
        for (px_) in (x0, x1 - 1):
            c.rect(px_, top - 8, px_ + 1, top, 7); c.put(px_, top - 9, 8)
        for xx in range(x0 + 2, x1 - 2, 2): c.put(xx, top - 2, 7)
        for yy in range(top + 6, WL - 8, 10):
            for xx in range(x0 + 3, x1 - 3, 5): c.rect(xx, yy, xx + 2, yy + 6, 14)
    tower(74, 100, 70); c.rect(87, 50, 88, 70, 6); c.rect(88, 51, 94, 55, 9)          # Victoria Tower, its flag
    c.rect(154, 112, 167, TOP, 7); c.rect(160, 112, 167, TOP, 6)                         # the central lantern
    for y in range(90, 112):
        hw = 6.5 * (y - 90) / 22
        for xx in range(int(160.5 - hw), int(160.5 + hw) + 1): c.put(xx, y, 7 if xx <= 160 else 6)
    c.put(160, 89, 8)
    tower(196, 210, 124); tower(118, 128, 130)
    # the Elizabeth Tower
    cx = 252
    shaded(c, 242, 62, 263, WL, [7, 6], 0.05, 0.75)
    for xx in (246, 252, 258): c.rect(xx, 64, xx + 1, WL, 6)
    for yy in range(70, WL, 14): c.rect(242, yy, 263, yy + 1, 6)
    shaded(c, 240, 42, 265, 63, [7, 6], 0.05, 0.7); c.rect(239, 62, 266, 64, 8)
    disc(c, cx + 0.5, 52, 9, 7); disc(c, cx + 0.5, 52, 7.5, 8)
    for k in range(12):
        a = TAU * k / 12; c.put(cx + 0.5 + 6.5 * math.sin(a), 52 - 6.5 * math.cos(a), 6)
    line(c, cx + 0.5, 52, cx + 0.5, 46.5, 1, 1, 4); line(c, cx + 0.5, 52, cx + 4, 54, 1, 1, 4)
    shaded(c, 243, 30, 262, 42, [7, 6], 0.05, 0.7); c.rect(241, 40, 264, 42, 8)
    for ax in (245, 250, 255): c.rect(ax, 32, ax + 3, 40, 14); c.put(ax + 1, 31, 14)
    for y in range(8, 30):
        hw = 9.5 * ((y - 8) / 22) ** 1.2
        for xx in range(int(cx + 0.5 - hw), int(cx + 0.5 + hw) + 1): c.ramp(xx, y, [7, 6], 0.1 + 0.8 * (xx - cx + hw) / (2 * hw + 1))
    for px_ in (242, 262, 247, 257): c.rect(px_, 22, px_ + 1, 30, 7); c.put(px_, 21, 8)
    c.rect(cx, 2, cx + 1, 8, 7); c.put(cx, 1, 8)
    # Westminster Bridge, its lamps
    c.vgrad(WL, H, [13, 12])
    c.rect(0, WL - 1, 242, WL + 3, 5); c.rect(0, WL - 1, 242, WL, 6)
    c.rect(263, 164, W, 171, 5); c.rect(263, 164, W, 165, 2); c.rect(263, 170, W, 171, 4)
    for px_ in range(270, W + 40, 44):
        c.rect(px_ - 4, 171, px_ + 4, 188, 5)
        disc(c, px_ + 22, 188, 17, 4, mask=lambda a, b: b >= 171 and b < 188)
    for lx in list(range(276, W, 22)) + list(range(10, 240, 30)):
        y0 = 156 if lx > 262 else 164
        c.rect(lx, y0, lx + 1, y0 + (8 if lx > 262 else 7), 4); c.put(lx, y0 - 1, 8); halo(c, lx, y0 - 1, 1, 5, 14, 0.5)
    reflect = [(xx, WL - y, c.get(xx, y)) for y in range(10, WL - 2) for xx in range(0, W, 2) if c.get(xx, y) in (7, 8, 14)]
    drops = [(r.uniform(0, W + 60), r.uniform(0, H + 20), r.choice([1, 1, 2])) for _ in range(110)]
    frames = []
    EX, EY, ER = 34, 102, 50
    for f in range(N):
        d = c.copy(); t = f / N
        # the Eye: 32 capsules and their spokes, turning one sixteenth in a loop
        rot = TAU / 16 * t
        def eye(x, y, col):
            x, y = int(x), int(y)
            if 0 <= x < W and 0 <= y < H and sky[y * W + x] <= 3 and d.p[y * W + x] <= 3: d.p[y * W + x] = col
        for k in range(360):
            a = TAU * k / 360; eye(EX + ER * math.cos(a), EY + ER * math.sin(a), 10); eye(EX + (ER - 3) * math.cos(a), EY + (ER - 3) * math.sin(a), 11 if k % 6 < 3 else 2)
        for k in range(32):
            a = rot + TAU * k / 32; ca, sa = math.cos(a), math.sin(a)
            for i in range(4, ER - 3, 3): eye(EX + i * ca, EY + i * sa, 10 if i % 2 else 2)
            px_, py = EX + (ER + 2) * ca, EY + (ER + 2) * sa
            eye(px_, py, 10); eye(px_ + 1, py, 14); eye(px_, py + 1, 10)
        for side in (-1, 1):
            for i in range(0, 70): eye(EX + side * i * 0.32, EY + i, 2)
        disc(d, EX, EY, 2.5, 10, mask=lambda a, b: sky[b * W + a] <= 3 if 0 <= a < W and 0 <= b < H else False)
        # the river: the lights shiver in it
        rf = random.Random(f // 2)
        for (xx, depth, col) in reflect:
            yy = WL + 3 + depth * 0.4 + rf.uniform(0, 2)
            if int(yy) % 2 or rf.random() > 0.5 * (1 - depth / 130): continue
            if yy < H and not (263 <= xx + 1 and 171 <= yy < 188 and d.get(xx, yy) in (4, 5)):
                d.put(xx + rf.choice([-1, 0, 1]), yy, 14 if col != 7 else 7)
        # a bus going over the bridge, gone behind the tower
        bx = W + 8 - t * (W + 30 - 236)
        for xx in range(int(bx), int(bx) + 22):
            if xx < 264 or xx >= W: continue
            d.rect(xx, 153, xx + 1, 164, 9); d.put(xx, 163, 15)
            if (xx - int(bx)) % 4 and 1 < xx - int(bx) < 21: d.put(xx, 155, 14); d.put(xx, 156, 14); d.put(xx, 159, 14); d.put(xx, 160, 14)
            if (xx - int(bx)) in (4, 5, 16, 17): d.put(xx, 164, 4)
        if 264 <= bx < W: d.put(bx, 161, 8)
        for (x0, y0, k) in drops:
            y = (y0 + f * (H + 20) * k / N) % (H + 20) - 10; x = x0 - y * 0.25
            for j in range(3): d.dot(x - j * 0.25, y + j, 2, 0.9)
        frames.append(d)
    return pal, frames, 1

def rome(N=48):
    """Rome at sunset: the Colosseum's arches warm in the last light, its broken outer ring on the
    right, St Peter's dome far off against the sun, umbrella pines, and swallows wheeling."""
    pal = ['#41508e', '#8070a8', '#e08e98', '#f6c486', '#fff1c6', '#5c3a40', '#8a5644', '#c4845a',
           '#ecb683', '#1c2620', '#3c5634', '#b0482c', '#2c1c24', '#7d5266', '#ffdc8c', '#3a2c44']
    c = C(); c.vgrad(0, 176, [0, 1, 2, 3])
    r = random.Random(141)
    SX, SY = 70, 150
    halo(c, SX, SY, 10, 70, 3, 0.55); halo(c, SX, SY, 10, 26, 4, 0.6); disc(c, SX, SY, 10, 4)
    for (cx_, cy_, w, h) in ((150, 70, 60, 3), (250, 52, 80, 4), (340, 90, 50, 3), (40, 100, 40, 2)):
        cloud(c, cx_, cy_, w, h, 3, 2)
    # the city beyond, St Peter's dome
    x = 0
    while x < W:
        w = r.randrange(10, 26); h = r.randrange(160, 172)
        c.rect(x, h, x + w, 200, 13); x += w
    c.rect(96, 150, 126, 162, 13); c.rect(100, 140, 122, 150, 13)
    for y in range(120, 141):
        hw = 13 * math.sqrt(max(0., 1 - ((140 - y) / 20.5) ** 2))
        for xx in range(int(111 - hw), int(111 + hw) + 1): c.put(xx, y, 13 if xx < 108 else 5)
    for xx in range(100, 123, 3): c.rect(xx, 142, xx + 1, 150, 5)
    c.rect(109, 112, 113, 120, 13); c.rect(110, 106, 112, 112, 13); c.put(111, 105, 14)
    for (dx_, dr) in ((40, 5), (180, 4), (226, 6)):
        for y in range(164 - dr, 165):
            hw = dr * math.sqrt(max(0., 1 - ((164 - y) / (dr + .5)) ** 2)); c.rect(dx_ - hw, y, dx_ + hw + 1, y + 1, 5)
    # roofs nearer: ochre walls, terracotta tiles
    x = -6
    while x < 160:
        w = r.randrange(14, 26); h = r.randrange(172, 184)
        shaded(c, x, h, x + w, 205, [7, 6], 0.1, 0.8)
        for k in range(5): c.rect(x - 1 + k, h - k, x + w + 1 - k, h - k + 1, 11 if k < 4 else 6)
        lit_windows(c, x + 3, h + 5, x + w - 3, 200, r, [12, 14], 0.4, 5, 7, 2, 3)
        x += w
    # the Colosseum
    CX, R = 272, 124
    def cy(y0, u): return y0 + 0.11 * (206 - y0) * u * u
    def top_of(u):
        if u < 0.18: return 66
        if u > 0.5: return 130
        k = (u - 0.18) / 0.32
        return 66 + int(k * 4) * 16 + (int(k * 16) % 4) * 4
    LV = [192, 162, 130, 98, 66]
    arches = []
    for k in range(-14, 15):
        th = k * math.pi / 28
        if abs(th) < 1.42: arches.append((CX + R * math.sin(th), R * math.pi / 28 * math.cos(th) * 0.33))
    for x in range(CX - R, min(W, CX + R + 1)):
        u = (x - CX) / R
        t0 = cy(top_of(u), u)
        for y in range(int(cy(LV[0], u)) - 1, int(t0) - 1, -1):
            c.ramp(x, y, [8, 7, 6], 0.08 + 0.85 * (u + 1) / 2 + 0.1 * (hn(x, y, 7) - 0.5))
        # behind the broken ring, the inner walls
        if t0 > cy(98, u) - 1:
            for y in range(int(cy(104, u)), int(t0)):
                c.ramp(x, y, [7, 6, 5], 0.3 + 0.6 * (u + 1) / 2)
                if (x // 6 + (y - 104) // 10) % 2 and (y - 104) % 10 > 3 and x % 6 > 2: c.put(x, y, 12)
    for i in range(4):
        for x in range(CX - R, min(W, CX + R + 1)):
            u = (x - CX) / R; yb, yt = cy(LV[i], u), cy(LV[i + 1], u)
            if yt < cy(top_of(u), u) - 0.5: continue
            c.put(x, yt, 8 if u < 0.3 else 7); c.put(x, yt + 1, 6); c.put(x, yt + 2, 7)
            if i == 3:
                for (ax, hw) in arches[::2]:
                    if abs(x - ax) < hw * 0.5:
                        for y in range(int(yt + 10), int(yt + 18)): c.put(x, y, 12)
                continue
            for (ax, hw) in arches:
                dx = abs(x - ax)
                if dx >= hw: continue
                spring = yt + 5 + hw
                for y in range(int(yt + 5), int(yb - 1)):
                    if y >= spring or dx * dx + (y - spring) ** 2 <= hw * hw:
                        c.put(x, y, 12 if y > spring - hw * 0.4 or hn(x, y, 3) < 0.7 else 6)
                if dx > hw - 1.2:
                    for y in range(int(yt + 3), int(yb - 1)): c.put(x, y, 8 if u < 0 else 7)
    # the ground, cypresses, the umbrella pines
    c.vgrad(198, H, [7, 6, 5])
    for y in range(198, H):
        for xx in range(W):
            if hn(xx // 2, y, 6) < 0.04: c.put(xx, y, 8)
    for (px_, h) in ((150, 54), (160, 66), (172, 48), (390, 50)):
        for y in range(202 - h, 202):
            hw = 4.5 * math.sin(math.pi * min(1., (y - (202 - h)) / h * 0.9 + 0.08)) ** 0.8
            for xx in range(int(px_ - hw), int(px_ + hw) + 1): c.put(xx, y, 10 if xx < px_ - 1 else 9)
    def umbrella(cx_, cy_, rx, tx, ty):
        line(c, tx, ty, cx_ + 4, cy_ + 4, 5, 3, 5)
        line(c, cx_ + 2, cy_ + 6, cx_ - rx * 0.4, cy_ + 2, 2, 1, 5); line(c, cx_ + 4, cy_ + 6, cx_ + rx * 0.5, cy_ + 1, 2, 1, 5)
        for (ox, oy, rr) in ((0, 0, 1), (-0.45, 0.1, 0.55), (0.45, 0.05, 0.6), (-0.2, -0.12, 0.6), (0.25, -0.1, 0.55)):
            blob(c, cx_ + ox * rx, cy_ + oy * rx * 0.4, rx * rr, [10, 9, 9], squash=0.32, rough=0.5, seed=int(cx_ + ox * 10))
    umbrella(38, 60, 62, 60, H); umbrella(372, 44, 48, 352, H)
    birds = [(r.random(), r.random(), r.uniform(-14, 14), r.uniform(-8, 8)) for _ in range(22)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for (p1, p2, ox, oy) in birds:
            x = 220 + 110 * math.sin(TAU * (t + p1 * 0.15)) + ox; y = 48 + 22 * math.sin(TAU * (2 * t + p2 * 0.1)) + oy
            up = math.sin(TAU * (t * 9 + p1)) > 0
            d.put(x, y, 15); d.put(x - 1, y - 1 if up else y, 15); d.put(x + 1, y - 1 if up else y, 15)
            d.put(x - 2, y - 1 if up else y + 1, 15); d.put(x + 2, y - 1 if up else y + 1, 15)
        rf = random.Random(f // 3)
        for _ in range(40):
            a = rf.uniform(0, TAU); rr = rf.uniform(11, 20); d.dot(SX + rr * math.cos(a), SY + rr * math.sin(a), 4, 0.9) if d.get(SX + rr * math.cos(a), SY + rr * math.sin(a)) in (3, 4) else None
        frames.append(d)
    return pal, frames, 1

def barcelona(N=48):
    """Barcelona from Park Güell: the Sagrada Família's spires over the Eixample's blocks, a crane
    still at work, the sea beyond, palms swaying over the mosaic bench, and gulls."""
    pal = ['#3f86d0', '#7cb6e6', '#cde4f0', '#fff6dc', '#dcb68a', '#a8805c', '#6b5040', '#ece0c8',
           '#c49c7c', '#be5c3c', '#2a6aa2', '#5aa8d2', '#2c5a30', '#6ea040', '#5a3e2c', '#f2c447']
    c = C(); c.vgrad(0, 124, [0, 1, 2])
    r = random.Random(151)
    for (cx_, cy_, w, h) in ((60, 40, 30, 7), (300, 28, 40, 8), (230, 70, 22, 5)):
        cloud(c, cx_, cy_, w, h, 3, 2)
    HZ = 124
    c.vgrad(HZ, 146, [11, 10])
    glints = [(r.randrange(W), r.randrange(HZ + 1, 146), r.random()) for _ in range(120)]
    # Montjuïc in the haze, the Torre Glòries by the sea
    hill = [HZ + 4 - 14 * math.exp(-((x - 40) / 46) ** 2) for x in range(W)]
    for x in range(0, 110):
        for y in range(int(hill[x]), HZ + 4): c.dot(x, y, 5, 0.55); c.dot(x, y, 2, 0.3)
    for y in range(92, 150):
        hw = 8 * math.sqrt(min(1., (y - 91) / 10))
        for xx in range(int(330 - hw), int(330 + hw) + 1):
            c.put(xx, y, 11 if (xx + y // 2) % 3 else (2 if xx < 328 else 10))
    # the Eixample: rows of blocks, nearer and taller as they come
    rows = [138, 144, 151, 159, 168, 178, 190]
    for i, ry in enumerate(rows):
        x = -r.randrange(0, 20); hgt = 3 + i * 2
        c.rect(0, ry, W, H if i == len(rows) - 1 else ry + hgt + 4, 8)
        while x < W:
            w = r.randrange(10, 18) + i * 3; up = r.randrange(0, 2 + i); y0 = ry - up
            wall = r.choice([7, 7, 7, 4, 3])
            c.rect(x, y0, x + w - 1, ry + hgt + 4, wall); c.rect(x + w - 3, y0, x + w - 1, ry + hgt + 4, 8 if wall != 4 else 5)
            c.rect(x, y0 - 1, x + w - 1, y0, 9 if r.random() < 0.6 else 5)
            lit_windows(c, x + 1, y0 + 2, x + w - 4, ry + hgt + 3, r, [8 if wall != 4 else 5], 0.55, 3, 3, 1, 1)
            x += w
            if i > 2 and r.random() < 0.12:
                for k in range(4): blob(c, x + k * 3 - 4, ry - 1, 1.6 + i * 0.25, [13, 12], squash=0.8, rough=0.3, seed=x + k)
    # the Sagrada Família
    def spire(x, top, w, base=176, crown=15):
        L = base - top
        for y in range(top, base):
            k = min(1., (y - top) / (0.5 * L)); hw = max(0.6, w / 2 * (1 - (1 - k) ** 2))
            for xx in range(int(x - hw), int(x + hw) + 1):
                tt = 0.05 + 0.85 * (xx - x + hw) / (2 * hw + 1)
                if 0.25 < (y - top) / L < 0.8 and (y + 2 * xx) % 6 == 0 and abs(xx - x) < hw - 0.5: c.put(xx, y, 6)
                else: c.ramp(xx, y, [4, 5, 6], tt)
        disc(c, x, top - 1, max(1., w / 5), crown); c.put(x, top - 2 - max(1, w // 5), 3)
    shaded(c, 108, 128, 216, 178, [4, 5, 6])
    for gx in range(112, 214, 12):
        for y in range(118, 129):
            hw = 6 * (y - 117) / 11; c.rect(gx + 6 - hw, y, gx + 6 + hw + 1, y + 1, 5 if gx > 160 else 4)
        c.rect(gx + 4, 134, gx + 8, 158, 6); disc(c, gx + 6, 134, 2, 6)
    for (x, top, w) in ((198, 58, 7), (206, 48, 7), (214, 58, 6), (190, 66, 6)): spire(x, top, w, crown=9)
    for (x, top, w) in ((152, 30, 10), (188, 30, 10)): spire(x, top, w, crown=3)
    spire(176, 34, 10, crown=15); spire(170, 10, 14, crown=3)
    c.rect(170, 0, 171, 9, 3); c.rect(166, 3, 175, 4, 3); c.put(170, 3, 15)
    for (x, top, w) in ((112, 54, 8), (124, 40, 9), (138, 40, 9), (150, 54, 8)): spire(x, top, w, crown=15)
    disc(c, 152, 26, 2, 3)
    # a crane beside it
    c.rect(232, 26, 234, 176, 15)
    for y in range(28, 176, 4): c.put(233, y, 6)
    c.rect(212, 26, 290, 28, 15); c.rect(212, 24, 226, 28, 6)
    for xx in range(226, 290, 4): c.put(xx, 27, 6)
    line(c, 233, 14, 212, 26, 1, 1, 15); line(c, 233, 14, 290, 26, 1, 1, 15)
    # the bench: Gaudí's mosaic, serpentine along the foreground
    edge = [204 + 7 * math.sin(x / 19) + 2 * math.sin(x / 7) for x in range(W)]
    tiles = [3, 15, 11, 1, 13, 9, 7, 3]
    for x in range(W):
        top = int(edge[x])
        for y in range(top, H):
            col = tiles[int(hn(x // 3, (y - top) // 2 + (x // 3) % 2, 8) * len(tiles)) % len(tiles)]
            if (x % 3 == 0 and hn(x, y, 1) < 0.5) or (y - top) % 2 == 1 and hn(x, y, 2) < 0.4: col = 7
            c.put(x, y, col)
        c.put(x, top, 3); c.put(x, top + 1, 7)
        for y in range(top + 10, H): c.dot(x, y, 8, (y - top - 10) / 20)
    palms = [(30, 218, 46, 66, 0.0), (368, 214, 352, 76, 0.4)]
    for (bx, by, tx, ty, _) in palms:
        for i in range(60):
            u = i / 59; x = bx + (tx - bx) * u + 10 * math.sin(math.pi * u) * (1 if tx > bx else -1); y = by + (ty - by) * u
            disc(c, x, y, 2.4 - u * 0.8, 14)
            if i % 4 == 0: c.put(x - 1, y, 6); c.put(x + 1, y, 6)
    gulls = [(r.uniform(40, 360), r.uniform(60, 110), r.random()) for _ in range(4)]
    frames = []
    for f in range(N):
        d = c.copy(); t = f / N
        for (x, y, ph) in glints:
            if math.sin(TAU * (t * 2 + ph)) > 0.7: d.put(x, y, 3); d.put(x + 1, y, 2)
        hook = 256 + 3 * math.sin(TAU * t)
        line(d, 256, 28, hook, 74, 1, 1, 6); d.rect(hook - 1, 74, hook + 2, 77, 9)
        for (x0, y0, ph) in gulls:
            x = x0 + 40 * math.cos(TAU * (t + ph)); y = y0 + 8 * math.sin(TAU * (t + ph))
            up = math.sin(TAU * (t * 3 + ph)) > 0.5
            d.put(x, y, 3); d.put(x - 1, y - (1 if up else 0), 3); d.put(x + 1, y - (1 if up else 0), 3)
            d.put(x - 2, y - (2 if up else 0), 3); d.put(x + 2, y - (2 if up else 0), 3); d.put(x, y + 1, 2)
        for (bx, by, tx, ty, ph) in palms:
            sway = 0.07 * math.sin(TAU * (t + ph))
            for k in range(11):
                a = math.pi + k * math.pi / 10 + sway + 0.05 * math.sin(TAU * (t * 2 + k / 3))
                ln = 34 + 8 * hn(k, 0, int(tx))
                for i in range(int(ln)):
                    u = i / ln; x = tx + math.cos(a) * ln * u; y = ty + math.sin(a) * ln * u * 0.7 + 22 * u * u
                    wdt = 3 * math.sin(math.pi * min(1., u * 1.3))
                    for j in range(int(wdt) + 1):
                        d.put(x, y + j, 13 if j == 0 else 12)
                        if j and i % 2: d.put(x - 1, y + j + 1, 12)
            blob(d, tx, ty, 4, [13, 12], squash=0.8, seed=3)
        frames.append(d)
    return pal, frames, 1

SCENES = {'sakura': sakura, 'night': night, 'shore': shore, 'snow': snow, 'autumn': autumn, 'dunes': dunes,
          'rain': rain, 'lake': lake, 'lavender': lavender, 'zen': zen, 'aurora': aurora,
          'krakow': krakow, 'paris': paris, 'tokyo': tokyo, 'newyork': newyork, 'sanfrancisco': sanfrancisco,
          'london': london, 'rome': rome, 'barcelona': barcelona}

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
