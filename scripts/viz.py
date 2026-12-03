"""Building blocks for original shorts drawn in code: no footage, nothing to license.

A template (scripts/viz_<name>.py) draws frames with Frame, adds them to a Movie and places
sounds on movie.sound. make_original.py runs templates from a plan.

    def render(spec: dict, movie: Movie):
        for i in range(8 * FPS):
            t = i / FPS
            f = Frame()
            f.circle(540, 960, 100 + 300 * ease_out(span(t, 0, 2)), PALETTE[3])
            f.text("1,000", 540, 960, size=120)
            f.hook(spec.get("hook"))
            movie.add(f)
        movie.sound.thud(2.0)

Coordinates are always in the 1080x1920 frame. Shapes are drawn on a double-size layer and
scaled down, which smooths their edges; text is drawn afterwards at full size. Colors are
(r, g, b) or (r, g, b, a): an alpha under 255 blends with what is already there.

Keep text inside SAFE: outside it the apps put their own buttons, captions and progress bar.
"""
from __future__ import annotations

import math
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from common import die, need, probe, run
from peek import contact_sheet, grab
from render import H, W, Emoji, TextBlock, _is_emoji, tiktok_box, tiktok_font

FPS = 30
SR = 44100
SS = 2
SAFE = (70, 250, W - 160, H - 430)  # left, top, right, bottom
HOOK_Y = 0.17                       # the hook box's centre, as a share of the height

BG = (11, 13, 20)
INK = (245, 246, 250)
MUTED = (150, 156, 172)
PALETTE = [(255, 92, 92), (255, 184, 64), (72, 209, 148), (84, 160, 255), (178, 124, 255), (255, 120, 200)]


# ---------- motion and numbers ----------

def clamp01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def span(t: float, a: float, b: float) -> float:
    """How far t is from a to b: 0 before a, 1 after b."""
    return clamp01((t - a) / (b - a)) if b > a else float(t >= b)


def lerp(a, b, t: float):
    return a + (b - a) * t


def ease(t: float) -> float:
    """Slow start, slow stop."""
    t = clamp01(t)
    return t * t * (3 - 2 * t)


def ease_out(t: float) -> float:
    """Fast start, slow stop: things arriving."""
    return 1 - (1 - clamp01(t)) ** 3


def ease_in(t: float) -> float:
    """Slow start, fast end: things leaving or falling."""
    return clamp01(t) ** 3


def overshoot(t: float) -> float:
    """Arrives a little past the mark and settles back: a pop."""
    t = clamp01(t) - 1
    return 1 + t * t * (2.70158 * t + 1.70158)


def mix(c1, c2, t: float) -> tuple:
    """A color between two colors."""
    t = clamp01(t)
    return tuple(round(a + (b - a) * t) for a, b in zip(c1, c2))


def fade(color, alpha: float) -> tuple:
    """The color at an opacity from 0 to 1."""
    return (*color[:3], round(255 * clamp01(alpha)))


def num(x: float, places: int = 0) -> str:
    """1234567 -> 1,234,567"""
    return f"{x:,.{places}f}"


def short(x: float) -> str:
    """1234567 -> 1.2 million. Whole numbers under a million stay as they are."""
    for size, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs(x) >= size:
            v = x / size
            return f"{v:,.0f} {word}" if v >= 100 else f"{v:.1f} {word}".replace(".0 ", " ")
    return num(x)


# ---------- drawing ----------

@lru_cache(maxsize=64)
def _font(size: int, weight: str):
    return tiktok_font(size, weight)


@lru_cache(maxsize=1)
def _emoji() -> Emoji:
    return Emoji()


@lru_cache(maxsize=8)
def _hook_box(text: str, y: float, size: int) -> tuple[Image.Image, int]:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bottom = tiktok_box(layer, TextBlock(tiktok_font(size, "SemiBold"), _emoji()), text, int(H * y))
    return layer, bottom


def hook_lines(text: str | None, size: int = 58) -> int:
    """How many lines the hook wraps to. Frame.hook shows four at most; three is the most that reads."""
    return len(TextBlock(tiktok_font(size, "SemiBold"), _emoji()).wrap(text, 800)) if text else 0


