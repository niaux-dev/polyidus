#!/usr/bin/env python3
"""Build the Polyidus GitHub Pages site: flip-card demo of rendered Mneme items.

Until the Polyidus package exists (PLAN.md, milestone 2) the figures are rendered at build time
by the spike (`spike/polyidus_spike.py`, matplotlib + mplhep) from the Mneme items in site/demo/.
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "site" / "assets"
DEMO = ROOT / "site" / "demo"
REPO = "https://github.com/niaux-dev/polyidus"
STYLES = {"daedalus": "house look", "hep": "ROOT-like, mplhep"}
FORMATS = ("svg", "png", "pdf")


def _spike():
    import importlib.util
    spec = importlib.util.spec_from_file_location("polyidus_spike", ROOT / "spike" / "polyidus_spike.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _e(s) -> str:
    return html.escape(str(s), quote=True)


def _svg(path: Path, label: str) -> str:
    text = path.read_text()
    return text[text.index("<svg"):].replace("<svg ", f'<svg role="img" aria-label="{_e(label)}" ', 1)


def _logo() -> str:
    def svg(theme):
        return _svg(ASSETS / f"polyidus-logo-{theme}.svg", "Polyidus, Daedalus results and previews")
    return f'<div class="logo light">{svg("light")}</div><div class="logo dark">{svg("dark")}</div>'


def _icon() -> str:
    def svg(name, cls):
        text = (ASSETS / name).read_text()
        return text[text.index("<svg"):].replace("<svg ", f'<svg class="{cls}" aria-hidden="true" ', 1)
    return svg("polyidus-icon.svg", "ic light") + svg("polyidus-icon-dark.svg", "ic dark")


def _when(s: str) -> str:
    return _e(s[:16].replace("T", " ")) if s else ""


def _source(s: dict) -> str:
    if s["kind"] == "generator":
        return f'generator <b>{_e(s.get("tool", ""))}</b> {_e(s.get("version", ""))} · seed {_e(s.get("seed", "?"))}'
    loc = ", ".join(f"{k} {v}" for k, v in (s.get("locator") or {}).items())
    ident = s.get("id") or s.get("uri", "")
    return f'{_e(s["kind"])} <code>{_e(ident)}</code>' + (f" · {_e(loc)}" if loc else "")


def _back(item: dict) -> str:
    rec = item["record"]
    core, lab = rec["core"], rec["labels"]
    m = core.get("method")
    stage = f'<span class="chip stage s-{_e(core["stage"])}">{_e(core["stage"])}' + \
        (f' · {_e(m["name"])}' if m else "") + "</span>"
    conf = lab["confidentiality"]
    level = f'<span class="chip lvl-{_e(conf["level"])}">{_e(conf["level"])}' + \
        (f' · {_e(", ".join(conf["groups"]))}' if conf["groups"] else "") + "</span>"
    prod = core["producer"]
    producer = " · ".join(_e(prod[k]) for k in ("tool", "version", "run", "agent", "operator") if prod.get(k))
    srcs = "".join(f"<li>{_source(s)}</li>" for s in core["sources"]) or "<li>none</li>"
    signs = "".join(f'<li><b>✓ {_e(s["tag"])}</b> · {_e(s["by"])}' + (f' ({_e(s["role"])})' if s.get("role") else "")
                    + f' · {_when(s["at"])}</li>' for s in lab["signoffs"]) or '<li class="none">none yet</li>'
    links = "".join(f'<li>{_e(x["rel"])} <code>{_e(x["target"][13:25])}…</code></li>' for x in lab["links"])
    extra = []
    if lab.get("licence"):
        extra.append(f"licence {_e(lab['licence'])}")
    if lab.get("retention"):
        extra.append(f"keep until {_e(lab['retention'].get('until'))}")
    log = "".join(f'<li><code>{e["seq"]}</code> {_e(e["action"])} · {_e(e["by"])} · {_when(e["at"])}</li>'
                  for e in rec["log"])
    head = rec["log"][-1]["hash"] if rec["log"] else ""
    rows = [
        ("id", f'<code title="{_e(rec["id"])}">{_e(rec["id"][:25])}…</code>'),
        ("stage", stage + (f'<div class="detail">{_e(m["detail"])}</div>' if m and m.get("detail") else "")),
        ("producer", producer),
        ("sources", f"<ul>{srcs}</ul>"),
        ("sign-offs", f"<ul>{signs}</ul>"),
        ("access", level + (f'<div class="detail">{" · ".join(extra)}</div>' if extra else "")),
    ]
    if links:
        rows.append(("links", f"<ul>{links}</ul>"))
    rows.append(("log", f'<ol class="log">{log}</ol><div class="detail">head <code>{_e(head[7:19])}…</code></div>'))
    return "<dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"


def _card(name: str, item: dict, style: str, icon: str) -> str:
    core = item["record"]["core"]
    title = core.get("title") or item["description"].get("title") or name
    stem = f"demo/{name}-{style}"
    lvl = item["record"]["labels"]["confidentiality"]["level"]
    figure = f'<img src="{stem}.svg" alt="{_e(title)}, {_e(style)} preset">'
    downloads = " · ".join(f'<a href="{stem}.{x}" download>{x.upper()}</a>' for x in ("svg", "png", "pdf")) + \
        f' · <a href="demo/{name}.mneme.json" download>Mneme</a>'
    turn = f'<button class="flip" type="button" aria-pressed="false" title="Show the record">{icon}</button>'
    return (f'<article class="card" data-level="{_e(lvl)}"><div class="inner">'
            f'<section class="face front"><header><h3>{_e(title)}</h3>{turn}</header>'
            f'<div class="fig">{figure}</div>'
            f'<footer><code>{_e(item["description"]["kind"])}</code> · {_e(core["stage"])} · {_e(lvl)}</footer></section>'
            f'<section class="face back" aria-hidden="true"><header><h3>{_e(title)}</h3>{turn}</header>'
            f'{_back(item)}<footer>{downloads}</footer></section>'
            f'</div></article>')


def render(commit: str, run_url: str) -> str:
    icon = _icon()
    names = sorted(p.name[: -len(".mneme.json")] for p in DEMO.glob("*.mneme.json"))
    items = {n: json.loads((DEMO / f"{n}.mneme.json").read_text()) for n in names}
    sections = []
    for style, blurb in STYLES.items():
        cards = "".join(_card(n, items[n], style, icon) for n in names)
        sections.append(f'<section class="preset"><div class="cathead"><h2><code>{_e(style)}</code></h2>'
                        f'<span class="catcount">Phaedra preset · {_e(blurb)}</span></div>'
                        f'<div class="cards">{cards}</div></section>')
    built = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    short = commit[:7] if commit else "local"
    commit_link = f'<a href="{REPO}/commit/{_e(commit)}">{_e(short)}</a>' if commit else short
    run_link = f' · <a href="{_e(run_url)}">CI run</a>' if run_url else ""
    return TEMPLATE.format(logo=_logo(), sections="".join(sections), n=len(names), presets=len(STYLES),
                           built=built, commit=commit_link, run=run_link, repo=REPO)


def build(out: Path, commit: str = "", run_url: str = "") -> Path:
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ASSETS, out / "assets", dirs_exist_ok=True)
    shutil.copytree(DEMO, out / "demo", dirs_exist_ok=True)
    spike = _spike()
    for src in sorted(DEMO.glob("*.mneme.json")):
        item = json.loads(src.read_text())
        stem = src.name[: -len(".mneme.json")]
        for style in STYLES:
            for fmt in FORMATS:
                (out / "demo" / f"{stem}-{style}.{fmt}").write_bytes(spike.render(item, style, fmt))
    (out / "index.html").write_text(render(commit, run_url))
    (out / ".nojekyll").write_text("")
    return out / "index.html"


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Polyidus · results and previews</title>
<link rel="icon" href="assets/polyidus-icon.svg" type="image/svg+xml">
<style>
:root {{ --ink:#282C30; --muted:#5F676F; --line:#D9DDE1; --accent:#F57816; --paper:#FFFFFF;
        --card:#F6F7F8; --mono:"IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --ink:#F1F3F5; --muted:#AAB4BE; --line:#2A2F36; --accent:#FF891C; --paper:#101318; --card:#171B21; }}
}}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--paper); color:var(--ink);
       font:15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }}
a {{ color:inherit; text-decoration-color:var(--accent); text-underline-offset:2px; }}
code {{ font-family:var(--mono); font-size:.92em; }}
.top {{ border-bottom:1px solid var(--line); }}
.top .inner {{ max-width:1240px; margin:0 auto; padding:28px 24px 22px; display:flex; gap:28px; align-items:center; flex-wrap:wrap; }}
.logo svg {{ height:150px; width:auto; display:block; }}
.logo.dark, .ic.dark {{ display:none; }}
@media (prefers-color-scheme: dark) {{ .logo.light, .ic.light {{ display:none; }} .logo.dark, .ic.dark {{ display:block; }} }}
.top h1 {{ margin:0 0 6px; font-size:28px; font-weight:600; letter-spacing:.01em; }}
.top p {{ margin:0; color:var(--muted); max-width:680px; }}
.stats {{ display:flex; gap:22px; margin-top:14px; font-family:var(--mono); font-size:13px; color:var(--muted); }}
.stats b {{ color:var(--ink); font-size:20px; display:block; font-weight:500; }}
.stats .rule {{ width:28px; height:2px; background:var(--accent); align-self:center; }}
main {{ max-width:1240px; margin:0 auto; padding:24px 24px 60px; }}
.cathead {{ display:flex; align-items:baseline; gap:14px; border-bottom:2px solid var(--ink); padding-bottom:6px; }}
.cathead h2 {{ margin:0; font-size:22px; }}
.cathead h2 code {{ border-left:3px solid var(--accent); padding-left:8px; }}
.catcount {{ font-family:var(--mono); font-size:13px; color:var(--muted); }}
.preset {{ margin-bottom:44px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(360px, 1fr)); gap:18px; margin-top:18px; }}
.card {{ perspective:1600px; min-height:430px; }}
.card .inner {{ position:relative; height:100%; min-height:430px; transition:transform .6s; transform-style:preserve-3d; }}
.card.flipped .inner {{ transform:rotateY(180deg); }}
.face {{ position:absolute; inset:0; backface-visibility:hidden; -webkit-backface-visibility:hidden;
        background:var(--card); border:1px solid var(--line); border-radius:8px; padding:12px 14px;
        display:flex; flex-direction:column; }}
.back {{ transform:rotateY(180deg); overflow:auto; }}
.face header {{ display:flex; align-items:center; gap:10px; }}
.face h3 {{ margin:0; font-size:15px; flex:1; }}
.flip {{ border:0; background:none; padding:2px; cursor:pointer; border-radius:6px; line-height:0; }}
.flip:hover, .flip:focus-visible {{ outline:2px solid var(--accent); }}
.flip svg {{ width:32px; height:32px; }}
.fig {{ flex:1; display:flex; align-items:center; justify-content:center; background:#fff; border:1px solid var(--line);
       border-radius:4px; margin:10px 0 8px; }}
.fig img {{ width:100%; height:auto; display:block; }}
.face footer {{ font-family:var(--mono); font-size:11px; color:var(--muted); }}
.card[data-level="internal"] .front footer, .card[data-level="restricted"] .front footer {{ color:var(--accent); }}
dl {{ display:grid; grid-template-columns:78px 1fr; gap:6px 10px; margin:10px 0; font-size:12.5px; flex:1; align-content:start; }}
dt {{ font-family:var(--mono); font-size:10.5px; text-transform:uppercase; letter-spacing:.08em; color:var(--muted); padding-top:2px; }}
dd {{ margin:0; min-width:0; overflow-wrap:anywhere; }}
dd ul, dd ol {{ margin:0; padding-left:16px; }}
.log {{ padding-left:0; list-style:none; }}
.none {{ color:var(--muted); }}
.detail {{ color:var(--muted); font-size:11.5px; }}
.chip {{ font-family:var(--mono); font-size:11px; border:1px solid var(--ink); border-radius:99px; padding:0 8px; display:inline-block; }}
.chip.s-extracted {{ border-color:var(--accent); }}
.chip.lvl-internal, .chip.lvl-restricted {{ background:var(--accent); border-color:var(--accent); color:#fff; }}
.note {{ color:var(--muted); font-size:13px; max-width:900px; }}
footer.page {{ border-top:1px solid var(--line); color:var(--muted); font-size:12px; font-family:var(--mono); }}
footer.page .inner {{ max-width:1240px; margin:0 auto; padding:16px 24px; }}
</style>
</head>
<body>
<div class="top"><div class="inner">
  {logo}
  <div>
    <h1>Results and previews</h1>
    <p>Polyidus draws Mneme items as print-ready figures (SVG, PNG, PDF) and as web cards.
       Click the Polyidus icon on a card to turn it around and read the item's record:
       stage, producer, sources, sign-offs, access and the change log.</p>
    <div class="stats"><div><b>{n}</b>Mneme items</div><div><b>{presets}</b>Phaedra presets</div>
      <span class="rule"></span>
      <div><a href="{repo}">niaux-dev/polyidus</a><br><a href="{repo}/blob/main/PLAN.md">plan</a></div></div>
  </div>
</div></div>
<main>
<p class="note">Demo: figures rendered with matplotlib (and mplhep for the <code>hep</code> preset) by the
milestone-0 spike, from three <a href="https://github.com/niaux-dev/mneme">Mneme</a> conformance items, at every
build of this site. See PLAN.md for what comes next.</p>
{sections}
</main>
<footer class="page"><div class="inner">DAEDALUS · POLYIDUS — built {built} from {commit}{run}</div></footer>
<script>
document.querySelectorAll(".card").forEach(card => {{
  card.querySelectorAll(".flip").forEach(btn => btn.addEventListener("click", () => {{
    const on = card.classList.toggle("flipped");
    card.querySelectorAll(".flip").forEach(b => b.setAttribute("aria-pressed", on));
    card.querySelector(".front").setAttribute("aria-hidden", on);
    card.querySelector(".back").setAttribute("aria-hidden", !on);
  }}));
}});
</script>
</body>
</html>
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path("_site"))
    ap.add_argument("--commit", default="")
    ap.add_argument("--run-url", default="")
    args = ap.parse_args(argv)
    print(build(args.out, args.commit, args.run_url))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
