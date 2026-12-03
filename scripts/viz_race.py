"""race: a bar chart race. The top N of something, values changing over the years, bars sliding
past each other as they overtake, a big year counter ticking, a flash when the lead changes.

For "the most populous countries 1960 to 2024", "most subscribed channels by year", "tallest
building by decade". Values are interpolated between the given times; the race slows down around
every change of leader so the swap can be seen. Fewer bars get taller rows and bigger text.

Settings:
  times      the years (or other whole numbers) the values belong to, at least 2, strictly
             ascending, e.g. [1960, 1970, 2024]. Fractions are rejected: the counter shows whole numbers
  series     the contenders, each {"label": "India", "emoji": "🐘", "color": ..., "values": [...]}
             with one value per time. color: 0 to 5 for a palette color, "#rrggbb" or [r, g, b]
             (default: the palette in turn). emoji: one single-character emoji (optional; one that
             cannot be drawn, such as a two-character flag, is rejected).
             Keep labels short (about 16 characters): a label too long to sit inside the leading
             bar at 40 px, or too long to sit either inside or after its own bar at some point of
             the race, is cut short with "…" and a warning is printed
  top        how many bars are shown (default 8, at most 8)
  unit       text put right after every value, e.g. "M" or "%" (default none)
  prefix     text put right before every value, e.g. "$" (default none)
  decimals   decimals shown on values (default 0)
  subtitle   the small line under the year, e.g. "people, in millions"
  lead_line  the line shown when the lead changes, {label} is the new leader (default "{label} takes #1")
  end_line   the line shown when the race ends (default "{label} is #1"; {label} is the final leader)
  seconds    how long the race itself runs, before the 2.8 s hold on the result (default 21)
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw
from render import _is_emoji

from viz import (BG, FPS, INK, MUTED, PALETTE, SAFE, Frame, Movie, _emoji, _font, ease, ease_out, fade, fit_size,
                 mix, num, overshoot, span, text_width)

START = 0.35          # the race starts this many seconds in; before that the bars pop open
HOLD = 2.8            # the result stays on screen this long
YEAR_Y = 505          # the year counter
LINE_Y = 650          # the subtitle, then the lead and end lines
SCALE_Y = 716         # the value scale's labels
ROWS = (759, 1470)    # the bars fill this band (fewer bars get taller rows, up to MAX_SLOT)
MAX_SLOT = 124
RIGHT = SAFE[2]       # nothing goes past this
LINE_W = 2 * (RIGHT - 540)  # the widest a line centred on the frame can be inside SAFE
WHITE = (255, 255, 255)


def color_of(c, i: int) -> tuple:
    if c is None:
        return PALETTE[i % len(PALETTE)]
    if isinstance(c, int):
        return PALETTE[c % len(PALETTE)]
    if isinstance(c, str):
        c = c.lstrip("#")
        return tuple(int(c[k:k + 2], 16) for k in (0, 2, 4))
    return tuple(int(v) for v in c[:3])


def emoji_img(ch: str, size: int, alpha: float):
    im = _emoji().get(ch, int(size)) if ch else None
    if im is None or alpha >= 0.999:
        return im
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
    return im


def text(f: Frame, s: str, x: float, y: float, size: int, fill, anchor: str = "mm", weight: str = "Bold"):
    """Frame.text, but a see-through fill really is see-through: Pillow ignores the alpha of plain
    text drawn on the RGB frame, so faded plain text goes on as a picture instead."""
    if len(fill) < 4 or fill[3] >= 255 or any(_is_emoji(ord(ch)) for ch in s):
        f.text(s, x, y, size, fill, anchor, weight)
        return
    if fill[3] < 3:
        return
    w = text_width(s, size, weight)
    tile = Image.new("RGBA", (int(w) + 24, size * 2), (*fill[:3], 0))
    ox = {"l": 12, "m": 12 + w / 2, "r": 12 + w}[anchor[0]]
    ImageDraw.Draw(tile).text((ox, size), s, font=_font(size, weight), fill=(*fill[:3], 255), anchor=anchor)
    tile.putalpha(tile.getchannel("A").point(lambda v: v * fill[3] // 255))
    f.paste(tile, x - ox, y - size)


def nice_steps(top: float, min_step: float = 0.0):
    """Two neighbouring 'nice' grid steps for a scale reaching top, with how much each shows.
    min_step keeps the lines far enough apart for their labels."""
    ideal = max(top / 3.2, min_step, 1e-9)
    cands = [m * 10 ** e for e in range(int(math.floor(math.log10(ideal))) - 1, int(math.floor(math.log10(ideal))) + 2)
             for m in (1, 2, 5)]
    out = []
    for s in cands:
        d = abs(math.log(s / ideal))
        w = 1 - span(d, 0.25, 0.75)
        if w > 0:
            out.append((s, w))
    return out


def step_places(s: float) -> int:
    """Decimals a scale label needs at grid step s: 0 for 1, 2, 5 and up, 1 for 0.1 to 0.5, 2 for 0.02."""
    return max(0, -math.floor(math.log10(s) + 1e-9))


def settle(yr: float, times: np.ndarray) -> float:
    """Where the values are at a moment of the race: they rest on each data point a little, then
    glide to the next with easing, so a paused frame shows real numbers, not a straight-line guess."""
    j = int(np.clip(np.searchsorted(times, yr, "right") - 1, 0, len(times) - 2))
    a, b = times[j], times[j + 1]
    return a + (b - a) * ease(span((yr - a) / (b - a), 0.1, 0.9))


def counter(pos: float) -> str:
    """The year on screen: the data point the values are nearest to, so a frame where the bars
    are still shows that year's real numbers."""
    return str(math.floor(pos + 0.5))


