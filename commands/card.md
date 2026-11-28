---
description: worklaude share card (PNG) of your Claude Code week
argument-hint: "[--format post|story|square] [--period week|all] [--api-factor 1]"
allowed-tools: Bash(python3:*)
model: claude-haiku-5-5
---

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/share_card.py" $ARGUMENTS --open`

Reply in the user's language. The card above was just created and opened. Give the PNG path, the numbers on the card in one line, and briefly name the options (--format story for Instagram stories, --period all, --api-factor). Never invent numbers.
