# /// script
# requires-python = ">=3.10"
# ///
"""Scout every live Content Rewards campaign without a browser.

The discover pages are public and carry each campaign's numbers in the page itself: budget,
paid so far, clippers, submissions, rate, launch date. This reads all of them and writes the
scout file that rank_campaigns.py scores, plus what a card can't show at a glance: what the
average submission has actually been paid.

Usage:
    uv run scripts/scout.py                         # clipping + UGC, every page
    uv run scripts/scout.py --kinds clipping        # clipping only
    uv run scripts/scout.py --details 40            # also open the 40 most promising campaigns
                                                    # for per-platform rates, payout floors and views
    uv run scripts/scout.py --details -1            # open every campaign that could pay (about 8 min)
    uv run scripts/scout.py --out work/scout/today.json

Then:
    uv run scripts/rank_campaigns.py work/scout/<date>.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, save  # noqa: E402

BASE = "https://contentrewards.com"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
DECODER = json.JSONDecoder()

GAMBLING = ("casino", "betting", "sportsbook", "stake", "roobet", "metawin", "1win", "vavada", "shuffle", "gamdom",
            "luxdrop", "lvbet", "coinpoker", "poker", "slots", "rollbit", "bc.game")
SOUND = ("sound campaign", "audio campaign", "music campaign", "| audio", "sound promo", "song")
AI_ONLY = ("ai-generated", "ai generated", "ai ugc", "ai video", "made with ai", "using ai")


def fetch(url: str, tries: int = 3) -> str:
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"could not fetch {url}: {last}")


def page_data(html: str) -> str:
    """The data Next.js streams into the page, joined into one string."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html)
    return "".join(json.loads('"' + c + '"') for c in chunks)


def value_after(data: str, key: str):
    i = data.find(key)
    if i < 0:
        return None
    try:
        return DECODER.raw_decode(data[i + len(key):])[0]
    except json.JSONDecodeError:
        return None


def enclosing_object(data: str, key: str):
    """The JSON object that directly contains `key`."""
    i = data.find(key)
    if i < 0:
        return None
    depth, j, in_str = 0, i - 1, False
    while j >= 0:
        ch = data[j]
        if ch == '"' and (j == 0 or data[j - 1] != "\\"):
            in_str = not in_str
        elif not in_str:
            if ch in "}]":
                depth += 1
            elif ch in "{[":
                if depth == 0:
                    break
                depth -= 1
        j -= 1
    if j < 0 or data[j] != "{":
        return None
    try:
        return DECODER.raw_decode(data[j:])[0]
    except json.JSONDecodeError:
        return None


def money(label) -> list[float]:
    """'$$2' -> [2.0], '$0.50–$2' -> [0.5, 2.0], 'Up to $2.00 per 1K' -> [2.0]."""
    if not label:
        return []
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(label).split(":")[0].replace(",", ""))]


def flags_for(c: dict) -> list[str]:
    text = f"{c.get('title', '')} {c.get('brand', '')} {c.get('description', '')}".lower()
    flags = []
    if re.search(r"\bgta\b|gta ?6|gta ?vi|grand theft auto", text):
        flags.append("gta")
    if any(s in text for s in SOUND) or (c.get("category") == "Music" and re.search(r"\bsound\b|\bsong\b|\btrack\b|\baudio\b", text)):
        flags.append("sound")
    if re.search(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, GAMBLING)) + r")(?![a-z0-9])", text):
        flags.append("gambling")  # whole words only: "stake" must not match "mistakes"
    if any(a in text for a in AI_ONLY):
        flags.append("ai_only")
    if c.get("requiresApplication"):
        flags.append("apply")
    if c.get("geoPriced"):
        flags.append("geo_priced")
    return flags


def normalize(c: dict, kind: str, now_ms: float) -> dict:
    kind_of = {"cpm": "per_view", "pool": "pool", "perPost": "per_post"}.get(c.get("type"), c.get("type") or "per_view")
    rates = money(c.get("ratePer1kLabel")) or money(c.get("bonusRateLabel"))
    budget = c.get("budgetTotalRaw") or 0
    paid = c.get("budgetSpentRaw") or 0
    subs = c.get("submissionCountRaw") or 0
    clippers = c.get("creatorCountRaw") or 0
    launched = c.get("launchedAtMs")
    days = max(0.0, (now_ms - launched) / 86_400_000) if launched else None
    per_post = money(c.get("amountLabel"))
    out = {
        "platform": "contentrewards",
        "id": c["id"],
        "kind": kind,
        "title": (c.get("title") or "").replace("$$", "$"),
        "agency": c.get("brand"),
        "url": f"{BASE}/c/campaigns/{c['id']}",
        "type": kind_of,
        "category": c.get("category"),
        "rate_per_1k": min(rates) if rates else None,
        "rate_max_per_1k": max(rates) if rates else None,
        "per_post_usd": per_post[0] if per_post else None,
        "budget": round(budget, 2),
        "paid": round(paid, 2),
        "budget_left": round(c.get("availableBudgetRaw") if c.get("availableBudgetRaw") is not None else budget - paid, 2),
        "clippers": clippers,
        "submissions": subs,
        "paid_per_submission": round(paid / subs, 2) if subs else None,
        "paid_per_clipper": round(paid / clippers, 2) if clippers else None,
        "paid_per_day": round(paid / days, 2) if days and days >= 1 else None,
        "min_payout_usd": None,
        "min_views": None,
        "max_payout_usd": round(c["maxPayoutCents"] / 100, 2) if c.get("maxPayoutCents") else None,
        "launched_days_ago": round(days, 1) if days is not None else None,
        "platforms": c.get("platforms") or [],
        "verified": bool(c.get("isVerified")),
        "footage": None,
        "notes": (c.get("description") or "").strip(),
        "flags": flags_for(c),
    }
    if c.get("poolCents"):
        out["pool_usd"] = c["poolCents"] / 100
    return out


