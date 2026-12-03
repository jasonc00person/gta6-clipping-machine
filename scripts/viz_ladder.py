"""ladder: a size comparison. Things of very different sizes arrive one after another on one
shared scale, smallest first, and the view zooms out so each new thing dwarfs the last.

Every thing is drawn at its true size relative to the others. The current one fills the stage;
the earlier ones shrink into its bottom-left corner and stay there as dots. The zoom runs on a
log scale (faint rings mark every power of ten), so a Moon and a giant star fit in one video.
Below the stage: the current thing's name, its size, and "25x bigger than the Sun".
For "how big do stars get", "animals from smallest to largest", "tallest things ever built".

Settings:
  items       smallest first, each bigger than the last (anything else is rejected), each {"label": "the Sun", "value": 1391400, "color": 1,
              "shape": "ball", "emoji": "🐳", "aspect": 0.3}
                value  its size in the base unit (one number above 0, the same unit for every item)
                color  0 to 5 for a palette color, or [r, g, b] (default: the palette in turn)
                shape  "ball" (a lit sphere, default) or "box" (a block, for buildings);
                       an "emoji" draws that emoji instead of a shape
                aspect width / height for a box or emoji (default 1); value is the larger side
                shown  the size as text, if the automatic one ("1.4 million km", "1.7 m",
                       "0.000008 m") won't do
                short  a shorter name for the comparison line, the tag on it once it has
                       shrunk, and the end pointer (default: label). A long label goes on
                       two lines; keep short to about 20 characters. A comparison line too long
                       for one line puts the name on a second; text that still won't fit shrinks
  unit        put after every size, e.g. "km across", "m tall" (default "")
  ratio_word  the comparison line's word: "bigger", "wider", "taller" (default "bigger")
  first_line  the small line under the first item, before there is anything to compare
  end_line    the line shown once the last item has landed
  pin         the label of an earlier item to point at in the end, e.g. "the Sun"
  pin_text    what the pointer says (default: the pinned item's short name)
  stars       true for a slowly drifting star field behind everything (default false)
  hold        seconds each item rests once it has landed (default: set from the number of
              items so the video runs about 22 s; 6 to 11 items fit 18 to 32 s)
"""
from __future__ import annotations

import math
import random

from PIL import Image

from viz import (BG, FPS, INK, MUTED, PALETTE, SAFE, Frame, Movie, _emoji, ease, ease_out, fade, fit_size,
                 lerp, mix, overshoot, short, span, text_width)

STAGE = (510, 760)   # the centre of the current item
TEXT_X = (SAFE[0] + SAFE[2]) // 2
D = 540              # the current item's size on screen, in pixels
FIRST = 1.4          # seconds the first item rests before the first zoom
END = 3.2            # seconds the last item holds: the payoff
NAME_Y, VALUE_Y, RATIO_Y, END_Y = 1132, 1236, 1322, 1408
BLACK, WHITE = (0, 0, 0), (255, 255, 255)
MAX_R = 2600         # anything bigger on screen is off the frame anyway: not drawn


def color_of(c, i: int) -> tuple:
    if isinstance(c, (list, tuple)):
        return tuple(int(x) for x in c[:3])
    return PALETTE[int(c) % len(PALETTE)] if c is not None else PALETTE[i % len(PALETTE)]


def sig(v: float, n: int = 3) -> str:
    """v to n significant figures, never in exponent form: 1.7, 29.9, 0.00526, 0.000008."""
    d = max(0, n - 1 - math.floor(math.log10(abs(v))))
    s = f"{v:,.{d}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def size_text(item: dict, unit: str) -> str:
    v = item["value"]
    s = item.get("shown") or (short(v) if v >= 1000 else sig(v))
    return f"{s} {unit}".strip()


def ratio_text(r: float) -> str:
    return f"{r:.1f}x" if r < 10 else f"{r:,.0f}x"


