"""doubling: one thing multiplied again and again, climbing past landmarks.

A counter and a big number at the top, a column on the left that grows on a scale where every
step is the same height, and landmarks on the right that scroll into view and get passed. For
"fold a paper 42 times", "a penny doubled for 30 days", "one bacterium after 24 hours".

Settings:
  start      the first value, in the base unit (metres for length, dollars for money)
  steps      how many times it is multiplied
  factor     multiplied by this each step, above 1 (default 2)
  step_word  what a step is called on screen: "fold", "day" (default "step")
  count_from the number the counter shows before the first step, when the start already counts:
             1 for "a penny on day 1" (default 0: the counter appears with the first step)
  format     "length" (mm, cm, m, km), "money" ($) or "plain" (default "plain")
  first_line the small line shown before the first step, e.g. "one sheet of paper"
             (this, the landmark labels and end_line: a few words each, they shrink to fit one line)
  marks      landmarks, each {"at": value in the base unit, "label": "Mount Everest", "emoji": "🏔"}
  end_line   the line shown when the last step lands, e.g. "past the Moon 🌙"
  color      the column: "paper" (white, layered), or 0 to 5 for a palette color (default 3, blue)
  stars_from the value from which stars come out behind the scale (leave out for no stars)
"""
from __future__ import annotations

import math
import random

from viz import (BG, FPS, INK, MUTED, PALETTE, Frame, Movie, ease, ease_out, fade, fit_size, lerp, mix,
                 num, overshoot, span, text_width)

UNIT = 150           # pixels per step
BASE_Y = 1500        # where the column stands before the view starts to scroll
TOP_Y = 1060         # where the column's top stays once it is tall enough
VIEW = (820, 1550)   # the part of the frame the scale is drawn in
BAR = (110, 300)     # the column's left and right edge
CALL_X = 344         # where the landmark names start
PAPER = (244, 242, 232)


def show(v: float, fmt: str) -> str:
    if fmt == "money":
        return f"${v:,.2f}" if v < 1000 else f"${v:,.0f}"
    if fmt == "length":
        if v < 0.01:
            return f"{v * 1000:.1f} mm"
        if v < 1:
            return f"{v * 100:.1f} cm" if v < 0.1 else f"{v * 100:.0f} cm"
        if v < 1000:
            return f"{v:.1f} m" if v < 10 else f"{v:,.0f} m"
        return f"{v / 1000:.1f} km" if v < 10000 else f"{v / 1000:,.0f} km"
    return num(v) if v >= 100 or v == int(v) else f"{v:.2f}"


