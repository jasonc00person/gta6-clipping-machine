---
name: make-clips
description: Turns a joined clipping campaign into ready-to-post 9:16 shorts. Reads the brief, downloads the campaign footage (Twitch/YouTube/Kick VODs, Drive/Dropbox folders), finds the best moments, cuts them with a native TikTok-style hook, and writes a posting sheet per clip. Use for "make clips", "clip this campaign", "clip this VOD", or step 4 of /printer.
---

# Make clips for a campaign

Input: a campaign the user has joined (a campaign page URL, or one picked in /find-campaigns).
Output: `work/<campaign>/clips/<name>/<name>.mp4` + `post.md` for each clip.

Everything runs with `uv run scripts/<script>.py`. Each script's `--help` explains it.

## 1. Read the brief → campaign.json

Open the campaign page in Chrome (load Claude in Chrome tools in one ToolSearch call, new tab).
Joined campaigns show **Reference materials** (usually a Drive folder or footage links) and
sometimes a rules page (e.g. reachclipping.com/<name>): read those too. Write
`work/<campaign-slug>/campaign.json`:

```json
{
  "title": "$2,500 AsianJeff Clipping Campaign",
  "url": "https://contentrewards.com/c/campaigns/...",
  "rate_per_1k": 1.0,
  "min_payout_usd": 10,
  "max_payout_usd": 300,
  "platforms": ["tiktok", "instagram", "youtube", "x"],
  "footage": ["https://www.twitch.tv/asianjeff"],
  "footage_rules": "GTA 6 playthrough streams from Nov 19 on only",
  "hashtags": ["#AsianJeff"],
  "mentions": [],
  "disclosure": "Paid partnership with AsianJeff",
  "caption_lead": "#ad",
  "rules": [
    "AsianJeff is the main focus and shown positively",
    "No logos of any kind",
    "Audience 50%+ US/CA/AU/UK/NZ"
  ],
  "logo": null,
  "submit_window_minutes": 30
}
```

`logo` is only for logo campaigns: `{"path": "refs/logo.png", "corner": "top-right", "width": 220}`.
`disclosure` is a small on-screen line (white on a dark pill) under the hook for the first 4 seconds
(`disclosure_secs` to change that) and `caption_lead` opens every caption: campaign clips are
paid promotion, and briefs and the FTC want that said up front. Use the brief's own wording and
required tags when it gives them (e.g. `"caption_lead": "#paidad @gocarvana"`).
Write down `min_payout_usd` ÷ `rate_per_1k` × 1000: that's the views a clip needs before it pays
a cent. If the page's posts don't get there (`uv run scripts/ledger.py`), say so before making clips.
`rules` become the checklist in every post.md, so copy them faithfully and keep them short.

## 2. Get the footage

```bash
uv run scripts/fetch.py work/<campaign> <url-or-file> [--id short-name]
uv run scripts/fetch.py work/<campaign> https://www.twitch.tv/<streamer>/videos --list
```

- A channel link: `--list` first, then fetch the newest VOD that fits `footage_rules`.
- Up to 40 min: downloads the whole video. Longer: audio only; video comes later, per clip.
- Drive/Dropbox folders: every video becomes a source; images (logos) land in `refs/`.
- Live streams can't be fetched until the VOD exists.

## 3. Find the moments

```bash
uv run scripts/find_moments.py work/<campaign> --source <id> [--top 25] [--range 2:00:00 5:00:00]
```

Then **read `work/<campaign>/moments/<id>.md`**, best windows first. Each window lists its
signals and mixes the transcript with chat messages (💬) from that moment:
- 👥 **viewer clips** (Twitch): the stream's own viewers clipped this. Strongest signal,
  especially with views. Many 0 to 5 view clips are other clippers testing: ignore them.
- 💬 **chat flood** (Twitch): read what chat says. "NOOO JEFF", "LMAOOO", "U KILLED IT" means a
  moment; "CLIX RAID", "stop botting", "gn" means a raid, drama, or the stream ending.