def ball(f: Frame, cx, cy, r, c, bg, a=1.0, glow=0.0):
    """A sphere lit from the upper left, faded in over the background by a."""
    if r > MAX_R:
        return
    if r < 2.5:
        f.circle(cx, cy, 2.5, mix(bg, mix(c, WHITE, 0.2), a))
        return
    for j in range(6, 0, -1):  # soft glow
        f.circle(cx, cy, r * (1 + 0.045 * j * (1 + glow)), fade(c, a * (0.035 + 0.05 * glow)))
    dark, light = mix(c, BLACK, 0.5), mix(c, WHITE, 0.5)
    n = int(max(4, min(48, r / 6)))
    for j in range(n):
        t = j / n
        rr = r * (1 - 0.9 * t)
        off = (r - rr) * 0.5
        f.circle(cx - off, cy - off, rr, mix(bg, mix(dark, light, t ** 0.8), a))


def box(f: Frame, x0, y0, x1, y1, c, bg, a=1.0, glow=0.0):
    """A block with a lit top edge, faded in over the background by a."""
    w, h = x1 - x0, y1 - y0
    if max(w, h) > MAX_R * 2:
        return
    if max(w, h) < 5:
        f.circle((x0 + x1) / 2, (y0 + y1) / 2, 2.5, mix(bg, c, a))
        return
    for j in range(5, 0, -1):
        g = 6 * j * (1 + glow)
        f.rect(x0 - g, y0 - g, x1 + g, y1 + g, fade(c, a * (0.035 + 0.05 * glow)), radius=g + 6)
    f.rect(x0, y0, x1, y1, mix(bg, mix(c, BLACK, 0.35), a), radius=min(w, h) * 0.08)
    f.rect(x0 + w * 0.06, y0 + h * 0.03, x1 - w * 0.06, y0 + h * 0.03 + max(2, min(h * 0.08, 30)),
           mix(bg, mix(c, WHITE, 0.45), a), radius=min(w, h) * 0.04)


def emoji_pic(base: Image.Image, w: float, h: float, a: float) -> Image.Image | None:
    if h < 6 or h > MAX_R * 2:
        return None
    pic = base.resize((max(1, round(w)), max(1, round(h))), Image.LANCZOS)
    if a < 1:
        pic.putalpha(pic.getchannel("A").point(lambda v: int(v * a)))
    return pic


def name(f: Frame, label: str, y: float, pop: float, a: float):
    """The current thing's name, big. A name too long for one line at a good size goes on two."""
    size = fit_size(label, 104, 840, "Black")
    lines = [label]
    words = label.split()
    if size < 76 and len(words) > 1:
        cuts = [(" ".join(words[:j]), " ".join(words[j:])) for j in range(1, len(words))]
        wide = lambda c: max(text_width(c[0], 68, "Black"), text_width(c[1], 68, "Black"))  # noqa: E731
        commas = [c for c in cuts if c[0].endswith(",") and wide(c) <= 840]  # break after a comma if it fits
        lines = list(commas[0] if commas else min(cuts, key=wide))
        size = min(68, *(fit_size(ln, 68, 840, "Black") for ln in lines))
    gap = size * 1.05
    for j, ln in enumerate(lines):
        sz = fit_size(ln, round(size * pop), 846, "Black")
        dy = 0 if len(lines) == 1 else (j - 0.5) * gap - 24  # two lines sit higher, clear of the size
        f.text(ln, TEXT_X, y + dy, sz, fade(INK, a), "mm", "Black")


