"""versus: a stat duel between two things, round by round, with a running score.

Two cards at the top, each with a big emoji, a name and a score. Each round puts a stat in the
middle, both values count up with a bar growing out of the centre, the winner's side lights up
and its score ticks up (equal values are a tie: nobody scores). At the end, the final score and a
winner line. For "Earth vs Mars", "T. rex vs African elephant", "1995 vs 2025 prices".

Settings:
  left       one side: {"label": "t. rex", "emoji": "🦖", "color": 0}. color is 0 to 5 for a
             palette color or [r, g, b]. Single-character emoji only.
  right      the other side, the same shape
  rounds     5 to 7 rounds (fewer than 3 is an error), each {"stat": "top speed", "left": 27,
             "right": 40, "unit": "km/h", "higher_wins": true, "places": 1}. higher_wins
             (default true, must be true or false) says which value wins; places (optional)
             fixes the decimals shown, otherwise they follow the numbers as written. The winner
             always follows from the numbers. Two different values that would show the same on
             screen (0.001 vs 0.002 at 2 places, 1.23 vs 1.21 million) are an error: set places.
  end_line   the line under the final score, e.g. "t. rex wins, barely 🦖" (default: who won,
             or "it's a tie"). An end_line that names the loser, or names a side next to
             "win" when the score is a draw, is an error.

Labels, stats, units and the end line must fit their space (a label two lines on its card, a
stat two lines, a unit its half, the end line two lines); text too long for that is an error.
  round_word what a round is called on screen (default "round")
"""
from __future__ import annotations

import math
import random
import re

import sys

from viz import (BG, FPS, INK, MUTED, PALETTE, Frame, Movie, ease, ease_in, ease_out, fade,
                 fit_size, hook_bottom, lerp, mix, num, overshoot, short, span, text_width)

CX = 500                  # the middle of the layout (the safe zone's centre, not the frame's)
CARD_W, CARD_GAP = 395, 40
CARD_Y = (440, 820)       # the two cards' top and bottom (the top moves down under a tall hook)
SIDE_X = (CX - CARD_GAP / 2 - CARD_W / 2, CX + CARD_GAP / 2 + CARD_W / 2)
LABEL_Y, STAT_Y = 912, 982        # "round n of m", the stat name
VAL_Y, UNIT_Y = 1180, 1262      # the values (crowns sit just above them), their unit
BAR_Y, BAR_MAX = 1350, 380
PIPS_Y = 1450

START = 0.35              # when the first round begins
R_IN, R_COUNT0, R_COUNT1, R_WIN, R_OUT, R_LEN = 0.32, 0.42, 1.5, 1.6, 2.85, 3.1
FINAL_HOLD = 3.0


def split2(s: str, size: int, max_w: float, weight: str) -> list[str]:
    """One line if it fits at this size, else the two-line split with the narrowest longest line."""
    words = s.split()
    if text_width(s, size, weight) <= max_w or len(words) < 2:
        return [s]
    cuts = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    return list(min(cuts, key=lambda c: max(text_width(c[0], size, weight), text_width(c[1], size, weight))))


def fit_lines(s: str, size: int, floor: int, max_w: float, weight: str, one_min: int) -> tuple[list[str], int]:
    """One line if it fits at one_min px or more, else two lines, shrunk only as far as needed."""
    one = fit_size(s, size, max_w, weight)
    if one >= one_min or len(s.split()) < 2:
        return [s], max(floor, one)
    lines = split2(s, size, max_w, weight)
    return lines, max(floor, min(size, *(fit_size(x, size, max_w, weight) for x in lines)))


def shown(v: float, places: int, huge: bool) -> str:
    if round(v, 0 if huge else places) == 0:
        v = 0.0                              # no "-0" or "-0.0" at the start of a count-up
    return short(v) if huge else num(v, places)


