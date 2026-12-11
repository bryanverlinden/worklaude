"""worklaude-galerij: per periode 3 kaarten en 3 stickers, met Copy- en Save-knoppen.

Werkt als Claude-artefact (Save gebruikt de `downloads`-capability) en als lokale
pagina (dan alleen Copy). Een echte deelknop kan niet: het artefact-frame weigert de Web Share API.

Update-knop: als het artefact als desktop-app is geinstalleerd (capability `desktop`, met
full-access), draait de knop workout_cards.py lokaal opnieuw, leest de nieuwe PNG's en
publiceert ze met de `artifact`-capability naar hetzelfde artefact. Zo krijgt je telefoon
de nieuwe cijfers zonder nieuw artefact.
"""
import html

esc = html.escape

MARK_PATH = ("M50 23 A36 36 0 1 1 49.99 23 Z "
             "M24 59 L33 47 L40 47 L31 59 L40 71 L33 71 Z "
             "M51 47 L57 47 L49 71 L43 71 Z "
             "M76 59 L67 71 L60 71 L69 59 L60 47 L67 47 Z")
MARK = ('<svg viewBox="0 0 100 100" width="34" height="34" aria-hidden="true">'
        f'<path fill-rule="evenodd" d="{MARK_PATH}" fill="#FC4C02"/>'
        '<rect x="35" y="11" width="30" height="9" rx="3" fill="#FC4C02"/>'
        '<rect x="44.5" y="18" width="11" height="7" fill="#FC4C02"/><rect x="69.7" y="23.9" width="12" height="9" rx="2" transform="rotate(-50 75.7 28.4)" fill="#FC4C02"/></svg>')

CSS = """
  /* Eén donkere look, gelijk aan de kaarten: Ink, Paper, Stone en het worklaude-oranje */
  :root { --bg: #0B0B0C; --panel: #161618; --line: #2A2927; --fg: #F4F2EF; --muted: #A29D97; --accent: #FC4C02;
          --ok: #4cc47c; color-scheme: dark; }
  body { background: var(--bg); color: var(--fg); font: 15px/1.5 -apple-system, BlinkMacSystemFont, "SF Pro Text", "Helvetica Neue", Arial, sans-serif; }
  .wrap { max-width: 1120px; margin: 0 auto; padding-block: 28px 56px;
          padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
  .display { font-family: "Archivo", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; font-weight: 900; font-stretch: 75%; }
  .brand { display: flex; align-items: center; gap: 10px; }
  .brand span { font-size: 30px; letter-spacing: -.01em; transform: skewX(-8deg); display: inline-block; }
  .tagline { color: var(--muted); font-size: 14px; margin-top: 2px; }
  .top { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px 20px; flex-wrap: wrap; }
  .update { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; color: var(--muted); font-size: 13px;
            font-variant-numeric: tabular-nums; }
  .update button { font: inherit; font-weight: 800; font-size: 14px; border-radius: 999px; padding: 8px 16px; cursor: pointer;
                   border: 1px solid var(--accent); background: transparent; color: var(--fg); min-height: 40px; }
  .update button:disabled { opacity: .6; cursor: progress; }
  .update-msg { margin: 12px 0 0; padding: 10px 14px; border-radius: 10px; border: 1px solid var(--line);
                background: var(--panel); color: var(--fg); font-size: 14px; max-width: 70ch; }
  .update-msg.ok { border-color: var(--ok); }
  h1 { font-size: clamp(38px, 7vw, 64px); line-height: .95; letter-spacing: -.02em; margin: 26px 0 8px; text-wrap: balance; }
  .tabs { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 18px; }
  .tabs button { font: inherit; font-weight: 800; font-size: 14px; border-radius: 999px; padding: 9px 16px; cursor: pointer;
                 border: 1px solid var(--line); background: transparent; color: var(--fg); min-height: 40px; }
  .tabs button[aria-selected="true"] { background: var(--accent); border-color: var(--accent); color: #fff; }
  .kicker { color: var(--muted); font-variant-numeric: tabular-nums; margin-top: 14px; }
  .how { margin: 22px 0 6px; display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
  .how div { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; min-width: 0; }
  .how b { display: block; margin-bottom: 4px; }
  .how span { color: var(--muted); font-size: 14px; }
  h2 { font-size: 13px; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); margin: 36px 0 14px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 18px; }
  .tile { margin: 0; min-width: 0; }
  .frame { border-radius: 12px; overflow: hidden; border: 1px solid var(--line); background: var(--panel); }
  .card .frame { aspect-ratio: 9 / 16; }
  .card img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .sticker .frame { aspect-ratio: 1 / 1; display: grid; place-items: center; padding: 18px; background: #4B5650; }
  .sticker img { max-width: 100%; max-height: 100%; object-fit: contain; display: block; }
  figcaption { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
  figcaption span { font-weight: 700; }
  .btns { display: flex; gap: 6px; }
  .btns button { font: inherit; font-weight: 700; font-size: 13px; border-radius: 999px; padding: 7px 14px; cursor: pointer;
           border: 1px solid var(--line); background: transparent; color: var(--fg); min-height: 36px; }
  .btns button.copy { background: var(--accent); border-color: var(--accent); color: #fff; }
  button:focus-visible { outline: 2px solid var(--fg); outline-offset: 2px; }
  .btns button.done { background: var(--ok); border-color: var(--ok); color: #0b1a10; }
  .note { color: var(--muted); font-size: 13px; margin-top: 40px; max-width: 70ch; }
  @media (prefers-reduced-motion: no-preference) { button { transition: background .15s, color .15s; } }
"""

