# Publishing FirstCall to GitHub

Status: **not pushed yet — `gh` is not authenticated on this machine**
(`gh auth status` → "You are not logged into any GitHub hosts").
Everything below is ready; the only blocker is one login.

## What is already done locally

- `git init -b main` in this directory, all source files staged and
  committed (see `git log`).
- `.gitignore` excludes `.env`, `.venv/`, `data/memory.db`,
  `data/summaries/`, `demo/.video-work/`, and the draft video
  `demo/firstcall-demo-draft.mp4` (regenerate it with
  `python demo/generate_video.py`).
- MIT `LICENSE` is in place; no real PII and no secrets are tracked
  (verified with `git grep` — no API keys in any tracked file).

## One-command push (after `gh auth login`)

```bash
cd ~/workspace/twilio-voice-hackathon/firstcall
gh auth login            # once: browser login as github.com/chenhuiyu
gh repo create firstcall-voice-screener --public --source=. --push
```

If the name `firstcall` is free and preferred, use it instead:

```bash
gh repo create firstcall --public --source=. --push
```

## Manual alternative (no `gh`)

```bash
cd ~/workspace/twilio-voice-hackathon/firstcall
# create an empty PUBLIC repo named firstcall-voice-screener on github.com first
git remote add origin https://github.com/chenhuiyu/firstcall-voice-screener.git
git push -u origin main
```

## After pushing

- Check the repo page shows README, LICENSE, and no `.env` file.
- Add the repo URL to the Devpost submission (see `SUBMISSION.md`).
- The demo video goes to YouTube, not to this repo — upload
  `demo/firstcall-demo-draft.mp4` only after re-shooting it with a real
  Twilio call (see `demo/shot-list-90s.md`).
