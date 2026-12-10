<picture>
  <source media="(prefers-color-scheme: dark)" srcset="site/assets/polyidus-logo-dark.svg">
  <img alt="Polyidus, Daedalus results and previews" src="site/assets/polyidus-logo-light.svg" height="160">
</picture>

# Polyidus

[![site](https://img.shields.io/badge/site-niaux--dev.github.io%2Fpolyidus-F57816)](https://niaux-dev.github.io/polyidus/)

Polyidus was the seer at Minos's court; his name means roughly "sees much".
Here he shows what Daedalus knows.

Polyidus is the viewer library of Daedalus. It draws [Mneme](https://github.com/niaux-dev/mneme)
items as print-ready figures (SVG, PNG, PDF) and as web cards. A small Polyidus icon on each card
turns it around and shows the item's record: stage and method, producer, sources, sign-offs,
confidentiality and the change log. Its style presets are called **Phaedra**.

Polyidus is planned as a Python package built on matplotlib (with mplhep for the HEP look).
Rust applications call it through a render worker in a separate process.

The flip card already exists. Items come in through [mneme](https://github.com/niaux-dev/mneme)
itself (pinned in `pyproject.toml`), which verifies them before a card is drawn: a record with a
broken hash chain, an extracted item without its method or numbers that do not match the id are
refused, never shown.

```python
import mneme, polyidus
item = mneme.read("hist.mneme.json")
page = polyidus.assets() + polyidus.card(item, figure="hist.svg",
                                         downloads=[("Mneme", "hist.mneme.json")])
```

`card()` takes a `mneme.Item`, the path of a `.mneme.json` or `.mneme.parquet` file, its parsed
JSON, or the catalogue's view (`{"record": cat.record(id), "description": cat.description(id)}`,
or `cat.open(path)`, which carry the newest sign-offs). `assets()` (CSS, icon, flip script) goes
on a page once; `card()` gives one card. The
[Perdix gallery](https://niaux-dev.github.io/perdix/) uses it. Install with
`pip install "polyidus @ git+https://github.com/niaux-dev/polyidus"`.

### Overlay: check an extraction against its source

An item that [Lynceus](https://github.com/niaux-dev/lynceus) extracted from a figure records
where each panel sat on the source page (its document source's `locator`: page size, frame box,
axis directions and the values at the frame edges). `polyidus.overlay` uses it to redraw the
item's numbers exactly where the source drew them and lays the redraw over the source page; a
fader goes from the source alone (left) through both (middle) to the redraw alone (right), so a
validator sees at a glance whether the numbers match the drawing. At the right end the redraw
has its own axes, and a click on the fader's handle switches it to the original's colours,
dashes and markers (the handle fills) and back.

```python
from pathlib import Path
import polyidus
from polyidus import overlay

Path("fig01.png").write_bytes(overlay.render_source("fig01.pdf"))      # the source page
html = polyidus.assets() + polyidus.card("fig01.mneme.json",
                                         figure_html=overlay.view("fig01.mneme.json", source="fig01.png"))
overlay.composite("fig01.mneme.json", "fig01.pdf", "check.png")        # the same, as a still
```

`overlay.redraw()` gives the redraw alone (a transparent page as SVG, PNG or PDF, deterministic),
as one of three layers: `data` (the check colour), `axes`, `styled` (the original's style).
Lines, markers with error bars, histograms (stacked too), bands, bars and 2D cells are placed;
a pie has no axes to place by and is refused. Needs `pip install "polyidus[overlay]"`
(matplotlib, and pypdfium2 to render a PDF page).

See [PLAN.md](PLAN.md) for the plan. The [site](https://niaux-dev.github.io/polyidus/) shows the
flip-card demo, rendered by the first spike (`spike/`) at every build.

## Licence

MIT OR Apache-2.0, like the other Daedalus components.
