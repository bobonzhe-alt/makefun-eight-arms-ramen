#!/usr/bin/env python3
"""Eight Arms, One Ramen Pot.

A focused octopus chef wearing a hachimaki headband runs a busy ramen
counter with all eight arms at once: lifting the stock-pot lid, stirring
with a ladle, chopping scallions, wiping the counter, lifting noodles
with chopsticks, presenting a finished bowl, tasting with a renge spoon,
and ringing the service bell. No text, no logos.

Pure standard library. The scene is rasterised by hand (ellipses,
polygons, capsules, tapered bezier paths, alpha blending) into three
channel planes at 2x supersampling, box-downscaled to 1024x1024, and
encoded as a PNG with zlib + struct. Deterministic: no randomness,
no clock, no network.
"""

import binascii
import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor
N = SIZE * SS        # internal raster size

# ---------------------------------------------------------------- palette
OUT = (94, 42, 30)        # warm dark-brown cartoon outline
CREAM = (255, 243, 214)
CORAL = (238, 108, 72)    # octopus
CORAL_D = (205, 76, 52)
CORAL_L = (250, 146, 104)
INDIGO = (39, 75, 99)     # noren curtain
INDIGO_D = (30, 58, 79)
WOOD = (196, 138, 84)
WOOD_D = (150, 98, 58)
WOOD_XD = (112, 70, 42)
STEEL = (176, 188, 198)
STEEL_D = (120, 134, 146)
BROTH = (247, 183, 84)
NOODLE = (252, 222, 140)
GREEN = (92, 168, 92)
RED = (205, 52, 48)
WHITE = (255, 252, 244)

_tables = {}