def hook_bottom(text: str | None, y: float = HOOK_Y, size: int = 58) -> float:
    """The y where Frame.hook's box ends (0 with no hook), so a layout can start under a tall one."""
    return float(_hook_box(text, y, size)[1]) if text else 0.0


@lru_cache(maxsize=256)
def _emoji_line(s: str, size: int, weight: str, rgb: tuple) -> tuple[Image.Image, int, int]:
    """A line of text with emoji in it, as a picture: (picture, baseline, cap height)."""
    block = TextBlock(_font(size, weight), _emoji())
    base = int(size * 1.15)
    tile = Image.new("RGBA", (int(block.width(s)) + 8, int(size * 1.6)), (*rgb, 0))
    block.draw_line(tile, s, 4, base, fill=(*rgb, 255))
    return tile, base, block.cap_h


def text_width(s: str, size: int = 64, weight: str = "Bold") -> float:
    return TextBlock(_font(int(size), weight), _emoji()).width(str(s))


def fit_size(s: str, size: int, max_w: float, weight: str = "Bold") -> int:
    """The size, or the largest smaller one at which the text is no wider than max_w."""
    while size > 12 and text_width(s, size, weight) > max_w:
        size -= 2
    return size


class Frame:
    """One frame of the video."""

    def __init__(self, color=BG):
        self.big = Image.new("RGB", (W * SS, H * SS), color)
        self.d = ImageDraw.Draw(self.big, "RGBA")
        self._late: list = []  # text and the hook, drawn after the scale-down

    def circle(self, x, y, r, fill=None, outline=None, width=0):
        if r > 0:
            self.d.ellipse(((x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS),
                           fill=fill, outline=outline, width=round(width * SS))

    def rect(self, x0, y0, x1, y1, fill=None, radius=0, outline=None, width=0):
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        radius = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
        self.d.rounded_rectangle((x0 * SS, y0 * SS, x1 * SS, y1 * SS), radius=radius * SS,
                                 fill=fill, outline=outline, width=round(width * SS))

    def line(self, points, fill=INK, width=4):
        """A line through the points, with round joints."""
        pts = [(x * SS, y * SS) for x, y in points]
        if len(pts) > 1:
            self.d.line(pts, fill=fill, width=max(1, round(width * SS)), joint="curve")

    def poly(self, points, fill=None, outline=None, width=0):
        pts = [(x * SS, y * SS) for x, y in points]
        if len(pts) > 2:
            self.d.polygon(pts, fill=fill, outline=outline, width=round(width * SS))

    def text(self, s, x, y, size=64, fill=INK, anchor="mm", weight="Bold", stroke=0, stroke_fill=(0, 0, 0)):
        """One line of text in the page's font, emoji allowed. anchor is Pillow's: "mm" centred,
        "lm" left, "rm" right, "ms" centred on the baseline. weight: Regular, Medium, SemiBold,
        Bold, ExtraBold, Black. Use fit_size() when a line must stay inside a width."""
        self._late.append(("text", str(s), x, y, int(size), fill, anchor, weight, stroke, stroke_fill))

    def hook(self, s: str | None, y: float = HOOK_Y, size: int = 58):
        """The hook in TikTok's own text style (black on a white box). Emoji are fine."""
        if s:
            self._late.append(("hook", s, y, size))

    def emoji(self, ch: str, x: float, y: float, size: int = 96):
        """One emoji, centred on (x, y), size pixels tall. Single-character emoji only."""
        im = _emoji().get(ch, int(size))
        if im:
            self._late.append(("image", im, x - im.width / 2, y - im.height / 2))

    def paste(self, img: Image.Image, x: float, y: float):
        """An RGBA picture with its top-left corner at (x, y), on top of the shapes."""
        self._late.append(("image", img, x, y))

    def image(self) -> Image.Image:
        img = self.big.reduce(SS)
        d = ImageDraw.Draw(img, "RGBA")
        for item in self._late:
            if item[0] == "text":
                _, s, x, y, size, fill, anchor, weight, stroke, stroke_fill = item
                if any(_is_emoji(ord(ch)) for ch in s):  # emoji need their own font: draw the line as a picture
                    tile, base, cap_h = _emoji_line(s, size, weight, tuple(fill[:3]))
                    if len(fill) > 3 and fill[3] < 255:
                        tile = tile.copy()
                        tile.putalpha(tile.getchannel("A").point(lambda v, a=fill[3]: v * a // 255))
                    left = x - {"l": 0, "m": tile.width / 2, "r": tile.width}[anchor[0]]
                    line = y + {"m": cap_h / 2, "s": 0, "t": cap_h, "b": 0}.get(anchor[1], cap_h / 2)
                    img.paste(tile, (round(left), round(line - base)), tile)
                elif len(fill) > 3 and fill[3] < 255:
                    # Pillow draws text at full strength whatever the fill's alpha, so faded text
                    # goes onto its own see-through tile first
                    font = _font(size, weight)
                    l, t, r, b = d.textbbox((x, y), s, font=font, anchor=anchor, stroke_width=stroke)
                    l, t = math.floor(l) - 2, math.floor(t) - 2
                    tile = Image.new("RGBA", (math.ceil(r) + 2 - l, math.ceil(b) + 2 - t), (*fill[:3], 0))
                    ImageDraw.Draw(tile).text((x - l, y - t), s, font=font, fill=(*fill[:3], 255), anchor=anchor,
                                              stroke_width=stroke, stroke_fill=stroke_fill)
                    tile.putalpha(tile.getchannel("A").point(lambda v, a=fill[3]: v * a // 255))
                    img.paste(tile, (l, t), tile)
                else:
                    d.text((x, y), s, font=_font(size, weight), fill=fill, anchor=anchor,
                           stroke_width=stroke, stroke_fill=stroke_fill)
            elif item[0] == "hook":
                layer = _hook_box(item[1], item[2], item[3])[0]
                img.paste(layer, (0, 0), layer)
            else:
                img.paste(item[1], (round(item[2]), round(item[3])), item[1])
        return img


# ---------- sound ----------

class Sound:
    """Sounds on a timeline, all made here from sine waves and noise. t is seconds from the start."""

    def __init__(self):
        self.parts: list[tuple[float, np.ndarray]] = []

    def _put(self, t: float, w: np.ndarray):
        self.parts.append((max(0.0, t), w.astype(np.float32)))

    def tone(self, t, freq, dur=0.2, vol=0.5, shape="sine"):
        """A short note. shape: sine (soft), tri (brighter), pluck (sharp start, quick fade)."""
        x = np.arange(int(dur * SR)) / SR
        if shape == "tri":
            w = 2 * np.abs(2 * ((x * freq) % 1) - 1) - 1
        else:
            w = np.sin(2 * np.pi * freq * x)
        if shape == "pluck":
            w = (w + 0.4 * np.sin(4 * np.pi * freq * x) + 0.2 * np.sin(6 * np.pi * freq * x)) / 1.6
            env = np.exp(-x * 9 / dur)
        else:
            env = np.minimum(1, x / 0.008) * np.exp(-x * 4 / dur)
        self._put(t, w * env * vol)

    def slide(self, t, f0, f1, dur, vol=0.4):
        """A pitch gliding from f0 to f1: a riser or a fall."""
        x = np.arange(int(dur * SR)) / SR
        f = f0 * (f1 / f0) ** (x / dur)
        env = np.minimum(1, x / 0.02) * np.minimum(1, (dur - x) / 0.05)
        self._put(t, np.sin(2 * np.pi * np.cumsum(f) / SR) * env * vol)

    def thud(self, t, vol=0.8):
        """A low hit: something landing, a reveal."""
        x = np.arange(int(0.4 * SR)) / SR
        f = 45 + 110 * np.exp(-x * 28)
        self._put(t, np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x * 10) * vol)

    def tick(self, t, vol=0.3, pitch=2400):
        """A tiny click: counting, collisions."""
        x = np.arange(int(0.03 * SR)) / SR
        self._put(t, np.sin(2 * np.pi * pitch * x) * np.exp(-x * 220) * vol)

    def whoosh(self, t, dur=0.5, vol=0.3):
        """Soft noise that swells and fades: a move or a zoom."""
        n = int(dur * SR)
        noise = np.random.default_rng(int(t * 1000) + n).standard_normal(n)
        noise = np.convolve(noise, np.ones(24) / 24, mode="same")
        self._put(t, noise * np.sin(np.pi * np.arange(n) / n) ** 2 * vol * 3)

    def pulse(self, t0, t1, bpm=100, root=55.0, vol=0.35):
        """A plain bed under the video from t0 to t1: a soft kick on each beat with a low note."""
        beat = 60 / bpm
        t, i = t0, 0
        while t < t1:
            self.thud(t, vol)
            self.tone(t, root * (1.5 if i % 8 == 6 else 1), beat * 0.9, vol * 0.5)
            self.tick(t + beat / 2, vol * 0.25, 6000)
            t, i = t + beat, i + 1

    def render(self, duration: float) -> np.ndarray:
        out = np.zeros(int(duration * SR) + 1, np.float32)
        for t, w in self.parts:
            i = int(t * SR)
            w = w[: max(0, len(out) - i)]
            out[i:i + len(w)] += w
        return np.tanh(out)


# ---------- the video ----------

class Movie:
    """Takes frames, makes the mp4. make_original.py opens and closes it; a template only adds."""

    def __init__(self, out_dir: Path, name: str, fps: int = FPS):
        need("ffmpeg")
        out_dir.mkdir(parents=True, exist_ok=True)
        self.out_dir, self.name, self.fps = out_dir, name, fps
        self.final = out_dir / f"{name}.mp4"
        self._silent = out_dir / "_silent.mp4"
        self._new = out_dir / "_new.mp4"   # the finished file under a working name, until it checks out
        self.proc = subprocess.Popen(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
             "-pix_fmt", "yuv420p", str(self._silent)], stdin=subprocess.PIPE)
        self.n = 0
        self.sound = Sound()
        self.cover_at: float | None = None  # seconds; set it to the frame that sells the video

    @property
    def t(self) -> float:
        """The time of the next frame."""
        return self.n / self.fps

    def add(self, frame, hold: float = 0.0):
        """Add a Frame (or a 1080x1920 picture). hold keeps it on screen that many more seconds."""
        img = frame.image() if isinstance(frame, Frame) else frame
        if img.size != (W, H):
            img = img.resize((W, H), Image.LANCZOS)
        data = img.convert("RGB").tobytes()
        try:
            for _ in range(1 + round(hold * self.fps)):
                self.proc.stdin.write(data)
                self.n += 1
        except BrokenPipeError:
            die(f"{self.name}: ffmpeg stopped while taking frames")

    def abort(self):
        """Stop a render that failed, leaving no half-made files behind."""
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        self.proc.kill()
        self.proc.wait()
        for f in (self._silent, self._new, self.out_dir / "_sound.wav"):
            f.unlink(missing_ok=True)

    def close(self) -> float:
        self.proc.stdin.close()
        if self.proc.wait() or not self.n:
            die(f"{self.name}: no video came out of the frames")
        duration = self.n / self.fps
        wav = self.out_dir / "_sound.wav"
        audio = (self.sound.render(duration) * 0.9 * 32767).astype(np.int16)
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(audio.tobytes())
        loud = "loudnorm=I=-14:TP=-1.5:LRA=11," if self.sound.parts else ""
        run(["ffmpeg", "-y", "-v", "error", "-i", self._silent, "-i", wav, "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-af", f"{loud}aresample=48000", "-c:a", "aac", "-b:a", "192k",
             "-t", f"{duration:.3f}", "-movflags", "+faststart", self._new])
        self._silent.unlink()
        wav.unlink()
        got = probe(self._new)
        if abs(got["duration"] - duration) > 0.5 or not got["has_audio"]:
            die(f"{self.name}: output looks wrong ({got['duration']:.1f}s vs {duration:.1f}s, audio={got['has_audio']})")
        self._new.replace(self.final)   # an earlier render stays whole until this one is good
        times = [duration * (i + 0.5) / 6 for i in range(6)]
        contact_sheet(self.final, times, [f"{t:.1f}s" for t in times], self.out_dir / "preview.jpg")
        cover = self.cover_at if self.cover_at is not None else min(1.0, duration / 2)
        grab(self.final, min(cover, duration - 0.1), self.out_dir / "cover.jpg", width=None)
        return duration