JS = """
(() => {
  const $ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const use = name => { try { return window.claude && window.claude.use ? window.claude.use(name).catch(() => null) : Promise.resolve(null); }
                        catch (e) { return Promise.resolve(null); } };
  const downloadsP = use("downloads");
  const desktopP = use("desktop");

  const flash = (btn, text, ok) => {
    const old = btn.dataset.label || btn.textContent;
    btn.dataset.label = old;
    btn.textContent = text;
    btn.classList.toggle("done", !!ok);
    setTimeout(() => { btn.textContent = old; btn.classList.remove("done"); }, 2200);
  };

  // Tabs, Copy en Save. Opnieuw aangeroepen nadat Update de inhoud heeft vervangen.
  function bind(selected) {
    const tabs = $(".tabs button");
    const show = key => {
      tabs.forEach(t => t.setAttribute("aria-selected", String(t.dataset.key === key)));
      $("section[data-key]").forEach(s => { s.hidden = s.dataset.key !== key; });
    };
    tabs.forEach(t => t.addEventListener("click", () => show(t.dataset.key)));
    const keys = tabs.map(t => t.dataset.key);
    if (keys.length) show(keys.includes(selected) ? selected : keys[0]);

    $("button.copy").forEach(btn => btn.addEventListener("click", async () => {
      try {
        if (!window.ClipboardItem || !navigator.clipboard || !navigator.clipboard.write) throw new Error("no image clipboard");
        // de blob als promise doorgeven houdt Safari binnen de klik
        const blob = fetch(btn.dataset.src).then(r => r.blob()).then(b => new Blob([b], { type: "image/png" }));
        await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
        flash(btn, "Copied", true);
      } catch (e) {
        flash(btn, document.querySelector("button.save:not([hidden])") ? "Use Save" : "Copy blocked");
      }
    }));
    downloadsP.then(d => $("button.save").forEach(b => { b.hidden = !d; }));
    $("button.save").forEach(btn => btn.addEventListener("click", async () => {
      const downloads = await downloadsP;
      if (!downloads) return;
      try {
        const blob = await (await fetch(btn.dataset.src)).blob();
        await downloads.save({ filename: btn.dataset.name || btn.dataset.src.split("/").pop(), data: blob });
        flash(btn, "Saved", true);
      } catch (e) {
        if (e && e.code === "declined") return;
        if (e && e.code === "rate_limited") { flash(btn, "Wait a moment"); return; }
        flash(btn, "Not available here");
      }
    }));
    setupUpdate();
  }

  // ---- Update: alleen in de geinstalleerde desktop-app kan de pagina het lokale script draaien ----
  const MARK = "__MARK_PATH__";
  const RESET = ":root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}html{scroll-padding-top:env(safe-area-inset-top,0px)}body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif;background:#fff;color:#000}img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}";
  // Alleen een eenvoudige handle en alleen worklaude's eigen script mogen mee naar het programma.
  const HANDLE_OK = /^@?[A-Za-z0-9._]{1,30}$/;
  const scriptOk = (p, home) => typeof p === "string" && p.startsWith(home + "/") && !p.includes("..")
    && /\\/scripts\\/workout_cards\\.py$/.test(p);

  // Start worklaude zonder dat er tekst van de pagina in een shell-opdracht komt: de shell-code is vast,
  // het script en de opties gaan als losse argumenten mee. zsh -l zorgt voor dezelfde PATH als in Terminal.
  function runScript(desktop, script, args) {
    return new Promise(resolve => {
      let out = "", done = false, timer = null;
      const finish = (code, extra) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        resolve({ code, out: (out + (extra ? "\\n" + extra : "")).trim() });
      };
      let p;
      try {
        p = desktop.childProcess.spawn("/bin/zsh", ["-lc", 'exec python3 "$0" "$@"', script].concat(args));
      } catch (e) { finish(null, (e && e.message) || "could not start worklaude"); return; }
      timer = setTimeout(() => { p.kill("SIGTERM").catch(() => {}); finish(null, "worklaude took longer than 5 minutes."); }, 300000);
      p.stdout.on("data", c => { out += c; });
      p.stderr.on("data", c => { out += c; });
      p.on("error", e => finish(null, (e && e.message) || "could not start worklaude"));
      p.on("exit", code => finish(code));
    });
  }
  const say = (text, ok) => {
    const m = document.getElementById("update-msg");
    if (!m) return;
    m.textContent = text;
    m.hidden = !text;
    m.classList.toggle("ok", !!ok);
  };

  function drawIcon() {
    const c = document.createElement("canvas");
    c.width = c.height = 256;
    const g = c.getContext("2d");
    g.fillStyle = "#0B0B0C";
    g.beginPath(); g.roundRect(0, 0, 256, 256, 56); g.fill();
    g.translate(18, 12); g.scale(2.2, 2.2);
    g.fillStyle = "#FC4C02";
    g.fill(new Path2D(MARK), "evenodd");
    g.beginPath(); g.roundRect(35, 11, 30, 9, 3); g.fill();
    g.fillRect(44.5, 18, 11, 7);
    g.translate(75.7, 28.4); g.rotate(-50 * Math.PI / 180); g.translate(-75.7, -28.4);
    g.beginPath(); g.roundRect(69.7, 23.9, 12, 9, 2); g.fill();
    return c.toDataURL("image/png");
  }

  async function findScript(desktop, home) {
    const box = document.getElementById("update");
    const tries = [];
    const given = box && box.dataset.script;
    if (given) tries.push(given.replace(/^~(?=\\/)/, home));
    const cache = home + "/.claude/plugins/cache/worklaude/worklaude";
    try {
      const vers = (await desktop.fs.readdir(cache)).filter(e => e.isDirectory).map(e => e.name)
        .sort((a, b) => b.localeCompare(a, undefined, { numeric: true }));
      vers.forEach(v => tries.push(cache + "/" + v + "/scripts/workout_cards.py"));
    } catch (e) { /* geen cache-map */ }
    tries.push(home + "/.claude/plugins/marketplaces/worklaude/scripts/workout_cards.py");
    for (const p of tries) {
      if (!scriptOk(p, home)) continue;
      try { if (await desktop.fs.exists(p)) return p; } catch (e) { /* volgende */ }
    }
    return null;
  }

  const toBlob = b64 => {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Blob([bytes], { type: "image/png" });
  };

  // Zelfde vorm als een publish van de Artifact-tool, zodat een latere publish vanuit Claude het skelet herkent.
  const wrapDoc = content => {
    const head = document.head && document.head.querySelector("style");
    const reset = head && head.textContent.includes("safe-area-inset") ? head.textContent : RESET;
    return '<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover"><style>'
      + reset + "</style></head><body>" + content + "</body></html>";
  };

  async function runUpdate(desktop, btn) {
    btn.disabled = true;
    btn.textContent = "Updating…";
    say("Counting your sessions and drawing new cards. This takes up to a minute.");
    const selected = (document.querySelector('.tabs button[aria-selected="true"]') || {}).dataset?.key;
    try {
      const home = await desktop.os.homedir();
      const script = await findScript(desktop, home);
      if (!script) throw new Error("worklaude is not installed in Claude Code on this Mac. Install the plugin and run /worklaude:workout once.");
      const handle = (document.getElementById("update").dataset.handle || "").trim();
      const args = ["--gallery"].concat(HANDLE_OK.test(handle) ? ["--handle", handle] : []);
      const r = await runScript(desktop, script, args);
      const out = r.out;
      if (r.code !== 0 || /ERROR: no images/.test(out)) {
        const lines = out.split("\\n").filter(Boolean).slice(-3).join(" ");
        throw new Error("The cards could not be made. " + (lines || "worklaude stopped with an error."));
      }
      const dir = home + "/.claude/claude-stats/workout/";
      const src = await desktop.fs.readFile(dir + "index.html", "utf8");
      const doc = new DOMParser().parseFromString(src, "text/html");
      const names = [...new Set($("img[src]", doc).map(i => i.getAttribute("src")))].filter(n => /^[\\w.-]+\\.png$/.test(n));
      if (!names.length) throw new Error("worklaude found no sessions to show.");
      const files = {};
      for (const n of names) files[n] = toBlob(await desktop.fs.readFile(dir + n, "base64"));

      say("Saving the new cards to your page…");
      let note;
      try {
        const artifact = await use("artifact");
        if (!artifact) throw { code: "not_granted" };
        await artifact.publish(Object.assign({ "index.html": wrapDoc(src) }, files));
        note = "Updated. Your phone shows the new numbers too after a refresh.";
      } catch (e) {
        if (e && e.code === "conflict") return;  // de pagina herlaadt zelf naar de nieuwste versie
        note = "Updated here, but the shared page could not be saved (" + ((e && e.code) || "error") + "). Run /worklaude:workout to publish it.";
      }

      const urls = {};
      names.forEach(n => { urls[n] = URL.createObjectURL(files[n]); });
      const fresh = doc.querySelector(".wrap");
      $("img[src]", fresh).forEach(i => { const u = urls[i.getAttribute("src")]; if (u) i.setAttribute("src", u); });
      $("[data-src]", fresh).forEach(b => { const n = b.dataset.src; if (urls[n]) { b.dataset.name = n; b.dataset.src = urls[n]; } });
      document.querySelector(".wrap").replaceWith(document.importNode(fresh, true));
      bind(selected);
      say(note, note.startsWith("Updated."));
    } catch (e) {
      say((e && e.message) || "Update failed: " + String(e));
    } finally {
      const b = document.getElementById("update-btn");
      if (b) { b.disabled = false; b.textContent = "Update"; }
    }
  }

  let iconSet = false;
  async function setupUpdate() {
    const btn = document.getElementById("update-btn");
    if (!btn) return;
    const desktop = await desktopP;
    if (desktop && desktop.fs) {
      if (!iconSet) { iconSet = true; desktop.app.dock.setIcon(drawIcon()).catch(() => {}); }
      btn.textContent = "Update";
      btn.title = "Count your latest sessions and refresh these cards";
      btn.hidden = false;
      btn.onclick = () => runUpdate(desktop, btn);
      return;
    }
    let state = "unavailable";
    try { state = desktop ? await desktop.install.state() : "unavailable"; } catch (e) { /* blijft unavailable */ }
    if (state === "available" || state === "installed") {
      btn.textContent = state === "installed" ? "Update" : "Install to update";
      btn.title = "Update runs worklaude on your Mac, so it works in the worklaude app";
      btn.hidden = false;
      btn.onclick = async () => {
        if (state === "installed") { say("Open the worklaude app on your Mac and tap Update there."); return; }
        say("Install worklaude as an app. In the app, tap Update and allow it to run worklaude on this Mac.");
        try {
          const r = await desktop.install.request();
          if (r === "installed") say("Installed. Open the worklaude app and tap Update.", true);
          else if (r !== "cancelled") say("Installing did not work here. Run /worklaude:workout to refresh instead.");
        } catch (e) { say("Installing did not work here. Run /worklaude:workout to refresh instead."); }
      };
    }
  }

  bind();
})();
"""


