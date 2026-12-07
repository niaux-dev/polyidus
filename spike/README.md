# Spike (milestone 0)

Throwaway proof of the rendering route in PLAN.md section 2: a Mneme item is laid out by our own
code into SVG, then resvg writes PNG and svg2pdf writes PDF. Two styles, `daedalus` and `hep`.
It made the figures in `site/demo/`. Removed once the real crates exist (milestone 2).

```bash
cargo run --release --manifest-path spike/Cargo.toml -- site/demo/hist1d_generated.mneme.json site/demo
```
