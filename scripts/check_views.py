# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = ["yt-dlp"]
# ///
"""Read the public view count of every logged post and add it to its history.

Usage:
    uv run scripts/check_views.py                    # every post in every campaign
    uv run scripts/check_views.py work/<campaign>    # one campaign
    uv run scripts/check_views.py --max-age-days 14  # skip posts older than this (default 35)

No browser and no login: it asks the platforms the way a logged-out visitor would. TikTok and
YouTube answer; Instagram usually wants a login, so those posts are listed at the end to read
from the browser (the reels tab shows the counts) and log with log_post.py --views.
Then run ledger.py for the scoreboard.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, load, save  # noqa: E402
from ledger import when  # noqa: E402


def views_of(url: str) -> tuple[int | None, int | None]:
    """(views, likes) or (None, None) when the platform won't say."""
    cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--no-progress", "--skip-download", "--no-playlist", "-J", url]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        info = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
    except (subprocess.TimeoutExpired, json.JSONDecodeError):
        info = {}
    return info.get("view_count"), info.get("like_count")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("work", nargs="?")
    p.add_argument("--max-age-days", type=float, default=35)
    a = p.parse_args()

    if a.work:
        work = Path(a.work)
        if not work.is_absolute() and not str(a.work).startswith("work"):
            work = WORK / a.work
        files = [work / "submissions.json"]
    else:
        files = sorted(WORK.glob("*/submissions.json"))

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    unread = []
    for path in files:
        data = load(path)
        if not data:
            continue
        changed = False
        for post in data.get("posts", []):
            posted = when(post.get("posted_at")) or when(post.get("submitted_at"))
            if posted and (now - posted).total_seconds() > a.max_age_days * 86400:
                continue
            views, likes = views_of(post["url"])
            if views is None:
                unread.append(f"{path.parent.name}  {post['clip']}  {post['platform']}  {post['url']}")
                continue
            post["views"] = views
            if likes is not None:
                post["likes"] = likes
            post.setdefault("checks", []).append({"at": stamp, "views": views})
            changed = True
            print(f"  {views:>8,} views  {path.parent.name} / {post['clip']} / {post['platform']}")
        if changed:
            save(path, data)
    if unread:
        print("\nCould not read these without a login (read them in the browser, then log_post.py --views):")
        for line in unread:
            print("  " + line)


if __name__ == "__main__":
    main()
