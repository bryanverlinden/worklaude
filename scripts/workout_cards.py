#!/usr/bin/env python3
"""Drie deelbare story-kaarten (1080x1920) van je Claude-week, in Strava-stijl.

Leest alleen metadata: tijdstippen, model, tokentellers, toolnamen (gegroepeerd),
kostenteller. Nooit de inhoud van gesprekken, nooit project- of bestandsnamen.

  python3 workout_cards.py --open
  python3 workout_cards.py --weeks-back 1
"""
import argparse
import collections
import datetime as dt
import glob
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as cs  # noqa: E402

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Vivaldi.app/Contents/MacOS/Vivaldi",
]
WEBKIT_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webkit_render.js")


def find_chrome():
    """Headless Chromium-browser voor het renderen van de PNG's (optioneel op macOS: dan WebKit)."""
    home = os.path.expanduser("~")
    for c in CHROME_CANDIDATES:
        for path in (c, home + c):
            if os.path.exists(path):
                return path
    if sys.platform == "darwin" and shutil.which("mdfind"):
        # Chrome op een andere plek (bv. een tweede kopie of buiten /Applications)
        try:
            out = subprocess.run(["mdfind", "kMDItemCFBundleIdentifier == 'com.google.Chrome'"],
                                 capture_output=True, text=True, timeout=10).stdout.split("\n")
            for app in out:
                exe = os.path.join(app.strip(), "Contents", "MacOS", "Google Chrome")
                if app.strip() and os.path.exists(exe):
                    return exe
        except (OSError, subprocess.SubprocessError):
            pass
    return shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")


def render_chrome(chrome, hp, png, w, h, transparent):
    cmd = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
           "--force-device-scale-factor=1", "--virtual-time-budget=4000",
           f"--window-size={w},{h}", f"--screenshot={png}"]
    if transparent:
        cmd.append("--default-background-color=00000000")
    with tempfile.TemporaryDirectory() as prof:
        try:
            r = subprocess.run(cmd + [f"--user-data-dir={prof}", "file://" + hp],
                               capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            return str(e)
    return None if os.path.exists(png) else (r.stderr.strip().splitlines() or ["no image written"])[-1]


def render_webkit(hp, png, w, h, transparent):
    """macOS zonder Chrome: WebKit (de engine van Safari) via osascript, daarna terugschalen met sips."""
    if sys.platform != "darwin" or not shutil.which("osascript"):
        return "WebKit is only available on macOS"
    try:
        r = subprocess.run(["osascript", "-l", "JavaScript", WEBKIT_JS, hp, png, str(w), str(h), "1" if transparent else "0"],
                           capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.SubprocessError) as e:
        return str(e)
    if not os.path.exists(png):
        return (r.stderr.strip() or r.stdout.strip() or "no image written").splitlines()[-1]
    if shutil.which("sips"):  # Retina-schermen leveren 2x; terug naar het juiste formaat
        subprocess.run(["sips", "-z", str(h), str(w), png], capture_output=True, timeout=30)
    return None


def fmt_tok(n):
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            v = n / div
            return (f"{v:.0f}" if v >= 1000 else f"{v:.1f}").rstrip("0").rstrip(".") + suf
    return str(int(n))

IDLE = cs.IDLE_SEC
W, H = 1080, 1920
ORANGE = "#FC4C02"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FONT_LINK = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
             'family=Archivo:wdth,wght@62..125,700..900&display=swap">')
DISPLAY = '"Archivo", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif'
PERIODS = [("last7", "Last 7 days", 7, "vs previous 7 days"),
           ("yesterday", "Yesterday", 1, "vs the day before"),
           ("today", "Today", 1, "vs yesterday")]
HOUSEKEEPING = ("mcp__ccd_turn__", "ToolSearch", "TodoWrite", "mcp__ccd_session")


# ---------------------------------------------------------------- data

def tool_category(name):
    if name.startswith(HOUSEKEEPING):
        return None
    if name == "Bash":
        return "Shell"
    if name in ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Glob", "Grep"):
        return "Files"
    if name.startswith("mcp__Claude_Browser") or name.startswith("mcp__claude-in-chrome") or name.startswith("mcp__computer-use"):
        return "Browser"
    if name in ("Agent", "Task"):
        return "Subagents"
    if name in ("WebSearch", "WebFetch"):
        return "Web"
    if name.startswith("mcp__"):
        return "Connectors"
    return "Other"


def model_label(mid):
    # claude-opus-5-5 -> Opus 5.5
    parts = mid.replace("claude-", "").split("-")
    if not parts:
        return mid
    fam = parts[0].capitalize()
    ver = ".".join(p for p in parts[1:3] if p.isdigit())
    return f"{fam} {ver}".strip()