def color_of(c, default: int) -> tuple:
    if isinstance(c, (list, tuple)):
        return tuple(int(v) for v in c[:3])
    return PALETTE[int(c if c is not None else default) % len(PALETTE)]


def places_of(r: dict) -> tuple[int, int]:
    """Decimals shown for the left and the right value."""
    if "places" in r:
        return int(r["places"]), int(r["places"])
    out = []
    for v in (r["left"], r["right"]):
        s = repr(float(v)) if not isinstance(v, int) else ""
        out.append(min(2, len(s.split(".")[1])) if "." in s and not s.endswith(".0") else 0)
    return out[0], out[1]


def winner_of(r: dict) -> int:
    """-1 left, 1 right, 0 tie."""
    a, b = float(r["left"]), float(r["right"])
    if a == b:
        return 0
    hw = r.get("higher_wins", True)
    if not isinstance(hw, bool):
        raise ValueError(f"versus: higher_wins must be true or false, got {hw!r} (round {r.get('stat')!r})")
    left_wins = (a > b) == hw
    return -1 if left_wins else 1


def glow(f: Frame, x0, y0, x1, y1, color, strength: float, radius=36, rings=6, spread=7):
    """A soft halo around a box: rings of fading color."""
    if strength <= 0.01:
        return
    for j in range(rings, 0, -1):
        g = j * spread
        f.rect(x0 - g, y0 - g, x1 + g, y1 + g, fade(color, strength * 0.09 * (1 - j / (rings + 1))),
               radius=radius + g)


