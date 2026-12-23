#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A purely procedural, deterministic illustration rendered with the Python
standard library only: an orange tabby sits bolt upright beside a toppled
teal mug, staring straight at the viewer with enormous innocent eyes --
while a coffee drop hangs from its whisker, one white paw is stained, and
a trail of tiny coffee pawprints leads from the puddle right to the cat.

Rendered at 2048x2048 and box-downscaled to 1024x1024 for smooth edges.
Writes /output/entry.png. No network, no assets, no randomness.
"""

import math
import os
import struct
import zlib

S = 2                      # supersampling factor
W = H = 1024 * S
buf = bytearray(W * H * 3)


def C(hexstr):
    return (int(hexstr[1:3], 16), int(hexstr[3:5], 16), int(hexstr[5:7], 16))


def mix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


def _span(y, x0, x1, col, alpha):
    """Fill one horizontal span (device pixels) with optional alpha."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(round(x0)))
    x1 = min(W - 1, int(round(x1)))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 255:
        buf[i:i + n * 3] = bytes(col) * n
    else:
        ia = 255 - alpha
        r, g, b = col
        for k in range(i, i + n * 3, 3):
            buf[k] = (r * alpha + buf[k] * ia) // 255
            buf[k + 1] = (g * alpha + buf[k + 1] * ia) // 255
            buf[k + 2] = (b * alpha + buf[k + 2] * ia) // 255


def rect(x0, y0, x1, y1, col, alpha=255):
    for y in range(int(y0 * S), int(y1 * S)):
        _span(y, x0 * S, x1 * S - 1, col, alpha)


def vgrad(x0, y0, x1, y1, top, bottom):
    """Vertical gradient rectangle."""
    ya, yb = int(y0 * S), int(y1 * S)
    for y in range(ya, yb):
        t = (y - ya) / max(1, yb - ya - 1)
        _span(y, x0 * S, x1 * S - 1, mix(top, bottom, t), 255)


def ellipse(cx, cy, rx, ry, col, alpha=255, clip=None):
    """Filled ellipse; clip=(cx,cy,rx,ry) optionally restricts it."""
    ya = max(0, int((cy - ry) * S))
    yb = min(H - 1, int((cy + ry) * S))
    for y in range(ya, yb + 1):
        fy = (y / S - cy) / ry
        if abs(fy) >= 1:
            continue
        dx = rx * math.sqrt(1 - fy * fy)
        x0, x1 = (cx - dx) * S, (cx + dx) * S
        if clip:
            ccx, ccy, crx, cry = clip
            cfy = (y / S - ccy) / cry
            if abs(cfy) >= 1:
                continue
            cdx = crx * math.sqrt(1 - cfy * cfy)
            x0 = max(x0, (ccx - cdx) * S)
            x1 = min(x1, (ccx + cdx) * S)
        _span(y, x0, x1, col, alpha)


