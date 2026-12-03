# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = [
#   "numpy",
#   "pillow",
#   "playwright",
# ]
# ///
"""Animated promo shorts: little 3D people act out a story, then the app's real screens float in.

Usage:
    uv run scripts/make_promo.py work/<campaign> [--only NAME]
    uv run scripts/make_promo.py work/<campaign> --only NAME --stills 0.5 4 9.2   # look at frames first

The story is told by a voiceover, and the voiceover sets the timing: every shot lasts as long as
its lines take to say. The 3D (promo/kit.js: sets, people, poses) and the flat layer on top
(promo/ui.js: title, captions, cards, stamps, the phone, the end card) are drawn in Chrome, one
frame at a time. Needs Google Chrome installed.

work/<campaign>/promo.json:
{
  "clips": [
    {
      "name": "library-book",
      "caption": "...", "title": "...",              # the post caption and the YouTube title
      "accent": "#ff6a3d",                           # the highlight colour
      "tempo": 1.1,                                  # speed up a slow voice (1 = as recorded)
      "lines": [                                      # the voiceover, one sound file per line
        {"say": "You return a library book on time.",
         "show": "You return a library book *on time*.", "title": true},
        {"say": "Because it costs ten cents a day."}            # "show" defaults to "say"; "" hides the caption
      ],
      "shots": [
        {"lines": [0, 0],                             # first and last line said during this shot
         "set": "clinic", "mood": "clinic",           # sets and moods: see promo/kit.js
         "cap_y": 1262,                                # the caption's top, lower it when it covers a face (1350 at most)
         "cam": {"pos": [1, 1.9, 2.6], "look": [0, 1.2, -0.3], "to": {"pos": [0.8, 1.8, 2.2]}},
         "actors": [{"look": {"top": "#f2b233", "hairStyle": "bun"}, "at": [0, 0, 0], "ry": 14, "pose": "recline"}],
         "ui": [{"type": "notif", "line": 1, "title": "...", "body": "..."},       # starts with line 1
                {"type": "stamp", "at": 1.6, "text": "BURIED", "x": 300, "y": 700},  # 1.6 s into the shot
                {"type": "phone", "src": "app-demo", "clip": [0, 1.6], "crop": 95, "h": 700}]}
      ]
    }
  ]
}

The voiceover: work/<campaign>/promo/<name>/voice/00.mp3, 01.mp3 ... one file per line, from any
text-to-speech (on a Mac, `say -o 00.aiff "..."` is enough for a draft). The paid-partnership line
and the caption tags come from campaign.json, as for any clip. Output: clips/<name>/ with the
mp4, preview.jpg, cover.jpg and post.md.
"""
from __future__ import annotations

import argparse
import http.server
import math
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, die, load, need, probe, run, workdir  # noqa: E402
from peek import contact_sheet, grab  # noqa: E402
from viz import FPS, SR, Sound  # noqa: E402

W, H = 1080, 1920
VOICE_EXT = (".mp3", ".wav", ".aiff", ".m4a")


