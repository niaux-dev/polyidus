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

See [PLAN.md](PLAN.md) for the plan. The [site](https://niaux-dev.github.io/polyidus/) shows the
flip-card demo, rendered by the first spike (`spike/`) at every build.

## Licence

MIT OR Apache-2.0, like the other Daedalus components.
