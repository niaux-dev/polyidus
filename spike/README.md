# Spike (milestone 0)

Throwaway proof of the route in PLAN.md section 2: a Mneme item is drawn with matplotlib
(mplhep for the `hep` preset) into SVG, PNG and PDF, and a Rust program calls the same code
through a render worker in a separate process. Removed once the `polyidus` package exists
(milestone 2).

```bash
pip install -r spike/requirements.txt
python spike/polyidus_spike.py render site/demo/hist1d_generated.mneme.json out/   # both presets, 3 formats

# Rust app -> render worker (one JSON line per request and per answer)
cargo run --release --manifest-path spike/rust-client/Cargo.toml -- \
    spike/polyidus_spike.py out/ site/demo/*.mneme.json
```

The site (`tools/build_site.py`) renders its demo figures with `polyidus_spike.render`.