- ⚡ **loudness**: weakest. Gunfire, cutscenes and music are loud too.

For marathon VODs over ~8 h, scan in `--range` chunks.

**The transcript mixes the streamer, the game's dialogue and music.** Scripted mission lines
("Hit the floor! Stay down!") are the game, not the streamer. Only count words that are clearly
the streamer talking to chat or reacting. When unsure, peek and check if his mouth moves.

Pick 3 to 6 moments. A good streamer clip (the examples here are from a GTA 6 stream):
- has **one clear event** (crash, death, getting wasted or busted, losing money, a glitch, a wild NPC,
  hitting something, a plan going wrong) **and the streamer's own reaction is the entertainment**:
  a funny line, panic, disbelief;
- is **unscripted** or goes off-script. A story-mission set piece every player sees (the robbery
  cutscene, the scripted shootout) is not a clip unless the streamer's reaction makes it one;
- **stands alone**: no "like I said earlier", no inside jokes that need the stream;
- opens **within a second or two of the action** (or on the setup line that makes the payoff land),
  never on chatter;
- ends right after the payoff (the punchline or reaction), 15 to 45 s total. Jump-cut dead air
  out of the middle with several segments;
- fits the brief (e.g. the streamer must be on screen and look good: no rage-bait framing).

Skip windows that are just music, menus, chat reading, raids, or the streamer AFK.
If nothing in the digest is genuinely funny or surprising, say so and scan another VOD rather
than shipping a weak clip: one good clip beats five boring ones.

## 4. Look before you cut

```bash
uv run scripts/peek.py work/<campaign> <source> <start> <end>
```

Read both images it prints. The contact sheet shows what's on screen across the span; skip a
moment if the gameplay doesn't show what the audio suggests. The `_grid.jpg` has 10% grid lines:
read the facecam box off it as `[x, y, w, h]` fractions of the frame (the facecam is usually the
same for the whole stream, so do this once per source). Set `game_x` so the split's gameplay crop
doesn't include the stream's own facecam box (or the face shows twice). Chat, alerts and other
stream overlays at the edges are fine: don't zoom in just to hide them.

Layouts:
- `split`: facecam top, gameplay bottom. **Default for streamer campaigns** (they want the streamer visible).
- `fit`: whole frame over a blurred background. For footage without a facecam, or when the action fills the frame.
- `crop`: a 9:16 slice centred on `x`. For close-up action with no important UI at the edges.
- `card`: the footage as a rounded card on a dark background, between the text at the top and the
  apps' buttons at the bottom. **For app demos and screen recordings**, where the footage fills
  the frame and any text on top would cover the app's own text. For a 16:9 recording with a phone
  in the middle, cut the card to the phone with `crop_w` (its share of the width, e.g. 0.26) and
  `x`. A whole phone screen comes out small, so also cut its height with `crop_h` and `y` (e.g.
  0.6 to 0.8 of it) to where the action is, dropping the status bar: peek across the clip first,
  since the app scrolls. Check the app's text reads at full size (open a frame, not just the preview).

Footage with no sound (or only silence) gets a quiet synthesized bed automatically: a silent
video does badly on every app. Footage with real sound is left alone. `"bed": false` turns it
off for a clip, `"bed": true` adds it even under real sound (about 12 dB down).

## 5. Write plan.json

`work/<campaign>/plan.json`. Times are SOURCE times from moments/<id>.json, which has every
word's start/end: start ~0.2 s before the first word you keep, end ~0.5 s after the last.

