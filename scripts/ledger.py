# /// script
# requires-python = ">=3.10"
# ///
"""The scoreboard: every post this page has made, what it got, and what it earned.

Usage:
    uv run scripts/ledger.py              # rebuild work/state/ledger.json and print the scoreboard
    uv run scripts/ledger.py --quiet      # rebuild only

Reads every work/<campaign>/submissions.json (written by log_post.py and check_views.py) and
writes work/state/ledger.json. rank_campaigns.py reads the "views" lists in it, so campaign
picks follow what this page's posts really get on each platform, not what a brief promises.

A post's views at 24 h, 72 h and 7 d come from its "checks" history: the check closest to each
age, if one was taken within a third of that age.

It also lists the queue: finished clips not yet posted on a platform their campaign pays on and
the page has an account for (work/state/page.json), next to how many posts went up on each
platform in the last 24 hours. A "status" in campaign.json parks a campaign (the text says why)
and keeps its clips out of the queue.
"""
from __future__ import annotations

import argparse
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, load, save  # noqa: E402

AGES = {"24h": 24, "72h": 72, "7d": 168}


def when(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def at_age(post: dict, hours: int) -> int | None:
    posted = when(post.get("posted_at")) or when(post.get("submitted_at"))
    if not posted:
        return None
    best = None
    for c in post.get("checks") or []:
        t = when(c.get("at"))
        if not t or c.get("views") is None:
            continue
        off = abs((t - posted).total_seconds() / 3600 - hours)
        if off <= hours / 3 and (best is None or off < best[0]):
            best = (off, c["views"])
    return best[1] if best else None


def collect() -> list[dict]:
    posts = []
    for path in sorted(WORK.glob("*/submissions.json")):
        campaign = load(path.parent / "campaign.json", {}) or {}
        # the page's own videos (make_original.py): no campaign behind them, and each has a template
        templates = {c.get("name"): c.get("template")
                     for c in (load(path.parent / "plan.json", {}) or {}).get("clips", [])
                     } if campaign.get("kind") == "original" else None
        for p in (load(path, {}) or {}).get("posts", []):
            row = {"campaign": path.parent.name, "campaign_title": campaign.get("title"), **p}
            if templates is not None:
                row["original"], row["template"] = True, templates.get(p.get("clip"))
            for name, hours in AGES.items():
                row[f"views_{name}"] = at_age(p, hours)
            posts.append(row)
    return posts


def queue(posts: list[dict]) -> list[dict]:
    """Finished clips still waiting to go up somewhere."""
    accounts = (load(WORK / "state" / "page.json", {}) or {}).get("accounts") or {}
    done = {(p["campaign"], p["clip"], p["platform"]) for p in posts}
    waiting = []
    for path in sorted(WORK.glob("*/campaign.json")):
        campaign = load(path, {}) or {}
        if campaign.get("status"):
            continue
        wanted = [p for p in campaign.get("platforms") or list(accounts) or ["tiktok", "instagram", "youtube"]
                  if not accounts or p in accounts]
        for clip in sorted(path.parent.glob("clips/*/")):
            if not (clip / f"{clip.name}.mp4").exists():
                continue
            missing = [p for p in wanted if (path.parent.name, clip.name, p) not in done]
            if missing:
                waiting.append({"campaign": path.parent.name, "clip": clip.name, "platforms": missing})
    return waiting


def build() -> dict:
    posts = collect()
    now = datetime.now(timezone.utc)
    recent, last = {}, {}
    for p in posts:
        t = when(p.get("posted_at")) or when(p.get("submitted_at"))
        if not t:
            continue
        if (now - t).total_seconds() < 86400:
            recent[p["platform"]] = recent.get(p["platform"], 0) + 1
        if p["platform"] not in last or t > when(last[p["platform"]]):
            last[p["platform"]] = t.strftime("%Y-%m-%dT%H:%M:%SZ")
    by_platform = {}
    for plat in sorted({p["platform"] for p in posts}):
        mine = [p for p in posts if p["platform"] == plat]
        # only posts at least a day old say what a post gets; younger ones are still climbing.
        # The page's own videos are left out: they don't say what a campaign clip would get.
        views = [p["views"] for p in mine if p.get("views") is not None and not p.get("original")
                 and (when(p.get("posted_at")) or when(p.get("submitted_at")) or now) <= now.replace(microsecond=0)
                 and (now - (when(p.get("posted_at")) or when(p.get("submitted_at")) or now)).total_seconds() >= 86400]
        by_platform[plat] = {
            "posts": len(mine),
            "views": sorted(views),
            "median_views": int(statistics.median(views)) if views else None,
            "best_views": max(views) if views else None,
            "share_over_1k": round(sum(v >= 1000 for v in views) / len(views), 2) if views else None,
        }
    originals = {}
    for p in posts:
        if p.get("original") and p.get("views") is not None:
            originals.setdefault(p.get("template") or "?", {}).setdefault(p["platform"], []).append(p["views"])
    by_campaign = {}
    for p in posts:
        c = by_campaign.setdefault(p["campaign"], {"title": p.get("campaign_title"), "posts": 0, "submitted": 0,
                                                    "approved": 0, "rejected": 0, "views": 0, "earned": 0.0})
        c["posts"] += 1
        c["submitted"] += bool(p.get("submitted_at"))
        c["approved"] += p.get("status") in ("approved", "paid")
        c["rejected"] += p.get("status") == "rejected"
        c["views"] += p.get("views") or 0
        c["earned"] += p.get("earned") or 0
    return {
        "updated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "totals": {
            "posts": len(posts),
            "submitted": sum(bool(p.get("submitted_at")) for p in posts),
            "approved": sum(p.get("status") in ("approved", "paid") for p in posts),
            "rejected": sum(p.get("status") == "rejected" for p in posts),
            "views": sum(p.get("views") or 0 for p in posts),
            "earned": round(sum(p.get("earned") or 0 for p in posts), 2),
        },
        "by_platform": by_platform,
        "by_campaign": by_campaign,
        "originals_by_template": {t: {plat: sorted(v) for plat, v in sorted(plats.items())}
                                  for t, plats in sorted(originals.items())},
        "posted_last_24h": recent,
        "last_post_at": last,
        "queue": queue(posts),
        "posts": posts,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--quiet", action="store_true")
    a = p.parse_args()
    led = build()
    out = WORK / "state" / "ledger.json"
    save(out, led)
    if a.quiet:
        return
    t = led["totals"]
    print(f"{t['posts']} posts, {t['submitted']} submitted, {t['approved']} approved, {t['rejected']} rejected, "
          f"{t['views']:,} views, ${t['earned']:.2f} earned")
    for plat, s in led["by_platform"].items():
        if s["views"]:
            print(f"  {plat:<10} {s['posts']:>3} posts  median {s['median_views']:,} views  best {s['best_views']:,}  "
                  f"{s['share_over_1k']:.0%} over 1K  (posts a day old or more: {s['views']})")
        else:
            print(f"  {plat:<10} {s['posts']:>3} posts  no view counts on posts a day old yet")
    for name, c in led["by_campaign"].items():
        print(f"  {name:<24} {c['posts']} posts, {c['submitted']} submitted, {c['approved']} approved, "
              f"{c['views']:,} views, ${c['earned']:.2f}")
    for tpl, plats in led["originals_by_template"].items():
        print(f"  originals / {tpl:<12} " + "  ".join(f"{plat} {v}" for plat, v in plats.items()))
    print("posted in the last 24 h: " + (", ".join(f"{p} {n}" for p, n in led["posted_last_24h"].items()) or "nothing"))
    for q in led["queue"]:
        print(f"  waiting: {q['campaign']} / {q['clip']} -> {', '.join(q['platforms'])}")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
