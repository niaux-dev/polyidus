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

Polyidus is planned as a Rust library (callable from Rust applications and, through bindings,
from Python) with its own figure layout, and resvg and krilla for PNG and PDF.

See [PLAN.md](PLAN.md) for the plan. The [site](https://niaux-dev.github.io/polyidus/) shows the
flip-card demo, rendered by the first spike (`spike/`).

## Licence

MIT OR Apache-2.0, like the other Daedalus components.
