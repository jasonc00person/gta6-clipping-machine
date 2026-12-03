# /// script
# requires-python = ">=3.10"
# ///
"""Record a post (and its campaign submission) in a campaign's submissions.json.

Usage:
    uv run scripts/log_post.py work/<campaign> <clip> <platform> <url> [--posted now] [--submitted now]
    uv run scripts/log_post.py work/<campaign> <clip> <platform> <url> --status approved --views 1840

Run it right after posting, and again when something changes (submitted, approved, rejected,
a view count). A post is matched by its URL, so a second run updates the same entry.
Times are UTC; "now" means this moment. --views also appends to the post's "checks" history,
which ledger.py turns into views at 24 h / 72 h / 7 d.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, load, save  # noqa: E402


def stamp(value: str | None) -> str | None:
    if value == "now":
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("work")
    p.add_argument("clip")
    p.add_argument("platform", choices=["tiktok", "instagram", "youtube", "facebook", "x", "snapchat"])
    p.add_argument("url")
    p.add_argument("--posted", help='ISO time, or "now"')
    p.add_argument("--submitted", help='ISO time, or "now"')
    p.add_argument("--status", help="pending, approved, rejected, paid, not_submitted ...")
    p.add_argument("--views", type=int)
    p.add_argument("--earned", type=float, help="dollars shown for this post on the campaign site")
    p.add_argument("--note")
    a = p.parse_args()

    work = Path(a.work)
    if not work.is_absolute() and not str(a.work).startswith("work"):
        work = WORK / a.work
    path = work / "submissions.json"
    data = load(path) if path.exists() else {"posts": []}
    parts = urlsplit(a.url)  # drop tracking parameters, keep the one that names a YouTube video
    keep = {k: v for k, v in parse_qs(parts.query).items() if k == "v"}
    url = parts._replace(query=urlencode(keep, doseq=True), fragment="").geturl()
    post = next((x for x in data["posts"] if x.get("url") == url), None)
    if post is None:
        post = {"clip": a.clip, "platform": a.platform, "url": url, "posted_at": None, "submitted_at": None}
        data["posts"].append(post)
    for key, value in (("posted_at", stamp(a.posted)), ("submitted_at", stamp(a.submitted)),
                       ("status", a.status), ("earned", a.earned), ("note", a.note)):
        if value is not None:
            post[key] = value
    if a.views is not None:
        post["views"] = a.views
        post.setdefault("checks", []).append({"at": stamp("now"), "views": a.views})
    save(path, data)
    print(f"{a.clip} / {a.platform}: {post}")


if __name__ == "__main__":
    main()
