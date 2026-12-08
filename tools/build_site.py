#!/usr/bin/env python3
"""Build the Polyidus GitHub Pages site: flip-card demo of rendered Mneme items.

The cards come from `polyidus.card`. Until the renderer exists (PLAN.md, milestone 2) the figures
are rendered at build time by the spike (`spike/polyidus_spike.py`, matplotlib + mplhep) from the
Mneme items in site/demo/.
"""
from __future__ import annotations

import argparse
import html
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))  # run from a checkout without installing

import mneme  # noqa: E402

from polyidus.card import assets, card  # noqa: E402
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


def _card(name: str, item: mneme.Item, style: str) -> str:
    stem = f"demo/{name}-{style}"
    downloads = [(x.upper(), f"{stem}.{x}") for x in FORMATS] + [("Mneme", f"demo/{name}.mneme.json")]
    return card(item, figure=f"{stem}.svg", alt=f"{item.record['core'].get('title', name)}, {style} preset",
                downloads=downloads)


def render(commit: str, run_url: str) -> str:
    names = sorted(p.name[: -len(".mneme.json")] for p in DEMO.glob("*.mneme.json"))
    items = {n: mneme.read(DEMO / f"{n}.mneme.json") for n in names}   # verified by mneme
    sections = []
    for style, blurb in STYLES.items():
        cards = "".join(_card(n, items[n], style) for n in names)
        sections.append(f'<section class="preset"><div class="cathead"><h2><code>{_e(style)}</code></h2>'
                        f'<span class="catcount">Phaedra preset · {_e(blurb)}</span></div>'
                        f'<div class="cards">{cards}</div></section>')
    built = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    short = commit[:7] if commit else "local"
    commit_link = f'<a href="{REPO}/commit/{_e(commit)}">{_e(short)}</a>' if commit else short
    run_link = f' · <a href="{_e(run_url)}">CI run</a>' if run_url else ""
    return TEMPLATE.format(logo=_logo(), card_assets=assets(), sections="".join(sections), n=len(names), presets=len(STYLES),
                           built=built, commit=commit_link, run=run_link, repo=REPO)


def build(out: Path, commit: str = "", run_url: str = "") -> Path:
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ASSETS, out / "assets", dirs_exist_ok=True)
    shutil.copytree(DEMO, out / "demo", dirs_exist_ok=True)
    spike = _spike()
    for src in sorted(DEMO.glob("*.mneme.json")):
        it = mneme.read(src)
        item = {"record": it.record, "description": it.description, "data": it.data}  # the spike takes plain JSON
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
.logo.dark {{ display:none; }}
@media (prefers-color-scheme: dark) {{ .logo.light {{ display:none; }} .logo.dark {{ display:block; }} }}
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
.cards .pcard {{ --pcard-min-height:430px; }}
.note {{ color:var(--muted); font-size:13px; max-width:900px; }}
footer.page {{ border-top:1px solid var(--line); color:var(--muted); font-size:12px; font-family:var(--mono); }}
footer.page .inner {{ max-width:1240px; margin:0 auto; padding:16px 24px; }}
</style>
</head>
<body>
{card_assets}<div class="top"><div class="inner">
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
