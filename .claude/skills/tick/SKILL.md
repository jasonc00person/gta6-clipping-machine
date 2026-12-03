---
name: tick
description: One unattended pass of Faceless Printer. Checks plan usage, updates the scoreboard, does the single most valuable next job inside the user's standing approvals (submit, post waiting clips, make clips, make the page's own videos, or scout), and leaves a handoff note for the next pass. Use for scheduled runs, "/tick", "run a pass", or "keep the printer running".
---

# One pass

Nobody is watching. Do one job well, leave the state true, stop. The next pass picks up from
`work/state/handoff.md`.

## 0. Before anything

1. **Approvals.** Read `CLAUDE.local.md`. It lists what the user pre-approved (posting to which
   accounts, joining and submitting on which sites, a usage cap, rules for subagents). Whatever
   it doesn't cover is not approved: no `CLAUDE.local.md` means this pass only reads (step 1),
   writes the handoff, and stops.
2. **Usage.** Load and call the app's usage tool (`mcp__ccd_session_mgmt__get_usage`). If any
   plan window is at or over the cap in `CLAUDE.local.md` (90% when it gives none), write one
   line in the handoff and stop. If usage can't be read, do step 1 only.
3. **State.** Read `work/state/handoff.md` and `work/state/page.json`. Anything under
   "Needs you" that is still unresolved stays there, and jobs that depend on it stay parked.

## 1. Scoreboard

```bash
uv run scripts/check_views.py
uv run scripts/ledger.py
```

Then in the browser (the page's profile, see `/submit-clips` step 1): Instagram play counts, and
`contentrewards.com/c/submissions` for approvals, rejections and earnings. Log what changed
with `log_post.py` and run `ledger.py` again. Skip the browser part if the last pass did it
under 6 hours ago.

In the same browser visit, open TikTok Studio → Posts and the analytics of each post under a week
old (`tiktok.com/tiktokstudio/analytics/<video id>`). Two things matter there. A notice that the
video "is not eligible for recommendation in the For You feed": log it on the post with `--note`,
and stop making that kind of video (two flagged posts of one kind is the limit). And the average
watch time: when most viewers leave in the first two seconds, the opening frame is the problem,
not the topic. Put both in the handoff's scoreboard.

Read every rejection reason. Two rejections on a campaign for the same reason: set `status` in
its `campaign.json` to park it until the cause is fixed.

## 2. One job: the first that applies

Submitting and posting are quick. After either one, carry on down the list and do one more
job (make, original or scout), so a pass that posts still builds the queue.

1. **Submit.** A post is up, not submitted, and its 30-minute window is open: submit it now.
   Posts logged with status `not_submitted` were left out on purpose: leave them. Posts from
   `work/originals` (status `original`) are the page's own videos: there is nothing to submit.
2. **Post.** The ledger shows clips waiting, it's between 7:00 and 23:00 local time, and the
   pace allows it: fewer than 4 posts on that platform in the last 24 hours and none in the
   last 2 hours (`posted_last_24h` and `last_post_at` in the ledger). Post 1 clip per platform
   per pass (`/submit-clips`): two posts a minute apart on one platform left the second at 0
   views on both TikTok and Instagram. Submit inside the window, log each one as it goes up.
   Check `preview.jpg` and the `post.md` checklist first: a clip that breaks a campaign rule
   doesn't go up. When campaign clips and originals both wait, alternate: a different kind
   on each platform this pass, the other kind next pass.
3. **Make.** A joined campaign with footage has fewer than 2 clips waiting: `/make-clips`,
   3 to 6 clips. Only for a campaign this page can get paid on: its `min_views` is within reach
   of the page's posts on at least one platform (the per-platform view lists in the ledger), and
   the page is the kind of page its brief allows. Park the others with the reason. With several
   to choose from, take the one `rank_campaigns.py` scores highest.
4. **Original.** Fewer than 2 originals wait in the queue: `/make-originals`, two videos on
   two different templates. These grow the page; they need no campaign and no footage.
5. **Scout.** No joined campaign is worth making clips for, or the newest scout file is over
   2 days old: `/find-campaigns`. Read the top briefs, join the best one this page qualifies for
   (only if joining is pre-approved), write its `campaign.json`. Skip any campaign that wants a
   kind of page this one isn't, an application, a link in the bio, or proof of audience.
6. **Nothing applies:** stop. An empty pass is fine.

## 3. Stop rules

- 6 clips submitted to a campaign, 7 days gone, $0 earned: park the campaign with the reason.
- A strike, a violation notice, a "confirm it's you" or sign-in screen, or a captcha on any
  platform: stop using that platform this pass and put it under "Needs you".
- Anything that needs a purchase, a new account, a password, payout details, accepting terms,
  or a message sent in the user's name: don't. Put it under "Needs you".
- A broken script: fix it in a worktree under the user's git rules if it's small, otherwise
  describe it in the handoff. Never edit tracked files in the main folder during a pass.
- A failure that repeats twice: stop the job and write down what happened.

## 4. Handoff

Overwrite `work/state/handoff.md`:

```markdown
# Handoff: <UTC time>
## This pass
<what was done, with links to posts>
## Scoreboard
<the totals line and per-platform medians from ledger.py>
## Queue
<clips waiting, campaigns in progress, what the next pass should do first>
## Needs you
<each thing only the user can do, with the date it was first raised>
```

If "Needs you" gained a new item this pass, send one notification (`PushNotification`, if the
session has it) that names it in a line. Close every browser tab the pass opened.
