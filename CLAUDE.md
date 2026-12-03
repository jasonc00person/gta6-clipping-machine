# Faceless Printer

A Claude Code project that runs a faceless content page for money. Two lanes. Clipping: it finds
paying clipping campaigns, cuts the campaign's footage into short vertical clips, posts them,
submits the links, then reads its own view counts and payouts to decide what to make next.
Originals: the page's own short videos, drawn in code, which grow the page so its clips clear
more payout floors.

Start with `/printer`. The steps are also separate skills: `/setup`, `/find-campaigns`,
`/make-clips`, `/make-originals`, `/submit-clips`, and `/tick` (one unattended pass, for
scheduled runs). All in `.claude/skills/`.

## Layout

- `scripts/`: Python, each run with `uv run scripts/<name>.py` (dependencies install themselves).
  `--help` on any script explains it.
  - `doctor.py`: setup check.
  - `scout.py`: reads every live Content Rewards campaign, no browser needed.
    `rank_campaigns.py`: what one clip would earn this page on each campaign.
  - `fetch.py`: footage in. `find_moments.py`: viewer clips + chat floods (Twitch, via `twitch.py`)
    + loudness spikes, transcribed. `peek.py`: frames to look at.
  - `make_clips.py`: plan.json to finished clips. `upload_copies.py`: sub-10 MB copies for browser uploads.
    `render.py`, `media.py`, `asr.py`, `common.py`: helpers.
  - `make_original.py`: the page's own videos, drawn in code from `work/originals/plan.json`.
    `viz.py` is the drawing and sound kit, each `viz_<template>.py` one kind of video.
  - `make_promo.py`: animated promo shorts for an app campaign, from `work/<campaign>/promo.json` and a
    voiceover. Little 3D people act out a story, then the app's real screens float in. `promo/` is
    the drawing kit: `kit.js` (Three.js sets, people, poses), `ui.js` + `style.css` (title, captions,
    cards, end card). Drawn frame by frame in headless Google Chrome.
  - `log_post.py`: records a post, a submission, a view count or a payout. `check_views.py`: reads
    public view counts. `ledger.py`: the scoreboard.
- `work/`: everything per user and per campaign (gitignored).
  - `work/state/`: `page.json` (the page's accounts, follower counts, payout setup),
    `ledger.json` (every post and what it got), `handoff.md` (what the last run did, what's next).
  - `work/scout/<date>.json`: scouted campaigns, `.ranked.json` next to it.
  - `work/<campaign>/`: `campaign.json`, `sources.json`, `audio/`, `video/`, `moments/`, `sheets/`,
    `plan.json`, `clips/<name>/{<name>.mp4, preview.jpg, cover.jpg, post.md}`, `submissions.json`.
  - `work/originals/`: the page's own videos. Same shape as a campaign folder (`plan.json`,
    `campaign.json` with `"kind": "original"`, `clips/`), nothing to submit.
- `CLAUDE.local.md` (gitignored): the user's standing approvals and anything else about their page.

## Rules

- Posting, joining a campaign and submitting links are the user's decisions. Ask in chat first
  (posting: the exact list of clip, platform and caption), unless `CLAUDE.local.md` holds a
  standing approval from the user that covers it. Then do exactly what it covers and nothing more.
- Post only from the browser profile signed in to the page's accounts (`work/state/page.json`),
  and check the account on screen before every post. `/submit-clips` has the per-platform steps.
- Never sign in, create accounts, type passwords, enter payout details, accept terms or reply to
  support for the user. If a page needs one of those, tell them.
- Follow each campaign's rules (required hashtags, who must be on screen, no logos, etc.).
  They go into `campaign.json` and every clip's `post.md` checklist.
- Campaign clips are paid promotion. Disclose it at the start of the video and at the top of the
  caption: `disclosure` and `caption_lead` in `campaign.json` do both.
- Hooks say only what the clip shows. No invented drama: briefs ban it and it gets clips rejected.
- Look at every clip's `preview.jpg` before calling it done.
- No bursts: at most 4 posts per platform per day, never two on one platform inside 30 minutes.
- Log every post the moment it's up (`log_post.py`), so the ledger is always true.
- Long jobs (downloads, transcription, renders) go in the background with a one-line heads-up.

## How the money works (Content Rewards)

- A clip earns views × rate per 1K, **nothing at all under the campaign's min payout**, and never
  more than its max payout. Min views = min payout ÷ rate × 1000. A $10 minimum at $1 per 1K is
  10,000 views: a new page never gets there. Pick campaigns by the floor first, the rate second.
- "Pay by country" campaigns pay only for views from the listed countries. On those, Instagram
  pays by follower country, and $0 under 100 followers.
- Links must be submitted within 30 minutes of posting. Every submission sits Pending until the
  campaign reviews it. Payouts go to Whop, and only once Whop is connected.
- `rank_campaigns.py` does this math with the page's own view counts from the ledger.

## Gotchas

- Times in `plan.json` and `moments/*.json` are source times (seconds or `h:mm:ss.s`).
- Transcripts mix the streamer with the game's own dialogue. Scripted mission lines are not reactions.
- Twitch's public API serves only the first page of a list to scripts (later pages hit an
  integrity check), so `twitch.py` combines the VOD's first 100 clips with the channel's top 100
  by views, and steps through chat by time offset instead of by cursor.
