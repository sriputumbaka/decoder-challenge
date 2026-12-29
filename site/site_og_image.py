# Provenance: copied from unitaryfoundation/synthesis-challenge
#   path: site/site_og_image.py
#   commit: 5122456354e3ca421966a8ebd72bc97bb2803def
#   adapted: only the PNG writer and the idea of a card drawn at build time are left; the drawing is this board's own
"""The preview card a shared link shows: a 1200 x 630 PNG, drawn with the standard library alone.

It follows the look of unitary.foundation: a flat white page, the yellow band that carries the wordmark, Manrope
headings, yellow marker behind the words that matter, and black labels in Space Mono. The repository takes no image
file, so the card is drawn at build time. It carries no result, so it never goes out of date.
"""

import functools
import math
import re
import struct
import zlib

import site_assets
from site_og_outlines import OUTLINES

WIDTH = 1200
HEIGHT = 630
SAMPLES = 5  # lines sampled in each row of pixels; along a line the coverage is exact

BLACK, WHITE, YELLOW = (17, 17, 17), (255, 255, 255), (255, 255, 0)
GRID, QUIET = (84, 84, 84), (207, 207, 207)
MARGIN = 64


def _contours(path):
    """The closed outlines of an SVG path with the absolute commands M, L, H, V, Q and Z, as lists of points."""
    out, at = [], (0.0, 0.0)
    for command, numbers in re.findall(r"([A-Za-z])([^A-Za-z]*)", path):
        v = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", numbers)]
        if command == "M":
            out.append([])
            points = list(zip(v[::2], v[1::2]))
        elif command == "L":
            points = list(zip(v[::2], v[1::2]))
        elif command == "H":
            points = [(x, at[1]) for x in v]
        elif command == "V":
            points = [(at[0], y) for y in v]
        elif command == "Q":
            points = []
            for cx, cy, x, y in zip(*[iter(v)] * 4):
                (x0, y0), n = at, 8
                points += [((1 - t) ** 2 * x0 + 2 * t * (1 - t) * cx + t * t * x,
                            (1 - t) ** 2 * y0 + 2 * t * (1 - t) * cy + t * t * y) for t in (i / n for i in range(1, n + 1))]
                at = (x, y)
        elif command == "Z":
            continue
        else:
            raise ValueError(f"og-image: path command {command!r} is not supported")
        out[-1] += points
        at = out[-1][-1]
    return out


def _fill(rows, contours, color, x=0.0, y=0.0, scale=1.0):
    """Fill outlines, scaled and then moved to (x, y), by the nonzero rule. The edges are smoothed."""
    edges = []
    for contour in contours:
        points = [(x + px * scale, y + py * scale) for px, py in contour]
        for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
            if ay != by:
                edges.append((ay, by, ax, bx, 1) if ay < by else (by, ay, bx, ax, -1))
    if not edges:
        return
    for row in range(max(0, math.floor(min(e[0] for e in edges))), min(HEIGHT, math.ceil(max(e[1] for e in edges)))):
        near = [e for e in edges if e[0] < row + 1 and e[1] > row]
        cover = {}
        for s in range(SAMPLES):
            at = row + (s + 0.5) / SAMPLES
            winding, start = 0, 0.0
            for cross, turn in sorted((ax + (at - ay) * (bx - ax) / (by - ay), turn)
                                      for ay, by, ax, bx, turn in near if ay <= at < by):
                if winding == 0:
                    start = cross
                winding += turn
                if winding == 0:
                    for px in range(max(0, math.floor(start)), min(WIDTH, math.ceil(cross))):
                        cover[px] = cover.get(px, 0.0) + min(cross, px + 1) - max(start, px)
        for px, amount in cover.items():
            a = min(1.0, amount / SAMPLES)
            for i in range(3):
                v = rows[row][3 * px + i]
                rows[row][3 * px + i] = int(v + (color[i] - v) * a + 0.5)


def _rect(rows, x, y, w, h, color):
    _fill(rows, [[(x, y), (x + w, y), (x + w, y + h), (x, y + h)]], color)


def _disc(rows, x, y, radius, color):
    _fill(rows, [[(x + radius * math.cos(k * math.pi / 32), y + radius * math.sin(k * math.pi / 32)) for k in range(64)]],
          color)


def _line(rows, a, b, width, color):
    """A line along x or y between two points, with square ends that close a corner."""
    (x0, y0), (x1, y1), h = min(a, b), max(a, b), width / 2
    _rect(rows, x0 - h, y0 - h, x1 - x0 + width, y1 - y0 + width, color)


def _width(text, size):
    return OUTLINES[text][0] * size / 1000


def _text(rows, text, x, y, size, color):
    """A line of text of site_og_outlines.py with its baseline at y."""
    _fill(rows, _contours(OUTLINES[text][1]), color, x, y, size / 1000)


def _wordmark(rows, x, y, scale):
    """The Foundation's wordmark (site_assets.UF_LOGO): the notched yellow block, then the lettering."""
    block, *lettering = re.findall(r' d="([^"]+)"', site_assets.UF_LOGO)
    _fill(rows, _contours(block), YELLOW, x, y, scale)
    for path in lettering:
        _fill(rows, _contours(path), BLACK, x, y, scale)


def _decoding_graph(rows, x, y, step):
    """A grid of checks: four detection events (yellow) and the two error chains a decoder pairs them with. The upper
    pair is the logo's (site_assets.MARK)."""
    n = 5
    points = {(i, j): (x + i * step, y + j * step) for i in range(n) for j in range(n)}
    for i in range(n):
        _line(rows, points[i, 0], points[i, n - 1], 1.5, GRID)
        _line(rows, points[0, i], points[n - 1, i], 1.5, GRID)
    chains = (((0, 0), (1, 0), (1, 1), (2, 1)), ((4, 2), (4, 3), (3, 3), (2, 3)))
    for p in set(points) - {p for chain in chains for p in chain}:
        _disc(rows, *points[p], 6, QUIET)
    for chain in chains:
        for a, b in zip(chain, chain[1:]):
            _line(rows, points[a], points[b], 9, YELLOW)
        for end in (chain[0], chain[-1]):
            _disc(rows, *points[end], 17, YELLOW)


def _png(rows):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + bytes(r) for r in rows), 9)) + chunk(b"IEND", b""))


@functools.lru_cache(maxsize=1)
def og_image_png():
    """The card as PNG bytes."""
    rows = [bytearray(bytes(WHITE) * WIDTH) for _ in range(HEIGHT)]

    # The band and the wordmark, joined as at the top of unitary.foundation.
    _rect(rows, 0, 0, WIDTH, 40, YELLOW)
    _rect(rows, 0, 0, MARGIN, 24 + 69 * 1.4, YELLOW)
    _wordmark(rows, MARGIN, 24, 1.4)

    _text(rows, "Decoder", MARGIN - 7, 268, 124, BLACK)
    _text(rows, "Challenge", MARGIN - 7, 388, 124, BLACK)
    marked = "quantum error correction"
    _text(rows, "Better decoders for", MARGIN, 486, 42, BLACK)
    _rect(rows, MARGIN - 4, 507, _width(marked, 42) + 8, 42, YELLOW)
    _text(rows, marked, MARGIN, 540, 42, BLACK)

    label = "Open leaderboard"
    _rect(rows, 756, 128, 380, 438, BLACK)
    _decoding_graph(rows, 802, 174, 72)
    _text(rows, label, 756 + (380 - _width(label, 26)) / 2, 534, 26, YELLOW)
    return _png(rows)
