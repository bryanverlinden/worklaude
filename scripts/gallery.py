"""worklaude-galerij: per periode 3 kaarten en 3 stickers, met Copy- en Save-knoppen.

Werkt als Claude-artefact (Save gebruikt de `downloads`-capability) en als lokale
pagina (dan alleen Copy). Een echte deelknop kan niet: het artefact-frame weigert de Web Share API.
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
  const tabs = [...document.querySelectorAll(".tabs button")];
  const show = key => {
    tabs.forEach(t => t.setAttribute("aria-selected", String(t.dataset.key === key)));
    document.querySelectorAll("section[data-key]").forEach(s => { s.hidden = s.dataset.key !== key; });
  };
  tabs.forEach(t => t.addEventListener("click", () => show(t.dataset.key)));
  if (tabs.length) show(tabs[0].dataset.key);

  const flash = (btn, text, ok) => {
    const old = btn.dataset.label || btn.textContent;
    btn.dataset.label = old;
    btn.textContent = text;
    btn.classList.toggle("done", !!ok);
    setTimeout(() => { btn.textContent = old; btn.classList.remove("done"); }, 2200);
  };
  document.querySelectorAll("button.copy").forEach(btn => btn.addEventListener("click", async () => {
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
  let downloads = null;
  (async () => {
    try { downloads = (window.claude && window.claude.use) ? await window.claude.use("downloads") : null; } catch (e) { downloads = null; }
    document.querySelectorAll("button.save").forEach(b => { b.hidden = !downloads; });
  })();
  document.querySelectorAll("button.save").forEach(btn => btn.addEventListener("click", async () => {
    if (!downloads) return;
    try {
      const blob = await (await fetch(btn.dataset.src)).blob();
      await downloads.save({ filename: btn.dataset.src.split("/").pop(), data: blob });
      flash(btn, "Saved", true);
    } catch (e) {
      if (e && e.code === "declined") return;
      if (e && e.code === "rate_limited") { flash(btn, "Wait a moment"); return; }
      flash(btn, "Not available here");
    }
  }));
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


def gallery_html(sections):
    tabs = "".join(f'<button type="button" role="tab" data-key="{esc(s["key"])}" aria-selected="false">{esc(s["label"])}</button>'
                   for s in sections)
    return f"""<title>worklaude</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,700..900&display=swap">
<style>{CSS}</style>
<div class="wrap">
  <div class="brand">{MARK}<span class="display">worklaude</span></div>
  <div class="tagline">Your Claude workout tracker</div>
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
<script>{JS}</script>
"""