def render(spec: dict, movie: Movie):
    items = [dict(it) for it in spec["items"]]
    if len(items) < 2:
        raise ValueError("ladder: items needs at least 2 items")
    for i, it in enumerate(items):
        v = float(it["value"])
        if v <= 0:
            raise ValueError(f"ladder: items[{i}] ({it['label']}) needs a value above 0, got {v:g}")
        if i and v <= float(items[i - 1]["value"]):
            raise ValueError(f"ladder: items must go smallest first, each bigger than the last "
                             f"(items[{i}] {it['label']}: {v:g} is not above {items[i - 1]['label']}: "
                             f"{float(items[i - 1]['value']):g})")
    unit, word = spec.get("unit", ""), spec.get("ratio_word", "bigger")
    n = len(items)
    per = (22.0 - END - FIRST) / (n - 1)  # seconds per step (zoom + rest) for a video of about 22 s
    move = min(1.6, max(1.15, per * 0.4))
    hold = float(spec["hold"]) if spec.get("hold") else min(2.3, max(1.5, per - move))
    for i, it in enumerate(items):
        it["value"] = float(it["value"])
        it["c"] = color_of(it.get("color"), i)
        asp = float(it.get("aspect", 1))
        it["w"], it["h"] = it["value"] * min(1, asp), it["value"] * min(1, 1 / asp)
        it["shape"] = "emoji" if it.get("emoji") else it.get("shape", "ball")
        if it["shape"] == "emoji":
            pic = _emoji().get(it["emoji"], 400)
            it["pic"] = pic.resize((round(400 * asp), 400), Image.LANCZOS) if pic and asp != 1 else pic
            if it["pic"] is None:
                it["shape"] = "ball"
        # where the shared corner sits on screen when this item is the current one
        it["P"] = (STAGE[0] - it["w"] / it["value"] * D / 2, STAGE[1] + it["h"] / it["value"] * D / 2)
        it["ls"] = math.log(D / it["value"])  # log of pixels per unit while it is current
    pin = next((i for i, it in enumerate(items) if it["label"] == spec.get("pin")), None)
    drift = math.log(0.965)  # the slow zoom-out while an item rests

    # the timeline: item 0 is there from the first frame; each later one zooms in, then rests
    t, land = FIRST, [0.0]
    for k in range(1, n):
        land.append(t + move)
        t += move + (hold if k < n - 1 else 0)
    end_t = land[-1]
    total = end_t + END

    snd = movie.sound
    snd.pulse(0, total, bpm=104, root=55.0, vol=0.22)
    snd.tone(0.0, 196, 0.3, 0.3, "pluck")
    snd.whoosh(0.0, 0.4, 0.12)
    for k in range(1, n):
        t0, t1 = land[k] - move, land[k]
        snd.whoosh(t0, move * 0.9, 0.2)
        snd.slide(t0 + 0.1, 180 * 2 ** (k / 8), 420 * 2 ** (k / 8), move - 0.2, 0.12)
        for j in range(6):  # the number counting up
            snd.tick(t0 + move * (0.4 + j * 0.09), 0.16, 1800 + 260 * j)
        snd.thud(t1, 0.75)
        snd.tone(t1, 261.6 * 2 ** (k * 2 / 12), 0.45, 0.3, "pluck")
        snd.tick(t1 + 0.18, 0.25, 3200)  # the comparison line
    for freq in (261.6, 392, 523.3, 784):
        snd.tone(end_t + 0.05, freq, 1.6, 0.22, "tri")
    if pin is not None:
        snd.tone(end_t + 0.6, 1046.5, 0.3, 0.18, "pluck")
        snd.tick(end_t + 0.6, 0.2, 4200)
    if spec.get("end_line"):
        snd.tick(end_t + 0.45, 0.22, 2600)
    movie.cover_at = end_t + 1.6

    rng = random.Random(11)
    stars = [(rng.uniform(0, 1080), rng.uniform(0, 1920), rng.uniform(1.1, 3.2), rng.uniform(0.3, 1))
             for _ in range(170)] if spec.get("stars") else []
    accent = PALETTE[1]
    ls_lo, ls_hi = min(it["ls"] for it in items) - 3, max(it["ls"] for it in items) + 3

    for fi in range(round(total * FPS)):
        now = fi / FPS
        k = max(i for i in range(n) if now >= land[i] - move or i == 0)  # newest item on screen
        moving = k > 0 and now < land[k]
        p = ease(span(now, land[k] - move, land[k])) if moving else 1.0
        cur = items[k]
        since = now - land[k]

        # the camera: log pixels-per-unit and where the shared corner is on screen
        if moving:
            prev = items[k - 1]
            ls = lerp(prev["ls"] + drift, cur["ls"], p)
            P = (lerp(prev["P"][0], cur["P"][0], p), lerp(prev["P"][1], cur["P"][1], p))
        else:
            rest = (FIRST if k == 0 else hold) if k < n - 1 else END
            ls = cur["ls"] + drift * ease_out(span(since, 0, rest)) * (0.5 if k == n - 1 else 1)
            P = cur["P"]
            if k == 0:  # the first item pops in from frame one
                ls += math.log(0.72 + 0.28 * overshoot(span(now, 0, 0.5)))
        s = math.exp(ls)
        zoom = span(ls, ls_hi, ls_lo)  # 0 at the start, 1 fully zoomed out: for the background

        tint = mix(cur["c"], items[k - 1]["c"], 1 - p) if k else cur["c"]
        bg = mix(mix(BG, (4, 5, 12), zoom), mix(tint, BLACK, 0.75), 0.16)
        f = Frame(bg)

        for sx, sy, r, a in stars:
            x = (sx - ls * 70) % 1080
            y = (sy - ls * 150) % 1920
            f.circle(x, y, r, fade(INK, a * (0.6 + 0.4 * math.sin(now * 2.2 + sx * 0.7))))

        # rings at every power of ten around the corner: they close in as the view zooms out
        e0 = math.floor(math.log10(30 / s))
        for e in range(e0, e0 + 5):
            r = 10 ** e * s
            if 30 < r < 2400:
                f.circle(P[0], P[1], r, outline=fade(INK, 0.075 * span(r, 30, 160)), width=2)

        # the things, biggest first so the small ones sit on top in the corner
        glow = (1 - span(since, 0, 0.6)) * (0.4 if k == 0 else 1) if since >= 0 else 0.0
        for i in range(k, -1, -1):
            it = items[i]
            w, h = it["w"] * s, it["h"] * s
            a = ease(span(p, 0.0, 0.55)) if (i == k and moving) else 1.0
            g = glow if i == k else 0.0
            if it["shape"] == "ball":
                ball(f, P[0] + w / 2, P[1] - h / 2, w / 2, it["c"], bg, a, g)
            elif it["shape"] == "box":
                box(f, P[0], P[1] - h, P[0] + w, P[1], it["c"], bg, a, g)
            else:
                pic = emoji_pic(it["pic"], w, h, a)
                if pic:
                    f.paste(pic, P[0], P[1] - h)
                elif h < 6:
                    f.circle(P[0] + 3, P[1] - 3, 3, it["c"])

        # a ring that bursts out of the new item as it lands
        if 0 <= since < 0.7 and k > 0:
            q = ease_out(span(since, 0, 0.7))
            if cur["shape"] == "ball":
                f.circle(STAGE[0], STAGE[1], D / 2 * (1.02 + 0.3 * q), outline=fade(cur["c"], 0.55 * (1 - q)), width=6)
            else:  # a frame that grows out of the block or picture
                cw, ch, g = cur["w"] * s, cur["h"] * s, 12 + 90 * q
                f.rect(P[0] - g, P[1] - ch - g, P[0] + cw + g, P[1] + g, radius=20 + g / 3,
                       outline=fade(cur["c"], 0.55 * (1 - q)), width=6)

        # the previous item's name on it, once it is big enough to carry one
        if k > 0:
            pv = items[k - 1]
            pw, ph = pv["w"] * s, pv["h"] * s
            tag = pv.get("short") or pv["label"]
            tw = text_width(tag, 42, "Bold")
            al = span(pw, tw * 1.3, tw * 1.6) * span(ph, 60, 90)
            if al > 0 and pw < 1400:
                f.text(tag, P[0] + pw / 2, P[1] - ph / 2, 42, fade(INK, al), "mm", "Bold",
                       stroke=3, stroke_fill=mix(pv["c"], BLACK, 0.6))

        # the pointer to an earlier item, at the end
        # (a ring around it that keeps pulsing, and its name up in the clear space at the left)
        if pin is not None and now >= end_t + 0.6:
            q = ease_out(span(now, end_t + 0.6, end_t + 1.1))
            pt = items[pin]
            pw, ph = pt["w"] * s, pt["h"] * s
            cx, cy = P[0] + pw / 2, P[1] - ph / 2
            rr = max(16, max(pw, ph) / 2 + 10)
            beat = 0.5 + 0.5 * math.sin((now - end_t) * 5)
            f.circle(cx, cy, rr + 40 * (1 - q) + 5 * beat, outline=fade(accent, q), width=5)
            f.circle(cx, cy, 5, fade(accent, q))
            label = spec.get("pin_text") or pt.get("short") or pt["label"]
            size = fit_size(label, 56, SAFE[2] - SAFE[0] - 20, "Black")
            lx, ly = SAFE[0] + 10, max(SAFE[1] + 150, cy - rr - 280)
            x0, y0 = lx + 34, ly + size * 0.62
            x1, y1 = cx - rr * 0.55, cy - rr * 0.85
            f.line([(x0, y0), (lerp(x0, x1, q), lerp(y0, y1, q))], fade(accent, q), 5)
            f.text(label, lx, ly - 14 * (1 - q), size, fade(accent, q), "lm", "Black", stroke=4,
                   stroke_fill=fade(BLACK, q))

        # the words: name, size, and how much bigger than the last one
        if moving and p < 0.35:
            name(f, items[k - 1]["label"], NAME_Y - 30 * ease(span(p, 0, 0.3)), 1.0, 1 - span(p, 0, 0.3))
        elif not moving or p >= 0.35:
            q = ease_out(span(p, 0.35, 0.75)) if moving else 1.0
            pop = 1 + 0.14 * (1 - overshoot(span(since, 0, 0.3))) if since >= 0 and k else 1.0
            if k == 0:
                pop = 0.86 + 0.14 * overshoot(span(now, 0, 0.45))
            name(f, cur["label"], NAME_Y + 40 * (1 - q), pop, q)

        if moving:  # the size counts up on a log scale once the new name is up, as the view zooms out
            v = math.exp(lerp(math.log(items[k - 1]["value"]), math.log(cur["value"]), ease(span(p, 0.35, 0.95))))
            shown = size_text({"value": v}, unit) if p < 0.95 else size_text(cur, unit)
        else:
            shown = size_text(cur, unit)
        f.text(shown, TEXT_X, VALUE_Y, fit_size(shown, 72, 840, "Bold"), mix(MUTED, INK, 0.35), "mm", "Bold")

        if k == 0 and spec.get("first_line"):
            f.text(spec["first_line"], TEXT_X, RATIO_Y, fit_size(spec["first_line"], 52, 840, "SemiBold"),
                   fade(accent, ease_out(span(now, 0.1, 0.5))), "mm", "SemiBold")
        elif k > 0 and since >= 0.15:
            q = ease_out(span(since, 0.15, 0.45))
            than = items[k - 1].get("short") or items[k - 1]["label"]
            head = f"{ratio_text(cur['value'] / items[k - 1]['value'])} {word} than"
            sz = fit_size(f"{head} {than}", 56, 840, "Bold")
            lines = [f"{head} {than}"]
            if sz < 40:  # too long for one line: the name goes on a second
                lines = [head, than]
                sz = min(48, *(fit_size(ln, 48, 840, "Bold") for ln in lines))
            for j, ln in enumerate(lines):
                dy = (j - (len(lines) - 1) / 2) * sz * 1.1
                f.text(ln, TEXT_X, RATIO_Y + dy + 18 * (1 - q), sz, fade(accent, q), "mm", "Bold")

        if spec.get("end_line") and now >= end_t + 0.45:
            q = ease_out(span(now, end_t + 0.45, end_t + 0.8))
            f.text(spec["end_line"], TEXT_X, END_Y + 18 * (1 - q), fit_size(spec["end_line"], 50, 840, "SemiBold"),
                   fade(INK, q), "mm", "SemiBold")

        f.hook(spec.get("hook"))
        movie.add(f)