def polygon(points, col, alpha=255, clip=None):
    """Scanline polygon fill (even-odd), optionally ellipse-clipped."""
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    ya = max(0, int(min(ys)))
    yb = min(H - 1, int(max(ys)))
    n = len(pts)
    for y in range(ya, yb + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        lo = hi = None
        if clip:
            ccx, ccy, crx, cry = clip
            cfy = (y / S - ccy) / cry
            if abs(cfy) >= 1:
                continue
            cdx = crx * math.sqrt(1 - cfy * cfy)
            lo, hi = (ccx - cdx) * S, (ccx + cdx) * S
        for i in range(0, len(xs) - 1, 2):
            x0, x1 = xs[i], xs[i + 1]
            if lo is not None:
                x0, x1 = max(x0, lo), min(x1, hi)
            _span(y, x0, x1, col, alpha)


def bez(p0, p1, p2, p3, steps=28):
    """Sample a cubic bezier segment (excluding the first point)."""
    out = []
    for i in range(1, steps + 1):
        t = i / steps
        u = 1 - t
        out.append((
            u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
            u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def blob(segments, col, alpha=255, clip=None):
    """Closed shape from cubic segments: [(p0,p1,p2,p3), ...] chained."""
    pts = [segments[0][0]]
    for seg in segments:
        pts += bez(*seg)
    polygon(pts, col, alpha, clip)


def stamp(cx, cy, r, col, alpha=255, clip=None):
    ellipse(cx, cy, r, r, col, alpha, clip)


def line(p0, p1, width, col, alpha=255, clip=None):
    """Round-capped thick line drawn as a chain of stamps."""
    dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    steps = max(1, int(dist / max(1.0, width * 0.16)))
    for i in range(steps + 1):
        t = i / steps
        stamp(p0[0] + (p1[0] - p0[0]) * t,
              p0[1] + (p1[1] - p0[1]) * t, width / 2, col, alpha, clip)


def curve(points, width, col, alpha=255, clip=None):
    """Thick polyline through points (already densely sampled)."""
    for a, b in zip(points, points[1:]):
        line(a, b, width, col, alpha, clip)


def arc(cx, cy, rx, ry, a0, a1, width, col, alpha=255, clip=None):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 6))
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    curve(pts, width, col, alpha, clip)


# ---------------------------------------------------------------- palette
WALL_TOP, WALL_BOT = C("#f9e7c8"), C("#f3cd9e")
TABLE_TOP, TABLE_BOT = C("#c08a54"), C("#96633a")
WOOD_LINE = C("#a5743f")
ORANGE, ORANGE_DK, ORANGE_LT = C("#f09a3e"), C("#d97c26"), C("#f7b563")
STRIPE = C("#c96a1e")
CREAM, CREAM_DK = C("#fff3dd"), C("#f3ddba")
PINK, PINK_DK = C("#f6a7b8"), C("#e87f97")
TEAL, TEAL_DK, TEAL_LT = C("#1f9e9a"), C("#14736f"), C("#4fc4bd")
COFFEE, COFFEE_LT, COFFEE_DK = C("#5a2d12"), C("#7c451e"), C("#3c1c09")
INK = C("#33231a")
WHITE = C("#ffffff")
GREEN = C("#3e7d4c")


def scene():
    # ---- room: warm wall, soft window glow, wooden table
    vgrad(0, 0, 1024, 692, WALL_TOP, WALL_BOT)
    # arched kitchen window: pale morning sky, wooden frame, little plant
    win = [((706, 478), (706, 216), (748, 104), (820, 104)),
           ((820, 104), (892, 104), (934, 216), (934, 478)),
           ((934, 478), (858, 478), (782, 478), (706, 478))]
    blob(win, C("#d9ecec"))
    ellipse(862, 196, 44, 44, C("#fbe3a1"))                 # morning sun
    ellipse(862, 196, 62, 62, C("#fbe3a1"), 70)
    blob([((706, 478), (740, 404), (806, 392), (862, 430)),
          ((862, 430), (902, 456), (922, 466), (934, 478)),
          ((934, 478), (858, 478), (782, 478), (706, 478))],
         C("#b9d8c8"), 200)                                # soft hill
    curve([win[0][0]] + bez(*win[0]) + bez(*win[1]), 17, C("#b98a5a"))
    line((706, 478), (934, 478), 17, C("#b98a5a"))
    line((820, 112), (820, 478), 11, C("#c79a68"))
    line((710, 302), (930, 302), 11, C("#c79a68"))
    rect(688, 478, 952, 498, C("#a5743f"))                  # sill
    # tiny potted herb on the sill
    polygon([(748, 478), (756, 446), (792, 446), (800, 478)], C("#c96f4a"))
    for dx, dy in ((-16, -34), (0, -46), (16, -34), (-8, -24), (9, -25)):
        line((774, 448), (774 + dx, 448 + dy), 8, C("#5d9464"))
    rect(0, 672, 1024, 692, C("#e2b47e"))                   # table back edge
    vgrad(0, 692, 1024, 1024, TABLE_TOP, TABLE_BOT)
    for i, y in enumerate((748, 822, 902, 976)):            # plank seams
        rect(0, y, 1024, y + 4, WOOD_LINE, 120)
    for x, y, ln in ((90, 790, 210), (640, 860, 260), (150, 940, 300),
                     (760, 760, 180)):                      # grain hints
        line((x, y), (x + ln, y + 6), 5, WOOD_LINE, 70)

    # ---- soft contact shadows
    ellipse(365, 952, 265, 46, C("#7c4f28"), 120)
    ellipse(800, 838, 235, 40, C("#7c4f28"), 110)

    # ---- coffee puddle (under mug, spreading toward the cat)
    blob([((612, 798), (560, 838), (520, 884), (548, 922)),
          ((548, 922), (575, 958), (665, 966), (745, 952)),
          ((745, 952), (850, 972), (962, 950), (978, 902)),
          ((978, 902), (992, 852), (940, 812), (862, 800)),
          ((862, 800), (760, 782), (662, 772), (612, 798))], COFFEE)
    blob([((640, 820), (600, 852), (592, 892), (628, 916)),
          ((628, 916), (700, 940), (820, 936), (900, 912)),
          ((900, 912), (952, 888), (930, 842), (862, 830)),
          ((862, 830), (760, 812), (678, 802), (640, 820))], COFFEE_LT, 150)
    arc(720, 884, 120, 26, math.pi * 1.08, math.pi * 1.62, 9, WHITE, 48)
    arc(872, 862, 62, 15, math.pi * 1.1, math.pi * 1.7, 7, WHITE, 42)
    for x, y, r in ((505, 858, 10), (530, 800, 7), (985, 838, 9),
                    (960, 968, 8), (600, 972, 7)):          # splatters
        ellipse(x, y, r, r * 0.62, COFFEE, 220)

    # (pawprint trail is drawn in the foreground, after the cat)

    # ---- the mug, on its side, mouth toward the cat
    # handle first (behind body), looped up over the top
    arc(822, 640, 78, 86, math.pi * 1.02, math.pi * 1.98, 34, TEAL_DK)
    arc(822, 640, 78, 86, math.pi * 1.06, math.pi * 1.94, 22, TEAL)
    # body: horizontal cylinder with a soft vertical shade
    blob([((668, 612), (760, 596), (880, 598), (922, 622)),
          ((922, 622), (946, 672), (946, 758), (920, 806)),
          ((920, 806), (830, 830), (730, 830), (668, 812)),
          ((668, 812), (640, 748), (640, 676), (668, 612))], TEAL)
    blob([((668, 742), (770, 764), (880, 762), (940, 736)),
          ((940, 736), (942, 776), (934, 796), (920, 806)),
          ((920, 806), (830, 830), (730, 830), (668, 812)),
          ((668, 812), (652, 782), (656, 758), (668, 742))], TEAL_DK, 130)
    arc(800, 646, 118, 30, math.pi * 1.12, math.pi * 1.78, 20, TEAL_LT, 150)
    ellipse(922, 714, 28, 90, TEAL_DK, 200)                 # base end
    ellipse(918, 714, 20, 78, TEAL, 170)
    # mouth: rim ring + dark coffee inside, tilted toward viewer
    ellipse(664, 712, 58, 104, TEAL_LT)
    ellipse(664, 712, 46, 90, TEAL_DK)
    ellipse(660, 716, 38, 78, COFFEE_DK)
    ellipse(648, 748, 24, 42, COFFEE, 200)
    arc(640, 668, 26, 52, math.pi * 0.95, math.pi * 1.55, 9, WHITE, 110)
    # coffee still pouring out of the mouth into the puddle
    blob([((622, 758), (606, 800), (606, 836), (626, 862)),
          ((626, 862), (644, 838), (652, 800), (648, 766)),
          ((648, 766), (640, 754), (630, 752), (622, 758))], COFFEE)
    arc(628, 806, 10, 34, math.pi * 0.9, math.pi * 1.5, 6, WHITE, 80)
    # two faint steam curls: it was hot, and it was just now
    for x0 in (742, 838):
        pts = [(x0 + 16 * math.sin(t * 5.2), 560 - t * 105)
               for t in [i / 24 for i in range(25)]]
        curve(pts, 10, WHITE, 125)

    # ---- THE CAT: bolt upright, paws together, butter wouldn't melt
    body_clip = (362, 668, 232, 292)
    # haunches + pear body
    ellipse(196, 806, 108, 150, ORANGE_DK)
    ellipse(528, 806, 108, 150, ORANGE_DK)
    ellipse(*body_clip[:2], body_clip[2], body_clip[3], ORANGE)
    ellipse(362, 700, 232, 262, ORANGE_LT, 90, clip=body_clip)
    for sx, sy, ln in ((176, 636, 52), (168, 712, 58), (548, 636, 52),
                       (556, 712, 58)):                     # flank stripes
        sgn = 1 if sx < 362 else -1
        line((sx, sy), (sx + sgn * ln, sy + 20), 16, STRIPE, 175,
             clip=body_clip)
    ellipse(362, 716, 118, 196, CREAM)                      # chest bib
    ellipse(362, 742, 88, 160, CREAM_DK, 80)

    # ears (behind head)
    for sgn in (-1, 1):
        cx = 362 + sgn * 168
        polygon([(cx - sgn * 92, 268), (cx - sgn * 30, 62),
                 (cx + sgn * 96, 196)], ORANGE)
        polygon([(cx - sgn * 56, 238), (cx - sgn * 26, 116),
                 (cx + sgn * 58, 196)], PINK)
        polygon([(cx - sgn * 40, 222), (cx - sgn * 22, 140),
                 (cx + sgn * 40, 196)], PINK_DK, 120)

    # head: big, round, front and centre
    head_clip = (362, 338, 238, 208)
    ellipse(362, 338, 238, 208, ORANGE)
    ellipse(362, 306, 210, 176, ORANGE_LT, 80, clip=head_clip)
    ellipse(196, 428, 86, 76, ORANGE)                       # cheeks
    ellipse(528, 428, 86, 76, ORANGE)
    for dx in (-58, 0, 58):                                 # forehead stripes
        line((362 + dx, 140), (362 + dx * 1.12, 196), 16, STRIPE, 200,
             clip=head_clip)
    for sgn in (-1, 1):                                     # cheek stripes
        line((362 + sgn * 196, 392), (362 + sgn * 146, 404), 14,
             STRIPE, 180, clip=head_clip)
        line((362 + sgn * 190, 448), (362 + sgn * 144, 450), 14,
             STRIPE, 180, clip=head_clip)
    ellipse(196, 478, 44, 26, PINK, 90)                     # blush
    ellipse(528, 478, 44, 26, PINK, 90)

    # muzzle
    ellipse(362, 462, 112, 66, CREAM)
    ellipse(362, 486, 78, 42, CREAM, 200)

    # THE EYES: huge, round, locked on the viewer. Pure innocence.
    for sgn in (-1, 1):
        ex = 362 + sgn * 96
        ellipse(ex, 344, 64, 76, WHITE)
        ellipse(ex, 344, 64, 76, CREAM_DK, 0)
        arc(ex, 344, 64, 76, math.pi * 1.02, math.pi * 1.98, 7, INK, 190)
        ellipse(ex, 350, 40, 48, GREEN)                     # iris
        ellipse(ex, 350, 40, 48, C("#5da36e"), 110)
        ellipse(ex, 352, 17, 24, INK)                       # tiny pupil
        stamp(ex - 15, 326, 13, WHITE)                      # highlights
        stamp(ex + 16, 372, 7, WHITE, 220)
        # raised brows: the picture of wounded innocence
        arc(ex, 252, 52, 30, math.pi * 1.12, math.pi * 1.88, 11,
            C("#a85a18"), 230)

    # nose + tiny flat mouth (saying nothing. absolutely nothing.)
    blob([((336, 438), (348, 428), (376, 428), (388, 438)),
          ((388, 438), (384, 456), (372, 466), (362, 466)),
          ((362, 466), (352, 466), (340, 456), (336, 438))], PINK_DK)
    stamp(350, 440, 6, WHITE, 160)
    line((362, 466), (362, 484), 6, INK, 200)
    line((330, 492), (394, 492), 7, INK, 230)               # flat little line

    # whiskers; the right-hand one is carrying evidence
    for sgn in (-1, 1):
        for dy, tilt in ((-16, -26), (2, -4), (20, 20)):
            line((362 + sgn * 74, 458 + dy),
                 (362 + sgn * 238, 458 + dy + tilt), 4.5,
                 C("#8a6a4a"), 190)
    # coffee drop hanging off the whisker tip, about to fall
    blob([((592, 452), (606, 478), (608, 498), (594, 510)),
          ((594, 510), (580, 510), (572, 496), (576, 478)),
          ((576, 478), (580, 464), (586, 456), (592, 452))], COFFEE)
    stamp(586, 488, 5, WHITE, 150)
    ellipse(594, 538, 7, 10, COFFEE, 220)                   # one already fell

    # tail curled neatly around the front, tip resting by the paws
    arc(362, 842, 252, 112, math.pi * 0.06, math.pi * 0.94, 54, ORANGE_DK)
    arc(362, 842, 252, 112, math.pi * 0.08, math.pi * 0.92, 42, ORANGE)
    for a in (0.22, 0.40, 0.60, 0.78):                      # tail bands
        x = 362 + 252 * math.cos(math.pi * a)
        y = 842 + 112 * math.sin(math.pi * a)
        stamp(x, y, 20, STRIPE, 150)

    # front legs pressed primly together, paws side by side
    for sgn in (-1, 1):
        lx = 362 + sgn * 50
        ellipse(lx, 800, 44, 138, ORANGE_DK)
        ellipse(lx - sgn * 4, 796, 40, 134, ORANGE)
        ellipse(lx - sgn * 10, 790, 26, 118, ORANGE_LT, 80)
        ellipse(lx, 928, 54, 35, CREAM)                     # white paw
        for tx in (-19, 19):                                # toe lines
            line((lx + tx, 910), (lx + tx, 940), 5, C("#ddc49c"), 255)
    line((362, 700), (362, 908), 7, C("#d98a3a"), 160)      # legs seam
    # ...and the right paw is wearing the coffee
    blob([((392, 916), (410, 900), (446, 900), (460, 918)),
          ((460, 918), (466, 940), (448, 958), (422, 958)),
          ((422, 958), (398, 956), (386, 938), (392, 916))], COFFEE, 240)
    ellipse(404, 912, 16, 10, COFFEE, 200)                   # splash lobe
    stamp(428, 924, 6, WHITE, 90)
    ellipse(478, 948, 10, 6, COFFEE, 200)                    # drip beside it

    # pawprint trail in the foreground: puddle -> stained paw. Case closed.
    for cx, cy, sc, ang in ((612, 900, 1.05, 0.55), (556, 942, 0.95, 0.4),
                            (504, 972, 0.88, 0.25)):
        ellipse(cx, cy, 16 * sc, 12 * sc, COFFEE_DK, 205)
        for dx, dy in ((-17, -13), (0, -20), (17, -13)):
            rx = cx + (dx * math.cos(ang) - dy * math.sin(ang)) * sc
            ry = cy + (dx * math.sin(ang) + dy * math.cos(ang)) * sc
            ellipse(rx, ry, 7 * sc, 8.5 * sc, COFFEE_DK, 205)


def write_png(path):
    """Box-downscale the supersampled buffer and encode a PNG."""
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = r0 + W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] +
                          buf[i1 + 4]) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] +
                          buf[i1 + 5]) >> 2
            o += 3
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        raw += out[y * 3072:(y + 1) * 3072]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    scene()
    os.makedirs("/output", exist_ok=True)
    write_png("/output/entry.png")


if __name__ == "__main__":
    main()
