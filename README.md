# worklaude

**Your Claude workout tracker.** Strava-style story cards and transparent stickers of your Claude Code sessions: tokens burned, active time, earliest and latest session, records and badges. Ready to paste into an Instagram story.

> Unofficial. Not affiliated with or endorsed by Anthropic. Beta: testers welcome.

## Install

In a terminal, with [Claude Code](https://claude.com/claude-code) installed:

```bash
claude plugin marketplace add bryanverlinden/worklaude
claude plugin install worklaude@worklaude
```

Then start a new Claude Code session and type:

```
/worklaude:workout
```

You get 3 story cards and 3 transparent stickers for **Today**, **Yesterday** and **Last 7 days**, on one page with Copy and Save buttons. Add `--period today` (or `yesterday`, `last7`) for just one period, or `--handle @you` to put your handle on the cards.

To share: open the page, pick a period, tap **Copy**, open a new Instagram story, tap the screen and choose **Paste**.

To refresh: the page keeps the same link every time. Run `/worklaude:workout` again, or install the page once as an app from the Claude desktop app (**Install to update** on the page) and tap **Update** there. The app runs worklaude on your Mac, so the first Update asks you to allow it to run programs. The new cards are then saved to the same page, so your phone gets them too.

## Requirements

- macOS (Linux should mostly work; Windows is untested)
- Python 3.8+ (no extra packages; Pillow is used to trim stickers when present)
- To render the images: Google Chrome, Chromium, Edge, Brave or Vivaldi if you have one; otherwise macOS's own WebKit (the engine behind Safari) is used, which is a bit slower
- Claude Code (CLI or the Code tab in the Claude desktop app)

## Privacy: what it reads and what leaves your computer

worklaude reads the session files Claude Code keeps on your computer (`~/.claude/projects/**/*.jsonl`). From those it only uses **metadata**:

- timestamps, model names and token counts
- tool names, grouped into types (shell, files, browser, …)
- Claude Code's own cost and lines-changed counters

The files are parsed on your computer, but conversation content, your files, project or folder names, API keys and settings are **never kept, shown or sent anywhere**. The code is short (three Python files and one small macOS script) and makes no network calls of its own; you can check that yourself, or ask Claude to review `scripts/`.

What leaves your computer:

- **Nothing**, unless you share it. The images are created locally in `~/.claude/claude-stats/`.
- `/worklaude:workout` asks Claude to publish the images as a **private** artifact in **your own** Claude account, so you can open them on your phone. Only the images go up, never your session files. The **Update** button in the desktop app does the same: it runs the script on your Mac and saves only the new images and page to that artifact.
- The images load the Archivo font from Google Fonts while rendering. No data about you is sent with that request.

## Security

- The script starts other programs (Chrome or WebKit, `sips`, `open`) with fixed arguments, never through a shell, and only reads `~/.claude/projects`.
- **The Update button runs worklaude on your Mac.** That is why the installed app asks to "run programs and change files". It only runs worklaude's own `scripts/workout_cards.py` from the installed plugin, with fixed options, and passes your handle as a plain argument.
- **Never give anyone edit access to your worklaude page.** Whoever can edit the page decides what the installed app runs on your Mac. The Claude desktop app asks again after every new version of the page, and refuses this access for pages edited by people outside your organization, but don't count on clicking No: keep the page private.
- Options typed after `/worklaude:workout` are checked: only `--period` and a plain `--handle` are passed on.

## How it counts

- **Active time**: time between messages; breaks longer than 10 minutes don't count, and parallel sessions count once.
- **Days** run from 04:00 to 04:00, so a late night counts towards the day before.
- **Last 7 days** = the 7 full days up to and including yesterday. Today has its own tab.
- **Tokens burned** = input + output + cache reads + cache writes, counted once per API message (subagents included).
- **API value** = what the usage would cost at API prices, from Claude Code's own cost counter. It is not what you pay on a subscription.
- Conversations on claude.ai (chat) are not stored on your computer, so they are not counted.

## Cost

The numbers and images are made by a local Python script, without any model. Claude only runs a few short steps around it (start the script, publish the page, write two lines). The command asks for Sonnet, not Opus.

## License

All rights reserved. You may install and use worklaude for yourself; you may not copy, redistribute or build on the code, designs, name or logo without written permission. See [LICENSE](LICENSE).