def _blend_table(src, a):
    key = (src, a)
    t = _tables.get(key)
    if t is None:
        ia = 255 - a
        t = bytes((src * a + v * ia + 127) // 255 for v in range(256))
        _tables[key] = t
    return t


class Canvas:
    """RGB raster in three channel planes; API coords are in 1024 space."""

    def __init__(self):
        self.p = [bytearray(N * N) for _ in range(3)]

    # -- low level -----------------------------------------------------
    def hspan(self, y, x0, x1, color, a=255):
        if y < 0 or y >= N:
            return
        x0 = max(0, x0)
        x1 = min(N, x1)
        if x1 <= x0:
            return
        base = y * N
        for i in range(3):
            plane = self.p[i]
            s, e = base + x0, base + x1
            if a >= 255:
                plane[s:e] = bytes((color[i],)) * (e - s)
            elif a > 0:
                plane[s:e] = plane[s:e].translate(_blend_table(color[i], a))

    # -- shapes --------------------------------------------------------
    def rect(self, x, y, w, h, color, a=255):
        x0, x1 = round(x * SS), round((x + w) * SS)
        for yy in range(round(y * SS), round((y + h) * SS)):
            self.hspan(yy, x0, x1, color, a)

    def vgrad(self, x, y, w, h, c0, c1):
        rows = round(h * SS)
        x0, x1 = round(x * SS), round((x + w) * SS)
        y0 = round(y * SS)
        for i in range(rows):
            t = i / max(1, rows - 1)
            c = tuple(round(c0[k] + (c1[k] - c0[k]) * t) for k in range(3))
            self.hspan(y0 + i, x0, x1, c)

    def ellipse(self, cx, cy, rx, ry, color, a=255):
        cxI, cyI, rxI, ryI = cx * SS, cy * SS, rx * SS, ry * SS
        for yy in range(math.floor(cyI - ryI), math.ceil(cyI + ryI)):
            dy = (yy + 0.5 - cyI) / ryI
            if -1.0 < dy < 1.0:
                dx = rxI * math.sqrt(1.0 - dy * dy)
                self.hspan(yy, round(cxI - dx), round(cxI + dx), color, a)

    def polygon(self, pts, color, a=255):
        P = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in P]
        for yy in range(math.floor(min(ys)), math.ceil(max(ys))):
            yc = yy + 0.5
            xs = []
            for i in range(len(P)):
                x0, y0 = P[i]
                x1, y1 = P[(i + 1) % len(P)]
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.hspan(yy, round(xs[i]), round(xs[i + 1]), color, a)

    def rrect(self, x, y, w, h, r, color, a=255):
        for yy in range(round(y * SS), round((y + h) * SS)):
            cy = (yy + 0.5) / SS
            inset = 0.0
            if cy < y + r:
                d = (y + r) - cy
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            elif cy > y + h - r:
                d = cy - (y + h - r)
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            self.hspan(yy, round((x + inset) * SS),
                       round((x + w - inset) * SS), color, a)

    def capsule(self, p, q, r, color, a=255):
        dx, dy = q[0] - p[0], q[1] - p[1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * r, dx / ln * r
        self.polygon([(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny),
                      (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)],
                     color, a)
        self.ellipse(p[0], p[1], r, r, color, a)
        self.ellipse(q[0], q[1], r, r, color, a)

    def polyline(self, pts, r, color, a=255):
        for i in range(len(pts) - 1):
            self.capsule(pts[i], pts[i + 1], r, color, a)

    def path(self, pts, r0, r1, color, a=255):
        """Tapered stroke along a polyline (tentacles, steam, strands)."""
        segs = []
        total = 0.0
        for i in range(len(pts) - 1):
            ln = math.hypot(pts[i + 1][0] - pts[i][0],
                            pts[i + 1][1] - pts[i][1])
            segs.append(ln)
            total += ln
        steps = max(2, int(total / 3.0))
        for s in range(steps + 1):
            d = total * s / steps
            acc = 0.0
            for i, ln in enumerate(segs):
                if acc + ln >= d or i == len(segs) - 1:
                    t = 0.0 if ln == 0 else min(1.0, (d - acc) / ln)
                    x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t
                    y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t
                    break
                acc += ln
            r = r0 + (r1 - r0) * (s / steps)
            self.ellipse(x, y, r, r, color, a)

    def arc(self, cx, cy, rx, ry, a0, a1, r, color, a=255):
        n = max(8, int(abs(a1 - a0) * max(rx, ry) / 6.0))
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
                cy + ry * math.sin(a0 + (a1 - a0) * i / n))
               for i in range(n + 1)]
        self.polyline(pts, r, color, a)

    def rot_ellipse(self, cx, cy, rx, ry, deg, color, a=255):
        th = math.radians(deg)
        ct, st = math.cos(th), math.sin(th)
        pts = []
        for i in range(56):
            t = 2 * math.pi * i / 56
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ct - ey * st, cy + ex * st + ey * ct))
        self.polygon(pts, color, a)

    def star(self, cx, cy, r, color, a=255):
        pts = []
        for i in range(8):
            t = math.pi / 4 * i - math.pi / 2
            rad = r if i % 2 == 0 else r * 0.34
            pts.append((cx + rad * math.cos(t), cy + rad * math.sin(t)))
        self.polygon(pts, color, a)

    # -- outlined variants ---------------------------------------------
    def ell_o(self, cx, cy, rx, ry, color, ow=5.0, oc=OUT, a=255):
        self.ellipse(cx, cy, rx + ow, ry + ow, oc, a)
        self.ellipse(cx, cy, rx, ry, color, a)

    def rot_ell_o(self, cx, cy, rx, ry, deg, color, ow=5.0, oc=OUT):
        self.rot_ellipse(cx, cy, rx + ow, ry + ow, deg, oc)
        self.rot_ellipse(cx, cy, rx, ry, deg, color)

    def poly_o(self, pts, color, ow=4.0, oc=OUT, a=255):
        self.polygon(pts, color, a)
        self.polyline(pts + [pts[0]], ow, oc, a)

    def capsule_o(self, p, q, r, color, ow=4.5, oc=OUT):
        self.capsule(p, q, r + ow, oc)
        self.capsule(p, q, r, color)

    def path_o(self, pts, r0, r1, color, ow=5.0, oc=OUT):
        self.path(pts, r0 + ow, r1 + ow, oc)
        self.path(pts, r0, r1, color)

    # -- output ----------------------------------------------------------
    def downscale(self):
        mask = int.from_bytes(b"\xfe" * SIZE, "big")
        one = int.from_bytes(b"\x01" * SIZE, "big")

        def avg(a, b):
            ia = int.from_bytes(a, "big")
            ib = int.from_bytes(b, "big")
            r = ((ia & mask) >> 1) + ((ib & mask) >> 1) + ((ia & ib) & one)
            return r.to_bytes(SIZE, "big")

        out = []
        for plane in self.p:
            small = bytearray(SIZE * SIZE)
            for oy in range(SIZE):
                r0 = plane[(2 * oy) * N:(2 * oy + 1) * N]
                r1 = plane[(2 * oy + 1) * N:(2 * oy + 2) * N]
                small[oy * SIZE:(oy + 1) * SIZE] = avg(
                    avg(r0[0::2], r0[1::2]), avg(r1[0::2], r1[1::2]))
            out.append(small)
        return out

    def png_bytes(self):
        chans = self.downscale()
        raw = bytearray()
        for oy in range(SIZE):
            row = bytearray(SIZE * 3)
            s = oy * SIZE
            row[0::3] = chans[0][s:s + SIZE]
            row[1::3] = chans[1][s:s + SIZE]
            row[2::3] = chans[2][s:s + SIZE]
            raw.append(0)
            raw += row

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", binascii.crc32(tag + data)
                                  & 0xFFFFFFFF))

        ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
                + chunk(b"IEND", b""))