def render(spec: dict, movie: Movie):
    if "start" not in spec or "steps" not in spec:
        raise ValueError("doubling needs start and steps")
    start, steps, factor = float(spec["start"]), int(spec["steps"]), float(spec.get("factor", 2))
    if start <= 0 or steps < 1 or factor <= 1:   # the column only climbs: a shrinking value needs its own picture
        raise ValueError("doubling: start must be above 0, steps at least 1, and factor above 1")
    fmt, word = spec.get("format", "plain"), spec.get("step_word", "step")
    # a landmark at or below the start is already behind: there is nothing to pass
    marks = sorted((dict(m) for m in spec.get("marks", []) if m["at"] > start), key=lambda m: m["at"])
    for m in marks:  # rounded, so a landmark at an exact step (log gives 29.000000000000004) lands on it
        m["level"] = round(math.log(m["at"] / start, factor), 9)
    count_from = int(spec.get("count_from", 0))
    paper = spec.get("color") == "paper"
    if not paper and spec.get("color", 3) not in range(len(PALETTE)):
        raise ValueError(f'doubling: color is "paper" or 0 to {len(PALETTE) - 1}')
    bar_color = PAPER if paper else PALETTE[int(spec.get("color", 3))]
    stars_level = math.log(spec["stars_from"] / start, factor) if spec.get("stars_from") else None
    has_stars = stars_level is not None
    rng = random.Random(7)
    stars = [(rng.uniform(0, 1080), rng.uniform(0, 1920), rng.uniform(1.2, 3.4), rng.uniform(0.35, 1)) for _ in range(150)]

    # the timeline: each step moves for a moment, then rests; steps that pass a landmark rest longer
    t, plan = 0.55, []   # the first step lands inside the first second: a still opening loses the viewer
    for k in range(1, steps + 1):
        move = lerp(0.42, 0.2, ease(span(k, 3, 14)))
        passed = [m for m in marks if k - 1 < m["level"] <= k]
        rest = (0.34 if k <= 3 else 0.1) + (0.62 if passed else 0)
        plan.append({"k": k, "t0": t, "t1": t + move, "passed": passed})
        t += move + rest
    end_t = plan[-1]["t1"]
    total = end_t + 2.8

    snd = movie.sound
    snd.pulse(0, total, bpm=112, root=55.0, vol=0.22)
    for s in plan:
        snd.tone(s["t1"] - 0.03, 196 * 2 ** (s["k"] / 14), 0.16, 0.34, "pluck")
        if s["passed"]:
            snd.thud(s["t1"], 0.8)
            snd.tone(s["t1"], 392, 0.5, 0.25, "tri")
            snd.tone(s["t1"], 587.3, 0.5, 0.2, "tri")
    snd.slide(end_t - 0.6, 220, 880, 0.6, 0.25)
    for freq in (261.6, 392, 523.3, 784):
        snd.tone(end_t, freq, 1.6, 0.28, "tri")
    movie.cover_at = end_t + 1.0

    accent = PALETTE[1]
    for i in range(round(total * FPS)):
        now = i / FPS
        done = [s for s in plan if now >= s["t1"]]
        k = len(done)
        moving = next((s for s in plan if s["t0"] <= now < s["t1"]), None)
        level = (moving["k"] - 1 + ease_out(span(now, moving["t0"], moving["t1"]))) if moving else float(k)
        cam = max(0.0, level - (BASE_Y - TOP_Y) / UNIT)
        y_of = lambda lv: BASE_Y - (lv - cam) * UNIT  # noqa: E731
        since = now - done[-1]["t1"] if done else 9.0
        last_mark = next((m for m in reversed(marks) if m["level"] <= k), None)
        flash = next((now - s["t1"] for s in reversed(done) if s["passed"]), 9.0)
        finished = now >= end_t

        night = span(level, stars_level - 4, stars_level) if has_stars else span(level, 0, steps)
        bg = mix((14, 30, 66), (4, 5, 12), night) if has_stars else mix(BG, (4, 5, 12), night)
        f = Frame(bg)

        if has_stars:
            out = span(level, stars_level - 2, stars_level + 1)
            for sx, sy, r, a in stars:
                y = (sy + cam * UNIT * 0.3) % 1920
                f.circle(sx, y, r, fade(INK, a * out * (0.75 + 0.25 * math.sin(now * 3 + sx))))

        # the scale: one faint line per step, so the climb can be felt
        for lv in range(int(cam) - 1, int(cam) + 7):
            y = y_of(lv)
            if lv >= 0 and VIEW[0] < y < VIEW[1]:
                f.line([(60, y), (1020, y)], fade(INK, 0.07), 2)

        # the column
        top = y_of(level) + 90 * (1 - overshoot(span(now, 0, 0.4)))   # it rises into the first frames
        glow = 1 - span(since, 0, 0.35)
        f.rect(BAR[0] - 16, top - 16, BAR[1] + 16, VIEW[1] + 60, fade(bar_color, 0.14 + 0.1 * glow), radius=30)
        f.rect(BAR[0], top, BAR[1], VIEW[1] + 60, mix(bar_color, (255, 255, 255), 0.5 * glow), radius=14)
        if paper:  # sheet edges, drifting down as the stack grows
            shift = (cam * UNIT) % 14
            y = top + 20 + shift
            while y < VIEW[1] + 40:
                f.line([(BAR[0] + 8, y), (BAR[1] - 8, y)], (0, 0, 0, 34), 2)
                y += 14

        # landmarks: a line from the column, the name above it, the size at the right edge
        for m in marks:
            y = y_of(m["level"])
            if not VIEW[0] + 70 < y < VIEW[1] - 10:
                continue
            reached = level >= m["level"]
            c = fade(accent if reached else INK, 1.0 if reached else 0.8)
            f.line([(60, y), (BAR[0] - 22, y)], c, 5)
            f.line([(BAR[1] + 22, y), (1020, y)], c, 5)
            x = CALL_X
            if m.get("emoji"):
                f.emoji(m["emoji"], x + 44, y - 58, 88)
                x += 100
            size_text = show(m["at"], fmt)
            room = 1015 - x - text_width(size_text, 44, "Medium") - 30
            f.text(m["label"], x, y - 54, fit_size(m["label"], 50, room, "SemiBold"), c, "lm", "SemiBold")
            f.text(size_text, 1015, y - 54, 44, c, "rm", "Medium")

        # hide the scale outside its window, with a soft edge
        for j in range(12):
            f.rect(0, VIEW[0] - 40 + j * 9, 1080, VIEW[0] - 31 + j * 9, fade(bg, 1 - j / 12))
        f.rect(0, 0, 1080, VIEW[0] - 40, bg)
        f.rect(0, VIEW[1], 1080, 1920, bg)

        # the counter and the number
        pop = 1 + 0.16 * (1 - overshoot(span(since, 0, 0.28))) if k else lerp(0.6, 1, overshoot(span(now, 0, 0.35)))
        if k == 0 and not count_from:
            f.text(spec.get("first_line", ""), 540, 500, 54, fade(MUTED, span(now, 0.0, 0.2)), "mm", "SemiBold")
        else:
            f.text(f"{word} {k + count_from}".upper(), 540, 500, 60, accent if finished else MUTED, "mm", "Bold")
        value = show(start * factor ** k, fmt)
        f.text(value, 540, 632, round(fit_size(value, 156, 940, "Black") * pop), INK, "mm", "Black")
        if finished and spec.get("end_line"):
            a = ease_out(span(now, end_t, end_t + 0.4))
            f.text(spec["end_line"], 540, 762 + 20 * (1 - a), fit_size(spec["end_line"], 64, 940, "Bold"),
                   fade(accent, a), "mm", "Bold")
        elif last_mark:
            a = 1.0 if flash > 0.5 else 0.6 + 0.4 * ease_out(span(flash, 0, 0.3))
            behind = f"past {last_mark['label']}"
            f.text(behind, 540, 762, fit_size(behind, 52, 940, "SemiBold"), fade(accent, a), "mm", "SemiBold")

        f.hook(spec.get("hook"))
        movie.add(f)
