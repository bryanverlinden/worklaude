---
description: worklaude story cards and transparent stickers of your Claude workouts (today, yesterday, last 7 days) with copy and save buttons
argument-hint: "[--period last7|yesterday|today] [--handle @name]"
allowed-tools: Bash(python3:*), Bash(mkdir:*), Bash(cp:*), Bash(ls:*)
model: claude-sonnet-5-5
---

The images were just generated locally from the metadata of this user's Claude Code sessions:

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/workout_cards.py" --gallery $ARGUMENTS`

Now do this, and reply in the user's language:

0. **If the output above starts with `ERROR: no images could be created`:** stop here. Tell the user in one or two sentences that the images could not be made, and give the fix from that message. Do not publish a page, and do not try to render the images another way. If it says a period was skipped because there were no sessions, that is normal for a new user: mention it in one line.
1. **If you have the Artifact tool:** copy only `index.html` and the `.png` files generated above (they start with `last7-`, `yesterday-` or `today-`) from `~/.claude/claude-stats/workout/` into a folder `workout` in your scratchpad directory. Publish `index.html` as a new artifact with:
   - `root`: that scratchpad folder
   - `files`: all those PNG file names
   - `capabilities`: `{"downloads": true}` (for the Save button)
   - `icon`: `image`
   It becomes a new, private artifact in this user's own account. Do not share it or make it public.
2. **No Artifact tool:** open `~/.claude/claude-stats/workout/index.html` locally with `open`. The Copy button works there too.
3. Sum up the workout in two sporty sentences per period, using only the numbers and badges shown above. Invent nothing.
4. Explain sharing in one line: pick Today, Yesterday or Last 7 days at the top, tap Copy and paste it into a new Instagram story (or tap Save and add it from Photos). On a Mac, Copy works too via Universal Clipboard.
