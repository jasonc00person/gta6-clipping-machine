---
name: make-originals
description: Makes the page's own short videos, drawn entirely in code (no footage, no credits, nothing to license). Picks an idea, checks every number against a source, renders a 20 to 30 second 9:16 video with sound, and queues it for posting. Use for "make an original", "make a video for the page", "grow the page", or when no campaign is worth clipping.
---

# Make originals

Campaign clips pay per view, but only above a floor a small page rarely reaches. Originals are how
the page gets bigger: videos it owns outright, made from numbers and code. They cost nothing to
make, so the only question for each one is whether a stranger would watch it to the end.

They live in `work/originals/`, shaped like a campaign folder, so the scoreboard, the upload
copies and the posting steps treat them like any other clip. Nothing is ever submitted for them.

## 1. Pick the idea

```bash
uv run scripts/make_original.py --templates     # what each template draws, and its settings
uv run scripts/ledger.py                        # what the page's posts got
```

Read `work/originals/plan.json`: every original made so far is in it. Don't repeat a topic, and
pick a template the last two entries didn't use (a page of one template looks mass-produced, and
YouTube says so in its monetization rules).

If `work/originals/ideas.json` exists, start there. It is a bank of complete plan entries whose
numbers were already checked against their sources, ranked best first. Take the best one with
`"used": null` whose template the last two entries didn't use, do what its `note` says if it has
one, copy it into `plan.json` without the bank's own fields (`rank`, `why`, `verified`, `facts`,
`used`, `note`) and go to step 3: its `verified` check stands in for step 2 unless the `note`
asks for new numbers. Once its preview passes, set its `used` to today's date in the bank. If
no unused idea fits, pick one the usual way below. The bank's `template_notes` say what each
template still draws badly. Under five unused ideas left: say so in the handoff.

A good idea is a question with an answer most people get wrong, where the answer can be *shown*:
how big, how many, how fast, how long, which one wins. The hook asks it in a few casual words; the
last seconds answer it. If the page already has posts, lean toward what did best in the ledger.

## 2. Get the numbers right

Every number on screen comes from a page you opened in this session (Wikipedia, NASA, World Bank,
a museum, the maker's own site), not from memory. Put the URLs in the clip's `sources`. Where
sources disagree or give a range, use the commonly cited figure and keep the claim modest. A wrong
number in a video about numbers is the one thing the comments never forgive.

## 3. Write the plan entry and draw it

Add the clip to `work/originals/plan.json` (the format is at the top of `make_original.py`; each
template's settings are in `--templates`). The first run also needs `work/originals/campaign.json`:

```json
{"title": "Originals", "kind": "original", "platforms": ["tiktok", "instagram", "youtube"], "hashtags": ["#math", "#science"]}
```

```bash
uv run scripts/make_original.py --only <name>
```

It takes seconds. Then look at `clips/<name>/preview.jpg`, and at the first and last frame at full
size (`uv run scripts/peek.py`, or ffmpeg `-ss`). Fix and redraw until:

- the hook reads in the first second and something is already moving
- no text overlaps, is cut off, or sits under the apps' buttons (bottom fifth, right edge, very top)
- every number matches its source
- the ending answers the hook and holds long enough to read

Hooks, captions and titles: lowercase and casual like a real post, no em dashes, single-character
emoji only, and they say only what the video shows. 3 to 5 hashtags.

## 4. Queue it

A finished clip folder is the queue: `ledger.py` lists it as waiting on every platform the page
has. Post it with `/submit-clips` steps 1 to 4 (same pace rules as campaign clips: they share
the per-platform limits). Leave TikTok's and Instagram's AI-content label off and answer No to
YouTube's "Altered content": these are drawn charts, not realistic synthetic footage. Log each
post with `--status original`:

```bash
uv run scripts/log_post.py work/originals <name> youtube <url> --posted now --status original
```

## 5. Keep what works

After a week, compare originals by template: `ledger.py` prints each template's view counts per
platform (`originals_by_template` in `ledger.json`). A template with 10 posts and none above
three times the page's median on that platform gets parked (say so in `work/state/handoff.md`).
One that breaks out gets more ideas next.

## A new template

When an idea needs a picture no template draws, write `scripts/viz_<name>.py`: a docstring that
lists its settings, and `render(spec, movie)`. `viz.py` has the pieces (frames, text in the page's
style, easing, synthesized sound) and `viz_doubling.py` is the model. Nothing topical goes in the
template: labels, numbers and colors come from the plan entry. Code changes follow the repo's
usual rule: a worktree and a branch, never the main folder mid-run.