def discover(kind: str, max_pages: int, pause: float) -> list[dict]:
    """Every campaign card under /c/discover/<kind>, raw."""
    seen: dict[str, dict] = {}
    for page in range(1, max_pages + 1):
        data = page_data(fetch(f"{BASE}/c/discover/{kind}?page={page}"))
        groups = value_after(data, '"initialResults":') or []
        cards = [c for g in groups for c in g.get("campaigns", [])]
        new = [c for c in cards if c["id"] not in seen]
        for c in new:
            seen[c["id"]] = c
        print(f"  {kind} page {page}: {len(cards)} cards, {len(new)} new", file=sys.stderr)
        if not new or not re.search(r'"nextPageHref":"/', data):
            break
        time.sleep(pause)
    return list(seen.values())


def add_details(c: dict) -> None:
    """Open the campaign page: per-platform rates, payout floors, approved submissions and views."""
    data = page_data(fetch(c["url"]))
    obj = enclosing_object(data, '"cpmMaxRateCents"') or enclosing_object(data, '"payouts":[')
    if not obj:
        c["details"] = "unreadable"
        return
    payouts = [p for p in obj.get("payouts") or [] if p.get("platform")]
    # the campaign's own settings: what it asks of a creator, and rates by viewer country
    config = enclosing_object(data, '"payoutModel"') or {}
    geo = config.get("geoRates") or {}
    geo_rate = {}  # platform -> (best country rate in cents, its countries)
    for t in geo.get("tiers") or []:
        if t.get("rate") and t["rate"] > geo_rate.get(t.get("platform"), (0, []))[0]:
            geo_rate[t["platform"]] = (t["rate"], t.get("countries") or [])
    rates = {}
    for p in payouts:
        r = {
            "rate_per_1k": p["rateCents"] / 100 if p.get("rateCents") is not None else None,
            "min_payout_usd": p["minPayoutCents"] / 100 if p.get("minPayoutCents") is not None else None,
            "max_payout_usd": p["maxPayoutCents"] / 100 if p.get("maxPayoutCents") is not None else None,
            "per_post_usd": p["amountCents"] / 100 if p.get("amountCents") else None,
        }
        if p["platform"] in geo_rate:  # paid by where the viewers are: the listed rate is the best country's
            cents, countries = geo_rate[p["platform"]]
            r["rate_per_1k"] = cents / 100
            r["paid_countries"] = countries
        if not r["rate_per_1k"] and not r["per_post_usd"] and c.get("rate_max_per_1k"):
            r["rate_per_1k"] = c["rate_max_per_1k"]  # country-priced with no tier for this platform: the card's rate
        if r["min_payout_usd"] and r["rate_per_1k"]:
            r["min_views"] = round(r["min_payout_usd"] / r["rate_per_1k"] * 1000)
        rates[p["platform"]] = r
    if rates:
        c["platform_rates"] = rates
        mins = [r["min_payout_usd"] for r in rates.values() if r["min_payout_usd"] is not None]
        if mins:
            c["min_payout_usd"] = min(mins)
        floors = [r["min_views"] for r in rates.values() if r.get("min_views")]
        if floors:
            c["min_views"] = min(floors)
    if obj.get("geoPriced") and "geo_priced" not in c["flags"]:
        c["flags"].append("geo_priced")
    asks = {k: v for k, v in (config.get("requirement") or {}).items() if v}
    if asks:
        c["requirement"] = asks  # preApproval, linkInBio, demographics, accountApproval ...
    m = obj.get("metrics") or {}
    points = m.get("chartPoints") or []
    if points:
        views = [p.get("totalViews") or 0 for p in points]
        # the chart is cumulative when it never goes down
        total = views[-1] if all(b >= a for a, b in zip(views, views[1:])) else sum(views)
        c["approved_submissions"] = m.get("approvedSubmissionCount")
        c["total_views"] = total
        if m.get("approvedSubmissionCount"):
            c["views_per_approved"] = round(total / m["approvedSubmissionCount"])
        if total and c.get("paid"):
            c["effective_rate_per_1k"] = round(c["paid"] / total * 1000, 3)
    c["brief_counts"] = obj.get("briefCounts")
    c["status"] = obj.get("status")
    c["references"] = [r.get("url") or r.get("href") for r in obj.get("referenceMaterials") or [] if isinstance(r, dict)]
    if obj.get("description") and len(obj["description"]) > len(c.get("notes") or ""):
        c["notes"] = obj["description"].strip()