def decode(path: Path, tempo: float) -> np.ndarray:
    """A sound file as mono samples, silence trimmed from both ends, tempo times as fast (same pitch)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-af", f"atempo={tempo}", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    if not len(x) or np.abs(x).max() < 1e-4:
        die(f"{path} has no sound in it")
    loud = np.flatnonzero(np.abs(x) > 0.012 * max(1e-6, float(np.abs(x).max())))
    a, b = max(0, loud[0] - int(0.02 * SR)), min(len(x), loud[-1] + int(0.06 * SR))
    x = x[a:b]
    return x / max(1e-6, float(np.abs(x).max())) * 0.9


def voices(folder: Path, n: int, tempo: float) -> list[np.ndarray]:
    out = []
    for i in range(n):
        found = [p for e in VOICE_EXT if (p := folder / f"{i:02d}{e}").exists()]
        if not found:
            die(f"no voiceover for line {i}: put {i:02d}.mp3 (or .wav, .aiff, .m4a) in {folder}")
        out.append(decode(max(found, key=lambda p: p.stat().st_mtime), tempo))   # the newest take wins
    return out


def timeline(clip: dict, durs: list[float], campaign: dict) -> tuple[dict, float]:
    """Turn lines + shots into what the page draws: shots and flat items, each with t0 and t1."""
    lines, shots = clip["lines"], clip["shots"]
    firsts = {s["lines"][0] for s in shots}
    if [i for s in shots for i in range(s["lines"][0], s["lines"][1] + 1)] != list(range(len(lines))):
        die(f"{clip['name']}: the shots' \"lines\": [first, last] must cover every line once, in order")
    t, at = clip.get("lead", 0.15), []
    for i, d in enumerate(durs):
        if i in firsts and i:
            t += clip.get("cut_gap", 0.1)
        t += lines[i].get("wait", 0)
        at.append((t, t + d))
        t += d + clip.get("gap", 0.14)
    total = at[-1][1] + clip.get("tail", 2.4)
    for k, s in enumerate(shots):
        s["t0"] = 0.0 if k == 0 else at[s["lines"][0]][0] - 0.12
    for k, s in enumerate(shots):
        s["t1"] = shots[k + 1]["t0"] if k + 1 < len(shots) else total
    ui = []
    if campaign.get("disclosure"):
        ui.append({"type": "note", "text": campaign["disclosure"], "t0": 0, "t1": campaign.get("disclosure_secs", 4),
                   "y": clip.get("note_y", 560)})
    for k, s in enumerate(shots):
        a, b = s["lines"]
        for i in range(a, b + 1):
            show = lines[i].get("show", lines[i]["say"])
            if lines[i].get("title"):
                ui.append({"type": "title", "text": show, "t0": s["t0"], "t1": s["t1"], "read": durs[i]})
            elif show:
                end = min(at[i + 1][0] - 0.06, s["t1"]) if i < b else s["t1"]
                ui.append({"type": "cap", "text": show, "y": s.get("cap_y", 1262), "t0": max(s["t0"], at[i][0] - 0.06), "t1": end})
        for it in s.pop("ui", []):
            it = dict(it)
            t0 = at[it.pop("line")][0] - 0.05 if "line" in it else s["t0"] + it.pop("at", 0)
            last = shots[min(len(shots) - 1, k + it.pop("hold", 0))]["t1"]
            it["t0"], it["t1"] = max(0.0, t0), min(last, t0 + it.pop("dur")) if "dur" in it else last
            ui.append(it)
    plan = {"accent": clip.get("accent", "#ff5a3c"), "shots": shots, "ui": ui, "lines": at}
    return plan, total


def footage(work: Path, plan: dict, tmp: Path):
    """The app's real screens: each phone card gets its own numbered frames, one per video frame."""
    for n, it in enumerate(x for x in plan["ui"] if x["type"] == "phone"):
        src = next(iter(sorted((work / "video").glob(f"{it['src']}.*"))), None) or die(f"no footage named {it['src']} in {work / 'video'}")
        a, b = it["clip"]
        want = math.ceil((it["t1"] - it["t0"]) * FPS)
        speed = it.get("speed") or max(0.25, (b - a) / max(0.2, it["t1"] - it["t0"] - it.get("rest", 0.4)))
        out = tmp / f"phone{n}"
        out.mkdir()
        run(["ffmpeg", "-v", "error", "-ss", a, "-t", b - a, "-i", src, "-vf", f"setpts=PTS/{speed:.4f},fps={FPS},scale=528:-2",
             "-frames:v", want, "-q:v", "3", out / "%04d.jpg"], quiet=True)
        it["frames"] = len(list(out.glob("*.jpg"))) or die(f"no frames came out of {src.name} at {a}-{b}s")
        it["dir"] = f"/tmp/{out.name}"


class Pages(http.server.SimpleHTTPRequestHandler):
    """Serves the drawing kit, the fonts and this clip's frames, and nothing else in the project."""
    tmp: Path
    extensions_map = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".jpg": "image/jpeg",
                      ".ttf": "font/ttf", "": "application/octet-stream"}   # Windows can get .js wrong

    def log_message(self, *a):
        pass

    def translate_path(self, path):
        path = path.split("?")[0]
        for start, base in (("/tmp/", self.tmp), ("/promo/", ROOT / "promo"), ("/assets/fonts/", ROOT / "assets" / "fonts")):
            full = (base / path[len(start):]).resolve()
            if path.startswith(start) and base.resolve() in full.parents and full.is_file():
                return str(full)
        return str(self.tmp / "nope")


def open_page(pw, url: str, errors: list[str]):
    args = ["--use-angle=metal", "--ignore-gpu-blocklist", "--enable-gpu"] if sys.platform == "darwin" else ["--ignore-gpu-blocklist"]
    try:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=args)
    except Exception as e:
        die(f"could not start Google Chrome for drawing ({str(e).splitlines()[0]}). Install Chrome, then run this again.")
    page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(url)
    return page