def tile(fname, label, kind):
    return (f'<figure class="tile {kind}"><div class="frame"><img src="{esc(fname)}" alt="{esc(label)}"></div>'
            f'<figcaption><span>{esc(label)}</span><div class="btns">'
            f'<button class="copy" data-src="{esc(fname)}">Copy</button>'
            f'<button class="save" data-src="{esc(fname)}" hidden>Save</button></div></figcaption></figure>')


def section(sec):
    return (f'<section data-key="{esc(sec["key"])}">'
            f'<div class="kicker">{esc(sec["label"])} · {esc(sec["date"])} · {esc(sec["tokens"])} tokens burned</div>'
            f'<h2>Story cards</h2><div class="grid">{"".join(tile(f, l, "card") for f, l in sec["cards"])}</div>'
            f'<h2>Stickers</h2><div class="grid">{"".join(tile(f, l, "sticker") for f, l in sec["stickers"])}</div>'
            f'</section>')


def gallery_html(sections, made="", script="", handle=""):
    tabs = "".join(f'<button type="button" role="tab" data-key="{esc(s["key"])}" aria-selected="false">{esc(s["label"])}</button>'
                   for s in sections)
    return f"""<title>worklaude</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,700..900&display=swap">
<script type="application/json" id="claude-artifacts-manifest">{{"permissions": ["full-access"]}}</script>
<style>{CSS}</style>
<div class="wrap">
  <div class="top">
    <div><div class="brand">{MARK}<span class="display">worklaude</span></div>
    <div class="tagline">Your Claude workout tracker</div></div>
    <div class="update" id="update" data-script="{esc(script)}" data-handle="{esc(handle)}">
      <span>Updated {esc(made)}</span><button type="button" id="update-btn" hidden>Update</button></div>
  </div>
  <p class="update-msg" id="update-msg" role="status" hidden></p>
  <h1 class="display">Your Claude workout</h1>
  <div class="tabs" role="tablist" aria-label="Period">{tabs}</div>
  {"".join(section(s) for s in sections)}
  <div class="how">
    <div><b>On your iPhone</b><span>Tap Copy, open a new Instagram story, tap the screen and choose Paste. Or tap Save and add the image from Photos.</span></div>
    <div><b>On your Mac</b><span>Tap Copy. With Universal Clipboard on, open a story on your iPhone, tap the screen and choose Paste.</span></div>
    <div><b>Stickers</b><span>Transparent, like on Strava. Paste them over your own photo or video in a story.</span></div>
  </div>
  <p class="note">Made from local Claude Code session metadata only: timestamps, token counts, model names and tool types. No conversation content or project names. worklaude is unofficial and not affiliated with Anthropic.</p>
</div>
<script>{JS.replace("__MARK_PATH__", MARK_PATH)}</script>
"""
