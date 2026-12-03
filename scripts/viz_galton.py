"""galton: a Galton board. Balls drop one after another, bounce left or right off rows of pegs
and pile up in bins until the pile is a bell curve.

The motion is simulated, not animated: gravity, round pegs the balls bounce off with a little
randomness, bins with dividers. Drops start slow, so single bounces can be followed, and speed up
into a stream. A counter shows the balls dropped; when the last one lands, a bell curve fitted
to the pile (its own mean and spread) is drawn over the bins and the end line answers the hook.
Every peg hit ticks, pitched by row, so it sounds like rain turning into a pattern. For "why do
random choices make a bell curve", the normal distribution, luck vs averages.

Settings:
  balls        how many balls drop (default 600; at least 1, 200 to 1500 look good)
  rows         rows of pegs (default 12; 4 to 16, anything else is rejected). There is one more
               bin than rows
  question     the hook at the top, a question the end answers (falls back to "hook"); at most
               three lines (about 90 characters), a longer one is rejected
  end_line     the big line once the curve is drawn, e.g. "that's a bell curve 🔔" (a long one
               wraps onto two lines)
  end_sub      an optional smaller line under it (wraps; keep it to about 15 words)
  colors       the pile's colors, from the middle bin out to the outer ones: a list of palette
               indexes 0 to 5 or "#rrggbb" (default [1, 0, 4, 3]: amber, coral, purple, blue)
  curve_color  the bell curve's color (default "#ffffff"); it glows in the middle bin's color
  drop_seconds how long the balls take to drop (default 17)
  seed         the random seed; another number is another run (default 1)
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from viz import (FPS, H, INK, MUTED, PALETTE, SS, W, Frame, Movie, ease, ease_out, fade, fit_size,
                 hook_bottom, mix, num, overshoot, span, text_width)

CX = 520            # the board's centre line (a little left of the frame's: the apps' buttons are right)
BOARD_W = 860       # from the outer bin's outer wall to the other's
TOP_Y = 604         # the first row of pegs
LAST_MAX = 1135     # the last row of pegs never goes lower than this
FLOOR_Y = 1478      # the bins' floor, just inside the safe zone
SPOUT_Y = 546       # where balls leave the funnel
G = 2300.0          # gravity, px/s²
REST = 0.55         # how much of its speed into a peg a ball keeps
FRIC = 0.6          # how much of its speed along a peg a ball keeps on a hit
DRAG = 3.0          # sideways air drag, per second
DT = 1 / 600        # simulation step, in the simulation's own time
SPEED = 2.5         # simulation seconds per video second: the physics is tuned slow, the video plays it at
                    # about real-board speed (a ball crosses 12 rows in about 1.4 s), so the air never clogs
FLASH = 0.35        # seconds a landed ball glows before it settles into the pile's colors
T0 = -0.5           # the simulation starts before the video, so the first ball is already falling
NOTES = [2093.0, 1760.0, 1568.0, 1318.5, 1174.7, 1046.5, 880.0, 784.0, 659.3, 587.3, 523.3, 440.0,
         392.0, 329.6, 293.7, 261.6]  # a falling pentatonic scale, one note per row


def _color(v, default):
    if v is None:
        return default
    if isinstance(v, int):
        return PALETTE[v % len(PALETTE)]
    if isinstance(v, str) and v.startswith("#") and len(v) == 7:
        return tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))
    if isinstance(v, (list, tuple)) and len(v) >= 3:
        return tuple(int(c) for c in v[:3])
    return default


def _wrap(s: str, size: int, max_w: float, weight: str) -> list[str]:
    lines, cur = [], ""
    for word in s.split():
        test = f"{cur} {word}".strip()
        if cur and text_width(test, size, weight) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = test
    return lines + [cur] if cur else lines


class Board:
    """Where everything is, for a number of rows and balls."""

    def __init__(self, rows: int, balls: int):
        self.rows, self.balls = rows, balls
        self.dx = BOARD_W / (rows + 1)
        self.dy = min(self.dx * 0.7, (LAST_MAX - TOP_Y) / max(1, rows - 1))
        self.rp = self.dx * 0.16
        self.k = self.dx / 66.15          # lengths and speeds scale with the peg spacing, so every board moves alike
        self.last_y = TOP_Y + (rows - 1) * self.dy
        self.bin_top = self.last_y + self.dy * 0.5
        self.wall = 4.0
        self.inner = self.dx - self.wall
        self.pegs = np.array([(CX + (j - i / 2) * self.dx, TOP_Y + i * self.dy, i)
                              for i in range(rows) for j in range(i + 1)])
        self.bin_x = CX + (np.arange(rows + 1) - rows / 2) * self.dx
        self.set_radius(min(self.dx * 0.12, 9.0))

    def set_radius(self, r: float):
        self.r = r
        self.m = max(1, int(self.inner // (2 * r)))
        self.s = self.inner / self.m
        self.vs = 2 * r if self.m == 1 else math.sqrt(max((2 * r) ** 2 - (self.s / 2) ** 2, r * r))
        self.per = self.m if self.m == 1 else self.m - 0.5     # balls per level, on average

    def pile_h(self, n: float) -> float:
        """How high n balls stand in a bin, floor to the top of the top ball."""
        levels = n / self.per
        return levels * self.vs + (2 * self.r - self.vs) * min(1.0, levels)

    def slot(self, k: int, n: int, order: list[list[int]]) -> tuple[float, float]:
        """Where the nth ball in bin k comes to rest."""
        level = 0
        while True:
            cnt = self.m if (self.m == 1 or level % 2 == 0) else self.m - 1
            if n < cnt:
                break
            n -= cnt
            level += 1
        perm = order[level % len(order)]
        col = [p for p in perm if p < cnt][n]
        x = self.bin_x[k] + (col - (cnt - 1) / 2) * self.s
        return x, FLOOR_Y - self.r - level * self.vs


def simulate(b: Board, spawn: np.ndarray, seed: int):
    """Runs the board. Returns per-frame positions and phases, peg hits, landings and bins."""
    rng = np.random.default_rng(seed)
    n = len(spawn)
    x = np.full(n, float(CX))
    y = np.full(n, float(SPOUT_Y))
    vx = np.zeros(n)
    vy = np.zeros(n)
    phase = np.zeros(n, np.int8)     # 0 waiting, 1 among the pegs, 2 falling into a bin, 3 at rest
    sx, sy = np.zeros(n), np.zeros(n)
    bin_of = np.full(n, -1)
    settle = np.full(n, np.inf)
    landed = np.zeros(n, bool)
    counts = [0] * (b.rows + 1)
    order = [list(rng.permutation(b.m)) for _ in range(7)]
    R = b.r + b.rp
    sc = b.k
    half = BOARD_W / 2 - b.r
    hits, lands = [], []
    rec_xy, rec_ph = [], []
    t, step = T0, 0
    next_frame = 0
    end_by = spawn[-1] + 8
    while True:
        while next_frame / FPS <= t + 1e-9:
            rec_xy.append(np.stack([x, y], 1).astype(np.float32))
            rec_ph.append(phase.copy())
            next_frame += 1
        if (phase == 3).all() or t > end_by:
            break
        new = (phase == 0) & (spawn <= t)
        if new.any():
            k = new.sum()
            phase[new] = 1
            x[new] = CX + rng.normal(0, 1.2, k)
            y[new] = SPOUT_Y
            vx[new] = rng.normal(0, 6 * sc, k)
            vy[new] = 90 * sc

        a = np.nonzero(phase == 1)[0]
        if a.size:
            xa, ya, vxa, vya = x[a], y[a], vx[a], vy[a]
            vya += G * sc * DT
            vxa *= 1 - DRAG * DT
            xa += vxa * DT
            ya += vya * DT
            rowf = (ya - TOP_Y) / b.dy
            for off in (0, 1):
                i = np.floor(rowf).astype(int) + off
                ok = (i >= 0) & (i < b.rows)
                i = np.clip(i, 0, b.rows - 1)
                j = np.clip(np.rint((xa - CX) / b.dx + i / 2), 0, i)
                px, py = CX + (j - i / 2) * b.dx, TOP_Y + i * b.dy
                ddx, ddy = xa - px, ya - py
                dist = np.hypot(ddx, ddy)
                h = np.nonzero(ok & (dist < R) & (dist > 1e-6))[0]
                if not h.size:
                    continue
                nx, ny = ddx[h] / dist[h], ddy[h] / dist[h]
                xa[h], ya[h] = px[h] + nx * R, py[h] + ny * R
                vn = vxa[h] * nx + vya[h] * ny
                inc = vn < 0
                hard = inc & (-vn > 60 * sc)
                tx, ty = vxa[h] - vn * nx, vya[h] - vn * ny
                f = np.where(hard, FRIC, 1.0)                 # friction on impact, free rolling after
                vn2 = np.where(inc, -REST * vn, vn)
                vxa[h] = tx * f + vn2 * nx
                vya[h] = ty * f + vn2 * ny
                # small boards (few, wide-spaced rows) need a harder kick, or the pile comes out narrower
                # than the binomial with its outer bins empty; 12 rows and up are right as they are
                kick = 22 * sc * (1 + 0.5 * max(0, 12 - b.rows))
                vxa[h] += np.where(hard, rng.normal(0, kick, h.size), 0)
                # balanced on top of a peg: it still has to go one way, the way it leans or at random
                stalled = inc & (np.abs(nx) < 0.12) & (np.hypot(tx, ty) < 20 * sc)
                lean = np.where(np.abs(nx) > 0.01, np.sign(nx), rng.choice([-1, 1], h.size))
                vxa[h] += np.where(stalled, lean * rng.uniform(50, 110, h.size) * sc, 0)
                for q in np.nonzero(inc & (-vn > 110 * sc))[0]:
                    row = int(i[h[q]])
                    hits.append((t, row, int(row * (row + 1) // 2 + j[h[q]]), float(-vn[q] / sc)))
            side = np.abs(xa - CX) > half
            xa[side] = CX + np.sign(xa[side] - CX) * half
            vxa[side] *= -0.4
            x[a], y[a], vx[a], vy[a] = xa, ya, vxa, vya
            out = a[ya > b.bin_top - b.r]
            for q in out:
                k = int(np.clip(np.rint((x[q] - CX) / b.dx + b.rows / 2), 0, b.rows))
                bin_of[q] = k
                sx[q], sy[q] = b.slot(k, counts[k], order)
                counts[k] += 1
                phase[q] = 2

        a = np.nonzero(phase == 2)[0]
        if a.size:
            vy[a] += G * sc * DT
            vx[a] += (500 * (sx[a] - x[a]) - 2 * math.sqrt(500) * vx[a]) * DT
            x[a] += vx[a] * DT
            y[a] += vy[a] * DT
            lo = b.bin_x[bin_of[a]] - b.inner / 2 + b.r
            x[a] = np.clip(x[a], lo, lo + b.inner - 2 * b.r)
            down = a[y[a] >= sy[a]]
            for q in down:
                y[q] = sy[q]
                if not landed[q]:
                    landed[q] = True
                    lands.append((t, int(bin_of[q]), float(vy[q] / sc)))
                if vy[q] > 170 * sc:
                    vy[q] *= -0.24
                else:
                    x[q], vx[q], vy[q] = sx[q], 0, 0
                    phase[q] = 3
                    settle[q] = t
        t += DT / SPEED
        step += 1
    for q in np.nonzero(phase != 3)[0]:  # never seen, but a ball must not hang in the air forever
        if bin_of[q] < 0:
            k = int(np.clip(np.rint((x[q] - CX) / b.dx + b.rows / 2), 0, b.rows))
            bin_of[q] = k
            sx[q], sy[q] = b.slot(k, counts[k], order)
            counts[k] += 1
        x[q], y[q], phase[q], settle[q] = sx[q], sy[q], 3, t
    rec_xy.append(np.stack([x, y], 1).astype(np.float32))
    rec_ph.append(phase.copy())
    return np.array(rec_xy), np.array(rec_ph), hits, lands, bin_of, settle, np.array(counts)


def drop_times(n: int, seconds: float) -> np.ndarray:
    """Slow at first, so the first bounces can be followed, then a stream."""
    k = np.arange(n) / max(1, n - 1)
    return T0 + 0.05 + seconds * k ** 0.55


def background(b: Board, glow_col, level: float) -> Image.Image:
    """The still parts at double size: the backdrop with a glow under the pile, the funnel, the bins."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    top, bot = np.array((17, 19, 33), np.float32), np.array((7, 8, 14), np.float32)
    img = top + (bot - top) * (yy / H)[..., None]
    d = ((xx - CX) / 560) ** 2 + ((yy - (FLOOR_Y - 120)) / 470) ** 2
    img += np.exp(-d * 1.6)[..., None] * np.array(glow_col, np.float32) * (0.05 + 0.2 * level)
    d2 = ((xx - CX) / 420) ** 2 + ((yy - 820) / 380) ** 2
    img += np.exp(-d2 * 2.0)[..., None] * np.array((60, 70, 110), np.float32) * 0.18
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((W * SS, H * SS), Image.BILINEAR)
    d = ImageDraw.Draw(im, "RGBA")
    S = SS
    # the board's panel
    x0, x1 = CX - BOARD_W / 2 - 18, CX + BOARD_W / 2 + 18
    d.rounded_rectangle((x0 * S, (TOP_Y - 80) * S, x1 * S, (FLOOR_Y + 14) * S), radius=34 * S,
                        fill=(255, 255, 255, 7), outline=(255, 255, 255, 20), width=2 * S)
    # the funnel
    for sgn in (-1, 1):
        pts = [(CX + sgn * 120, 452), (CX + sgn * 15, SPOUT_Y - 8), (CX + sgn * 15, SPOUT_Y + 6)]
        d.line([(px * S, py * S) for px, py in pts], fill=(200, 206, 225, 210), width=7 * S, joint="curve")
    # bins: dividers and the floor
    for k in range(b.rows + 2):
        xw = CX + (k - (b.rows + 1) / 2) * b.dx
        d.rounded_rectangle(((xw - b.wall / 2) * S, b.bin_top * S, (xw + b.wall / 2) * S, FLOOR_Y * S),
                            radius=2 * S, fill=(185, 192, 214, 120))
    d.rounded_rectangle(((CX - BOARD_W / 2 - 4) * S, FLOOR_Y * S, (CX + BOARD_W / 2 + 4) * S, (FLOOR_Y + 6) * S),
                        radius=3 * S, fill=(185, 192, 214, 170))
    return im


