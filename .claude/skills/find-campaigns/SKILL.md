---
name: find-campaigns
description: Reads every live clipping campaign on Content Rewards (and Clipping.net on request), works out what one clip would earn this page on each (payout floor, country pricing, the page's own view counts), and recommends which to join. Use for "find campaigns", "what should I clip", "best paying campaigns", or step 3 of /printer.
---

# Find the campaigns that would pay this page

Goal: a short, ranked list of campaigns worth clipping **today**, with the reason for each.

A listed rate means little on its own. A clip earns nothing under the campaign's minimum payout,
so a $1 per 1K campaign with a $10 minimum needs 10,000 views per clip, and most posts from a
small page get a few hundred. The campaigns that pay a small page have a low floor, a flat rate
(not priced by viewer country), budget left and few clippers.

## 1. Scout

```bash
uv run scripts/scout.py --details -1      # every campaign that could pay, about 10 min
uv run scripts/scout.py --details 40      # quicker: the 40 most promising
```

No browser and no login: the discover pages are public. Run the full one in the background.
It writes `work/scout/<date>.json` with, per campaign: budget, paid, clippers, launch date, and
per platform the rate, min and max payout, the views a clip needs before it pays, and which
countries count. It also flags gambling sponsors, sound and logo campaigns, AI-only briefs, and
campaigns that want an application, a draft approval, a link in the bio or audience proof.

## 2. Rank

```bash
uv run scripts/ledger.py --quiet          # refresh the page's own view counts
uv run scripts/rank_campaigns.py work/scout/<date>.json --top 15
```

The score is expected dollars for one clip posted on every platform the campaign pays on, using
this page's real view counts per platform (`work/state/ledger.json`) and follower counts
(`work/state/page.json`). A page with no history is scored as a typical new page. Each line says
which share of the page's posts would clear the floor.

## 3. Read the top few before recommending

Open the top 3 to 5 campaign pages (Claude in Chrome, new tab, close it after) and read the full
brief. The scout can't judge:
- **Footage**: is there a Drive folder, VOD or channel to clip from, and is it any good?
- **Rules that don't fit**: face on camera, original voiceover, a product in hand, a language.
- **Whether it's really clipping**: some "clipping" listings want original videos.
- Anything that needs the user: an application form, Discord, a link in the bio.

## 4. Clipping.net (only if the user asks)

`https://clipping.net/c/discover`, "All campaigns". Rates show **per 100K views** (divide by 100)
and "To qualify" is the minimum views per clip, often 50K to 1M, which a small page rarely hits.
Add what's worth keeping to the scout file by hand: same fields, `null` for what the page doesn't
show, never a guess.

## 5. Recommend

Show the top 5 as a short table: campaign, $/1K, pays from (views), budget left, clippers, why.
Give one recommendation and say why in a sentence. Flag anything that could get the user banned
or unpaid: high floors, country rules, "AI content" bans, required hashtags or logos.

**Joining is the user's call.** Joining accepts the campaign's terms, so open the campaign page
and let the user click **Join Campaign** themselves (they must be signed in). Click it for them
only if they say so in chat for that campaign, or `CLAUDE.local.md` pre-approves joining. Once
joined, continue with `/make-clips`.
