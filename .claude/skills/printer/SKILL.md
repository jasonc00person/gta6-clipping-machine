---
name: printer
description: Runs the whole Faceless Printer loop. Checks what the page's posts earned, finds the clipping campaigns that would actually pay this page, makes ready-to-post shorts from the campaign's footage, posts them, and submits the links, and makes the page's own videos to grow it. Use when the user types /printer, "run the printer", "run the machine", "start clipping", or "make me money with clipping".
---

# The Faceless Printer loop

Run these in order. Each one is its own skill and can also be run alone.

1. **Setup** (first run only): `/setup`. Skip if `uv run scripts/doctor.py` already ends with "All good".
2. **Scoreboard**: what did the last posts get?
   ```bash
   uv run scripts/check_views.py     # TikTok + YouTube view counts, no login
   uv run scripts/ledger.py          # every post, views, approvals, dollars
   ```
   Instagram counts and campaign approvals come from the browser (`/submit-clips`, step 7).
   Skip on a page with no posts yet.
3. **Find campaigns**: `/find-campaigns`. Scouts every live campaign and ranks them by what one
   clip would earn this page. The user picks and joins one, unless `CLAUDE.local.md` says joining
   is pre-approved.
4. **Make clips**: `/make-clips` for the joined campaign. Brief, footage, moments, plan, build, check.
5. **Post + submit**: `/submit-clips`. The user posts each clip themselves (caption from `post.md`)
   and gives you the links, or asks you to post them in the browser after approving the captions
   (or `CLAUDE.local.md` pre-approves posting). Either way the links go in within the campaign's
   window (usually 30 min) and every post gets logged.
6. **Originals** (any time, and whenever no campaign is worth clipping): `/make-originals`. The
   page's own videos, drawn in code. They pay nothing directly; they grow the page, and a bigger
   page clears more campaigns' payout floors.

Keep the user in the loop at the decision points (which campaign, which moments if they want a
say, final submit) and move fast everywhere else. Tell them in a line what's happening at each
step; long downloads and transcriptions take minutes. Run them in the background and say so.

At the end, write `work/state/handoff.md` (what's posted, what's waiting, what's next) and recap:
clips made (with paths), what's posted and submitted, and the next thing to do (post the rest in
a later slot, check views tomorrow, run /make-clips again on the next stream).

To keep it running without the user, schedule `/tick`.