def render(spec: dict, movie: Movie):
    n = int(spec.get("balls", 600))
    if n < 1:
        raise ValueError(f"galton: balls must be at least 1 (200 to 1500 look good), got {n}")
    rows = int(spec.get("rows", 12))
    if not 4 <= rows <= 16:
        raise ValueError(f"galton: rows must be 4 to 16, got {rows}")
    question = spec.get("question") or spec.get("hook")
    if question and hook_bottom(question) > 440:     # the funnel's rim is at y=452; a 4th line reaches it
        raise ValueError("galton: question too long for the hook (keep it to three lines, about 90 characters)")
    stops = [_color(c, PALETTE[1]) for c in (spec.get("colors") or [1, 0, 4, 3])]
    mid_c = stops[0]
    curve_c = _color(spec.get("curve_color"), INK)
    seed = int(spec.get("seed", 1))
    spawn = drop_times(n, float(spec.get("drop_seconds", 17)))

    # the ball size: as big as fits, so the tallest pile stays inside its bin
    b = Board(rows, n)
    room = FLOOR_Y - b.bin_top - 8
    expect = n * math.comb(rows, rows // 2) / 2 ** rows * 1.05
    r = b.r
    while r > 2.5 and b.pile_h(expect) > room:
        r -= 0.25
        b.set_radius(r)
    for _ in range(5):
        xy, ph, hits, lands, bin_of, settle, counts = simulate(b, spawn, seed)
        if b.pile_h(counts.max()) <= room + 6 or b.r <= 2.5:
            break
        b.set_radius(b.r - 0.5)

    last_land = float(settle.max())
    curve_t0 = last_land + 0.35
    curve_t1 = curve_t0 + 1.4
    end_t = curve_t1 - 0.15
    total = end_t + 2.9
    movie.cover_at = end_t + 1.3

    # the pile's own bell curve: its mean and spread, in bins
    ks = np.arange(rows + 1)
    mu = float((counts * ks).sum() / n)
    sd = float(math.sqrt((counts * (ks - mu) ** 2).sum() / n)) or 1.0

    def curve_y(xp):
        u = (xp - CX) / b.dx + rows / 2
        c = n * np.exp(-0.5 * ((u - mu) / sd) ** 2) / (sd * math.sqrt(2 * math.pi))
        return FLOOR_Y - np.array([b.pile_h(v) for v in c])

    cx_pts = np.linspace(CX - (rows + 1) / 2 * b.dx + 6, CX + (rows + 1) / 2 * b.dx - 6, 160)
    cy_pts = curve_y(cx_pts)

    # sound
    snd = movie.sound
    snd.pulse(0, total, bpm=100, root=55.0, vol=0.2)
    snd.whoosh(0.0, 0.4, 0.14)
    ht = np.array([h[0] for h in hits])
    for (t, row, _, speed) in hits:
        if 0 <= t < total:
            busy = ((ht > t - 0.25) & (ht < t + 0.25)).sum() / 0.5      # hits per second around now
            vol = (0.04 + 0.08 * min(1.0, speed / 700)) * min(1.0, math.sqrt(400 / max(busy, 1)))
            snd.tick(t, vol, NOTES[row % len(NOTES)])
    lt = np.array([l[0] for l in lands])
    for (t, k, speed) in lands:
        if t >= 0:
            busy = ((lt > t - 0.25) & (lt < t + 0.25)).sum() / 0.5
            snd.tick(t, (0.08 + 0.06 * min(1.0, speed / 900)) * min(1.0, math.sqrt(8 / max(busy, 1))), 620)
    miles = [(float(spawn[m - 1]), m) for m in range(100, n + 1, 100)]
    for j, (t, m) in enumerate(miles):
        if t >= 0:
            snd.tone(t, 392 * 2 ** (j * 2 / 12), 0.3, 0.22, "pluck")
    snd.slide(curve_t0, 220, 660, 1.4, 0.16)
    snd.whoosh(curve_t0, 1.1, 0.16)
    snd.thud(end_t, 0.8)
    for freq in (261.6, 329.6, 392, 523.3):
        snd.tone(end_t, freq, 1.8, 0.24, "tri")

    # per-peg hit times, for the glow
    peg_hits = [[] for _ in range(len(b.pegs))]
    for (t, _, p, _) in hits:
        peg_hits[p].append(t)
    peg_hits = [np.array(v) for v in peg_hits]

    bin_frac = np.abs(ks - rows / 2) / (rows / 2)
    def stop_col(f):
        if len(stops) == 1:
            return stops[0]
        u = f * (len(stops) - 1)
        i = min(int(u), len(stops) - 2)
        return mix(stops[i], stops[i + 1], u - i)
    bin_col = [stop_col(f) for f in bin_frac]
    ball_ink = (236, 239, 248)

    # the pile is drawn once into its own layer as balls settle
    y0 = int(b.bin_top - 40)
    pile = Image.new("RGBA", (W * SS, (FLOOR_Y + 20 - y0) * SS), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pile)
    cached = np.zeros(n, bool)

    def ball(d, xb, yb, rb, col, oy=0, glow=0.0):
        S = SS
        if glow > 0:
            g = rb * (1 + 1.2 * glow)
            d.ellipse(((xb - g) * S, (yb - oy - g) * S, (xb + g) * S, (yb - oy + g) * S), fill=fade(col, 0.35 * glow))
        d.ellipse(((xb - rb) * S, (yb - oy - rb) * S, (xb + rb) * S, (yb - oy + rb) * S), fill=col)
        hr = rb * 0.38
        hx, hy = xb - rb * 0.32, yb - oy - rb * 0.34
        d.ellipse(((hx - hr) * S, (hy - hr) * S, (hx + hr) * S, (hy + hr) * S), fill=(255, 255, 255, 120))

    bgs: dict[int, Image.Image] = {}
    end_line, end_sub = spec.get("end_line", ""), spec.get("end_sub", "")
    # the answer panel sits between the counters and the top of the curve; text shrinks to fit there
    panel_lo, panel_hi = 742, float(cy_pts.min()) - 22
    for end_px, sub_px in ((76, 46), (66, 44), (60, 42), (54, 40), (48, 40)):
        end_size = fit_size(end_line, end_px, 780, "Black") if end_line else 0
        end_lines = [end_line] if end_line else []
        if end_line and end_size < end_px - 10:      # too long for one line at a good size: two lines
            end_lines = _wrap(end_line, end_px, 780, "Black")
            end_size = min(fit_size(ln, end_px, 780, "Black") for ln in end_lines)
        sub_size = sub_px
        sub_lines = _wrap(end_sub, sub_size, 760, "SemiBold") if end_sub else []
        end_lh, sub_lh = round(end_size * 1.08), round(sub_size * 1.25)
        ph_h = 56 + end_lh * len(end_lines) + (14 + sub_lh * len(sub_lines) if sub_lines else 0)
        if ph_h <= panel_hi - panel_lo:
            break
    panel_mid = max(panel_lo + ph_h / 2, (panel_lo + panel_hi) / 2)
    funnel_slots = []
    for lv in range(6):
        for q in range(lv + 2):
            funnel_slots.append((CX + (q - (lv + 1) / 2) * 15, SPOUT_Y - 18 - lv * 13))
    funnel_slots = funnel_slots[:26]

    nf = round(total * FPS)
    for fi in range(nf):
        now = fi / FPS
        ri = min(fi, len(xy) - 1)
        pos, phs = xy[ri], ph[ri]
        prev = xy[max(0, ri - 1)]
        landed_frac = float((phs == 3).mean())
        lvl = min(11, int(landed_frac * 11 + 0.5))
        if lvl not in bgs:
            bgs[lvl] = background(b, mid_c, lvl / 11)
        f = Frame()
        f.big.paste(bgs[lvl])
        d = f.d
        S = SS
        finale = ease(span(now, curve_t0, curve_t0 + 0.6))

        # pegs, with a glow where a ball just hit
        for p, (pxp, pyp, prow) in enumerate(b.pegs):
            last = peg_hits[p]
            k = np.searchsorted(last, now, "right")
            g = 1 - span(now - last[k - 1], 0, 0.3) if k else 0.0
            base = mix((118, 126, 150), (60, 64, 80), finale)
            if g > 0:
                gr = b.rp * (1 + 0.8 * g)
                d.ellipse(((pxp - gr) * S, (pyp - gr) * S, (pxp + gr) * S, (pyp + gr) * S),
                          fill=fade(mid_c, 0.3 * g * (1 - finale)))
            c = mix(base, INK, g)
            d.ellipse(((pxp - b.rp) * S, (pyp - b.rp) * S, (pxp + b.rp) * S, (pyp + b.rp) * S), fill=c)

        # what is left in the funnel
        left = int((spawn > now).sum())
        show = math.ceil(len(funnel_slots) * left / n)
        for (fx, fy) in funnel_slots[:show]:
            ball(d, fx, fy, min(b.r, 6.5), ball_ink)

        # the pile: settled balls go into the layer once their flash is over
        newly = np.nonzero((phs == 3) & ~cached & (settle + FLASH <= now))[0]
        for q in newly:
            ball(pd, pos[q, 0], pos[q, 1], b.r, bin_col[bin_of[q]], oy=y0)
            cached[q] = True
        f.big.paste(pile, (0, y0 * S), pile)
        for q in np.nonzero((phs == 3) & ~cached)[0]:
            p = span(now - settle[q], 0, FLASH)
            ball(d, pos[q, 0], pos[q, 1], b.r * (1 + 0.18 * (1 - ease_out(p))),
                 mix(INK, bin_col[bin_of[q]], ease(p)), glow=1 - p)

        # balls in the air, with a little motion blur
        for q in np.nonzero((phs == 1) | (phs == 2))[0]:
            xq, yq = pos[q]
            if ri > 0 and ph[ri - 1][q] in (1, 2):
                d.line([(prev[q, 0] * S, prev[q, 1] * S), (xq * S, yq * S)],
                       fill=(236, 239, 248, 40), width=round(b.r * 1.4 * S))
            ball(d, xq, yq, b.r, ball_ink)

        # the curve, drawn left to right
        if now >= curve_t0:
            p = ease(span(now, curve_t0, curve_t1))
            m = max(2, int(len(cx_pts) * p))
            pts = list(zip(cx_pts[:m], cy_pts[:m]))
            breathe = 0.5 + 0.5 * math.sin((now - curve_t1) * 3.2) if now > curve_t1 else 0.5
            f.line(pts, fade(mid_c, 0.16 + 0.12 * breathe), 26)
            f.line(pts, fade(mid_c, 0.4), 13)
            f.line(pts, curve_c, 6)
            if p < 1:
                hx, hy = pts[-1]
                f.circle(hx, hy, 16, fade(mid_c, 0.55))
                f.circle(hx, hy, 9, INK)

        # counters
        dropped = int((spawn <= now).sum())
        since = min((now - t for t, _ in miles if t <= now), default=9.0)
        pop = 1 + 0.18 * (1 - overshoot(span(since, 0, 0.3)))
        f.text(num(dropped), 92, 626, round(104 * pop), INK, "lm", "Black")
        f.text("balls dropped", 94, 700, 42, MUTED, "lm", "SemiBold")
        f.text(str(rows), 908, 626, 104, INK, "rm", "Black")
        f.text("rows of pegs", 906, 700, 42, MUTED, "rm", "SemiBold")

        # the answer
        if now >= end_t and end_line:
            a = ease_out(span(now, end_t, end_t + 0.35))
            sc = overshoot(span(now, end_t, end_t + 0.4))
            top = panel_mid - ph_h / 2 + 24 * (1 - a)
            f.rect(110, top, 930, top + ph_h, fade((10, 11, 19), 0.9 * a), radius=34,
                   outline=fade(mid_c, 0.6 * a), width=3)
            yy = top + 28 + end_lh / 2
            for line in end_lines:
                f.text(line, 520, yy, max(40, round(end_size * (0.85 + 0.15 * sc))), fade(INK, a), "mm", "Black")
                yy += end_lh
            yy += 14 - end_lh / 2 + sub_lh / 2
            for line in sub_lines:
                f.text(line, 520, yy, sub_size, fade(mix(mid_c, INK, 0.35), a), "mm", "SemiBold")
                yy += sub_lh

        f.hook(question)
        movie.add(f)
