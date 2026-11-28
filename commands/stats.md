---
description: worklaude dashboard of your Claude Code usage this week (sessions, active time, tokens)
argument-hint: "[weeks back, e.g. 1 for last week]"
allowed-tools: Bash(python3:*)
model: claude-haiku-5-5
---

These are the user's Claude Code stats, just computed locally from their session files:

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/claude_stats.py" $ARGUMENTS --open`

Reply in the user's language. Give a short, sporty weekly recap (like a Strava summary): the three headline numbers first (sessions, active time, tokens), then the earliest start and latest activity, and one notable fact from the per-day numbers. Say the full dashboard opened in the browser and give its path. Never invent numbers that are not shown above.
