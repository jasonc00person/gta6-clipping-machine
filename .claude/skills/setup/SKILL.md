---
name: setup
description: Checks and installs what Faceless Printer needs (ffmpeg, uv, a font, disk space) on Mac or Windows and confirms the Chrome extension is connected. Use for "setup", "install", "it doesn't work", or the first run of /printer.
---

# Setup

1. Run `uv run scripts/doctor.py`. If `uv` itself is missing, tell the user to install it
   (Mac/Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`, Windows:
   `winget install --id astral-sh.uv -e`) and reopen the terminal.
2. For each ✗, show the fix line it printed and offer to run it. Installing software changes the
   user's machine, so run an install command only after they say yes. On Windows, a new
   terminal is needed before a fresh `ffmpeg` install shows up.
3. Check Claude in Chrome: load its tools and call `tabs_context_mcp`. If it isn't connected,
   point the user to the Claude in Chrome extension and to connecting it in Claude Code.
4. Run doctor again until it ends with "All good".

The first transcription downloads a speech model (0.5 to 1.6 GB). That's expected, once.

5. Write `work/state/page.json` once the user says which accounts the page posts from: the
   Chrome profile, each account's handle, link and follower count, and whether payouts are
   connected. `rank_campaigns.py` and `/tick` read it.

```json
{
  "page": "My Clip Page",
  "browser": {"name": "Browser 1", "profile": "Clips"},
  "accounts": {
    "tiktok": {"handle": "myclippage", "url": "https://www.tiktok.com/@myclippage", "followers": 0},
    "instagram": {"handle": "myclippage", "url": "https://www.instagram.com/myclippage/", "followers": 0},
    "youtube": {"handle": "My Clip Page", "channel_id": "UC...", "followers": 0}
  },
  "content_rewards": {"account": "My Clip Page", "whop_connected": false}
}
```
