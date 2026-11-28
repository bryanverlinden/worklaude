#!/usr/bin/env python3
"""Claude Stats: leest je lokale Claude Code-sessies en maakt een weekoverzicht.

Bron: ~/.claude/projects/**/*.jsonl (Claude Code CLI + de Code-tab van de desktop-app).
Alleen standaardbibliotheek, Python 3.8+.
"""
import argparse
import collections
import datetime as dt
import glob
import json
import os
import subprocess
import sys

HOME = os.path.expanduser("~")
PROJECTS = os.path.join(HOME, ".claude", "projects")
OUT_DIR = os.path.join(HOME, ".claude", "claude-stats")
HERE = os.path.dirname(os.path.abspath(__file__))

IDLE_SEC = 10 * 60               # een pauze langer dan dit telt niet als actieve tijd
DAY_SHIFT = dt.timedelta(hours=4)  # werk tot 04:00 telt bij de vorige dag
ROUTE_POINTS = 48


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
    if d.get("isMeta") or d.get("isSidechain"):
        return False
    origin = d.get("origin")
    if isinstance(origin, dict) and origin.get("kind"):
        return origin["kind"] == "human"
    content = (d.get("message") or {}).get("content")
    if isinstance(content, str):
        return not content.lstrip().startswith(("<local-command", "<system-reminder", "<command-stdout"))
    if isinstance(content, list):
        kinds = {b.get("type") for b in content if isinstance(b, dict)}
        return "text" in kinds and "tool_result" not in kinds
    return False


def project_name(cwd):
    if not cwd:
        return "onbekend"
    return os.path.basename(cwd.rstrip("/")) or cwd