def collect():
    events = []                 # (ts, sid, is_human, mode)
    msgs = {}                   # msg id -> dict
    tool_ids = {}               # tool_use id -> (ts, category)
    compacts, prs, subfiles = [], {}, {}
    cost_state = {}

    for path in glob.glob(os.path.join(cs.PROJECTS, "**", "*.jsonl"), recursive=True):
        sub = os.sep + "subagents" + os.sep in path
        first_ts = None
        try:
            fh = open(path, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if not any(k in line for k in ('"type":"assistant"', '"type":"user"', '"cost-state"',
                                               '"compact_boundary"', '"pr-link"')):
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                t, sid = d.get("type"), d.get("sessionId")
                if t == "cost-state":
                    old = cost_state.get(sid)
                    if old is None or (d.get("totalCostUSD") or 0) >= (old.get("totalCostUSD") or 0):
                        cost_state[sid] = d
                    continue
                ts = cs.parse_ts(d.get("timestamp"))
                if ts is None:
                    continue
                if t == "system" and d.get("subtype") == "compact_boundary":
                    compacts.append(ts)
                    continue
                if t == "pr-link":
                    prs[(d.get("prRepository"), d.get("prNumber"))] = ts
                    continue
                if t not in ("user", "assistant"):
                    continue
                if first_ts is None:
                    first_ts = ts
                if not sub and not d.get("isSidechain"):
                    human = t == "user" and cs.is_human_prompt(d)
                    events.append((ts, sid, human, d.get("permissionMode") if human else None))
                if t == "assistant":
                    m = d.get("message") or {}
                    for b in m.get("content") or []:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            cat = tool_category(b.get("name", ""))
                            if cat:
                                tool_ids[b.get("id") or id(b)] = (ts, cat)
                    u = m.get("usage") or {}
                    model = m.get("model") or ""
                    if not u or model == "<synthetic>":
                        continue
                    mid = m.get("id") or d.get("uuid")
                    rec = {"ts": ts, "sid": sid, "model": model,
                           "in": u.get("input_tokens") or 0, "out": u.get("output_tokens") or 0,
                           "cr": u.get("cache_read_input_tokens") or 0, "cc": u.get("cache_creation_input_tokens") or 0,
                           "think": (u.get("output_tokens_details") or {}).get("thinking_tokens") or 0}
                    old = msgs.get(mid)
                    if old is None or rec["out"] >= old["out"]:
                        msgs[mid] = rec
        if sub and first_ts:
            subfiles[path] = first_ts
    events.sort(key=lambda e: e[0])
    return {"events": events, "msgs": msgs, "tools": list(tool_ids.values()), "compacts": compacts,
            "prs": prs, "subfiles": subfiles, "cost": cost_state}


def aggregate(raw, start, end):
    """start/end: logische datums (inclusief)."""
    inr = lambda ts: start <= cs.logical_day(ts) <= end  # noqa: E731
    ev = [e for e in raw["events"] if inr(e[0])]
    msgs = [m for m in raw["msgs"].values() if inr(m["ts"])]
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]

    a = {"start": start, "end": end, "days": days}
    a["sessions"] = len({e[1] for e in ev})
    humans = [e for e in ev if e[2]]
    a["prompts"] = len(humans)
    modes = collections.Counter(e[3] for e in humans if e[3])
    a["auto_pct"] = round(100 * modes.get("auto", 0) / sum(modes.values())) if modes else 0

    # actieve tijd (globaal, parallel telt één keer), per uur en per dag
    active, hours = 0.0, [0.0] * 24
    per_day = collections.Counter()
    for (t1, *_), (t2, *_) in zip(ev, ev[1:]):
        g = (t2 - t1).total_seconds()
        if 0 < g <= IDLE:
            active += g
            hours[t1.hour] += g
            per_day[cs.logical_day(t1)] += g
    a["active"], a["hours"] = active, hours
    a["per_day"] = [per_day.get(d, 0) for d in days]
    a["active_days"] = sum(1 for v in a["per_day"] if v > 0)
    mins = [cs.minutes_in_day(e[0]) for e in ev]
    a["first"] = min(mins) if mins else None
    a["last"] = max(mins) if mins else None

    # per sessie: actieve tijd, segmenten, solo-runs
    by_s = collections.defaultdict(list)
    for e in ev:
        by_s[e[1]].append(e)
    longest, solo, segments = 0, 0, []
    for es in by_s.values():
        s_act = sum(g for g in ((b[0] - a_[0]).total_seconds() for a_, b in zip(es, es[1:])) if 0 < g <= IDLE)
        longest = max(longest, s_act)
        seg_start = es[0][0]
        for prev, cur in zip(es, es[1:]):
            if (cur[0] - prev[0]).total_seconds() > IDLE:
                segments.append((seg_start, prev[0]))
                seg_start = cur[0]
        segments.append((seg_start, es[-1][0]))
        # solo-run: van een prompt tot Claude stopt (volgende prompt of pauze > IDLE)
        for i, e in enumerate(es):
            if not e[2]:
                continue
            j, run_end = i, e[0]
            while j + 1 < len(es) and not es[j + 1][2] and (es[j + 1][0] - es[j][0]).total_seconds() <= IDLE:
                j += 1
                run_end = es[j][0]
            solo = max(solo, (run_end - e[0]).total_seconds())
    a["longest"], a["solo"] = longest, solo

    sweep = sorted([(s, 1) for s, e in segments if e > s] + [(e, -1) for s, e in segments if e > s])
    cur = par = 0
    for _, d in sweep:
        cur += d
        par = max(par, cur)
    a["parallel"] = par

    # tokens en modellen
    for k in ("in", "out", "cr", "cc", "think"):
        a[k] = sum(m[k] for m in msgs)
    a["tokens"] = a["in"] + a["out"] + a["cr"] + a["cc"]
    a["cache_pct"] = round(100 * a["cr"] / (a["cr"] + a["cc"] + a["in"])) if (a["cr"] + a["cc"] + a["in"]) else 0
    fam = collections.Counter()
    for m in msgs:
        fam[model_label(m["model"])] += m["out"]
    tot = sum(fam.values()) or 1
    a["models"] = [(k, v / tot) for k, v in fam.most_common()]

    # tools, subagents, compactions, PR's
    tools = collections.Counter(c for ts, c in raw["tools"] if inr(ts))
    a["tool_calls"] = sum(tools.values())
    a["tools"] = tools.most_common()
    a["subagents"] = sum(1 for ts in raw["subfiles"].values() if inr(ts))
    a["compacts"] = sum(1 for ts in raw["compacts"] if inr(ts))
    a["prs"] = sum(1 for ts in raw["prs"].values() if inr(ts))

    # kostenteller: kosten verdeeld naar rato van tokens in de periode; regels code per sessie in de periode
    sess_w = collections.Counter()
    sess_w_in = collections.Counter()
    for m in raw["msgs"].values():
        w = m["in"] + 5 * m["out"] + 0.1 * m["cr"] + 1.25 * m["cc"]
        sess_w[m["sid"]] += w
        if inr(m["ts"]):
            sess_w_in[m["sid"]] += w
    cost = added = removed = searches = 0.0
    for sid, c in raw["cost"].items():
        if not sess_w.get(sid) or not sess_w_in.get(sid):
            continue
        share = sess_w_in[sid] / sess_w[sid]
        cost += (c.get("totalCostUSD") or 0) * share
        added += (c.get("totalLinesAdded") or 0) * share
        removed += (c.get("totalLinesRemoved") or 0) * share
        for mu in (c.get("modelUsage") or {}).values():
            searches += (mu.get("webSearchRequests") or 0) * share
    a["cost"], a["added"], a["removed"], a["searches"] = cost, round(added), round(removed), round(searches)

    # effort: opaak maar stabiel, zoals Strava's relative effort
    a["effort"] = round(a["active"] / 3600 * 12 + a["out"] / 25000 + a["think"] / 25000 + a["tool_calls"] / 15)
    return a