def promise(c: dict) -> float:
    """Cheap pre-score to choose which campaigns are worth opening."""
    if "gambling" in c["flags"] or c["type"] == "pool":
        return 0.0
    left = c.get("budget_left") or 0
    if left < 150:
        return 0.0
    rate = c.get("rate_max_per_1k") or (1.0 if c.get("per_post_usd") else 0)
    room = left / (c.get("clippers", 0) + 5)
    return rate * min(room, 500) ** 0.5


def summary(camps: list[dict]) -> str:
    live = [c for c in camps if (c.get("budget_left") or 0) >= 150]
    cpm = [c for c in live if c["type"] == "per_view" and c.get("rate_max_per_1k")]
    rates = sorted(c["rate_max_per_1k"] for c in cpm)
    pps = sorted(c["paid_per_submission"] for c in cpm if c.get("paid_per_submission") and c["submissions"] >= 20)

    def q(xs, p):
        return xs[min(len(xs) - 1, int(len(xs) * p))] if xs else 0

    lines = [
        f"{len(camps)} campaigns, {len(live)} with $150+ left, ${sum(c.get('budget_left') or 0 for c in live):,.0f} unpaid budget in total",
        f"types: " + ", ".join(f"{t} {sum(1 for c in camps if c['type'] == t)}" for t in ("per_view", "per_post", "pool")),
    ]
    if rates:
        lines.append(f"listed rate per 1K: p25 ${q(rates, .25):.2f}, median ${q(rates, .5):.2f}, p75 ${q(rates, .75):.2f}")
    if pps:
        lines.append(f"paid per submission (campaigns with 20+ submissions): p25 ${q(pps, .25):.2f}, median ${q(pps, .5):.2f}, p75 ${q(pps, .75):.2f}, p90 ${q(pps, .9):.2f}")
    # one agency with many open campaigns is a lane: a page built for its niche can work all of them
    by_agency: dict[str, list[dict]] = {}
    for c in cpm:
        if c.get("agency") and "gambling" not in c.get("flags", []):
            by_agency.setdefault(c["agency"], []).append(c)
    lanes = sorted((cs for cs in by_agency.values() if len(cs) >= 4), key=lambda cs: -sum(c["budget_left"] for c in cs))[:5]
    if lanes:
        lines.append("agencies with the most unpaid budget (4+ campaigns):")
    for cs in lanes:
        clippers = sorted(c.get("clippers") or 0 for c in cs)
        lines.append(f"  {cs[0]['agency']}: {len(cs)} campaigns, ${sum(c['budget_left'] for c in cs):,.0f} left, "
                     f"median {clippers[len(clippers) // 2]} clippers a campaign")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--kinds", nargs="+", default=["clipping", "ugc"], choices=["clipping", "ugc"])
    p.add_argument("--max-pages", type=int, default=30, help="pages of 100 per kind (default: all)")
    p.add_argument("--details", type=int, default=0,
                   help="open this many of the most promising campaigns (-1: every campaign that could pay)")
    p.add_argument("--pause", type=float, default=0.8, help="seconds between requests")
    p.add_argument("--out", help="default: work/scout/<today>.json")
    a = p.parse_args()

    now = dt.datetime.now(dt.timezone.utc)
    now_ms = now.timestamp() * 1000
    camps: dict[str, dict] = {}
    for kind in a.kinds:
        for raw in discover(kind, a.max_pages, a.pause):
            if raw["id"] not in camps:
                camps[raw["id"]] = normalize(raw, kind, now_ms)
    out = list(camps.values())

    if a.details:
        picks = [c for c in sorted(out, key=promise, reverse=True) if promise(c) > 0]
        if a.details > 0:
            picks = picks[: a.details]
        for i, c in enumerate(picks, 1):
            try:
                add_details(c)
            except Exception as e:  # one bad page must not lose the whole scout
                c["details"] = str(e)
            print(f"  details {i}/{len(picks)}: {c['title'][:60]}", file=sys.stderr)
            time.sleep(a.pause)

    path = Path(a.out) if a.out else WORK / "scout" / f"{dt.date.today().isoformat()}.json"
    save(path, {"scouted_at": now.isoformat(timespec="seconds"), "source": "contentrewards public discover pages", "campaigns": out})
    print(summary(out))
    print(f"-> {path}")


if __name__ == "__main__":
    main()
