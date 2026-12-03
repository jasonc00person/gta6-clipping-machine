# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = [
#   "numpy",
#   "pillow",
# ]
# ///
"""Draw original shorts in code: no footage, no credits, nothing to license.

Usage:
    uv run scripts/make_original.py [work/originals] [--only NAME]
    uv run scripts/make_original.py --templates          # what each template draws and its settings

For each clip in work/originals/plan.json, runs its template (scripts/viz_<template>.py) and
writes clips/<name>/<name>.mp4, preview.jpg (6 frames, to check it), cover.jpg and post.md
(caption, title, sources). The folder is shaped like a campaign's, so the ledger, the upload
copies and the posting steps treat these clips like any other.

plan.json:
{
  "clips": [
    {
      "name": "paper-to-the-moon",
      "template": "doubling",                       # scripts/viz_doubling.py
      "hook": "fold a paper 42 times 🌙",            # on-screen text, TikTok style, emoji ok
      "caption": "42 folds. that's it.",            # the post caption
      "title": "Fold Paper 42 Times and It Reaches the Moon",   # YouTube Shorts title
      "sources": ["https://..."],                   # where every number on screen comes from
      ...the template's own settings
    }
  ]
}

work/originals/campaign.json holds what every post shares:
{"title": "Originals", "kind": "original", "platforms": ["tiktok", "instagram", "youtube"], "hashtags": ["#math"]}
"""
from __future__ import annotations

import argparse
import importlib
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, die, load, need, workdir  # noqa: E402
from viz import Movie, hook_lines  # noqa: E402

HERE = Path(__file__).resolve().parent


def templates() -> list[str]:
    return sorted(p.stem[4:] for p in HERE.glob("viz_*.py"))


def write_post(out_dir: Path, clip: dict, campaign: dict, duration: float):
    tags = " ".join(clip.get("hashtags") or campaign.get("hashtags") or [])
    caption = " ".join(x for x in [clip.get("caption", ""), tags] if x).strip()
    sources = clip.get("sources") or []
    lines = [
        f"# {clip['name']}",
        "",
        f"- File: `{clip['name']}.mp4` ({duration:.0f}s)",
        f"- Original video, drawn in code (template: {clip['template']}). Nothing to submit anywhere.",
        "",
        "## Caption (TikTok / Instagram / X)",
        "",
        caption or "(write one)",
        "",
        "## YouTube Shorts title + description",
        "",
        clip.get("title") or (clip.get("hook") or clip["name"]).strip()[:90],
        "",
        f"Description: {caption or '(write one)'}",
        *([""] + [f"Source: {s}" for s in sources] if sources else []),
        "",
        "## Before you post",
        "",
        "- [ ] Every number on screen matches its source",
        "- [ ] The hook reads in the first second and nothing sits under the apps' buttons (preview.jpg)",
        "- [ ] Posted from the page's own account",
        "",
    ]
    (out_dir / "post.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("work", nargs="?", default=str(WORK / "originals"))
    p.add_argument("--only", help="build just this clip name")
    p.add_argument("--templates", action="store_true", help="list the templates and their settings")
    a = p.parse_args()

    if a.templates:
        for name in templates():
            print(f"== {name}\n{(importlib.import_module(f'viz_{name}').__doc__ or '').strip()}\n")
        return

    need("ffmpeg")
    work = workdir(a.work)
    plan = load(work / "plan.json") or die(f"no plan.json in {work}")
    campaign = load(work / "campaign.json", {})
    clips = plan.get("clips", [])
    if any(not isinstance(c.get("name"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", c["name"])
           for c in clips):
        die("plan.json: every clip needs a name made of letters, digits, dots and dashes (it becomes a file name)")
    if a.only:
        clips = [c for c in clips if c["name"] == a.only] or die(f"no clip named '{a.only}' in plan.json")
    names = [c["name"] for c in clips]
    if len(set(names)) != len(names):
        die("clip names in plan.json must be unique")
    for c in clips:
        if c.get("template") not in templates():
            die(f"clip '{c['name']}': unknown template '{c.get('template')}'. Known: {', '.join(templates())}")

    print(f"drawing {len(clips)} clip(s) ...")
    failed = []
    for c in clips:
        started = time.time()
        out_dir = work / "clips" / c["name"]
        movie = Movie(out_dir, c["name"])
        try:
            if hook_lines(c.get("hook")) > 3:
                raise ValueError("the hook runs past three lines: shorten it (about 90 characters at most)")
            importlib.import_module(f"viz_{c['template']}").render(c, movie)
            duration = movie.close()
        except KeyboardInterrupt:
            movie.abort()   # stopped by hand: the working files go, an earlier render stays
            raise
        except (Exception, SystemExit) as e:
            # a plan entry that does not draw leaves no half-made file and no older render behind:
            # a finished mp4 in clips/ is what puts a clip in the posting queue
            movie.abort()
            for stale in (movie.final, movie.final.with_suffix(".upload.mp4")):
                stale.unlink(missing_ok=True)
            if not any(out_dir.iterdir()):
                out_dir.rmdir()
            why = "see the error above" if isinstance(e, SystemExit) else f"{type(e).__name__}: {e}"
            print(f"  ✗ {c['name']} ({c['template']}): {why}", file=sys.stderr)
            failed.append(c["name"])
            continue
        write_post(out_dir, c, campaign, duration)
        print(f"  ✓ {movie.final.relative_to(work)}  ({duration:.1f}s, {c['template']}, "
              f"drawn in {time.time() - started:.0f}s)")
    if failed:
        die(f"{len(failed)} clip(s) did not draw: {', '.join(failed)}. Check their settings against --templates.")
    print(f"\ndone. Clips + post.md files are in {work / 'clips'}")


if __name__ == "__main__":
    main()