def soundtrack(plan: dict, voice: list[np.ndarray], total: float) -> np.ndarray:
    s = Sound()
    notes = [220.0, 277.18, 329.63, 440.0, 329.63, 277.18, 246.94, 329.63]   # a soft loop in A
    beat, t, i = 60 / 92, 0.0, 0
    while t < total - 0.4:
        s.tone(t, notes[i % 8], 1.1, 0.10)
        if i % 4 == 0:
            s.tone(t, 110.0 if (i // 4) % 4 < 2 else 92.5, beat * 3.6, 0.13)
        t, i = t + beat, i + 1
    for sh in plan["shots"][1:]:
        s.whoosh(sh["t0"] - 0.16, 0.36, 0.2)
    for it in plan["ui"]:
        t0 = it["t0"]
        if it["type"] == "notif":
            s.tone(t0 + 0.05, 1318.5, 0.25, 0.22)
            s.tone(t0 + 0.17, 1760.0, 0.4, 0.2)
        elif it["type"] == "stamp":
            s.thud(t0 + 0.1, 0.9)
        elif it["type"] == "phone":
            s.slide(t0, 500, 1100, 0.22, 0.12)
        elif it["type"] == "hud":
            s.tick(t0 + 0.05, 0.3, 1800)
        elif it["type"] == "inbox":
            for k in range(it["hot"]):
                s.tick(t0 + it.get("wait", 0.3) + k * it.get("every", 0.16), 0.22, 2600)
        elif it["type"] == "end":
            for k, f in enumerate([440.0, 554.37, 659.25, 880.0]):
                s.tone(t0 + 0.1 + k * 0.09, f, 1.6, 0.22)
    mix = s.render(total) * 0.42
    for (t0, _), v in zip(plan["lines"], voice):
        i = int(t0 * SR)
        v = v[: len(mix) - i]
        mix[i:i + len(v)] += v
    return np.clip(mix, -1, 1)


def write_post(out_dir: Path, clip: dict, campaign: dict, duration: float):
    lead = campaign.get("caption_lead", "")
    rest = " ".join(t for t in campaign.get("hashtags", []) + campaign.get("mentions", []) if t not in lead.split())
    caption = " ".join(x for x in [lead, clip.get("caption", ""), rest] if x).strip()
    said = " ".join(ln["say"] for ln in clip["lines"])
    lines = [
        f"# {clip['name']}", "",
        f"- File: `{clip['name']}.mp4` ({duration:.0f}s), animated promo (make_promo.py)",
        f"- Campaign: {campaign.get('title', '?')} {campaign.get('url', '')}",
        f"- Pays: ${campaign.get('rate_per_1k', '?')}/1K views on {', '.join(campaign.get('platforms', [])) or '?'}", "",
        "## Caption (TikTok / Instagram / X)", "", caption or "(write one)", "",
        "## YouTube Shorts title + description", "", clip.get("title") or clip["name"], "",
        f"Description: {caption or '(write one)'}", "",
        "## Before you post", "",
        *[f"- [ ] {r}" for r in campaign.get("rules", [])],
        "- [ ] Every claim in the voiceover is one the product page makes",
        "- [ ] Posted from the account you linked to the campaign",
        f"- [ ] Submit the post link on the campaign page within {campaign.get('submit_window_minutes', 30)} minutes of posting", "",
        "## What's said", "", said, "",
    ]
    (out_dir / "post.md").write_text("\n".join(lines), encoding="utf-8")


def draw(page, plan: dict, total: float, out: Path):
    """Every frame of the video, without sound."""
    # screenshots are full-range JPEGs; the apps expect limited-range bt709
    color = "scale=in_range=pc:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p"
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", str(FPS), "-i", "-",
                           "-vf", color, "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-color_range", "tv",
                           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", str(out)],
                          stdin=subprocess.PIPE)
    try:
        for n in range(round(total * FPS)):
            page.evaluate("t => window.draw(t)", n / FPS)
            ff.stdin.write(page.screenshot(type="jpeg", quality=95))
        ff.stdin.close()
        if ff.wait():
            die("no video came out of the frames")
    finally:
        if ff.poll() is None:
            ff.kill()
            ff.wait()


def build(work: Path, clip: dict, campaign: dict, stills: list[float] | None):
    from playwright.sync_api import sync_playwright

    name = clip["name"]
    voice = voices(work / "promo" / name / "voice", len(clip["lines"]), clip.get("tempo", 1.0))
    plan, total = timeline(clip, [len(v) / SR for v in voice], campaign)
    audio = soundtrack(plan, voice, total)
    out_dir = work / "clips" / name
    out_dir.mkdir(parents=True, exist_ok=True)
    # everything unfinished stays in a temporary folder: an mp4 in clips/ means "ready to post"
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        footage(work, plan, tmp)
        silent, wav, new = tmp / "silent.mp4", tmp / "sound.wav", tmp / "new.mp4"
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), type("P", (Pages,), {"tmp": tmp}))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        errors: list[str] = []
        try:
            with sync_playwright() as pw:
                page = open_page(pw, f"http://127.0.0.1:{server.server_port}/promo/index.html", errors)
                page.evaluate("p => window.setup(p)", plan)
                if stills is not None:
                    shots = out_dir / "stills"
                    shots.mkdir(exist_ok=True)
                    for t in stills or [(s["t0"] + s["t1"]) / 2 for s in plan["shots"]]:
                        page.evaluate("t => window.draw(t)", t)
                        page.screenshot(path=str(shots / f"{t:06.2f}.jpg"), type="jpeg", quality=90)
                    starts = ", ".join(f"{s['t0']:.2f}" for s in plan["shots"])
                    print(f"  {name}: {total:.1f}s, shots start at {starts}; stills in {shots}")
                    return None
                draw(page, plan, total, silent)
        finally:
            if errors:
                print(f"  {name}: the page reported: " + " | ".join(dict.fromkeys(errors)), file=sys.stderr)
            server.shutdown()
            server.server_close()
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((audio * 0.9 * 32767).astype(np.int16).tobytes())
        run(["ffmpeg", "-y", "-v", "error", "-i", silent, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
             "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}",
             "-movflags", "+faststart", new])
        got = probe(new)
        if abs(got["duration"] - total) > 0.5 or not got["has_audio"]:
            die(f"{name}: output looks wrong ({got['duration']:.1f}s vs {total:.1f}s, audio={got['has_audio']})")
        times = [total * (i + 0.5) / 6 for i in range(6)]
        contact_sheet(new, times, [f"{t:.1f}s" for t in times], out_dir / "preview.jpg")
        grab(new, clip.get("cover_at", 1.0), out_dir / "cover.jpg", width=None)
        write_post(out_dir, clip, campaign, total)
        final = out_dir / f"{name}.mp4"
        (out_dir / f"{name}.upload.mp4").unlink(missing_ok=True)   # it was made from the old render
        part = out_dir / "_new.part"
        shutil.move(new, part)
        part.replace(final)
    return total


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("work")
    p.add_argument("--only", help="build just this clip name")
    p.add_argument("--stills", nargs="*", type=float, metavar="SECONDS",
                   help="draw single frames to clips/<name>/stills instead of the video (no times = one per shot)")
    a = p.parse_args()
    need("ffmpeg")
    work = workdir(a.work)
    clips = (load(work / "promo.json") or die(f"no promo.json in {work}")).get("clips", [])
    campaign = load(work / "campaign.json", {})
    if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", str(c.get("name", ""))) for c in clips):
        die("promo.json: every clip needs a name made of letters, digits, dots and dashes")
    if a.only:
        clips = [c for c in clips if c["name"] == a.only] or die(f"no clip named '{a.only}' in promo.json")
    if len({c["name"] for c in clips}) != len(clips):
        die("clip names in promo.json must be unique")
    failed = []
    for c in clips:
        started = time.time()
        try:
            total = build(work, c, campaign, a.stills)
        except (Exception, SystemExit) as e:
            print(f"  ✗ {c['name']}: {'see the error above' if isinstance(e, SystemExit) else f'{type(e).__name__}: {e}'}", file=sys.stderr)
            failed.append(c["name"])
            if a.stills is None:   # an older render of a plan that no longer draws must not stay in the posting queue
                for old in (f"{c['name']}.mp4", f"{c['name']}.upload.mp4"):
                    (work / "clips" / c["name"] / old).unlink(missing_ok=True)
            continue
        if total:
            print(f"  ✓ clips/{c['name']}/{c['name']}.mp4  ({total:.1f}s, drawn in {time.time() - started:.0f}s)")
    if failed:
        die(f"{len(failed)} clip(s) did not draw: {', '.join(failed)}")


if __name__ == "__main__":
    main()