- On-screen text is TikTok Sans (`assets/fonts`, OFL) with the system's color emoji font.
  Pillow here has no text shaping (raqm), so only single-character emoji render.
- Long streams are never downloaded whole: `find_moments.py` uses the audio, and the
  video for each clip is fetched on demand (`media.local_span`).
- On-screen text is drawn with Pillow and overlaid, so any ffmpeg build works.
- App demos and screen recordings fill the frame, so text on top covers the app: use the `card`
  layout. Silent footage gets a quiet synthesized bed (`bed` in plan.json).
- Promo shorts: the voiceover sets every cut, so changing a line or the voice moves the whole
  video. Write the script first, draft it with any free voice, look at `--stills`, and only then
  pay for the real one. Claims come from the product page; keep faces clear of cards and captions.
- `check_views.py` reads TikTok and YouTube without a login. Instagram needs the browser: open
  `instagram.com/<handle>/reels/` and read the counts off the grid.
- TikTok Studio's caption box takes typed text as plain text: a typed `#tag` or `@name` does
  not link on the live post, so the hashtag does nothing and a campaign's required mention is
  missing. Add each one with the box's own **# Hashtags** and **@ Mention** buttons (click the
  button, type the name without the symbol, click the right suggestion) and type the rest in
  between. A live post's caption can be fixed the same way from TikTok Studio → Posts → the
  pencil: once a day, within 7 days of posting.
- TikTok says per post why it stopped showing it: TikTok Studio → Posts → the analytics icon
  (`/tiktokstudio/analytics/<video id>`) gives average watch time, where viewers leave, and a
  banner when a video "is not eligible for recommendation in the For You feed". Game violence
  got two of three clips flagged that way on one page. A flagged video gets almost no views
  whatever the hook.
- A new TikTok can sit in "Content under review", shown as "Only me" in TikTok Studio → Posts,
  for its first few minutes. It turns public by itself and its link is already final: log the
  post right away. A new Instagram reel shows 0 plays for about 20 minutes before the count moves.
- TikTok's "Branded content" switch and Instagram's paid-partnership label both come with an
  agreement to accept. That's the user's call: without their yes, leave them off and rely on the
  on-screen line and `#ad` in the caption.
- Content Rewards campaign pages are Next.js payloads. `scout.py` reads rates, floors, country
  pricing and requirements straight from them; if the site changes shape, that's where it breaks.
- A new git worktree gets `CLAUDE.local.md` through `.worktreeinclude` but no `work/`: link it
  (`ln -s <main folder>/work work`). The Write and Edit tools refuse paths under that link, so
  write those files with a small script run through Bash.

## Lab Notes

- A new page's posts get a few to a couple of thousand views. A campaign with a 10,000-view
  floor can never pay it, however good the clips are. Check the floor before making a single clip.
- What clippers actually get paid differs wildly by campaign. `paid_per_submission` and
  `views_per_approved` in the scout file show where clips do numbers: toy, collectible and
  unboxing campaigns averaged 15K to 25K views a submission while most podcast campaigns sat
  under 5K. Read those two fields next to the score.
- Briefs often restrict the kind of page (a dedicated page, a themed page, 25K followers). That
  is only visible after joining, in the guidelines doc. Read it before making clips, and export
  Google Docs as text (`/export?format=txt`) instead of reading them in the browser.
- One agency often runs many campaigns in one niche, and some let a single themed page post for
  all of them. `scout.py` ends with the agencies holding the most unpaid budget. One themed page
  per niche beats one general page.
- Watch time decides reach before anything else does. On one small page the best TikTok held
  viewers 12 seconds on average and got nearly all its views from For You; the worst lost them
  by second 2 and stopped at 85 views. A clip that opens on a logo, a title card or a slow
  establishing shot is dead on arrival: the first frame has to be the thing itself.
- Two posts one minute apart on one platform: the second stayed at 0 views, on TikTok and on
  Instagram alike, with no flag on it anywhere. That is where the 30-minute rule comes from.