def bez(p0, p1, p2, p3, n=30):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                    + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                    + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return pts


# ------------------------------------------------------------------- scene
def steam(c, x, y, h, sway=26, r=13, a=120):
    pts = bez((x, y), (x - sway, y - h * 0.35),
              (x + sway, y - h * 0.65), (x - sway * 0.4, y - h))
    c.path(pts, r, r * 0.45, WHITE, a)


def bowl(c, cx, cy, rx, body, rim=CREAM):
    """Ramen bowl: foot, body, rim, broth surface. Returns broth centre."""
    ry = rx * 0.34
    c.ellipse(cx, cy + ry * 1.55, rx * 0.42, ry * 0.42, OUT)
    c.ellipse(cx, cy + ry * 1.5, rx * 0.38, ry * 0.38, body)
    pts = []
    for i in range(33):
        t = math.pi * i / 32
        pts.append((cx - rx * math.cos(t), cy + ry * 1.7 * math.sin(t)))
    c.poly_o(pts, body, 4.5)
    c.ell_o(cx, cy, rx, ry, rim, 4.5)
    c.ellipse(cx, cy, rx * 0.88, ry * 0.82, BROTH)
    return cy


def toppings(c, cx, cy, rx):
    # noodle swirls
    for dx, dy, r in ((-0.4, 0.0, 0.30), (0.05, -0.25, 0.34),
                      (0.42, 0.12, 0.27)):
        c.arc(cx + dx * rx, cy + dy * rx * 0.34, r * rx, r * rx * 0.4,
              0.2, 5.6, 4.5, NOODLE)
    # halved egg
    ex, ey = cx + rx * 0.48, cy - rx * 0.10
    c.ell_o(ex, ey, rx * 0.20, rx * 0.15, WHITE, 3.5)
    c.ellipse(ex, ey, rx * 0.10, rx * 0.085, (244, 158, 44))
    # narutomaki slice (pink swirl, no text)
    nx, ny = cx - rx * 0.55, cy - rx * 0.06
    c.ell_o(nx, ny, rx * 0.17, rx * 0.13, WHITE, 3.5)
    c.arc(nx, ny, rx * 0.09, rx * 0.065, 0, 5.2, 3.5, (240, 120, 150))
    # scallion confetti
    for dx, dy in ((-0.2, 0.18), (0.25, 0.22), (-0.05, -0.3), (0.62, -0.28),
                   (-0.72, 0.15)):
        c.ellipse(cx + dx * rx, cy + dy * rx * 0.34, 6, 4.5, GREEN)
        c.ellipse(cx + dx * rx, cy + dy * rx * 0.34, 2.6, 2, CREAM)


