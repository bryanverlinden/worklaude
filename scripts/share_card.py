#!/usr/bin/env python3
"""Deelbare Strava-achtige kaart (PNG) van je Claude-week.

Voorbeelden:
  python3 share_card.py --open
  python3 share_card.py --earliest 5:13am --latest 10:47pm --api-factor 2 --open
  python3 share_card.py --format story --period all
"""
import argparse
import datetime as dt
import html
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claude_stats as cs  # noqa: E402

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
]
SIZES = {"post": (1080, 1350), "story": (1080, 1920), "square": (1080, 1080)}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fmt12(m):
    if m is None:
        return "–"
    m %= 1440
    h, mi = divmod(m, 60)
    suffix = "am" if h < 12 else "pm"
    return f"{(h % 12) or 12}:{mi:02d}{suffix}"


def fmt_dur_en(sec):
    h, m = divmod(int(sec) // 60, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def fmt_tok(n):
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            v = n / div
            return (f"{v:.0f}" if v >= 1000 else f"{v:.1f}").rstrip("0").rstrip(".") + suf
    return str(int(n))


def gather(data, period, weeks_back):
    today = cs.logical_day(dt.datetime.now().astimezone())
    if period == "week":
        start = today - dt.timedelta(days=today.weekday()) - dt.timedelta(weeks=weeks_back)
        end = start + dt.timedelta(days=6)
    else:
        keys = sorted(data["days"])
        start = dt.date.fromisoformat(keys[0]) if keys else today
        end = today
    sess, tokens, cost, first, last = set(), 0, 0.0, None, None
    daily = []
    d = start
    while d <= end:
        v = data["days"].get(d.isoformat())
        daily.append((d, v))
        if v:
            sess.update(v["sessions"])
            tokens += v["in"] + v["out"] + v["cr"] + v["cc"]
            cost += v["cost"]
            if v["first"] is not None and v["active"] > 0:
                first = v["first"] if first is None else min(first, v["first"])
            if v["last"] is not None:
                last = v["last"] if last is None else max(last, v["last"])
        d += dt.timedelta(days=1)
    in_range = [s for s in data["sessions"] if start <= dt.date.fromisoformat(s["day"]) <= end]
    longest = max((s["active"] for s in in_range), default=0)
    # langste reeks aaneengesloten actieve dagen binnen de periode
    best = run = 0
    for _, v in daily:
        run = run + 1 if v and v["active"] > 0 else 0
        best = max(best, run)
    return {
        "start": start, "end": end, "sessions": len(sess), "tokens": tokens, "cost": cost,
        "first": first, "last": last, "longest": longest, "streak": best, "daily": daily,
    }


def route_path(daily, w, h):
    """Strava-'route': actieve minuten per uur over de hele periode, als vloeiende lijn."""
    pts = []
    for _, v in daily:
        pts.extend(v["hours"] if v else [0] * 24)
    # dag-shift: uur-arrays staan op klokuur; voor de vorm maakt dat niet uit
    if not pts or max(pts) == 0:
        return "", ""
    # glad maken met een eenvoudig voortschrijdend gemiddelde
    k = 3
    sm = [sum(pts[max(0, i - k):i + k + 1]) / len(pts[max(0, i - k):i + k + 1]) for i in range(len(pts))]
    mx = max(sm)
    n = len(sm)
    xy = [(i / (n - 1) * w, h - 6 - (v / mx) * (h - 16)) for i, v in enumerate(sm)]
    line = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    area = line + f" L{w:.1f},{h} L0,{h} Z"
    return line, area


def card_html(st, args, size):
    W, H = size
    period_label = "This week" if args.period == "week" else "All time"
    if args.period == "week" and args.weeks_back:
        period_label = "Last week" if args.weeks_back == 1 else f"{args.weeks_back} weeks ago"
    s, e = st["start"], st["end"]
    date_label = (f"{s.day} {MONTHS[s.month - 1]} – {e.day} {MONTHS[e.month - 1]} {e.year}")
    week_no = s.isocalendar()[1]
    kicker = f"Week {week_no} · {date_label}" if args.period == "week" else f"Since {s.day} {MONTHS[s.month - 1]} {s.year}"

    api = st["cost"] * args.api_factor
    api_note = "Claude Code + Chat, estimated" if args.api_factor != 1 else "at API prices"
    longest_label = "Longest session"
    longest_val = fmt_dur_en(st["longest"])
    if args.longest_label:
        longest_label = args.longest_label

    stats = [
        ("Total sessions", str(st["sessions"])),
        (longest_label, longest_val),
        ("Earliest session", args.earliest or fmt12(st["first"])),
        ("Latest session", args.latest or fmt12(st["last"])),
    ]

    route_w, route_h = W - 2 * 84, 110 if H < 1500 else 220
    line, area = route_path(st["daily"], route_w, route_h)

    bars = ""
    if args.period == "week":
        mx = max([(v["active"] if v else 0) for _, v in st["daily"]] + [1])
        for d, v in st["daily"]:
            a = v["active"] if v else 0
            hpx = max(6, a / mx * 70) if a else 6
            bars += (f'<div class="bar"><i style="height:{hpx:.0f}px;{"" if a else "opacity:.18"}"></i>'
                     f'<span>{"MTWTFSS"[d.weekday()]}</span></div>')

    esc = html.escape
    grid = "".join(f'<div class="stat"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div></div>' for k, v in stats)
    tall = H >= 1500
    return f"""<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,700..900&display=swap"><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: {W}px; height: {H}px; overflow: hidden; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Helvetica Neue", Arial, sans-serif;
    background: #101010; color: #fff; -webkit-font-smoothing: antialiased;
    font-variant-numeric: tabular-nums;
  }}
  .card {{
    position: relative; width: 100%; height: 100%; padding: {120 if tall else 68}px 84px {110 if tall else 58}px;
    display: flex; flex-direction: column;
    background:
      radial-gradient(900px 600px at 110% -10%, rgba(252,76,2,.38), transparent 60%),
      radial-gradient(700px 500px at -20% 110%, rgba(252,76,2,.16), transparent 60%),
      #101010;
  }}
  .top {{ display: flex; align-items: center; justify-content: space-between; }}
  .brand {{ display: flex; align-items: center; gap: 12px; color: #fff; font-family: "Archivo", -apple-system, sans-serif; font-weight: 900; font-stretch: 75%; font-size: 44px; letter-spacing: -.01em; }}
  .brand span {{ transform: skewX(-8deg); display: inline-block; }}
  .brand svg {{ width: 34px; height: 34px; }}
  .pill {{ border: 2px solid rgba(255,255,255,.18); border-radius: 999px; padding: 10px 22px; font-size: 24px; font-weight: 700; color: rgba(255,255,255,.8); }}
  .kicker {{ margin-top: {80 if tall else 40}px; font-size: 28px; color: rgba(255,255,255,.6); font-weight: 600; }}
  h1 {{ font-size: {104 if tall else 80}px; line-height: .98; font-weight: 900; letter-spacing: -.035em; margin-top: 14px; }}
  .hero {{ margin-top: {70 if tall else 34}px; }}
  .k {{ font-size: 24px; text-transform: uppercase; letter-spacing: .12em; color: rgba(255,255,255,.55); font-weight: 700; }}
  .hero .v {{ font-size: {200 if tall else 150}px; line-height: .95; font-weight: 900; letter-spacing: -.045em; color: #FC4C02; margin-top: 10px; }}
  .route {{ margin-top: {50 if tall else 16}px; }}
  .route svg {{ display: block; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: {58 if tall else 30}px 40px; margin-top: {60 if tall else 28}px; }}
  .stat .v {{ font-size: {84 if tall else 66}px; font-weight: 800; letter-spacing: -.03em; line-height: 1; margin-top: 10px; }}
  .api {{ margin-top: {60 if tall else 32}px; padding-top: {44 if tall else 26}px; border-top: 2px solid rgba(255,255,255,.12);
          display: flex; align-items: flex-end; justify-content: space-between; gap: 30px; }}
  .api .v {{ font-size: {84 if tall else 66}px; font-weight: 800; letter-spacing: -.03em; line-height: 1; margin-top: 10px; }}
  .api .note {{ font-size: 22px; color: rgba(255,255,255,.45); margin-top: 10px; }}
  .bars {{ display: flex; gap: 12px; align-items: flex-end; height: 104px; }}
  .bar {{ width: 34px; display: flex; flex-direction: column; align-items: center; gap: 8px; }}
  .bar i {{ display: block; width: 100%; background: #FC4C02; border-radius: 5px 5px 0 0; }}
  .bar span {{ font-size: 20px; color: rgba(255,255,255,.5); font-weight: 700; }}
  .foot {{ margin-top: auto; display: flex; justify-content: space-between; font-size: 22px; color: rgba(255,255,255,.4); font-weight: 600; }}
</style></head><body><div class="card">
  <div class="top">
    <div class="brand"><svg viewBox="0 0 100 100" aria-hidden="true"><path fill-rule="evenodd" d="M50 24 A34 34 0 1 1 49.99 24 Z M24 58 L33 46 L40 46 L31 58 L40 70 L33 70 Z M51 46 L57 46 L49 70 L43 70 Z M76 58 L67 70 L60 70 L69 58 L60 46 L67 46 Z" fill="#FC4C02"/><rect x="40" y="5" width="20" height="10" rx="3" fill="#FC4C02"/><rect x="45.5" y="13" width="9" height="12" fill="#FC4C02"/></svg><span>worklaude</span></div>
    <div class="pill">{esc(period_label)}</div>
  </div>
  <div class="kicker">{esc(kicker)}</div>
  <h1>{esc(args.title)}</h1>
  <div class="hero"><div class="k">Tokens burned</div><div class="v">{esc(fmt_tok(st["tokens"]))}</div></div>
  <div class="route"><svg width="{route_w}" height="{route_h}" viewBox="0 0 {route_w} {route_h}">
    <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FC4C02" stop-opacity=".45"/><stop offset="1" stop-color="#FC4C02" stop-opacity="0"/></linearGradient></defs>
    <path d="{area}" fill="url(#g)"/><path d="{line}" fill="none" stroke="#FC4C02" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"/>
  </svg></div>
  <div class="grid">{grid}</div>
  <div class="api">
    <div><div class="k">API value</div><div class="v">≈ ${api:,.0f}</div><div class="note">{esc(api_note)}</div></div>
    <div class="bars">{bars}</div>
  </div>
  <div class="foot"><span>worklaude · Your Claude workout tracker</span><span>{esc(args.handle)}</span></div>
</div></body></html>"""


def find_chrome():
    for c in CHROME_CANDIDATES:
        if os.path.exists(c):
            return c
    return shutil.which("google-chrome") or shutil.which("chromium")


def main():
    ap = argparse.ArgumentParser(description="Maak een deelbare Strava-achtige kaart van je Claude-gebruik")
    ap.add_argument("--period", choices=["week", "all"], default="week")
    ap.add_argument("--weeks-back", type=int, default=0)
    ap.add_argument("--format", choices=list(SIZES), default="post", help="post 1080x1350, story 1080x1920, square 1080x1080")
    ap.add_argument("--earliest", help='overschrijf vroegste sessie, bv. "5:13am"')
    ap.add_argument("--latest", help='overschrijf laatste sessie, bv. "10:47pm"')
    ap.add_argument("--api-factor", type=float, default=1.0, help="vermenigvuldig de API-waarde (Claude Chat telt lokaal niet mee)")
    ap.add_argument("--longest-label", help="eigen label voor de langste sessie")
    ap.add_argument("--title", default="Another week\nin Claude.")
    ap.add_argument("--handle", default="")
    ap.add_argument("--out", default=os.path.join(cs.OUT_DIR, "share-card.png"))
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args()
    args.title = args.title.replace("\\n", "\n")

    data = cs.build(*cs.collect())
    st = gather(data, args.period, args.weeks_back)
    size = SIZES[args.format]
    page = card_html(st, args, size).replace("<h1>" + html.escape(args.title) + "</h1>",
                                              "<h1>" + html.escape(args.title).replace("\n", "<br>") + "</h1>")

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    html_path = os.path.splitext(os.path.abspath(args.out))[0] + ".html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(page)

    chrome = find_chrome()
    if not chrome:
        print(f"Geen Chrome gevonden. HTML-kaart staat in {html_path}")
        return
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([
            chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
            f"--user-data-dir={prof}", "--force-device-scale-factor=1", "--virtual-time-budget=4000",
            f"--window-size={size[0]},{size[1]}", f"--screenshot={os.path.abspath(args.out)}",
            "file://" + html_path,
        ], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

    if os.path.exists(args.out):
        print(f"Kaart: {os.path.abspath(args.out)}")
        print(f"  Tokens burned {fmt_tok(st['tokens'])} · Sessions {st['sessions']} · Longest {fmt_dur_en(st['longest'])} · "
              f"API value ≈ ${st['cost'] * args.api_factor:,.0f} (×{args.api_factor:g})")
        if args.open and sys.platform == "darwin":
            subprocess.run(["open", args.out], check=False)
    else:
        print(f"Screenshot mislukt. HTML-kaart staat in {html_path}")


if __name__ == "__main__":
    main()