def render(spec: dict, movie: Movie):
    sides = []
    for key, default in (("left", 0), ("right", 3)):
        s = spec[key]
        sides.append({"label": str(s["label"]), "emoji": s.get("emoji", ""), "color": color_of(s.get("color"), default)})
    rounds = list(spec["rounds"])
    word = spec.get("round_word", "round")
    if len(rounds) < 3:
        raise ValueError(f"versus: rounds needs at least 3 rounds, got {len(rounds)}")
    if not 5 <= len(rounds) <= 7:
        print(f"  versus: {len(rounds)} rounds (5 to 7 reads best)", file=sys.stderr)

    # card layout: the cards start under the hook box, whatever its height
    card_top = max(CARD_Y[0], hook_bottom(spec.get("hook")) + 34)
    ch = CARD_Y[1] - card_top
    cs = ch / (CARD_Y[1] - CARD_Y[0])            # 1.0 normally, smaller under a tall hook
    for side in sides:
        side["lines"], side["ns"] = fit_lines(side["label"], round(56 * min(1, cs + 0.1)), 40, CARD_W - 44, "Bold", 44)
        if len(side["lines"]) > 1:
            side["ns"] = min(side["ns"], 46)
        if any(text_width(x, side["ns"], "Bold") > CARD_W - 44 for x in side["lines"]):
            raise ValueError(f"versus: label {side['label']!r} is too long for its card even on two lines; shorten it")

    for k, r in enumerate(rounds):
        r["t0"] = START + k * R_LEN
        r["win"] = winner_of(r)
        vals = (float(r["left"]), float(r["right"]))
        r["huge"] = "places" not in r and max(abs(v) for v in vals) >= 1e6   # 227,956,000 -> 228 million
        r["places"] = places_of(r)
        finals = [shown(v, p, r["huge"]) for v, p in zip(vals, r["places"])]
        if finals[0] == finals[1] and vals[0] != vals[1]:
            raise ValueError(f"versus: round {k + 1} ({r['stat']!r}) shows {finals[0]!r} on both sides but "
                             f"{vals[0]:g} != {vals[1]:g}: set \"places\" so the difference shows")
        r["vs"] = max(40, min(fit_size(s, 104, CARD_W - 30, "Black") for s in finals))
        r["stat_lines"], r["ss"] = fit_lines(str(r["stat"]), 80, 40, 830, "Black", 56)
        if len(r["stat_lines"]) > 1:
            r["ss"] = min(r["ss"], 56)
        if any(text_width(x, r["ss"], "Black") > 830 for x in r["stat_lines"]):
            raise ValueError(f"versus: round {k + 1} stat {r['stat']!r} is too long even on two lines; shorten it")
        unit = str(r.get("unit") or "")
        r["us"] = fit_size(unit, 44, CARD_W - 30, "SemiBold") if unit else 0
        if unit and r["us"] < 28:
            raise ValueError(f"versus: round {k + 1} unit {unit!r} is too long for its half of the screen; shorten it")
    final_t = START + len(rounds) * R_LEN
    total = final_t + 0.45 + FINAL_HOLD

    score = [0, 0]
    for r in rounds:
        if r["win"]:
            score[(r["win"] + 1) // 2] += 1
    champ = 0 if score[0] == score[1] else (-1 if score[0] > score[1] else 1)
    end_line = spec.get("end_line") or (f"{sides[(champ + 1) // 2]['label']} wins" if champ else "it's a tie")
    low = end_line.lower()
    names = [s["label"].lower() for s in sides]
    if champ:
        loser, winner = names[(1 - champ) // 2], names[(champ + 1) // 2]
        if loser in low and winner not in low:
            raise ValueError(f"versus: end_line names {loser!r}, but the numbers make it "
                             f"{score[0]} : {score[1]} for {winner!r}")
    elif re.search(r"\b(win|wins|winner|winners|winning|won)\b", low) and any(n in low for n in names):  # not 'winter'
        raise ValueError(f"versus: end_line {end_line!r} names a winner, but the numbers make it "
                         f"{score[0]} : {score[1]}, a draw")
    end_lines, end_size = fit_lines(end_line, 68, 44, 840, "Black", 52)
    if any(text_width(x, end_size, "Black") > 840 for x in end_lines):
        raise ValueError(f"versus: end_line {end_line!r} is too long even on two lines; shorten it")

    # ---------- sound ----------
    snd = movie.sound
    snd.pulse(0, total, bpm=104, root=55.0, vol=0.2)
    snd.whoosh(0.0, 0.45, 0.22)
    snd.thud(0.32, 0.6)
    for k, r in enumerate(rounds):
        t0 = r["t0"]
        snd.whoosh(t0, 0.4, 0.2)
        snd.tone(t0 + 0.2, 330 * 2 ** (k / 12), 0.18, 0.2, "pluck")
        n_ticks = 12
        for j in range(n_ticks):  # the count-up
            a = j / (n_ticks - 1)
            snd.tick(t0 + lerp(R_COUNT0, R_COUNT1 - 0.06, a), 0.16, 1800 + 1400 * a)
        tw = t0 + R_WIN
        if r["win"]:
            base = 392 if r["win"] < 0 else 440
            snd.thud(tw, 0.75)
            snd.tone(tw, base, 0.45, 0.24, "tri")
            snd.tone(tw, base * 1.5, 0.45, 0.18, "tri")
            snd.tone(tw + 0.12, base * 2, 0.3, 0.2, "pluck")   # the score ticking up
        else:
            snd.thud(tw, 0.45)
            snd.tone(tw, 294, 0.4, 0.2, "sine")
            snd.tone(tw + 0.1, 294, 0.4, 0.16, "sine")
        snd.whoosh(t0 + R_OUT, 0.3, 0.12)
    snd.slide(final_t - 0.1, 220, 880, 0.55, 0.22)
    snd.thud(final_t + 0.45, 0.85)
    for freq in (261.6, 329.6, 392, 523.3):
        snd.tone(final_t + 0.45, freq, 1.8, 0.24, "tri")
    snd.tone(final_t + 0.75, 1046.5, 0.35, 0.16, "pluck")   # the crown landing on the winner
    movie.cover_at = final_t + 1.4

    rng = random.Random(11)
    motes = [(rng.uniform(0, 1080), rng.uniform(0, 1920), rng.uniform(1.5, 4), rng.uniform(12, 40),
              rng.random() < 0.5, rng.uniform(0, 6.28)) for _ in range(46)]

    for i in range(round(total * FPS)):
        now = i / FPS
        # where are we
        cur = next((r for r in rounds if r["t0"] <= now < r["t0"] + R_LEN), None)
        k = rounds.index(cur) if cur else len(rounds)
        decided = [r for r in rounds if now >= r["t0"] + R_WIN]
        sc = [sum(1 for r in decided if r["win"] == -1), sum(1 for r in decided if r["win"] == 1)]
        last = decided[-1] if decided else None
        since_win = now - (last["t0"] + R_WIN) if last else 9.0
        final = now >= final_t
        fa = ease_out(span(now, final_t + 0.2, final_t + 0.7))   # the final screen coming in
        lead = (sc[1] > sc[0]) - (sc[1] < sc[0])

        # ---------- background: two side tints that lean to whoever leads ----------
        f = Frame(BG)
        for idx, side in enumerate(sides):
            sgn = -1 if idx == 0 else 1
            hot = 0.55 + 0.25 * (lead == sgn) + 0.2 * (1 - span(since_win, 0, 0.8)) * (last is not None and last["win"] == sgn)
            if final:
                hot = lerp(hot, 1.25 if champ == sgn else 0.35, fa)
            cx = 540 + sgn * 470 + 30 * math.sin(now * 0.6 + idx * 2)
            cy = 700 + 60 * math.cos(now * 0.45 + idx)
            for j in range(7, 0, -1):
                f.circle(cx, cy, 120 + j * 95, fade(side["color"], 0.022 * hot))
        for x, y0, r, sp, left, ph in motes:
            y = (y0 - now * sp) % 1920
            c = sides[0 if left else 1]["color"]
            f.circle(x + 8 * math.sin(now + ph), y, r, fade(mix(c, INK, 0.5), 0.18 + 0.12 * math.sin(now * 2 + ph)))

        # ---------- the two cards ----------
        for idx, side in enumerate(sides):
            sgn = -1 if idx == 0 else 1
            enter = overshoot(span(now, 0, 0.42))
            x = SIDE_X[idx] + sgn * 55 * (1 - enter)
            col = side["color"]
            won_now = last is not None and last["win"] == sgn
            flash = (1 - ease(span(since_win, 0.0, 0.9))) if won_now else 0.0
            lit = 0.35 + 0.3 * (lead == sgn) + 0.9 * flash
            dim = 0.0
            if final:
                lit = lerp(lit, 1.3 if champ == sgn else 0.1, fa)
                dim = fa * 0.55 if champ and champ != sgn else 0.0
            pop = 1 + (0.05 * (1 - overshoot(span(since_win, 0, 0.35))) if won_now else 0)
            if final and champ == sgn:
                pop *= 1 + 0.06 * fa
            hw, hh = CARD_W / 2 * pop, ch / 2 * pop
            cy = (card_top + CARD_Y[1]) / 2
            x0, y0, x1, y1 = x - hw, cy - hh, x + hw, cy + hh
            u = pop * cs                     # card-internal unit: positions below are for a 380 px card
            glow(f, x0, y0, x1, y1, col, lit)
            f.rect(x0, y0, x1, y1, mix(mix((22, 25, 36), col, 0.10 + 0.12 * flash), BG, dim), radius=36,
                   outline=fade(col, 0.45 + 0.55 * min(1, lit)), width=4)
            two = len(side["lines"]) > 1
            # emoji, gently bobbing
            bob = 6 * math.sin(now * 2.2 + idx * 1.7)
            esz = 2 * round((128 + 26 * flash + (16 * fa if final and champ == sgn else 0)) * cs * (0.8 if two else 1) / 2)
            if side["emoji"]:
                f.emoji(side["emoji"], x, y0 + (92 if two else 112) * u + bob, esz)
            ncol = mix(INK, MUTED, dim * 1.6)
            if two:
                for j, line in enumerate(side["lines"]):
                    f.text(line, x, y0 + (196 + 52 * j) * u, side["ns"], ncol, "mm", "Bold")
            else:
                f.text(side["lines"][0], x, y0 + 238 * u, side["ns"], ncol, "mm", "Bold")
            # score
            sy = y0 + (316 if two else 318) * u
            spop = 1 + 0.35 * (1 - overshoot(span(since_win, 0.1, 0.45))) if won_now else 1.0
            f.text(str(sc[idx]), x, sy, round(78 * cs * spop), mix(mix(INK, col, 0.55), MUTED, dim * 1.4), "mm", "Black")
            if won_now and since_win < 1.0:   # a +1 floating off the score
                a = 1 - span(since_win, 0.55, 1.0)
                f.text("+1", x + 70 + 50 * ease_out(span(since_win, 0.1, 1.0)), sy, 46, fade(col, a), "mm", "Black")
            if final and champ == sgn:      # the crown lands on the winner's card
                ca = span(now, final_t + 0.6, final_t + 0.95)
                if ca > 0:
                    f.emoji("👑", x1 - 46, y0 + 40 - 60 * (1 - ease_out(ca)) + 3 * math.sin(now * 4),
                            max(2, 2 * round(34 * overshoot(ca))))

        # the VS badge between the cards
        vpulse = 1 + 0.06 * math.sin(now * 4.2)
        vy = (card_top + CARD_Y[1]) / 2
        f.circle(CX, vy, 58 * vpulse, (12, 14, 22))
        f.circle(CX, vy, 50 * vpulse, (30, 33, 46), outline=fade(INK, 0.5), width=3)
        f.text("VS", CX, vy, round(42 * vpulse), INK, "mm", "Black")

        # ---------- the round in the middle ----------
        if cur:
            t = now - cur["t0"]
            a_in = ease_out(span(t, 0, R_IN))
            a_out = ease_in(span(t, R_OUT, R_LEN))
            vis = a_in * (1 - a_out)
            dy = 40 * (1 - a_in) - 30 * a_out
            f.text(f"{word} {k + 1} of {len(rounds)}", CX, LABEL_Y + dy, 42, fade(MUTED, vis), "mm", "SemiBold")
            sp = 1 + 0.12 * (1 - overshoot(span(t, 0, R_IN)))
            lines = cur["stat_lines"]
            for j, line in enumerate(lines):
                ly = STAT_Y + (0 if len(lines) == 1 else (j - 0.3) * 64)
                f.text(line, CX, ly + dy, round(cur["ss"] * sp), fade(INK, vis), "mm", "Black")

            c = ease_out(span(t, R_COUNT0, R_COUNT1))
            revealed = t >= R_WIN
            wpop = span(t, R_WIN, R_WIN + 0.35)
            vals = (float(cur["left"]), float(cur["right"]))
            top = max(abs(vals[0]), abs(vals[1])) or 1.0
            for idx, side in enumerate(sides):
                sgn = -1 if idx == 0 else 1
                x = SIDE_X[idx]
                col = side["color"]
                is_win = cur["win"] == sgn
                txt = shown(vals[idx] * c, cur["places"][idx], cur["huge"])
                pop = 1 + (0.22 * (1 - overshoot(wpop)) if revealed and is_win else 0)
                if revealed and cur["win"] and not is_win:
                    vcol = mix(INK, MUTED, ease(wpop) * 0.85)
                elif revealed and is_win:
                    vcol = mix(INK, mix(col, INK, 0.25), ease(wpop))
                else:
                    vcol = INK
                f.text(txt, x, VAL_Y + dy, round(cur["vs"] * pop), fade(vcol, vis), "mm", "Black")
                if cur["us"]:
                    f.text(str(cur["unit"]), x, UNIT_Y + dy, cur["us"], fade(MUTED, vis), "mm", "SemiBold")
                if revealed and is_win:   # crown over the winning value
                    ca = ease_out(wpop) * vis
                    f.emoji("👑", x, VAL_Y - cur["vs"] * 0.36 - 34 + dy - 24 * (1 - ease_out(wpop)) - 3 * math.sin(now * 5),
                            2 * round(18 + 10 * ca))
                # the bar, growing out from the middle (hollow for a value under zero)
                length = BAR_MAX * abs(vals[idx]) / top * c * vis
                bx0 = CX - 6 if sgn > 0 else CX + 6
                bx1 = bx0 + sgn * max(length, 0.1)
                bcol = col if not (revealed and cur["win"] and not is_win) else mix(col, BG, 0.55 * ease(wpop))
                if revealed and is_win:
                    glow(f, min(bx0, bx1), BAR_Y - 20, max(bx0, bx1), BAR_Y + 20, col, ease(wpop) * vis, radius=20, rings=4, spread=6)
                if length > 2:
                    if vals[idx] < 0:
                        f.rect(bx0, BAR_Y - 20, bx1, BAR_Y + 20, fade(bcol, 0.18 * vis), radius=20,
                               outline=fade(bcol, vis), width=4)
                    else:
                        f.rect(bx0, BAR_Y - 20, bx1, BAR_Y + 20, fade(bcol, vis), radius=20)
            f.rect(CX - 3, BAR_Y - 34, CX + 3, BAR_Y + 34, fade(INK, 0.6 * vis), radius=3)
            if revealed and not cur["win"]:
                ta = ease_out(wpop) * vis
                f.text("tie", CX, UNIT_Y + dy, round(56 * (1 + 0.2 * (1 - overshoot(wpop)))), fade(PALETTE[1], ta), "mm", "Black")

        # ---------- the final score ----------
        if final:
            a = fa
            dy = 50 * (1 - a)
            f.text("final score", CX, LABEL_Y + dy, 46, fade(MUTED, a), "mm", "SemiBold")
            sp = 1 + 0.25 * (1 - overshoot(span(now, final_t + 0.45, final_t + 0.85)))
            big = round(190 * sp)
            for idx, sgn in ((0, -1), (1, 1)):
                col = sides[idx]["color"]
                c = mix(col, INK, 0.2) if champ in (0, sgn) else mix(MUTED, BG, 0.2)
                f.text(str(score[idx]), CX + sgn * 150, 1090 + dy, big, fade(c, a), "mm", "Black")
            f.text(":", CX, 1078 + dy, round(150 * sp), fade(MUTED, a), "mm", "Black")
            la = ease_out(span(now, final_t + 0.55, final_t + 1.0))
            lcol = sides[(champ + 1) // 2]["color"] if champ else PALETTE[1]
            for j, line in enumerate(end_lines):
                f.text(line, CX, 1272 + j * round(end_size * 1.15) + 30 * (1 - la), end_size,
                       fade(mix(lcol, INK, 0.2), la), "mm", "Black")

        # ---------- the scoreboard pips: one per round ----------
        pip_r, gap = 15, 50
        x0 = CX - gap * (len(rounds) - 1) / 2
        for j, r in enumerate(rounds):
            x = x0 + gap * j
            done = now >= r["t0"] + R_WIN
            if done:
                col = sides[(r["win"] + 1) // 2]["color"] if r["win"] else MUTED
                pp = 1 + 0.6 * (1 - overshoot(span(now, r["t0"] + R_WIN, r["t0"] + R_WIN + 0.3)))
                f.circle(x, PIPS_Y, pip_r * pp, col)
            else:
                active = r is cur
                f.circle(x, PIPS_Y, pip_r, outline=fade(INK, 0.65 if active else 0.25), width=3)

        f.hook(spec.get("hook"))
        movie.add(f)