def collect():
    sessions = {}      # sid -> info
    events = []        # (ts, sid) uit hoofdgesprekken
    messages = {}      # message id -> tokenrecord
    costs = {}         # sid -> USD (laatste cost-state)

    def sess(sid):
        if sid not in sessions:
            sessions[sid] = {"id": sid, "title": None, "cwd": None, "ts": [], "prompts": [], "models": collections.Counter()}
        return sessions[sid]

    files = glob.glob(os.path.join(PROJECTS, "**", "*.jsonl"), recursive=True)
    for path in files:
        sub = os.sep + "subagents" + os.sep in path
        try:
            fh = open(path, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                # snelle voorselectie: grote api-request-blobs nooit parsen
                if '"type":"assistant"' not in line and '"type":"user"' not in line \
                        and '"custom-title"' not in line and '"cost-state"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                t = d.get("type")
                sid = d.get("sessionId")
                if not sid:
                    continue
                if t == "custom-title":
                    if d.get("customTitle"):
                        sess(sid)["title"] = d["customTitle"]
                    continue
                if t == "cost-state":
                    if isinstance(d.get("totalCostUSD"), (int, float)):
                        costs[sid] = max(costs.get(sid, 0), d["totalCostUSD"])
                    continue
                if t not in ("user", "assistant"):
                    continue
                ts = parse_ts(d.get("timestamp"))
                if ts is None:
                    continue
                if not sub and not d.get("isSidechain"):
                    s = sess(sid)
                    s["ts"].append(ts)
                    if not s["cwd"] and d.get("cwd"):
                        s["cwd"] = d["cwd"]
                    events.append((ts, sid))
                    if t == "user" and is_human_prompt(d):
                        s["prompts"].append(ts)
                if t == "assistant":
                    msg = d.get("message") or {}
                    usage = msg.get("usage") or {}
                    model = msg.get("model") or ""
                    if not usage or model == "<synthetic>":
                        continue
                    mid = msg.get("id") or d.get("uuid")
                    rec = {
                        "ts": ts, "sid": sid, "model": model,
                        "in": usage.get("input_tokens") or 0,
                        "out": usage.get("output_tokens") or 0,
                        "cr": usage.get("cache_read_input_tokens") or 0,
                        "cc": usage.get("cache_creation_input_tokens") or 0,
                    }
                    old = messages.get(mid)
                    if old is None or rec["out"] >= old["out"]:
                        messages[mid] = rec
    return sessions, events, messages, costs


def weight(m):
    # ruwe kostenverhouding, alleen gebruikt om sessiekosten over dagen te verdelen
    return m["in"] + 5 * m["out"] + 0.1 * m["cr"] + 1.25 * m["cc"]


def build(sessions, events, messages, costs):
    def empty_day():
        return {"active": 0, "in": 0, "out": 0, "cr": 0, "cc": 0, "cost": 0.0,
                "prompts": 0, "sessions": set(), "first": None, "last": None,
                "hours": [0] * 24, "projects": collections.Counter(), "models": collections.Counter()}

    days = collections.defaultdict(empty_day)

    # actieve tijd: alle gebeurtenissen samen, zodat parallelle sessies niet dubbel tellen
    events.sort(key=lambda e: e[0])
    for (a, sid), (b, _) in zip(events, events[1:]):
        gap = (b - a).total_seconds()
        if 0 < gap <= IDLE_SEC:
            day = days[logical_day(a)]
            day["active"] += gap
            day["hours"][a.hour] += gap
            day["projects"][project_name(sessions[sid]["cwd"])] += gap

    for ts, sid in events:
        day = days[logical_day(ts)]
        day["sessions"].add(sid)
        m = minutes_in_day(ts)
        day["first"] = m if day["first"] is None else min(day["first"], m)
        day["last"] = m if day["last"] is None else max(day["last"], m)

    for s in sessions.values():
        for ts in s["prompts"]:
            days[logical_day(ts)]["prompts"] += 1

    # tokens + kostenverdeling
    sess_weight = collections.Counter()
    sess_tokens = collections.defaultdict(list)
    for m in messages.values():
        sess_weight[m["sid"]] += weight(m)
        sess_tokens[m["sid"]].append(m)
    for m in messages.values():
        day = days[logical_day(m["ts"])]
        for k in ("in", "out", "cr", "cc"):
            day[k] += m[k]
        day["models"][m["model"]] += m["out"]
        total_w = sess_weight[m["sid"]]
        if total_w and m["sid"] in costs:
            day["cost"] += costs[m["sid"]] * weight(m) / total_w

    # sessies (activiteiten)
    acts = []
    for s in sessions.values():
        if not s["ts"]:
            continue
        ts = sorted(s["ts"])
        active = sum(g for g in ((b - a).total_seconds() for a, b in zip(ts, ts[1:])) if 0 < g <= IDLE_SEC)
        toks = sorted(sess_tokens.get(s["id"], []), key=lambda m: m["ts"])
        total = sum(m["in"] + m["out"] + m["cr"] + m["cc"] for m in toks)
        out = sum(m["out"] for m in toks)
        models = collections.Counter()
        for m in toks:
            models[m["model"]] += m["out"]
        # intensiteitsprofiel: output-tokens per tijdsvak
        span = max((ts[-1] - ts[0]).total_seconds(), 1)
        route = [0] * ROUTE_POINTS
        for m in toks:
            i = min(int((m["ts"] - ts[0]).total_seconds() / span * ROUTE_POINTS), ROUTE_POINTS - 1)
            if i >= 0:
                route[i] += m["out"]
        if not s["prompts"] and total == 0:
            continue
        acts.append({
            "id": s["id"],
            "title": s["title"] or (project_name(s["cwd"]) + " sessie"),
            "project": project_name(s["cwd"]),
            "start": ts[0].isoformat(),
            "end": ts[-1].isoformat(),
            "day": logical_day(ts[0]).isoformat(),
            "active": round(active),
            "prompts": len(s["prompts"]),
            "tokens": total,
            "out": out,
            "cost": round(costs.get(s["id"], 0), 2),
            "model": models.most_common(1)[0][0] if models else "",
            "route": route,
        })
    acts.sort(key=lambda a: a["start"], reverse=True)

    out_days = {}
    for d, v in sorted(days.items()):
        out_days[d.isoformat()] = {
            "active": round(v["active"]),
            "in": v["in"], "out": v["out"], "cr": v["cr"], "cc": v["cc"],
            "cost": round(v["cost"], 2),
            "prompts": v["prompts"],
            "sessions": sorted(v["sessions"]),
            "first": v["first"], "last": v["last"],
            "hours": [round(h) for h in v["hours"]],
            "projects": dict(v["projects"]),
            "models": dict(v["models"]),
        }
    return {
        "generated": dt.datetime.now().astimezone().isoformat(),
        "idleMinutes": IDLE_SEC // 60,
        "dayShiftHours": int(DAY_SHIFT.total_seconds() // 3600),
        "days": out_days,
        "sessions": acts,
    }


# ---------- tekstsamenvatting voor in de chat ----------

def fmt_dur(sec):
    h, m = divmod(int(sec) // 60, 60)
    return f"{h}u {m:02d}m" if h else f"{m}m"


def fmt_tok(n):
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            return f"{n / div:.1f}{suf}".replace(".0", "")
    return str(int(n))


def fmt_min(m):
    if m is None:
        return "–"
    m %= 1440
    return f"{m // 60:02d}:{m % 60:02d}"


DAYNAMES = ["ma", "di", "wo", "do", "vr", "za", "zo"]


def week_summary(data, weeks_back=0):
    today = logical_day(dt.datetime.now().astimezone())
    monday = today - dt.timedelta(days=today.weekday()) - dt.timedelta(weeks=weeks_back)
    dates = [monday + dt.timedelta(days=i) for i in range(7)]
    rows = [(d, data["days"].get(d.isoformat())) for d in dates]
    sess = set()
    active = prompts = tokens = out = 0
    cost = 0.0
    first = last = None
    for d, v in rows:
        if not v:
            continue
        sess.update(v["sessions"])
        active += v["active"]
        prompts += v["prompts"]
        tokens += v["in"] + v["out"] + v["cr"] + v["cc"]
        out += v["out"]
        cost += v["cost"]
        if v["first"] is not None and (first is None or v["first"] < first[0]):
            first = (v["first"], d)
        if v["last"] is not None and (last is None or v["last"] > last[0]):
            last = (v["last"], d)
    label = "Deze week" if weeks_back == 0 else f"Week van {monday:%d/%m}"
    lines = [
        f"{label} ({monday:%d/%m} – {dates[-1]:%d/%m})",
        f"  Sessies            {len(sess)}",
        f"  Actieve tijd       {fmt_dur(active)}",
        f"  Prompts            {prompts}",
        f"  Tokens             {fmt_tok(tokens)}  (output {fmt_tok(out)})",
        f"  Eerste start       {fmt_min(first[0]) + ' (' + DAYNAMES[first[1].weekday()] + ')' if first else '–'}",
        f"  Laatste activiteit {fmt_min(last[0]) + ' (' + DAYNAMES[last[1].weekday()] + ')' if last else '–'}",
        f"  API-waarde         ≈ ${cost:,.2f}",
        "  Per dag            " + "  ".join(
            f"{DAYNAMES[d.weekday()]} {fmt_dur(v['active']) if v else '–'}" for d, v in rows),
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="Strava-achtige stats van je Claude Code-gebruik")
    ap.add_argument("weeks_back", nargs="?", type=int, default=0, help="0 = deze week, 1 = vorige week, ...")
    ap.add_argument("--open", action="store_true", help="open de pagina in je browser")
    ap.add_argument("--json", action="store_true", help="schrijf alleen de ruwe data naar stdout")
    args = ap.parse_args()

    if not os.path.isdir(PROJECTS):
        sys.exit(f"Geen Claude Code-data gevonden in {PROJECTS}")

    data = build(*collect())
    if args.json:
        json.dump(data, sys.stdout)
        return

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(HERE, "template.html"), encoding="utf-8") as f:
        html = f.read()
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    html = html.replace("/*__DATA__*/null", payload).replace("__WEEKS_BACK__", str(args.weeks_back))
    out_path = os.path.join(OUT_DIR, "index.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(week_summary(data, args.weeks_back))
    print(f"\nPagina: {out_path}")
    if args.open and sys.platform == "darwin":
        subprocess.run(["open", out_path], check=False)
    elif args.open:
        import webbrowser
        webbrowser.open("file://" + out_path)


if __name__ == "__main__":
    main()