```json
{
  "defaults": {"layout": "split", "cam": [0.74, 0.04, 0.25, 0.31], "game_x": 0.45},
  "clips": [
    {
      "name": "jeff-loses-everything",
      "source": "day3",
      "segments": [["5:44:29.8", "5:44:43.3"], ["5:44:49.9", "5:44:53.0"], ["5:45:17.9", "5:45:29.9"]],
      "hook": "bro forgot gta 6 has a bank and lost EVERYTHING 😭",
      "caption": "always put it in the bank chat 💀 #gta6 #gta",
      "title": "He Lost Every Dollar In GTA 6 😭",
      "why": "most-viewed viewer clip; crash, wasted, banking app shows $450"
    }
  ]
}
```

- `segments`: one span, or several for jump cuts (cut dead air out of the middle).
- `hook`: the one line of on-screen text, shown the whole clip in TikTok's native style (white
  boxes, black text) on the seam between facecam and gameplay. It's the most important thing you
  write: it's what stops the scroll. Write it the way a Gen Z clip page would type it in the
  TikTok app:
  - all lowercase, except **one word in CAPS** for emphasis ("lost EVERYTHING", "the HAPPY ending");
  - call the streamer **"bro"** (or "he", "this guy"), not by name: nobody scrolling knows a
    mid-size streamer, and using his name reads like trying too hard. Use the name only for
    creators everyone on the app knows (Lacy, Marlon, IShowSpeed, Kai Cenat, xQc tier);
  - one specific detail, 6 to 14 words, no period at the end;
  - **end with one emoji** (two max): 😭 💀 🥹 😂 🙏 😳 🫡 🤣 😤 🔥 😮. Single-character emoji
    only: skin tones, flags and combined emoji don't render;
  - the voice: "bro really thought…", "not bro…", "bro is the only one who…", "no way he…",
    "the way he…", "lowkey…", "bro is so cooked". Never explain the joke or spoil the punchline;
  - **say only what the clip shows.** No invented drama ("roasted", "destroyed", "exposed") when
    it didn't happen: briefs ban exaggerated hooks and campaigns reject clips for it. Brand
    campaigns usually want a plainer, positive line: read the brief's examples and match them;
  - e.g. "bro really thought he ran over a DOG 💀", "bro forgot gta 6 has a bank and lost
    EVERYTHING 😭", and for a huge creator "lacy is apart of the 0.002% to get the HAPPY ending 🥹".
- `caption`: the post caption, same voice, short ("bro is cooked 😭 #gta6 #gta"). Campaign
  hashtags and mentions are appended automatically.
- `captions`: `true` adds word-by-word speech captions (white with a black outline). Off by
  default: native clips usually carry just the hook. Turn on for dialogue-heavy clips.
- Per-clip overrides: `layout`, `cam`, `zoom` (1.0 to 1.5, zooms the gameplay), `x` (crop),
  `game_x` / `game_y` (where the split's gameplay crop centres), `hook_secs` (hide the hook after N s),
  `hook_y` / `cap_y` (0 to 1, where the hook and the speech captions sit: move the hook to about
  0.13 on `fit` or `crop` clips when it would cover a face), `crop_w` / `crop_h` / `y` (the
  `card` layout's cut of the frame), `bed` (`"auto"`, `true` or `false`).
- `name` is a unique kebab-case title.

## 6. Build and check

```bash
uv run scripts/make_clips.py work/<campaign>          # all clips
uv run scripts/make_clips.py work/<campaign> --only jeff-vs-the-cops
```

For every clip, **read `clips/<name>/preview.jpg`**: facecam framed (no half faces, no overlay
junk), the gameplay showing the action, the hook readable and sitting on the seam, nothing
important (a face above all) under the text, the disclosure line readable. With speech captions on, read the transcript at the bottom of
`post.md` for misheard names. Fix plan.json and rebuild
with `--only`. Don't hand over a clip you haven't looked at.

## 7. Hand over

List each clip: name, length, the hook, and the path to its `post.md`. Next step is `/submit-clips`:
the user either posts each clip themselves from the accounts linked to the campaign (caption from
post.md) and hands you the links, or asks you to post them in the browser. Most campaigns want
the link within 30 minutes of posting.

Don't post anything to social accounts unless the user asks for it.