def badges(a):
    b = []
    if a["first"] is not None and a["first"] < 6 * 60:
        b.append(("🌅", "5AM Club"))
    if a["last"] is not None and a["last"] >= 24 * 60:
        b.append(("🦉", "Night Owl"))
    if a["longest"] >= 6 * 3600:
        b.append(("🏔️", "Ultra"))
    elif a["longest"] >= 3 * 3600:
        b.append(("🏃", "Marathon"))
    if a["tokens"] >= 1e9:
        b.append(("💎", "1B Club"))
    elif a["tokens"] >= 1e8:
        b.append(("🔥", "100M Club"))
    if a["think"] >= 1e6:
        b.append(("🧠", "Big Brain"))
    if a["parallel"] >= 3:
        b.append(("🔀", "Multitasker"))
    if a["subagents"] >= 5:
        b.append(("🤝", "Team Lead"))
    if a["auto_pct"] >= 80:
        b.append(("🙌", "No Hands"))
    if a["prs"]:
        b.append(("🚢", "Shipped"))
    if a["active_days"] >= 5:
        b.append(("📆", "5-Day Streak" if a["active_days"] < 7 else "Perfect Week"))
    return b


# ---------------------------------------------------------------- formatting

def dur(sec):
    h, m = divmod(int(round(sec / 60)), 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def t12(m):
    if m is None:
        return "–"
    m %= 1440
    h, mi = divmod(m, 60)
    return f"{(h % 12) or 12}:{mi:02d}{'am' if h < 12 else 'pm'}"


def num(n):
    return f"{int(round(n)):,}".replace(",", ".")


def delta(cur, prev):
    if not prev:
        return ""
    p = round((cur - prev) / prev * 100)
    arrow = "▲" if p > 0 else "▼" if p < 0 else "•"
    cls = "up" if p > 0 else "down" if p < 0 else ""
    return f'<span class="delta {cls}">{arrow} {abs(p)}%</span>'


esc = html.escape

BASE_CSS = f"""
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{ width: {W}px; height: {H}px; overflow: hidden; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Helvetica Neue", Arial, sans-serif;
  background: #101010; color: #fff; -webkit-font-smoothing: antialiased; font-variant-numeric: tabular-nums; }}
.card {{ position: relative; width: 100%; height: 100%; padding: 110px 84px 96px; display: flex; flex-direction: column;
  background: radial-gradient(900px 640px at 112% -8%, rgba(252,76,2,.36), transparent 60%),
              radial-gradient(760px 560px at -22% 108%, rgba(252,76,2,.15), transparent 60%), #101010; }}
.top {{ display: flex; align-items: center; justify-content: space-between; }}
.brand {{ display: flex; align-items: center; gap: 14px; }}
.brand span {{ font-family: {DISPLAY}; font-weight: 900; font-stretch: 75%; letter-spacing: -.01em; transform: skewX(-8deg); display: inline-block; }}
.pill {{ border: 2px solid rgba(255,255,255,.18); border-radius: 999px; padding: 10px 22px; font-size: 24px; font-weight: 700; color: rgba(255,255,255,.8); }}
.kicker {{ margin-top: 70px; font-size: 28px; color: rgba(255,255,255,.6); font-weight: 600; }}
h1 {{ font-family: {DISPLAY}; font-stretch: 75%; font-size: 108px; line-height: .94; font-weight: 900; letter-spacing: -.02em; margin-top: 12px; }}
.k {{ font-size: 23px; text-transform: uppercase; letter-spacing: .12em; color: rgba(255,255,255,.55); font-weight: 700; }}
.v {{ font-family: {DISPLAY}; font-stretch: 80%; font-size: 84px; font-weight: 800; letter-spacing: -.02em; line-height: 1; margin-top: 10px; }}
.s {{ font-size: 23px; color: rgba(255,255,255,.5); margin-top: 8px; font-weight: 500; }}
.o {{ color: {ORANGE}; }}
.grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 52px 40px; }}
.rule {{ border-top: 2px solid rgba(255,255,255,.12); }}
.delta {{ font-size: 26px; font-weight: 700; color: rgba(255,255,255,.5); margin-left: 10px; letter-spacing: 0; vertical-align: middle; }}
.delta.up {{ color: #4cc47c; }} .delta.down {{ color: #ff7a6b; }}
.badges {{ display: flex; flex-wrap: wrap; gap: 14px; }}
.badge {{ display: flex; align-items: center; gap: 10px; padding: 14px 22px; border-radius: 999px; background: rgba(252,76,2,.14);
  border: 2px solid rgba(252,76,2,.45); font-size: 24px; font-weight: 800; }}
.foot {{ margin-top: auto; display: flex; justify-content: space-between; font-size: 22px; color: rgba(255,255,255,.4); font-weight: 600; }}
"""

BRAND = "worklaude"
TAGLINE = "Your Claude workout tracker"
MARK_PATH = ("M50 23 A36 36 0 1 1 49.99 23 Z "
             "M24 59 L33 47 L40 47 L31 59 L40 71 L33 71 Z "
             "M51 47 L57 47 L49 71 L43 71 Z "
             "M76 59 L67 71 L60 71 L69 59 L60 47 L67 47 Z")


def mark(fill, size):
    """Het worklaude-logo: volle stopwatch met </> uitgesneden, één kleur."""
    return (f'<svg viewBox="0 0 100 100" width="{size}" height="{size}" aria-hidden="true">'
            f'<path fill-rule="evenodd" d="{MARK_PATH}" fill="{fill}"/>'
            f'<rect x="35" y="11" width="30" height="9" rx="3" fill="{fill}"/>'
            f'<rect x="44.5" y="18" width="11" height="7" fill="{fill}"/><rect x="69.7" y="23.9" width="12" height="9" rx="2" transform="rotate(-50 75.7 28.4)" fill="{fill}"/></svg>')


def lockup(mark_px, text_px, color="#fff", fill=ORANGE):
    return (f'<div class="brand">{mark(fill, mark_px)}'
            f'<span style="font-size:{text_px}px;color:{color}">{BRAND}</span></div>')


def date_label(a):
    s, e = a["start"], a["end"]
    if s == e:
        return f"{DAYS_EN[s.weekday()]} {s.day} {MONTHS[s.month - 1]} {s.year}"
    if s.month == e.month:
        return f"{s.day} – {e.day} {MONTHS[e.month - 1]} {e.year}"
    return f"{s.day} {MONTHS[s.month - 1]} – {e.day} {MONTHS[e.month - 1]} {e.year}"


def frame(idx, a, title, body, handle):
    return f"""<!doctype html><html><head><meta charset="utf-8">{FONT_LINK}<style>{BASE_CSS}</style></head><body><div class="card">
<div class="top">{lockup(52, 46)}<div class="pill">{esc(a["label"])}</div></div>
<div class="kicker">{esc(date_label(a))}</div>
<h1>{title}</h1>
{body}
<div class="foot"><span>{BRAND} · {TAGLINE}</span><span>{esc(handle)} {idx}/3</span></div>
</div></body></html>"""


def card_summary(a, p, handle):
    novels = a["out"] * 0.75 / 90000
    # kleine hoeveelheden: pagina's (± 300 woorden) in plaats van romans (± 90.000 woorden)
    if novels >= 1:
        text_n, text_unit = f"{novels:.0f}", "novels'"
    else:
        pages = max(1, round(a["out"] * 0.75 / 300))
        text_n, text_unit = str(pages), "pages'" if pages != 1 else "a page's"
    d = delta(a["tokens"], p["tokens"])
    vs_html = f'{d}<span style="margin-left:12px">{esc(a["vs"])}</span>' if d else "&nbsp;"
    # route: actieve tijd per dag x uur
    w, h = W - 168, 200
    series = a["route"]
    one_day = len(a["days"]) == 1
    k = 1 if one_day else 3
    sm = [sum(series[max(0, i - k):i + k + 1]) / len(series[max(0, i - k):i + k + 1]) for i in range(len(series))]
    mx = max(sm) or 1
    xy = [(i / (len(sm) - 1) * w, h - 6 - v / mx * (h - 20)) for i, v in enumerate(sm)]
    line = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    if one_day:
        # de dag loopt van 04:00 tot 04:00
        cols = 4
        labels = "".join(f'<text x="{i / 4 * w:.0f}" y="{h + 34}" text-anchor="{"start" if i == 0 else "middle"}">'
                         f'{(4 + i * 6) % 24:02d}:00</text>' for i in range(4))
    else:
        cols = 7
        labels = "".join(f'<text x="{(i + .5) / 7 * w:.0f}" y="{h + 34}" text-anchor="middle">{"MTWTFSS"[d.weekday()]}</text>'
                         for i, d in enumerate(a["days"]))
    sessions_sub = "&nbsp;" if one_day else f'{a["active_days"]} of 7 days'
    prompts_sub = "&nbsp;" if one_day else f'{round(a["prompts"] / max(a["active_days"], 1))} per active day'
    body = f"""
<div style="margin-top:56px"><div class="k">Tokens burned</div>
  <div class="v o" style="font-size:210px;letter-spacing:-.05em;line-height:.92;margin-top:14px">{fmt_tok(a["tokens"])}</div>
  <div class="s" style="font-size:26px">{vs_html}</div></div>
<div style="margin-top:44px"><svg width="{w}" height="{h + 44}" viewBox="0 0 {w} {h + 44}" style="overflow:visible">
  <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ORANGE}" stop-opacity=".45"/><stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/></linearGradient></defs>
  {"".join(f'<line x1="{i / cols * w:.0f}" x2="{i / cols * w:.0f}" y1="0" y2="{h}" stroke="rgba(255,255,255,.07)" stroke-width="2"/>' for i in range(1, cols))}
  <path d="{line} L{w},{h} L0,{h} Z" fill="url(#g)"/><path d="{line}" fill="none" stroke="{ORANGE}" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"/>
  <g fill="rgba(255,255,255,.45)" font-size="22" font-weight="700">{labels}</g></svg></div>
<div class="grid" style="margin-top:64px">
  <div><div class="k">Active time</div><div class="v">{dur(a["active"])}</div><div class="s">{delta(a["active"], p["active"]) or "&nbsp;"}</div></div>
  <div><div class="k">Sessions</div><div class="v">{a["sessions"]}</div><div class="s">{sessions_sub}</div></div>
  <div><div class="k">Prompts</div><div class="v">{a["prompts"]}</div><div class="s">{prompts_sub}</div></div>
  <div><div class="k">Effort</div><div class="v o">{a["effort"]}</div><div class="s">{delta(a["effort"], p["effort"]) or "&nbsp;"}</div></div>
</div>
<div class="rule" style="margin-top:60px;padding-top:40px;display:flex;align-items:baseline;gap:18px">
  <div class="v" style="font-size:64px">≈ {text_n}</div><div class="s" style="font-size:28px;margin:0">{text_unit} worth of text written by Claude<br>({fmt_tok(a["out"])} output tokens)</div>
</div>"""
    return frame(1, a, "Your Claude<br>workout.", body, handle)


def card_clock(a, handle):
    size, cx, cy = 700, 350, 350
    r0, r1 = 168, 282
    mx = max(a["hours"]) or 1
    bars = []
    for hr, v in enumerate(a["hours"]):
        ang = (hr / 24) * 2 * math.pi - math.pi / 2 + (math.pi / 24)
        L = r0 + 8 + (v / mx) * (r1 - r0 - 8) if v else r0 + 6
        x0, y0 = cx + r0 * math.cos(ang), cy + r0 * math.sin(ang)
        x1, y1 = cx + L * math.cos(ang), cy + L * math.sin(ang)
        op = 1 if v else .18
        bars.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{ORANGE}" stroke-opacity="{op}" stroke-width="30" stroke-linecap="round"/>')
    ticks = []
    for hr, lab in ((0, "00"), (6, "06"), (12, "12"), (18, "18")):
        ang = (hr / 24) * 2 * math.pi - math.pi / 2
        x, y = cx + (r1 + 50) * math.cos(ang), cy + (r1 + 50) * math.sin(ang)
        ticks.append(f'<text x="{x:.0f}" y="{y + 10:.0f}" text-anchor="middle">{lab}</text>')

    def marker(m, label):
        if m is None:
            return ""
        hh = (m % 1440) / 60
        ang = hh / 24 * 2 * math.pi - math.pi / 2
        x0, y0 = cx + (r0 - 26) * math.cos(ang), cy + (r0 - 26) * math.sin(ang)
        x1, y1 = cx + (r0 - 8) * math.cos(ang), cy + (r0 - 8) * math.sin(ang)
        return (f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="#fff" stroke-width="5" stroke-linecap="round"/>'
                f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="8" fill="#fff"/>')
    busiest = max(range(24), key=lambda i: a["hours"][i])
    bl = badges(a)
    badge_html = "".join(f'<div class="badge"><span>{e}</span>{esc(n)}</div>' for e, n in bl) or '<div class="s">No badges yet</div>'
    body = f"""
<div style="margin-top:34px;display:flex;justify-content:center">
<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" style="overflow:visible">
  <circle cx="{cx}" cy="{cy}" r="{r1 + 20}" fill="none" stroke="rgba(255,255,255,.08)" stroke-width="2"/><circle cx="{cx}" cy="{cy}" r="{r0 - 17}" fill="none" stroke="rgba(255,255,255,.12)" stroke-width="2"/>
  {"".join(bars)}
  <g fill="rgba(255,255,255,.5)" font-size="28" font-weight="800">{"".join(ticks)}</g>
  {marker(a["first"], "first")}{marker(a["last"], "last")}
  <text x="{cx}" y="{cy - 6}" text-anchor="middle" fill="#fff" font-size="64" font-weight="900" letter-spacing="-2">{dur(a["active"]).replace(" 00m", "h").replace("h ", "h")}</text>
  <text x="{cx}" y="{cy + 38}" text-anchor="middle" fill="rgba(255,255,255,.5)" font-size="22" font-weight="700" letter-spacing="3">ACTIVE</text>
</svg></div>
<div class="grid" style="margin-top:30px;gap:40px 40px">
  <div><div class="k">Earliest session</div><div class="v">{t12(a["first"])}</div></div>
  <div><div class="k">Latest session</div><div class="v">{t12(a["last"])}</div></div>
  <div><div class="k">Peak hour</div><div class="v o">{t12(busiest * 60).replace(":00", "")}</div><div class="s">{dur(a["hours"][busiest])} in that hour</div></div>
  <div><div class="k">Longest session</div><div class="v">{dur(a["longest"])}</div></div>
</div>
<div class="rule" style="margin-top:44px;padding-top:34px"><div class="k" style="margin-bottom:20px">Badges earned</div><div class="badges">{badge_html}</div></div>"""
    return frame(2, a, "When you<br>trained.", body, handle)


def card_gear(a, handle):
    top = a["models"][0][0] if a["models"] else "–"
    mix = "".join(
        f'<div style="flex:{max(share, .02):.3f};background:{ORANGE};opacity:{1 - i * .28:.2f};border-radius:6px"></div>'
        for i, (_, share) in enumerate(a["models"][:3]))
    mix_lbl = "".join(f'<span><b>{esc(n)}</b> {share * 100:.0f}%</span>' for n, share in a["models"][:3])
    tools_top = ", ".join(f"{n} {c / max(a['tool_calls'], 1) * 100:.0f}%" for n, c in a["tools"][:2])
    lines = (f'<div class="v"><span style="color:#4cc47c">+{num(a["added"])}</span></div><div class="s">−{num(a["removed"])} lines removed</div>'
             if a["added"] or a["removed"] else '<div class="v">–</div>')
    body = f"""
<div class="rule" style="margin-top:56px;padding-top:40px;border-top:0">
  <div class="k">Gear</div>
  <div class="v o" style="font-size:120px;letter-spacing:-.045em">{esc(top)}</div>
  <div style="display:flex;gap:6px;height:22px;margin-top:28px">{mix}</div>
  <div class="s" style="display:flex;gap:30px;margin-top:14px;font-size:24px">{mix_lbl}</div>
</div>
<div class="grid" style="margin-top:64px">
  <div><div class="k">Longest solo run</div><div class="v">{dur(a["solo"])}</div><div class="s">Claude working on one prompt</div></div>
  <div><div class="k">Tool calls</div><div class="v">{num(a["tool_calls"])}</div><div class="s">{round(a["tool_calls"] / max(a["prompts"], 1))} per prompt · {esc(tools_top)}</div></div>
  <div><div class="k">Lines shipped</div>{lines}</div>
  <div><div class="k">Thinking</div><div class="v">{fmt_tok(a["think"])}</div><div class="s">tokens of reasoning</div></div>
  <div><div class="k">Subagents</div><div class="v">{a["subagents"]}</div><div class="s">max {a["parallel"]} sessions at once</div></div>
  <div><div class="k">Cache hit</div><div class="v">{a["cache_pct"]}%</div><div class="s">{a["compacts"]} context resets</div></div>
</div>
<div class="rule" style="margin-top:60px;padding-top:40px;display:flex;justify-content:space-between;align-items:flex-end">
  <div><div class="k">API value</div><div class="v o">≈ ${a["cost"]:,.0f}</div><div class="s">at API prices</div></div>
  <div style="text-align:right"><div class="k">Auto mode</div><div class="v">{a["auto_pct"]}%</div><div class="s">of prompts hands-off</div></div>
</div>"""
    return frame(3, a, "Records<br>&amp; gear.", body, handle)


# ---------------------------------------------------------------- main

def route_series(raw, a):
    """Actieve seconden per uur over de 7 dagen (168 punten), voor de lijn op kaart 1."""
    idx = {d: i for i, d in enumerate(a["days"])}
    series = [0.0] * (24 * len(a["days"]))
    ev = [e for e in raw["events"] if cs.logical_day(e[0]) in idx]
    for (t1, *_), (t2, *_) in zip(ev, ev[1:]):
        g = (t2 - t1).total_seconds()
        if 0 < g <= IDLE:
            shifted = t1 - cs.DAY_SHIFT
            series[idx[cs.logical_day(t1)] * 24 + shifted.hour] += g
    return series


# ---------------------------------------------------------------- stickers (transparant)

STICKER_CSS = f"""
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{ background: transparent; overflow: hidden; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Helvetica Neue", Arial, sans-serif;
  color: #fff; -webkit-font-smoothing: antialiased; font-variant-numeric: tabular-nums;
  display: flex; align-items: center; justify-content: center; }}
.st {{ display: flex; flex-direction: column; align-items: center; text-align: center;
  text-shadow: 0 2px 4px rgba(0,0,0,.28), 0 4px 22px rgba(0,0,0,.22); }}
.k {{ font-size: 30px; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; opacity: .92; }}
.v {{ font-size: 124px; font-weight: 900; letter-spacing: -.04em; line-height: 1; margin-top: 6px; }}
.brand {{ display: flex; align-items: center; gap: 12px; }}
.brand span {{ font-family: {DISPLAY}; font-weight: 900; font-stretch: 75%; letter-spacing: -.01em; transform: skewX(-8deg); display: inline-block; }}
.v {{ font-family: {DISPLAY}; font-stretch: 80%; }}
.sub {{ font-size: 28px; font-weight: 700; opacity: .85; margin-top: 18px; }}
svg.shadow {{ filter: drop-shadow(0 3px 8px rgba(0,0,0,.3)); overflow: visible; }}
"""


def sticker_page(body, w, h):
    return (f'<!doctype html><html><head><meta charset="utf-8">{FONT_LINK}<style>{STICKER_CSS}'
            f'html,body{{width:{w}px;height:{h}px}}</style></head><body>{body}</body></html>')


def week_label(a):
    return f"{a['label']} · {date_label(a)}"


def sticker_stack(a):
    rows = [("Tokens burned", fmt_tok(a["tokens"])), ("Active time", dur(a["active"])), ("Sessions", str(a["sessions"]))]
    items = "".join(f'<div style="margin-top:{40 if i else 34}px"><div class="k">{k}</div><div class="v">{esc(v)}</div></div>'
                    for i, (k, v) in enumerate(rows))
    body = f'<div class="st">{lockup(46, 40)}{items}<div class="sub">{esc(week_label(a))}</div></div>'
    return sticker_page(body, 1080, 1080)


def sticker_clock(a):
    size, c = 640, 320
    r0, r1 = 150, 300
    mx = max(a["hours"]) or 1
    bars = []
    for hr, v in enumerate(a["hours"]):
        ang = (hr / 24) * 2 * math.pi - math.pi / 2 + math.pi / 24
        L = r0 + 8 + (v / mx) * (r1 - r0 - 8) if v else r0 + 4
        x0, y0 = c + r0 * math.cos(ang), c + r0 * math.sin(ang)
        x1, y1 = c + L * math.cos(ang), c + L * math.sin(ang)
        col, op = (ORANGE, 1) if v else ("#fff", .55)
        bars.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{col}" stroke-opacity="{op}" '
                    f'stroke-width="{28 if v else 10}" stroke-linecap="round"/>')
    t = dur(a["active"]).replace(" ", "")
    body = f"""<div class="st">{lockup(46, 40)}
<svg class="shadow" width="{size}" height="{size}" viewBox="0 0 {size} {size}" style="margin-top:26px">{"".join(bars)}
  <text x="{c}" y="{c + 4}" text-anchor="middle" fill="#fff" font-size="76" font-weight="900" letter-spacing="-2">{t}</text>
  <text x="{c}" y="{c + 48}" text-anchor="middle" fill="#fff" font-size="24" font-weight="800" letter-spacing="4">ACTIVE</text></svg>
<div style="display:flex;gap:90px;margin-top:26px">
  <div><div class="k">Earliest</div><div class="v" style="font-size:84px">{t12(a["first"])}</div></div>
  <div><div class="k">Latest</div><div class="v" style="font-size:84px">{t12(a["last"])}</div></div>
</div></div>"""
    return sticker_page(body, 1080, 1080)


def sticker_route(a):
    w, h = 900, 190
    series = a["route"]
    k = 1 if len(a["days"]) == 1 else 3
    sm = [sum(series[max(0, i - k):i + k + 1]) / len(series[max(0, i - k):i + k + 1]) for i in range(len(series))]
    mx = max(sm) or 1
    xy = [(i / (len(sm) - 1) * w, h - 8 - v / mx * (h - 24)) for i, v in enumerate(sm)]
    line = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    top = a["models"][0][0] if a["models"] else "–"
    cols = [("Gear", top), ("Tool calls", num(a["tool_calls"])), ("Lines", "+" + num(a["added"]))]
    row = "".join(f'<div style="flex:1"><div class="k" style="font-size:26px">{k}</div>'
                  f'<div class="v" style="font-size:72px">{esc(v)}</div></div>' for k, v in cols)
    body = f"""<div class="st" style="width:{w}px">{lockup(46, 40)}
<svg class="shadow" width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="margin-top:30px">
  <path d="{line}" fill="none" stroke="{ORANGE}" stroke-width="9" stroke-linejoin="round" stroke-linecap="round"/></svg>
<div style="display:flex;width:100%;margin-top:34px">{row}</div>
<div class="sub">{esc(week_label(a))} · {fmt_tok(a["tokens"])} tokens</div></div>"""
    return sticker_page(body, 1080, 760)


RENDER_ERRORS = []


def render(pages, out_dir, open_after):
    """pages: (naam, html, breedte, hoogte, transparant). Eerst Chrome, anders WebKit (macOS)."""
    chrome = find_chrome()
    paths = []
    for name, page, w, h, transparent in pages:
        hp = os.path.join(out_dir, name + ".html")
        with open(hp, "w", encoding="utf-8") as f:
            f.write(page)
        png = os.path.join(out_dir, name + ".png")
        if os.path.exists(png):
            os.remove(png)  # geen oude afbeelding laten staan als het renderen nu mislukt
        err = render_chrome(chrome, hp, png, w, h, transparent) if chrome else "no Chrome, Edge or Brave found"
        if err:
            err2 = render_webkit(hp, png, w, h, transparent)
            if err2:
                RENDER_ERRORS.append(f"{name}: {err} / WebKit: {err2}")
        if transparent and os.path.exists(png):
            trim_transparent(png)
        paths.append(png if os.path.exists(png) else hp)
    if open_after and sys.platform == "darwin":
        subprocess.run(["open"] + paths, check=False)
    return paths


def trim_transparent(path, pad=28):
    """Snijdt lege transparante rand weg (alleen als Pillow aanwezig is; anders blijft het canvas)."""
    try:
        from PIL import Image
    except ImportError:
        return
    im = Image.open(path)
    box = im.getchannel("A").getbbox() if im.mode == "RGBA" else None
    if box:
        l, t, r, b = box
        im.crop((max(0, l - pad), max(0, t - pad), min(im.width, r + pad), min(im.height, b + pad))).save(path)


ARTIFACT_URL = re.compile(r"https://claude\.ai/(code/)?artifact/[A-Za-z0-9-]+")
HANDLE_RE = re.compile(r"@?[A-Za-z0-9._]{1,30}")


def handle_arg(value):
    """Alleen een gewone Instagram-handle: letters, cijfers, punt en underscore."""
    value = value.strip()
    if value and not HANDLE_RE.fullmatch(value):
        raise argparse.ArgumentTypeError("use only letters, digits, dots and underscores, e.g. @yourname")
    return value


def copy_png_to_clipboard(path):
    """macOS: zet de PNG op het klembord. Met Universeel klembord plak je hem zo op je iPhone in een story."""
    if sys.platform != "darwin" or not path.endswith(".png"):
        return False
    # het pad gaat als argument mee en wordt nooit in de AppleScript-tekst geplakt
    script = ["on run argv", "set the clipboard to (read (POSIX file (item 1 of argv)) as «class PNGf»)", "end run"]
    cmd = ["osascript"] + [part for line in script for part in ("-e", line)] + [os.path.abspath(path)]
    return subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def period_window(key, today):
    if key == "last7":
        # 7 volle dagen t/m gisteren: vandaag is nog bezig en heeft zijn eigen tabblad,
        # en zo vergelijk je 7 volle dagen met 7 volle dagen
        return today - dt.timedelta(days=7), today - dt.timedelta(days=1), 7
    if key == "yesterday":
        y = today - dt.timedelta(days=1)
        return y, y, 1
    return today, today, 1


def main():
    ap = argparse.ArgumentParser(description="worklaude: story-kaarten en stickers van je Claude-workouts")
    ap.add_argument("--period", choices=["all"] + [k for k, *_ in PERIODS], default="all",
                    help="all = vandaag, gisteren en afgelopen 7 dagen")
    ap.add_argument("--handle", default="", type=handle_arg, help="je Instagram-handle, bv. @jouwnaam")
    ap.add_argument("--out-dir", default=os.path.join(cs.OUT_DIR, "workout"))
    ap.add_argument("--only", choices=["cards", "stickers", "all"], default="all")
    ap.add_argument("--copy", type=int, choices=[1, 2, 3], help="zet sticker 1, 2 of 3 (afgelopen 7 dagen) op het klembord")
    ap.add_argument("--gallery", action="store_true", help="schrijf ook index.html met Copy/Save-knoppen (voor een artefact)")
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--remember-url", metavar="URL",
                    help="onthoud het artefact, zodat /worklaude:workout en de Update-knop hetzelfde artefact bijwerken")
    args = ap.parse_args()

    url_file = os.path.join(cs.OUT_DIR, "workout", "artifact-url.txt")
    if args.remember_url:
        url = args.remember_url.strip()
        if not ARTIFACT_URL.fullmatch(url):
            print(f"ERROR: not a claude.ai artifact link: {url}")
            return
        os.makedirs(os.path.dirname(url_file), exist_ok=True)
        with open(url_file, "w", encoding="utf-8") as f:
            f.write(url + "\n")
        print(f"Remembered: {url}")
        return

    raw = collect()
    today = cs.logical_day(dt.datetime.now().astimezone())
    os.makedirs(args.out_dir, exist_ok=True)

    done = []
    all_paths = []
    for key, label, n, vs in PERIODS:
        if args.period not in ("all", key):
            continue
        start_d, end_d, n = period_window(key, today)
        a = aggregate(raw, start_d, end_d)
        p = aggregate(raw, start_d - dt.timedelta(days=n), start_d - dt.timedelta(days=1))
        if not a["sessions"]:
            print(f"{label}: geen sessies, overgeslagen")
            continue
        a["label"], a["vs"] = label, vs
        a["route"] = route_series(raw, a)

        pages = []
        if args.only in ("cards", "all"):
            pages += [(f"{key}-1-summary", card_summary(a, p, args.handle), W, H, False),
                      (f"{key}-2-when", card_clock(a, args.handle), W, H, False),
                      (f"{key}-3-records", card_gear(a, args.handle), W, H, False)]
        if args.only in ("stickers", "all") or args.copy:
            pages += [(f"{key}-sticker-1-stats", sticker_stack(a), 1080, 1080, True),
                      (f"{key}-sticker-2-clock", sticker_clock(a), 1080, 1080, True),
                      (f"{key}-sticker-3-route", sticker_route(a), 1080, 760, True)]
        paths = render(pages, args.out_dir, False)
        all_paths += paths
        done.append((key, label, a, paths))

        print(f"{label} ({date_label(a)}): {fmt_tok(a['tokens'])} tokens · {dur(a['active'])} actief · "
              f"{a['sessions']} sessies · {a['prompts']} prompts · {t12(a['first'])}–{t12(a['last'])} · "
              f"gear {a['models'][0][0] if a['models'] else '–'} · ≈${a['cost']:.0f}")
        print("  Badges: " + (", ".join(n for _, n in badges(a)) or "–"))

    pngs = [x for x in all_paths if x.endswith(".png")]
    if done and not pngs:
        print("\nERROR: no images could be created.")
        print("worklaude needs Google Chrome (or Edge/Brave), or macOS to render the cards.")
        print("Fix: install Google Chrome from https://www.google.com/chrome/ and run /worklaude:workout again.")
        for e in RENDER_ERRORS[:3]:
            print("  detail:", e)
        return
    if RENDER_ERRORS:
        print(f"Warning: {len(RENDER_ERRORS)} image(s) could not be created; first: {RENDER_ERRORS[0]}")
    if args.gallery and done:
        from gallery import gallery_html
        sections = []
        for key, label, a, paths in done:
            base = {os.path.basename(x) for x in paths if x.endswith(".png")}
            cards = [(f"{key}-{f}", l) for f, l in (("1-summary.png", "Summary"), ("2-when.png", "When you trained"),
                                                     ("3-records.png", "Records & gear")) if f"{key}-{f}" in base]
            stickers = [(f"{key}-{f}", l) for f, l in (("sticker-1-stats.png", "Stats"), ("sticker-2-clock.png", "Clock"),
                                                        ("sticker-3-route.png", "Route")) if f"{key}-{f}" in base]
            if cards or stickers:
                sections.append({"key": key, "label": label, "date": date_label(a),
                                 "tokens": fmt_tok(a["tokens"]), "cards": cards, "stickers": stickers})
        gp = os.path.join(args.out_dir, "index.html")
        now = dt.datetime.now()
        script = os.path.abspath(__file__)
        if script.startswith(cs.HOME + os.sep):
            script = "~" + script[len(cs.HOME):]
        with open(gp, "w", encoding="utf-8") as f:
            f.write(gallery_html(sections, made=f"{now:%a} {now.day} {now:%b}, {now:%H:%M}",
                                 script=script, handle=args.handle))
        print(gp)
        all_paths.append(gp)
        try:
            with open(url_file, encoding="utf-8") as f:
                known = f.read().strip()
            if ARTIFACT_URL.fullmatch(known):
                print(f"Existing page: {known}")
            elif known:
                print("Warning: the remembered page link is not a claude.ai artifact link; a new page will be made.")
        except OSError:
            pass
    else:
        for pth in all_paths:
            print(pth)

    if args.open and sys.platform == "darwin" and all_paths:
        target = [x for x in all_paths if x.endswith("index.html")] or all_paths
        subprocess.run(["open"] + target, check=False)
    if args.copy and done:
        key = done[0][0]
        sticker = [x for x in all_paths if os.path.basename(x).startswith(f"{key}-sticker-{args.copy}-")]
        if sticker and copy_png_to_clipboard(sticker[0]):
            print(f"Sticker {args.copy} ({done[0][1]}) staat op je klembord: plak hem in een Instagram-story.")


if __name__ == "__main__":
    main()
