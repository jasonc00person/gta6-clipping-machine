# /// script
# requires-python = ">=3.10"
# ///
"""Rank scouted campaigns by what one clip would earn this page.

Usage:
    uv run scripts/rank_campaigns.py work/scout/<date>.json [--top 10] [--include-pools]

The scout file comes from scout.py (or from /find-campaigns reading campaign pages in the
browser). The score is expected dollars for one edit posted to every platform the campaign
pays on:

    for each platform:  average over this page's own recent view counts of
                        what that many views would pay (zero under the payout floor, capped at the max)
    x  the odds it gets approved and the campaign can still pay
    x  fit: sound, logo, application, draft-approval and link-in-bio campaigns are marked down

This page's view counts come from work/state/ledger.json (run ledger.py). A page with fewer
than 3 day-old posts on a platform is scored as a typical new page. Follower counts come from
work/state/page.json: campaigns priced by viewer country pay Instagram by follower country, and
nothing at all under 100 followers. Platforms the page has no account on are left out.

Dropped outright: gambling sponsors, pools (unless --include-pools), AI-only briefs, campaigns
with under $150 left.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, die, load, save  # noqa: E402

GAMBLING = ("casino", "bet", "stake", "roobet", "metawin", "1win", "vavada", "shuffle", "gamdom", "luxdrop", "csgo", "bc.game", "rollbit")
SOUND = ("sound campaign", "audio campaign", "music campaign", "song", "remix", "| audio")
NEW_PAGE_VIEWS = [20, 100, 250, 600, 1500]  # what a page with no history tends to get per post
PAID_COUNTRY_SHARE = 0.7  # share of a US page's views that count when the US is a paid country (else none)
APPROVAL = 0.5  # until the ledger says otherwise
ASKS = {  # campaign settings that add a step: (factor, what to tell the user)
    "preApproval": (0.6, "draft must be approved before posting"),
    "linkInBio": (0.3, "needs their link in the bio (one such campaign at a time)"),
    "demographics": (0.5, "wants audience-country proof"),
    "accountApproval": (0.5, "the account must be approved first"),
}


def page_facts() -> tuple[dict, dict]:
    """(view counts by platform, follower counts by platform) for this page."""
    ledger = load(WORK / "state" / "ledger.json", {}) or {}
    views = {p: s.get("views") or [] for p, s in (ledger.get("by_platform") or {}).items()}
    page = load(WORK / "state" / "page.json", {}) or {}
    followers = {p: (acct or {}).get("followers", 0) for p, acct in (page.get("accounts") or {}).items()}
    return views, followers


def pays(views: float, rate: float, floor: float | None, cap: float | None) -> float:
    earned = views * rate / 1000
    if floor and earned < floor:
        return 0.0
    return min(earned, cap) if cap else earned


def platform_rates(c: dict) -> dict:
    """Per-platform terms; campaigns scouted without details get one shared set."""
    if c.get("platform_rates"):
        return c["platform_rates"]
    rate = c.get("rate_max_per_1k") or c.get("rate_per_1k")
    floor = c.get("min_payout_usd")
    if not floor and c.get("min_views") and rate:
        floor = c["min_views"] * rate / 1000
    shared = {"rate_per_1k": rate, "min_payout_usd": floor, "max_payout_usd": c.get("max_payout_usd"),
              "per_post_usd": c.get("per_post_usd")}
    return {p: dict(shared) for p in (c.get("platforms") or ["tiktok", "instagram", "youtube"])}


def score(c: dict, include_pools: bool, views: dict, followers: dict) -> tuple[float, list[str], str | None]:
    """Returns (expected dollars per clip, reasons, skip_reason)."""
    title = (c.get("title", "") + " " + (c.get("agency") or "") + " " + c.get("notes", "")).lower()
    flags = {f.lower() for f in c.get("flags", [])}
    reasons: list[str] = []

    if "gambling" in flags or re.search(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, GAMBLING)) + r")(?![a-z0-9])", title):
        return 0, reasons, "gambling sponsor (account-ban risk)"
    if c.get("type") == "pool" and not include_pools:
        return 0, reasons, "pool: you split a fixed pot with every clipper"
    if "ai_only" in flags:
        return 0, reasons, "wants AI-generated video, not clips"

    budget = float(c.get("budget") or 0)
    left = c.get("budget_left")
    if left is None and budget:
        left = max(0.0, budget - float(c.get("paid") or 0))
    clippers = int(c.get("clippers") or 0)
    if left is not None and left < 150:
        return 0, reasons, f"only ${left:,.0f} left"

    total, parts = 0.0, []
    for plat, r in platform_rates(c).items():
        if followers and plat not in followers:
            continue  # the page has no account there
        mine = views.get(plat) or []
        mine = mine if len(mine) >= 3 else NEW_PAGE_VIEWS
        if r.get("per_post_usd"):
            total += r["per_post_usd"]
            parts.append(f"{plat} ${r['per_post_usd']:.0f} a post")
            continue
        rate = r.get("rate_per_1k") or 0
        if rate <= 0:
            continue
        share = 1.0
        if r.get("paid_countries"):
            if plat == "instagram" and followers.get("instagram", 0) < 100:
                parts.append("instagram $0 (pays by follower country, nothing under 100 followers)")
                continue
            share = PAID_COUNTRY_SHARE if "US" in r["paid_countries"] else 0.0
        ev =sum(pays(v * share, rate, r.get("min_payout_usd"), r.get("max_payout_usd")) for v in mine) / len(mine)
        total += ev
        bar = r.get("min_views") or (round(r["min_payout_usd"] / rate * 1000) if r.get("min_payout_usd") else 0)
        cleared = sum(v * share >= bar for v in mine) / len(mine)
        only = f" {'/'.join(r['paid_countries'][:3])} views only," if r.get("paid_countries") else ""
        parts.append(f"{plat} ${rate:.2f}/1K,{only} pays from {bar:,} views ({cleared:.0%} of this page's posts get there)")
    if total <= 0:
        return 0, parts, "nothing this page posts would reach a payout" if parts else "no rate shown"
    reasons += parts

    if left is not None:
        per_clipper = left / (clippers + 1)
        room = min(1.0, max(0.3, math.log10(1 + per_clipper) / 2))  # $100 left per clipper or more = full
        reasons.append(f"${left:,.0f} left, {clippers} clipper{'s' if clippers != 1 else ''}")
    else:
        room = 0.7
        reasons.append("budget not shown")

    fit = 1.0
    if not c.get("platform_rates"):
        fit *= 0.5
        reasons.append("payout floor not checked (scout with --details, or open the campaign page)")
    if "sound" in flags or any(s in title for s in SOUND):
        fit *= 0.45
        reasons.append("sound/music campaign: clip must use their track")
    if "logo" in flags or "logo campaign" in title:
        fit *= 0.6
        reasons.append("logo campaign: must overlay their logo")
    if "apply" in flags:
        fit *= 0.5
        reasons.append("needs an application")
    for key, value in (c.get("requirement") or {}).items():
        if value and key in ASKS:
            fit *= ASKS[key][0]
            reasons.append(ASKS[key][1])
    if c.get("kind") == "ugc":
        fit *= 0.5
        reasons.append("UGC brief: wants original content, not clips")
    age = c.get("launched_days_ago")
    if age is not None and age <= 3:
        fit *= 1.15
        reasons.append("launched in the last 3 days")

    return total * APPROVAL * room * fit, reasons, None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("scout")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--include-pools", action="store_true")
    a = p.parse_args()

    data = load(Path(a.scout))
    if not data or not data.get("campaigns"):
        die(f"no campaigns in {a.scout}")

    views, followers = page_facts()
    ranked, skipped = [], []
    for c in data["campaigns"]:
        s, reasons, skip = score(c, a.include_pools, views, followers)
        if skip:
            skipped.append((c, skip))
        else:
            ranked.append({**c, "score": round(s, 3), "why": reasons})
    ranked.sort(key=lambda c: c["score"], reverse=True)

    out = Path(a.scout).with_name(Path(a.scout).stem + ".ranked.json")
    save(out, {"ranked": ranked, "skipped": [{"title": c.get("title"), "why": w} for c, w in skipped]})

    known = {p: v for p, v in views.items() if len(v) >= 3}
    print(f"{len(ranked)} campaigns ranked, {len(skipped)} skipped -> {out}")
    print("scored on this page's posts: " + (", ".join(f"{p} {sorted(v)}" for p, v in known.items()) or "no history yet, typical new page assumed") + "\n")
    for i, c in enumerate(ranked[: a.top], 1):
        print(f"{i:>2}. [${c['score']:.2f} a clip] {c.get('title')}  ({c.get('agency') or '?'})")
        for line in c["why"]:
            print(f"      {line}")
        print(f"      {c.get('url', '')}")
    if skipped:
        print("\nSkipped:")
        for c, why in skipped[:12]:
            print(f"   - {c.get('title')}: {why}")


if __name__ == "__main__":
    main()