def draw():
    c = Canvas()

    # ---- warm kitchen wall -------------------------------------------
    c.vgrad(0, 0, SIZE, SIZE, (252, 228, 182), (240, 190, 130))
    # subtle wall tiles behind the counter line
    for x in range(0, SIZE, 128):
        c.rect(x, 470, 3, 340, (255, 240, 210), 70)
    for y in range(470, 810, 85):
        c.rect(0, y, SIZE, 3, (255, 240, 210), 70)
    # warm glow behind the chef
    c.ellipse(512, 520, 430, 400, (255, 214, 140), 55)
    c.ellipse(512, 520, 320, 300, (255, 224, 160), 55)

    # ---- noren curtain (plain panels, ring motif, no text) ------------
    c.rect(36, 58, 952, 16, WOOD_XD)
    c.ellipse(36, 66, 16, 16, WOOD_XD)
    c.ellipse(988, 66, 16, 16, WOOD_XD)
    for i in range(5):
        x = 66 + i * 182
        col = INDIGO if i % 2 == 0 else INDIGO_D
        pts = [(x, 74), (x + 168, 74), (x + 168, 238)]
        for k in range(8, -1, -1):          # scalloped hem
            pts.append((x + 168 * k / 8, 238 + 14 * math.sin(math.pi * k / 8)))
        c.poly_o(pts, col, 4)
        c.arc(x + 84, 158, 27, 27, 0, 2 * math.pi, 5, CREAM, 170)
        c.ellipse(x + 84, 158, 7, 7, CREAM, 170)

    # string lights under the noren
    for x0, x1 in ((60, 430), (594, 964)):
        pts = bez((x0, 262), (x0 + (x1 - x0) * 0.3, 306),
                  (x0 + (x1 - x0) * 0.7, 306), (x1, 262))
        c.polyline(pts, 2.5, WOOD_XD, 180)
        for i in range(1, 8):
            bx, by = pts[i * len(pts) // 8]
            c.ellipse(bx, by + 13, 19, 19, (255, 200, 96), 110)
            c.ell_o(bx, by + 13, 10, 12, (255, 204, 102), 2.5)

    # ---- paper lanterns ----------------------------------------------
    for lx in (118, 906):
        c.capsule((lx, 252), (lx, 292), 3, WOOD_XD)
        c.ellipse(lx, 378, 104, 116, (255, 205, 110), 70)
        c.ell_o(lx, 378, 60, 78, (255, 198, 96), 4.5)
        for s in (-0.62, -0.32, 0.0, 0.32, 0.62):
            c.arc(lx, 378, 60 * abs(s) + 6, 76, -math.pi / 2, math.pi / 2,
                  2.2, (214, 140, 62), 170)
            c.arc(lx, 378, 60 * abs(s) + 6, 76, math.pi / 2, 3 * math.pi / 2,
                  2.2, (214, 140, 62), 170)
        c.rrect(lx - 24, 292, 48, 16, 5, WOOD_XD)
        c.rrect(lx - 24, 448, 48, 16, 5, WOOD_XD)
        c.capsule((lx, 464), (lx, 492), 3, RED)
        c.ellipse(lx, 500, 7, 12, RED)

    # ---- side shelves with jars and stacked bowls ---------------------
    for sx, flip in ((36, 1), (988, -1)):
        c.rrect(min(sx, sx + flip * 216), 512, 216, 14, 5, WOOD_D)
        for j, (w, h, col) in enumerate(((44, 66, (214, 120, 80)),
                                         (38, 52, (120, 168, 140)),
                                         (48, 74, (226, 176, 96)))):
            jx = sx + flip * (34 + j * 66)
            c.rrect(jx - w / 2, 512 - h, w, h, 9, col)
            c.rrect(jx - w / 2 + 4, 512 - h - 12, w - 8, 14, 5, WOOD_XD)
            c.rect(jx - w / 2 + 7, 512 - h + 10, 8, h - 24, WHITE, 90)

    # ---- counter -------------------------------------------------------
    c.polygon([(0, 798), (SIZE, 798), (SIZE, 858), (0, 858)], WOOD)
    c.rect(0, 798, SIZE, 8, (226, 170, 110))
    for x in range(90, SIZE, 170):
        c.rect(x, 806, 4, 52, WOOD_D, 120)
    c.vgrad(0, 858, SIZE, SIZE - 858, WOOD_D, WOOD_XD)
    for x in range(0, SIZE, 146):
        c.rect(x, 858, 5, SIZE - 858, (84, 50, 30), 160)
    c.rect(0, 858, SIZE, 10, (84, 50, 30), 200)

    # ---- the eight arms (roots hidden behind the body) ----------------
    # L1 lifts the pot lid, L2 stirs with a ladle, L3 chops scallions,
    # L4 wipes the counter; R1 lifts noodles with chopsticks, R2 presents
    # a finished bowl, R3 tastes with a renge spoon, R4 rings the bell.
    def draw_arm(pts, r0=34):
        c.path_o(pts, r0, 19, CORAL, 5.5)
        # cream suckers along the arm
        for i in range(4, len(pts) - 2, 5):
            t = i / (len(pts) - 1)
            r = (r0 + (19 - r0) * t) * 0.34
            c.ellipse(pts[i][0], pts[i][1] + r * 0.9, r, r * 0.8,
                      (255, 214, 178), 210)

    # five arms reach out from behind the body
    for pts in (
        bez((392, 448), (268, 392), (212, 338), (240, 284)),   # L1 lid
        bez((362, 548), (252, 566), (198, 596), (206, 630)),   # L2 ladle
        bez((634, 436), (776, 366), (846, 338), (830, 290)),   # R1 sticks
        bez((656, 544), (792, 576), (852, 618), (846, 664)),   # R2 bowl
        bez((626, 722), (748, 808), (800, 816), (824, 790)),   # R4 bell
    ):
        draw_arm(pts)

    # ---- body, apron, head ---------------------------------------------
    c.ell_o(512, 512, 202, 262, CORAL, 6)
    c.ellipse(600, 540, 130, 210, CORAL_D, 70)        # soft side shade
    c.ellipse(428, 420, 96, 140, CORAL_L, 90)         # soft highlight
    # apron
    c.poly_o([(402, 618), (622, 618), (664, 806), (360, 806)], CREAM, 5)
    c.capsule_o((436, 626), (452, 590), 9, CREAM, 3.5)   # straps
    c.capsule_o((588, 626), (572, 590), 9, CREAM, 3.5)
    c.rrect(452, 700, 120, 84, 12, WHITE)             # pocket
    c.polyline([(452, 712), (572, 712), (572, 784), (452, 784), (452, 712)],
               3, (214, 150, 110))
    for i in range(6):                                # stitch dashes
        c.capsule((386 + i * 44, 790), (404 + i * 44, 790), 3, RED)
    # red neckerchief
    c.poly_o([(452, 596), (572, 596), (512, 668)], RED, 4.5)
    c.ell_o(512, 600, 20, 16, (176, 38, 36), 4)

    # two arms work in front of the apron so every arm stays readable
    # (L4, the wiping arm, is drawn later, over the counter and board)
    draw_arm(bez((418, 652), (398, 742), (430, 762), (458, 738)), 27)  # L3
    draw_arm(bez((612, 652), (706, 668), (728, 624), (704, 598)), 27)  # R3

    # ---- face: focused, delighted, looking up at the noodles ----------
    for ex in (444, 580):
        c.ell_o(ex, 478, 36, 44, WHITE, 5)
        c.ellipse(ex + 11, 462, 17, 21, (52, 34, 30))
        c.ellipse(ex + 17, 452, 6.5, 8, WHITE)
        c.ellipse(ex + 4, 474, 3.5, 4.5, WHITE, 220)
    # determined brows, angled down toward the middle
    c.capsule((406, 426), (478, 442), 10, OUT)
    c.capsule((618, 426), (546, 442), 10, OUT)
    # open smile: dark mouth, tongue, smile creases
    c.ell_o(512, 562, 34, 27, (110, 40, 36), 4.5)
    c.ellipse(512, 574, 20, 12, (240, 130, 140))
    c.arc(512, 552, 48, 34, 0.25, 1.15, 5, OUT)
    c.arc(512, 552, 48, 34, math.pi - 1.15, math.pi - 0.25, 5, OUT)
    # blush
    c.ellipse(384, 548, 34, 20, (248, 140, 120), 150)
    c.ellipse(640, 548, 34, 20, (248, 140, 120), 150)

    # ---- hachimaki headband ---------------------------------------------
    band = [(338, 330), (420, 306), (604, 306), (686, 330),
            (686, 378), (604, 356), (420, 356), (338, 378)]
    c.poly_o(band, WHITE, 5)
    c.ell_o(512, 331, 27, 25, RED, 4)
    # knot and short tapered flying tails on the right
    c.poly_o([(686, 326), (764, 298), (756, 330), (698, 354)], WHITE, 4.5)
    c.poly_o([(692, 358), (766, 380), (748, 408), (688, 386)], WHITE, 4.5)
    c.ell_o(690, 348, 20, 22, WHITE, 4.5)
    # sweat drop of honest effort, flying off the left of the headband
    c.poly_o([(352, 234), (368, 264), (370, 284), (352, 300),
              (334, 284), (336, 264)], (140, 205, 240), 4)
    c.ellipse(343, 282, 5, 8, WHITE, 200)

    # ---- stock pot (left), broth, ladle, lifted lid ---------------------
    c.ellipse(222, 812, 150, 20, (84, 50, 30), 110)   # contact shadow
    c.rrect(104, 778, 236, 30, 8, (70, 66, 70))       # burner
    for i in range(5):
        c.ellipse(140 + i * 42, 786, 11, 7, (250, 140, 60))
    c.poly_o([(102, 648), (342, 648), (330, 782), (114, 782)], STEEL, 5)
    c.rect(102, 648, 240, 20, STEEL_D)
    c.ellipse(222, 716, 96, 52, WHITE, 70)            # steel sheen
    c.capsule((102, 690), (76, 700), 10, STEEL_D)     # handles
    c.capsule((342, 690), (368, 700), 10, STEEL_D)
    c.ell_o(222, 648, 122, 30, STEEL_D, 4.5)
    c.ellipse(222, 648, 108, 24, BROTH)
    for dx, dy in ((-52, -4), (8, 6), (58, -6), (-14, -10)):
        c.arc(222 + dx, 648 + dy, 26, 8, 0.2, 5.8, 4, NOODLE)
    # ladle from L2 tip down into the broth
    c.capsule_o((206, 630), (262, 672), 7, WOOD_D, 3.5)
    c.ell_o(276, 680, 30, 15, WOOD, 4)
    c.ellipse(276, 676, 22, 10, BROTH)
    # lifted lid, tilted, dripping
    c.rot_ell_o(222, 330, 104, 34, -16, STEEL, 5)
    c.rot_ellipse(222, 322, 88, 24, -16, (205, 216, 224))
    c.capsule_o((240, 300), (240, 284), 8, WOOD_XD, 3.5)
    for dx, dy in ((-64, 44), (-6, 58), (52, 40)):
        c.ellipse(222 + dx, 330 + dy, 6, 10, (247, 200, 120))
        c.capsule((222 + dx, 330 + dy - 16), (222 + dx, 330 + dy - 6),
                  2.5, (247, 200, 120))

    # ---- chopping board + scallions + knife (L3) -------------------------
    c.ellipse(462, 850, 118, 16, (84, 50, 30), 100)
    c.rrect(362, 792, 200, 52, 14, (226, 178, 118))
    c.polyline([(362, 806), (562, 806)], 3, WOOD_D, 140)
    for i, (gx, gy) in enumerate(((408, 812), (438, 824), (470, 810),
                                  (500, 826), (528, 814), (452, 834),
                                  (492, 838))):
        c.ell_o(gx, gy, 13, 9, GREEN if i % 2 else (140, 205, 120), 3)
        c.ellipse(gx, gy, 5.5, 4, CREAM)
    # knife blade down to the board, handle in L3's grip
    c.poly_o([(462, 742), (530, 792), (508, 808), (448, 762)],
             (214, 224, 232), 4)
    c.polyline([(462, 742), (522, 790)], 3, STEEL_D, 160)
    c.capsule_o((458, 738), (428, 710), 10, WOOD_XD, 3.5)
    c.arc(486, 772, 44, 44, -2.4, -1.2, 4, OUT, 160)  # chop motion
    c.arc(486, 772, 62, 62, -2.4, -1.2, 4, OUT, 110)

    # ---- wiping arm + folded cloth (L4), drawn over board and counter -----
    draw_arm(bez((404, 762), (356, 828), (326, 852), (316, 860)), 27)
    c.rot_ellipse(312, 876, 68, 27, -8, (84, 50, 30), 90)   # shadow
    c.poly_o([(246, 848), (350, 834), (382, 862), (292, 884), (242, 868)],
             (120, 180, 205), 4.5)
    c.polyline([(264, 852), (350, 842)], 4, WHITE, 210)
    c.polyline([(262, 868), (342, 858)], 4, WHITE, 210)
    c.arc(312, 860, 92, 38, 3.3, 5.7, 4.5, WHITE, 180)  # wipe swoosh

    # ---- main bowl + lifted noodles (R1) ----------------------------------
    c.ellipse(692, 856, 128, 18, (84, 50, 30), 110)
    bowl(c, 692, 788, 112, INDIGO)
    toppings(c, 692, 788, 112)
    # noodle strands from bowl up to the bundle
    for i, dx in enumerate((-34, -18, -4, 10, 24, 38)):
        pts = bez((692 + dx, 780), (716 + dx * 0.7, 660),
                  (728 + dx * 0.5, 548), (742 + dx * 0.55, 452))
        c.path(pts, 5.5, 5.5, OUT)
        c.path(pts, 3.6, 3.6, NOODLE)
    # bundle wound around the chopsticks
    for i in range(4):
        c.arc(742, 446 - i * 13, 40 - i * 4, 15, 0.15, math.pi - 0.15,
              6, NOODLE)
        c.arc(742, 446 - i * 13, 40 - i * 4, 15, 0.15, math.pi - 0.15,
              2.2, (226, 178, 92))
    # chopsticks from R1 grip to the bundle
    c.capsule_o((830, 290), (758, 438), 6.5, WOOD_XD, 3)
    c.capsule_o((812, 306), (726, 442), 6.5, (140, 88, 52), 3)

    # ---- presented bowl (R2) ----------------------------------------------
    bowl(c, 846, 624, 96, RED)
    toppings(c, 846, 624, 96)

    # ---- renge spoon tasting (R3) ------------------------------------------
    c.capsule_o((704, 598), (662, 578), 7, WHITE, 3.5)
    c.rot_ell_o(640, 570, 34, 20, -24, WHITE, 4)
    c.rot_ellipse(640, 568, 24, 13, -24, BROTH)

    # ---- service bell (R4), clear of the rabbit customer's ears -------------
    c.ellipse(838, 852, 58, 12, (84, 50, 30), 110)
    c.ell_o(838, 844, 52, 13, STEEL_D, 4)
    pts = [(838 + 44 * math.cos(math.pi * i / 20),
            844 - 46 * math.sin(math.pi * i / 20)) for i in range(21)]
    c.poly_o(pts, (246, 196, 84), 4.5)
    c.ellipse(820, 818, 14, 20, WHITE, 130)
    c.ell_o(838, 792, 10, 10, STEEL_D, 3.5)
    c.arc(838, 822, 72, 72, -2.5, -0.7, 4.5, OUT, 160)
    c.star(916, 786, 15, (255, 226, 150))

    # ---- grip curls over handles -------------------------------------------
    for gx, gy in ((240, 284), (206, 630), (458, 738), (316, 860),
                   (830, 290), (704, 598), (824, 790)):
        c.ell_o(gx, gy, 21, 21, CORAL, 5)
        c.ellipse(gx - 6, gy - 7, 7, 5.5, CORAL_L)
    # R2 tip cupped under the presented bowl
    c.ell_o(846, 688, 30, 20, CORAL, 5)

    # ---- steam + sparkles ----------------------------------------------------
    steam(c, 176, 618, 190, 30, 14, 115)
    steam(c, 272, 614, 150, -24, 12, 100)
    steam(c, 646, 762, 120, 22, 11, 105)
    steam(c, 812, 598, 104, -20, 10, 100)
    steam(c, 884, 600, 84, 18, 9, 90)
    for sx, sy, sr in ((128, 262, 17), (906, 238, 15), (742, 372, 16),
                       (958, 724, 14), (96, 560, 13)):
        c.star(sx, sy, sr, (255, 226, 150))

    # ---- waiting customers (backs of heads, foreground) ----------------------
    # cat, bottom left: tall ears on a round head, seen from behind
    c.poly_o([(66, 972), (52, 884), (128, 936)], (58, 74, 92), 5)
    c.poly_o([(224, 972), (238, 884), (162, 936)], (58, 74, 92), 5)
    c.polygon([(76, 946), (68, 904), (108, 934)], (240, 150, 160))
    c.polygon([(214, 946), (222, 904), (182, 934)], (240, 150, 160))
    c.ell_o(145, 1002, 102, 88, (58, 74, 92), 5)
    c.arc(145, 986, 58, 40, 0.4, 2.7, 5, (86, 104, 126))   # head sheen
    # rabbit, bottom right
    c.rot_ell_o(868, 930, 29, 84, -9, (150, 140, 168), 5)
    c.rot_ell_o(960, 930, 29, 84, 9, (150, 140, 168), 5)
    c.rot_ellipse(868, 936, 14, 60, -9, (244, 178, 192))
    c.rot_ellipse(960, 936, 14, 60, 9, (244, 178, 192))
    c.ell_o(914, 1006, 104, 84, (150, 140, 168), 5)
    c.arc(914, 992, 60, 38, 0.4, 2.7, 5, (178, 168, 194))
    return c


def main():
    img = draw().png_bytes()
    out_dir = "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        with open(path, "wb") as fh:
            fh.write(img)
    except OSError:
        path = os.path.join(os.getcwd(), "entry.png")
        with open(path, "wb") as fh:
            fh.write(img)
    print("Eight Arms, One Ramen Pot")
    print("wrote %s (%d bytes, %dx%d PNG)" % (path, len(img), SIZE, SIZE))


if __name__ == "__main__":
    main()