def render(spec: dict, movie: Movie):
    times = np.array([float(x) for x in spec["times"]])
    if len(times) < 2 or np.any(np.diff(times) <= 0):
        raise ValueError("race: times must be at least 2 values, strictly ascending")
    if np.any(times != np.round(times)):
        raise ValueError("race: times must be whole numbers (the counter shows whole years)")
    series = spec["series"]
    for s in series:
        ch = s.get("emoji", "")
        if ch and _emoji().font and _emoji().get(ch, 64) is None:
            raise ValueError(f"race: the emoji {ch!r} of {s['label']!r} cannot be drawn: use one "
                             "single-character emoji (flags are two characters) or none")
    n = len(series)
    top = max(1, min(int(spec.get("top", 8)), 8, n))
    vals = np.array([[float(v) for v in s["values"]] for s in series])
    if vals.shape[1] != len(times):
        raise ValueError("every series needs one value per time")
    colors = [color_of(s.get("color"), i) for i, s in enumerate(series)]
    names = [str(s["label"]) for s in series]   # in full, for the lines under the year
    labels = list(names)                         # on the bars, cut short if they must be
    emos = [s.get("emoji", "") for s in series]
    dec, unit, prefix = int(spec.get("decimals", 0)), spec.get("unit", ""), spec.get("prefix", "")
    show = lambda v: f"{prefix}{num(v, dec)}{unit}"  # noqa: E731
    race = float(spec.get("seconds", 21))
    y0, y1 = times[0], times[-1]

    # sample the race finely: who leads, who overtakes whom
    grid = np.linspace(y0, y1, max(400, int((y1 - y0) * 100)))
    pos = np.array([settle(g, times) for g in grid])
    at = np.array([np.interp(pos, times, v) for v in vals])            # n x len(grid)
    order = np.argsort(-at, axis=0, kind="stable")
    rank = np.empty_like(order)
    for j in range(order.shape[1]):
        rank[order[:, j], j] = np.arange(n)
    leader = order[0]
    lead_years = [(grid[j], int(leader[j])) for j in range(1, len(grid)) if leader[j] != leader[j - 1]]
    passes = []                                                            # (year, series, new rank)
    for j in range(1, len(grid)):
        for i in np.nonzero(rank[:, j] < rank[:, j - 1])[0]:
            if rank[i, j] < top:
                passes.append((grid[j], int(i), int(rank[i, j])))

    # time warp: slower around each change of leader
    w = np.ones_like(grid)
    for yc, _ in lead_years:
        w += 2.6 * np.exp(-((grid - yc) / max(0.8, (y1 - y0) / 40)) ** 2)
    cum = np.concatenate([[0], np.cumsum((w[1:] + w[:-1]) / 2 * np.diff(grid))])
    t_of_grid = START + race * cum / cum[-1]
    t_of = lambda yr: float(np.interp(yr, grid, t_of_grid))               # noqa: E731
    end_t = START + race
    total = end_t + HOLD
    lead_events = [(t_of(yc), i) for yc, i in lead_years]
    pass_times = [[t_of(yr) for yr, i, _ in passes if i == k] for k in range(n)]

    # rows: fewer bars get taller rows, the block sits in the middle of its band
    slot = min(MAX_SLOT, (ROWS[1] - ROWS[0]) / (top - 0.28))
    bar_h = 0.72 * slot
    row0 = ROWS[0] + ((ROWS[1] - ROWS[0]) - ((top - 1) * slot + bar_h)) / 2 + bar_h / 2
    grid_bot = row0 + (top - 1) * slot + bar_h / 2
    ts = 44 if slot < 105 else 50                     # label and value size
    br = min(52.0, 0.435 * slot)                      # badge radius
    badge_x = max(112.0, SAFE[0] + br - 10)
    x0 = badge_x + br + 16                            # where the bars start
    room = RIGHT - x0

    # a label sits inside its bar while the bar is long enough, else just past its end. Labels
    # are sized so that every one fits inside the leading bar (never under 40 px)
    widest_val = max(text_width(show(x), ts, "SemiBold") for x in vals.max(axis=1))
    max_lab = min(0.62 * room, room - 16 - widest_val - 70)
    lab_s, lab_w = [], []
    for i in range(n):
        s = fit_size(labels[i], ts, max_lab, "Bold")
        if s < 40:
            print(f"  race: the label {names[i]!r} is too long for the bars and was cut short")
        while s < 40 and len(labels[i]) > 4:
            labels[i] = labels[i][:-2].rstrip(" …") + "…"
            s = fit_size(labels[i], ts, max_lab, "Bold")
        lab_s.append(max(40, s))
        lab_w.append(text_width(labels[i], lab_s[-1], "Bold"))

    # the scale loop below shrinks the bars when a label that sits after its bar would run past
    # the edge, but never below a floor. Stopped by that floor, a bar can be too short to hold its
    # label inside yet too long for the label and value to fit after it. A label that meets that
    # in the race is cut shorter until it never does
    lead_len = room - 16 - widest_val
    bar_full = at * lead_len / np.maximum(at.max(axis=0), 1e-9)                     # n x len(grid)
    vw_max = np.array([text_width(show(vals[i].max()), ts, "SemiBold") for i in range(n)])[:, None]
    on_screen = rank < top

    def stuck() -> np.ndarray:
        """n x len(grid): where a bar's label fits neither inside nor after it, at the scale
        (a share of full) the scale loop settles on at that moment."""
        lw = np.array(lab_w)[:, None]
        after = room - 34 - lw - vw_max                    # the longest bar with room after it
        low = np.maximum(0.5, (lw[leader, 0] + 64) / lead_len)
        scale = np.ones(bar_full.shape[1])
        for _ in range(4):
            ln = bar_full * scale
            over = on_screen & (ln < lw + 60) & (ln > after)
            want = np.where(over, after / np.maximum(bar_full, 1e-9), np.inf).min(axis=0)
            scale = np.maximum(np.minimum(scale, want), low)
        ln = bar_full * scale
        return on_screen & (ln < lw + 60) & (ln > after + 0.5)

    was_cut = set()
    again = True
    while again:
        again = False
        bad = stuck().any(axis=1)
        for i in range(n):
            if bad[i] and len(labels[i]) > 4:
                labels[i] = labels[i][:-2].rstrip(" …") + "…"
                lab_w[i] = text_width(labels[i], lab_s[i], "Bold")
                was_cut.add(i)
                again = True
    for i in sorted(was_cut):
        print(f"  race: the label {names[i]!r} is too long to sit inside or after its bar and was cut short")

    def fits(i: int, ln: float) -> bool:
        """Whether the label belongs inside the bar, with some slack so it does not flip back and forth."""
        return ln - lab_w[i] >= (30 if inside[i] else 60)

    def place(i: int, ln: float, vw: float, q: float):
        """(where the value starts, where it ends) with the label q of the way inside the bar"""
        vx = x0 + ln + 16 + (1 - q) * (lab_w[i] + 18)
        return vx, vx + vw

    # sound
    snd = movie.sound
    snd.pulse(0, total, bpm=104, root=55.0, vol=0.22)
    snd.whoosh(0, 0.5, 0.18)
    for k in range(top):
        snd.tick(0.04 * k + 0.05, 0.22, 1800 + 120 * k)
    shown = [counter(p) for p in pos]
    turns = [t_of(grid[j]) for j in range(1, len(grid)) if shown[j] != shown[j - 1]]
    for t in turns:
        snd.tick(t, 0.16, 3000)
    last = -1.0
    for yr, i, r in passes:
        t = t_of(yr)
        if t - last > 0.12 and r > 0:
            snd.tone(t, 330 * 2 ** ((top - r) / 12), 0.18, 0.26, "pluck")
            snd.whoosh(t, 0.35, 0.1)
            last = t
    for t, _ in lead_events:
        snd.whoosh(t - 0.25, 0.5, 0.25)
        snd.thud(t, 0.85)
        for f_ in (392, 493.9, 587.3):
            snd.tone(t, f_, 0.7, 0.2, "tri")
    snd.slide(end_t - 0.7, 220, 660, 0.7, 0.2)
    snd.thud(end_t, 0.8)
    for f_ in (261.6, 392, 523.3, 659.3):
        snd.tone(end_t, f_, 1.8, 0.24, "tri")
    movie.cover_at = end_t + 1.2

    disp = np.array(rank[:, 0], dtype=float)
    ppu = None
    inside = [True] * n       # where each label is headed; moving tells how far it has got (0 to 1)
    moving = [1.0] * n
    for fi in range(round(total * FPS)):
        now = fi / FPS
        yr = float(np.interp(now, t_of_grid, grid)) if now > START else y0
        here = settle(yr, times)
        v = np.array([np.interp(here, times, s) for s in vals])
        target = np.empty(n)
        target[np.argsort(-v, kind="stable")] = np.arange(n)
        disp += (target - disp) * 0.2
        lead = int(np.argmax(v))
        finished = now >= end_t
        past_leads = [e for e in lead_events if e[0] <= now]
        since_lead = now - past_leads[-1][0] if past_leads else 9.0
        flash = 1 - span(since_lead, 0, 0.7)
        # the bars pop open (height only, so the layout never jumps), the top bar first
        grow = [0.5 + 0.5 * overshoot(span(now, 0.04 * k, 0.04 * k + 0.4)) for k in rank[:, 0]]

        # background: dark, tinted by the leader, a soft glow drifting
        lc = colors[lead]
        bg = mix(BG, lc, 0.05 + 0.12 * flash)
        f = Frame(bg)
        gx = 540 + 260 * math.sin(now * 0.35)
        gy = 1100 + 180 * math.cos(now * 0.27)
        for k in range(12):  # many faint layers: a soft glow with no visible rings
            f.circle(gx, gy, 950 - 62 * k, fade(lc, 0.011 + 0.004 * flash))

        # the scale: the leader's bar and value fill the width; a bar whose label and value would
        # run past the edge shrinks the scale, never below half, and never so far that the
        # leader's label no longer fits inside it
        vis = [i for i in range(n) if disp[i] < top - 0.4]
        vw = {i: text_width(show(v[i]), ts, "SemiBold") for i in vis}
        lv = max(vis, key=lambda i: v[i])
        full = (room - 16 - vw[lv]) / max(v[lv], 1e-9)
        floor = max(0.5 * full, (lab_w[lv] + 64) / max(v[lv], 1e-9))
        want = full
        for _ in range(4):
            i, o = max(((i, place(i, v[i] * want, vw[i], float(fits(i, v[i] * want)))[1] - RIGHT) for i in vis),
                       key=lambda io: io[1])
            if o <= 0.5:
                break
            if fits(i, v[i] * want):                     # label inside: shorten the bar by the overflow
                want *= (v[i] * want - o) / max(v[i] * want, 1e-9)
            else:                                        # label outside: short enough for both after it
                want = (room - 34 - lab_w[i] - vw[i]) / max(v[i], 1e-9)
            want = max(want, floor)
        # eased, but never more than 10% past the target: values rising from 0 shrink the scale
        # many times over within a few frames, and a lagging scale would throw the bars off the frame
        ppu = want if ppu is None else min(ppu + (want - ppu) * (0.35 if want < ppu else 0.15), 1.1 * want)
        for i in range(n):  # a label that changes sides slides across in about a quarter second
            inside[i] = fits(i, v[i] * ppu)
            moving[i] = min(1.0, moving[i] + 0.14) if inside[i] else max(0.0, moving[i] - 0.14)
        if fi == 0:
            moving = [float(x) for x in inside]
        vmax = room / ppu
        # measured with the decimals of the finest step nice_steps could pick (a tenth of top / 3.2)
        label_px = text_width(num(v.max(), step_places(max(v.max() / 32, 1e-9))), 40, "Medium") + 50
        # the step that shows most and has room for its labels gets them; they crossfade on a change
        steps = nice_steps(v.max(), label_px / ppu) if v.max() > 0 else []   # no scale while all are 0
        eff = sorted((wgt * span(s * ppu, 0.85 * label_px, label_px), s) for s, wgt in steps)
        labelled = eff[-1][1] if eff and eff[-1][0] > 0 else None
        clear = span(eff[-1][0] - (eff[-2][0] if len(eff) > 1 else 0), 0, 0.35) if eff else 0.0
        for s, wgt in steps:
            label_a = clear if s == labelled else 0.0
            k = 1
            while k * s < vmax:
                x = x0 + k * s * ppu
                a = wgt * (1 - span(x, RIGHT - 120, RIGHT))
                f.line([(x, SCALE_Y + 28), (x, grid_bot)], fade(INK, 0.07 * a), 2)
                if a * label_a > 0.05:
                    text(f, num(k * s, step_places(s)), x, SCALE_Y, 40, fade(MUTED, 0.75 * a * label_a), "mm", "Medium")
                k += 1
        f.line([(x0, SCALE_Y + 28), (x0, grid_bot)], fade(INK, 0.18), 2)

        # the bars, the lowest first so a climbing bar passes over the one it beats
        for i in sorted(range(n), key=lambda i: -disp[i]):
            if disp[i] > top - 0.35:
                continue
            alpha = 1 - span(disp[i], top - 1 + 0.05, top - 0.35)
            if target[i] > disp[i] + 0.02:  # a bar being passed fades back, its text out, so the climber reads
                sink = span(target[i] - disp[i], 0.02, 0.25)
                ink_a, alpha = alpha * (1 - sink), alpha * (1 - 0.55 * sink)
            else:
                ink_a = alpha
            y = row0 + disp[i] * slot
            c = colors[i]
            gained = [t for t in pass_times[i] if t <= now]
            pop = 1 - span(now - gained[-1], 0, 0.45) if gained else 0.0
            is_lead = i == lead
            glow = max(pop * 0.8, flash if is_lead else 0, (0.5 + 0.3 * math.sin((now - end_t) * 5)) * is_lead * finished)
            ln = max(6.0, v[i] * ppu)
            h = bar_h * (1 + 0.08 * pop) * grow[i]
            top_y, bot_y = y - h / 2, y + h / 2
            rr = h * 0.21
            f.rect(x0 + 4, top_y + 8, x0 + ln + 4, bot_y + 8, (0, 0, 0, round(90 * alpha)), radius=rr)
            if glow > 0.02:
                f.rect(x0 - 10, top_y - 10, x0 + ln + 10, bot_y + 10, fade(c, 0.28 * glow * alpha), radius=rr + 10)
            f.rect(x0, top_y, x0 + ln, bot_y, fade(mix(c, WHITE, 0.45 * pop + 0.25 * flash * is_lead), alpha), radius=rr)
            f.rect(x0, top_y, x0 + ln, top_y + h * 0.4, fade(WHITE, 0.14 * alpha), radius=rr)

            # badge with the emoji, a crown on the leader
            f.circle(badge_x, y, br, fade(mix(c, BG, 0.7), alpha), fade(c, alpha), 3)
            im = emoji_img(emos[i], br * 1.25, alpha)
            if im:
                f.paste(im, badge_x - im.width / 2, y - im.height / 2)
            if is_lead:
                cs = br * (1 + 0.5 * flash + 0.25 * overshoot(span(now, end_t, end_t + 0.4)) * finished)
                crown = emoji_img("👑", cs, alpha)
                if crown:
                    f.paste(crown, badge_x + 0.75 * br - crown.width / 2, y - 0.9 * br - crown.height / 2)

            # the label sits inside the bar while it fits, else slides out past its end; then the value
            val = show(v[i])
            q = ease(moving[i])
            vx, _ = place(i, ln, text_width(val, ts, "SemiBold"), q)
            dark = mix(INK, BG, q * span(grow[i], 0.6, 1.0))   # dark on the bar, white beside it
            text(f, labels[i], x0 + 20 + (1 - q) * (ln - 4), y, lab_s[i], fade(dark, ink_a), "lm", "Bold")
            text(f, val, vx, y, ts, fade(mix(INK, c, 0.45 * (1 - q)), ink_a), "lm", "SemiBold")

        # the year
        year = counter(here)
        turned = max([t for t in turns if t <= now], default=-9.0)
        ypop = 1 + 0.06 * (1 - ease_out(span(now - turned, 0, 0.25)))
        if finished:
            ypop += 0.12 * (1 - overshoot(span(now, end_t, end_t + 0.35)))
        text(f, year, 540, YEAR_Y, round(150 * ypop), mix(INK, lc, 0.35 * flash), "mm", "Black")
        # progress through the years
        p = (yr - y0) / max(1e-9, y1 - y0)
        f.line([(330, 590), (750, 590)], fade(INK, 0.14), 6)
        f.line([(330, 590), (330 + 420 * p, 590)], fade(lc, 0.9), 6)
        f.circle(330 + 420 * p, 590, 9 + 5 * flash, lc)

        # the line under the year: subtitle, then who took the lead, then the result
        if finished:
            s = spec.get("end_line", "{label} is #1").replace("{label}", names[lead])
            a = ease_out(span(now, end_t, end_t + 0.35))
            size = max(40, round(fit_size(s, 60, LINE_W, "Bold") * (0.8 + 0.2 * overshoot(span(now, end_t, end_t + 0.4)))))
            text(f, s, 540, LINE_Y, size, fade(mix(lc, WHITE, 0.25), a), "mm", "Bold")
        elif past_leads:
            s = spec.get("lead_line", "{label} takes #1").replace("{label}", names[past_leads[-1][1]])
            a = ease_out(span(since_lead, 0, 0.3))
            size = max(40, round(fit_size(s, 54, LINE_W, "Bold") * (0.8 + 0.2 * overshoot(span(since_lead, 0, 0.4)))))
            text(f, s, 540, LINE_Y, size, fade(mix(lc, WHITE, 0.25), a), "mm", "Bold")
        elif spec.get("subtitle"):
            text(f, spec["subtitle"], 540, LINE_Y, max(40, fit_size(spec["subtitle"], 46, LINE_W, "SemiBold")), MUTED, "mm", "SemiBold")

        f.hook(spec.get("hook"))
        movie.add(f)
