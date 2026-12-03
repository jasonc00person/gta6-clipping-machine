# Faceless Printer

Run a faceless clipping page with Claude Code. Brands and creators pay per view for short clips
of their footage. This does the boring parts for you:

1. **Finds the campaigns that would pay your page.** Reads every live campaign on
   [Content Rewards](https://contentrewards.com) (no browser needed) and works out what one clip
   would earn you on each: the rate, the views a clip needs before it pays anything, which
   countries count, the budget left, and how many clippers are already in.
2. **Grabs the footage.** Most campaigns hand you the raw footage (a Twitch/YouTube/Kick VOD or a Drive
   folder). It downloads it for you. Even a 7-hour stream takes under a minute, because it only pulls the audio first.
3. **Finds the clippable moments.** It listens to the whole thing for the spots worth clipping
   (viewer clips, chat floods, loud moments), transcribes them, and picks the ones that work as a
   standalone clip.
4. **Cuts basic shorts.** 9:16, facecam on top and gameplay underneath (or full-frame), with one
   hook line in TikTok's own text style (TikTok Sans, white boxes, emoji) and the paid-partnership
   line campaigns need. Word-by-word speech captions are there if you want them.
5. **Gives you a posting sheet** for every clip (caption, hashtags, the campaign's rules),
   **posts the clips** to TikTok, Reels and Shorts in your browser if you ask, and **submits the
   links** to the campaign inside its 30-minute window.
6. **Keeps score.** Every post is logged. It reads the view counts back, tracks approvals and
   payouts, and uses your page's real numbers to pick the next campaign.
7. **Makes your page's own videos.** Short number-and-scale videos drawn entirely in code (how
   many folds until paper reaches the Moon?), with sound, in seconds, for free. A new page's clips
   rarely reach a campaign's payout floor; originals are how the page grows until they do.

Posting is your call: post the clips yourself and hand Claude the links, or ask it to post them in
your browser after you approve every caption. Use a separate Chrome profile for your clipping
accounts so nothing ever lands on your personal ones. To let it run on a schedule, write your
standing approvals in `CLAUDE.local.md` and schedule `/tick`.

## What you need

- [Claude Code](https://claude.com/claude-code) (a Claude Pro or Max plan)
- The Claude in Chrome extension (Chrome Web Store), connected to Claude Code (for steps 1 and 5)
- A free [Content Rewards](https://contentrewards.com) and/or [Clipping](https://clipping.net) account
- TikTok / YouTube / Instagram accounts to post from
- A Mac or Windows PC with ~10 GB free disk space

## Install

**1. Get the tools**

Mac (Terminal):
```bash
brew install ffmpeg uv
```

Windows (PowerShell), then close and reopen PowerShell:
```powershell
winget install --id Gyan.FFmpeg -e
winget install --id astral-sh.uv -e
```

**2. Get this repo**

```bash
git clone https://github.com/jasonc00person/gta6-clipping-machine.git
cd gta6-clipping-machine
```

(Or click **Code → Download ZIP** on GitHub and unzip it.)

**3. Open it in Claude Code** and type:

```
/printer
```

The first run checks your setup and tells you how to fix anything missing.

## Commands

| Command | What it does |
|---|---|
| `/printer` | The whole loop, start to finish |
| `/find-campaigns` | Scout every campaign, rank them for your page, recommend one |
| `/make-clips` | Footage → moments → finished clips + posting sheets |
| `/make-originals` | Your page's own videos, drawn in code: idea, checked numbers, render |
| `/submit-clips` | Post your clips (only if you ask), submit the links, check results |
| `/tick` | One unattended pass, for scheduled runs |
| `/setup` | Check and install what's needed |

You can also just talk to it: *"make 5 clips from this podcast"*, *"redo the second
clip with the full frame instead of the facecam"*, *"find me campaigns that pay from 500 views"*.

## How it picks campaigns

Every campaign gets a score in dollars: what one clip would earn **your page**.

```
for each platform the campaign pays on:
    take your page's real view counts there (a typical new page if you have no posts yet)
    work out what each would have paid: views × rate, zero under the minimum payout, capped at the max
    average them
× the odds it gets approved
× room   (budget left ÷ clippers already in)
× fit    (sound, logo, application and draft-approval campaigns are marked down;
          gambling sponsors, pools and AI-only briefs are skipped)
```

The floor matters more than the rate. A $1 per 1K campaign with a $10 minimum pays nothing until
a clip passes 10,000 views. A $2 campaign with a $1 minimum pays from 500. The math is in
[`scripts/rank_campaigns.py`](scripts/rank_campaigns.py) if you want to tune it.

## How it finds moments

It lets the stream's own audience vote. Three signals, strongest first:

1. **Viewer clips** (Twitch): clips the streamer's viewers already made from that VOD, ranked by
   views. People only clip what made them laugh or gasp.
2. **Chat floods** (Twitch): the moments chat suddenly explodes with "NOOO", "LMAOOO", "💀".
3. **Loudness**: when the stream suddenly gets much louder than the minutes around it. Weakest,
   because gunfire and cutscenes are loud too, but it works on any footage.

Each candidate gets transcribed with the chat messages from that moment mixed in. Claude reads
them, skips scripted mission cutscenes and dead air, looks at frames from the best ones, and
writes a plan: which seconds to cut (jump cuts included), the hook text, the caption. Then it builds
the clips and checks every one before handing them over.

## The money, honestly

- Campaigns pay roughly **$1 to $3 per 1,000 views** (the median listing is $1.50). At $1.50 per
  1K, $10K a month is about 7 million views a month.
- A clip earns **nothing** until it passes the campaign's floor (often 500 to 10,000 views), and
  there's a cap on what one clip can earn (often $125 to $500).
- Many campaigns pay only for views from certain countries, and some pay Instagram by where your
  followers live: nothing at all under 100 followers.
- Every submission is reviewed. Broken rules (a missing hashtag, an exaggerated hook, the wrong
  kind of page) get a clip rejected.
- Content Rewards takes a 10% fee and pays out in rounds about every 10 days, to a Whop account.
- A new page's posts mostly get a few hundred views. Expect a few dollars a clip at best in the
  first month. A few take off. The pages that earn pick campaigns their views can clear, post
  every day, and grow. Nothing here guarantees income.

## Don't get banned

- **Never buy views or use bots.** Every platform checks for it and bans you from every campaign.
- **Follow each campaign's rules**: required hashtags, who must be on screen, audience country,
  no logos. They're copied into every clip's `post.md` checklist.
- **Submit within the window** (usually 30 minutes after posting).
- Some agencies ban "AI-generated content". These clips are real footage with basic edits, but if a
  campaign is strict, ask the campaign's support first.
- Don't post the same clip on several accounts on the same platform, and space out your posts.

## Troubleshooting

- **"ffmpeg not found"**: install it (above), then open a new terminal.
- **Chrome steps don't work**: make sure the Claude in Chrome extension is installed and connected.
- **First transcription is slow**: it's downloading a speech model (0.5 to 1.6 GB) the first time.
  On Windows without an NVIDIA GPU, transcription runs on the CPU and takes longer.
- **A stream is still live**: wait for the VOD.
- **Captions misspell a name**: tell Claude the right spelling and ask it to rebuild the clip.

Everything you make lives in `work/` (ignored by git).

## License

MIT. TikTok Sans (in `assets/fonts`) is © TikTok Inc. under the SIL Open Font License. Not affiliated with Rockstar Games, Content Rewards, Whop or Clipping. Make sure you have the
right to clip any footage you use. Campaign footage comes with that permission.
