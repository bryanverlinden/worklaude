"""Gedeelde hulpfuncties voor worklaude: paden, tijd en het herkennen van echte prompts.

Bron: ~/.claude/projects/**/*.jsonl (Claude Code CLI + de Code-tab van de desktop-app).
Alleen standaardbibliotheek, Python 3.8+.
"""
import datetime as dt
import os

HOME = os.path.expanduser("~")
PROJECTS = os.path.join(HOME, ".claude", "projects")
OUT_DIR = os.path.join(HOME, ".claude", "claude-stats")

IDLE_SEC = 10 * 60                 # een pauze langer dan dit telt niet als actieve tijd
DAY_SHIFT = dt.timedelta(hours=4)  # werk tot 04:00 telt bij de vorige dag


def parse_ts(s):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def logical_day(ts):
    return (ts - DAY_SHIFT).date()


def minutes_in_day(ts):
    """Minuten sinds middernacht van de logische dag (01:30 na middernacht = 1530)."""
    d = logical_day(ts)
    midnight = dt.datetime.combine(d, dt.time(0), tzinfo=ts.tzinfo)
    return int((ts - midnight).total_seconds() // 60)


def is_human_prompt(d):
    """Is dit bericht een prompt van de gebruiker (en geen toolresultaat of systeemmelding)?
    Kijkt alleen naar het soort bericht, nooit naar wat erin staat."""
    if d.get("isMeta") or d.get("isSidechain"):
        return False
    origin = d.get("origin")
    if isinstance(origin, dict) and origin.get("kind"):
        return origin["kind"] == "human"
    content = (d.get("message") or {}).get("content")
    if isinstance(content, str):
        # oudere versies: alleen het label aan het begin bepaalt of het een systeemmelding is
        return not content.lstrip().startswith(("<local-command", "<system-reminder", "<command-stdout"))
    if isinstance(content, list):
        kinds = {b.get("type") for b in content if isinstance(b, dict)}
        return "text" in kinds and "tool_result" not in kinds
    return False
