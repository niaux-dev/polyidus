# Polyidus — plan for the Daedalus viewer library

*Draft 2026-12-07, for review. Rendering engine decided by Andi: matplotlib (section 2).*

## 1. Purpose

Polyidus was the seer at Minos's court; his name means roughly "sees much". Here he shows what
Daedalus knows: every plot, and later every table, that the platform holds as a
[Mneme](https://github.com/niaux-dev/mneme) item.

Polyidus takes a Mneme item (data + description + record) and a style, and gives back:

- **plots for print**: SVG, PNG and PDF, ready for a paper, a TDR or a slide;
- **views for the web**: the same figure as an HTML card. A small Polyidus icon on the card turns
  it around, and the back shows the item's record (stage and method, producer, sources,
  sign-offs, confidentiality, links and the change log), in a fixed, structured layout;
- **overlays** (planned, for Rhadamanthys): several items, or an item and the source figure it
  was extracted from, drawn on the same axes for review.

Polyidus also hosts **Phaedra**, the style presets (section 5). Phaedra ("the bright one") was a
Cretan princess, daughter of Minos; she decides how everything Polyidus draws looks. (Iris, goddess
of the rainbow, was the first idea, but the brief keeps Iris off the list because of IRIS-HEP.)

Requirements:

| # | Requirement |
|---|---|
| R1 | Callable from Rust applications (the orchestrator, Lynceus, later Rhadamanthys) |
| R2 | Callable from Python (agents, notebooks, other Daedalus tools) |
| R3 | Print-ready SVG, PNG and PDF: vector, fonts embedded, exact sizes |
| R4 | Web view with the flip card that reveals the Mneme record |
| R5 | Covers every Mneme mark: line, step, markers, hist, band, bar, cells, contour, wedge; multi-panel and twin axes |
| R6 | Pluggable styles (Phaedra), at least a house look and a ROOT-like HEP look |
| R7 | Overlays of items and of source figures (plan only) |
| R8 | Deterministic: the same item, style and Polyidus environment give byte-identical files, so a rendered figure can itself be hashed and recorded (Mneme `rendered_as` link) |

Out of scope for now: interactive data exploration (zoom, pan, brushing), 3D, animation, and
event displays.

## 2. Rendering engine: matplotlib

**Decided (Andi, 2026-12-07): matplotlib**, with [mplhep](https://github.com/scikit-hep/mplhep)
for the HEP look. It is the de facto standard for HEP figures, prints well, and its HEP styles
already exist. Rust applications use it through a **render worker in its own process**
(section 3.2), so no Rust application links Python.

### 2.1 Options considered

| Option | Rust apps | Print | Web | HEP look | Verdict |
|---|---|---|---|---|---|
| **matplotlib + mplhep, render worker for Rust** | separate process, JSON lines | very good; vector PDF, embedded fonts | static SVG in the card | best today (mplhep) | **chosen** |
| plotly (plotly.py / plotly.rs + plotly.js) | plotly.rs builds the figure JSON natively | needs headless Chrome (Kaleido v1, or WebDriver + Chrome in plotly.rs); measured about 2 s per file, PDF not byte-identical (creation date) | best: interactive out of the box | close with work (inside ticks, mirror, minor ticks), no ready HEP styles | possible later as an optional *interactive* view (section 6), not for print |
| Own layout in Rust → SVG; resvg → PNG; krilla/svg2pdf → PDF | native | good | same SVG | must be written | first spike of this plan; dropped for matplotlib, because writing the layout is the cost matplotlib already paid |
| Vega-Lite + vl-convert, Typst + Lilaq, young Rust crates (ruviz, charton, plotters) | | | | | not a fit for HEP figures today |

### 2.2 Spike (done today)

`spike/polyidus_spike.py` (about 170 lines) draws three Mneme conformance items
(`hist1d_generated`, `markers_extracted` with a band and log x, `line_generated` with a dashed
series) with matplotlib 3.11 in two presets: `daedalus` (house look) and `hep` (mplhep ROOT
style, scaled to a 4.8 × 3.6 in figure, Petroff palette). `spike/rust-client` is a 30-line Rust
program that starts the worker once (`polyidus_spike.py serve`) and sends one JSON line per
figure. Results:

- **Rust → worker works**: 9 files (3 items × SVG, PNG, PDF) in 2.6 s including Python start-up
  (importing matplotlib + mplhep: about 0.45 s, once); **0.15 to 0.25 s per file** after that.
  The Rust client binary is 0.6 MB and links nothing from Python.
- **Byte-identical output** across runs for all three formats, once the dates and software
  versions are switched off in the metadata (`metadata={"CreationDate": None, …}`) and
  `svg.hashsalt` is fixed.
- PDF is vector with embedded font subsets (`pdf.fonttype` 42): TeX Gyre Heros (from mplhep) for
  `hep`, DejaVu Sans for `daedalus`; text selectable (`pdftotext` returns the labels).
- matplotlib's mathtext typesets labels: the spike turns Mneme's plain `p_T [GeV]` into
  `$p_{T}$ [GeV]`.
- Lesson: matplotlib reads rcParams again when it saves, so the style must stay active through
  `savefig`, not only while drawing (otherwise tick labels fall back to the default font).

The site's flip-card demo is rendered by this spike at every build.

## 3. Architecture

### 3.1 Python package `polyidus` (the renderer)

| Module | What |
|---|---|
| `polyidus.figure` | Mneme item → matplotlib `Figure`: panels, axes (linear, log, category), marks (section 4), legend, colour bars, labels. Returns the `Figure`, so a caller can still adjust it. |
| `polyidus.phaedra` | Style presets (section 5): TOML files → rcParams (+ an optional mplhep base), inheritance, validation. |
| `polyidus.render` | `render(item, style="hep", fmt="pdf", width_mm=86) -> bytes`: deterministic save with provenance metadata (section 7). |
| `polyidus.card` | HTML for the flip card (section 6). |
| `polyidus.worker` | The render worker (3.2). |
| `polyidus.cli` | `polyidus render item.mneme.json -o fig.pdf --style hep --width 86mm`; `polyidus card`; `polyidus serve`; `polyidus styles`. |

```python
import mneme, polyidus
item = mneme.read("hist.mneme.json")
polyidus.render(item, style="hep", fmt="pdf", path="fig.pdf")
fig = polyidus.figure(item, style="daedalus")      # a matplotlib Figure, to tweak further
item                                               # in Jupyter: the flip card
```

Mneme is used through its Python package (`mneme.read`, verified items only), pinned by git
commit as Perdix pins it. Polyidus never renders data that came without its record: Mneme's
"never alone" rule carried into the viewer.

### 3.2 Render worker and Rust client

A Rust application starts `polyidus serve` once and keeps it; requests and answers are one JSON
object per line on stdin/stdout (protocol `polyidus/worker/1`):

```json
{"id": 7, "path": "hist.mneme.json", "style": "hep", "format": "pdf", "width_mm": 86, "out": "fig.pdf"}
{"id": 7, "ok": true, "out": "fig.pdf", "sha256": "…", "ms": 180}
```

- The item can be given by `path`, inline as `item`, or (later) by Mneme id with a catalogue.
- Without `out`, the file comes back base64-encoded in `data`.
- Errors are typed (`{"ok": false, "error": {"code": "invalid_item", "message": …}}`) and the
  worker keeps serving.
- Other requests: `card` (HTML), `styles` (list presets), `version` (Polyidus, matplotlib,
  mplhep and font versions, for provenance).

The **Rust crate `polyidus`** (`crates/polyidus`) is the client: it starts a small pool of
workers, restarts one that dies, applies timeouts, and gives Rust types:

```rust
let r = polyidus::Renderer::start(Config::default())?;        // finds the Python environment
let pdf: Vec<u8> = r.render(&item_path, "hep", Format::Pdf { width_mm: 86.0 })?;
```

The Python environment for the worker is a pinned virtual environment (a lock file in this
repository, installed with `uv`), so every Rust deployment renders with the same matplotlib,
mplhep and fonts; the Rust client checks the worker's `version` answer at start. An HTTP mode
for the same protocol (a shared render service for the Daedalus front end) can come later.

### 3.3 Dependencies

| Need | Choice | Notes |
|---|---|---|
| Plotting | matplotlib (PSF-based licence) | pinned |
| HEP look, fonts | mplhep (MIT), mplhep_data (TeX Gyre fonts, GUST licence) | ROOT base style for `hep` |
| Presets | TOML (`tomllib`, standard library) | |
| Mneme | `mneme` from git, pinned to a commit | reads and verifies every item; also brings pyarrow |
| Rust client | serde, serde_json; no Python linking | |

### 3.4 Fonts and labels

- **Fonts are bundled** with the package and registered with matplotlib's font manager, never
  taken from the system, so output is the same on every machine: TeX Gyre Heros (via
  mplhep_data) for `hep`; Archivo and IBM Plex for the house look (SIL OFL).
- **Labels**: matplotlib mathtext handles the TeX subset HEP axis labels need. Mneme labels are
  plain text today (`p_T [GeV]`), so Polyidus converts `x_y` to `$x_{y}$`. Full LaTeX (`usetex`)
  is an option per preset where a LaTeX installation exists.
- Proposal for Mneme: let `label` hold `$…$` (or add `label_tex`), so producers can say what
  they mean.

## 4. Figure model and marks

One Mneme description → one figure. Panels are laid out on a grid; each panel has x, y and
optionally y2. Every Mneme mark maps to matplotlib:

| Mark | Drawn with | Notes |
|---|---|---|
| `line` | `plot` | dash, width, optional markers from `style` |
| `step` | `stairs` / `plot(drawstyle=…)` | |
| `markers` | `errorbar` (`ex_*`, `ey_*`) | caps optional (Phaedra) |
| `hist` | `mplhep.histplot` | step, fill, or points with √N bars (`style.mode`); stacked when `extra.stacked` |
| `band` | `fill_between` | drawn under lines and markers |
| `bar` | `bar` by `label` or `x` | grouped / stacked |
| `cells` | `pcolormesh` / `mplhep.hist2dplot` + colour bar | hist2d, matrix |
| `contour` | `contour` on the `x, y, z` grid | levels from Phaedra or `extra` |
| `wedge` | `pie` | office look mainly |

Ratio panels and twin axes come from the description (multi-panel with shared x; `y2` via
`twinx`). Description `style` hints (colour, line style, marker) are honoured; Phaedra fills
everything else.

## 5. Phaedra: style presets

Phaedra owns how things look; Polyidus owns what is drawn. A preset is a TOML file that
becomes matplotlib rcParams on top of an optional base style:

```toml
[phaedra]
name = "hep"
extends = "base"
mplhep = "ROOT"          # optional base style from mplhep

[rc]                     # any matplotlib rcParams
"font.size" = 11
"xtick.minor.size" = 2.5
"legend.frameon" = false
"axes.prop_cycle" = ["#5790fc", "#f89c20", "#e42536", "#964a8b", "#9c9ca1", "#7a21dd"]  # Petroff 6

[figure]
width_mm = 86            # default print width (one column)
aspect = 0.75

[label]                  # optional experiment-style label, text from the caller
template = "{experiment} {status}"
```

First presets:

| Preset | Look |
|---|---|
| `daedalus` | house look: graphite ink, light grid, one orange accent, Archivo/Plex |
| `hep` | ROOT-like (mplhep ROOT base): TeX Gyre Heros, inward mirrored ticks, minor ticks, Petroff palette (colour-blind safe) |
| `print-bw` | greyscale, series told apart by dash and marker only |
| `office` | slide look: larger fonts, no mirrored ticks, light grid |

Rules: presets inherit (`extends`), are validated (unknown rcParams are an error), and their name
and a hash of the resolved rcParams are written into every output (section 7), so a figure says
which style made it. The same TOML also yields CSS custom properties for the web card, so card
chrome and figure match. mplhep's experiment styles (ATLAS, CMS, LHCb, ALICE) stay available as
bases for users' own presets; their labels are the experiments' to use.

## 6. Web view: the flip card

- **Front**: the figure (SVG rendered by matplotlib, the same as print), title, and a small
  Polyidus icon in a corner.
- **Back** (click the icon, or press Enter on it): the Mneme record, always in the same order:
  1. title and kind; id (short, copyable);
  2. **stage** and **method** (e.g. `extracted · direct`, with the method detail);
  3. producer (tool, version, run, agent, operator);
  4. sources (document + page + figure, generator + seed, items);
  5. **sign-offs** (tag, by, role, when), and missing sign-offs once Rhadamanthys defines which are
     required;
  6. **confidentiality** level and access groups; licence; retention;
  7. links to other items (`derived_from`, `rendered_as`, …), each a link to that item's card;
  8. the change log (seq, action, by, when) with the result of the hash-chain check.
- Downloads on the back: SVG, PNG, PDF, and the Mneme file.
- Hover read-out: matplotlib can tag artists with `gid`, which end up as SVG ids; the card maps
  them back to table rows, so hovering a marker or bin shows the exact row.
- Delivered as a framework-free web component (`<polyidus-card>`, one JS and one CSS file, no
  build step), plus server-side HTML from `polyidus card`, so a static page, a notebook and the
  Daedalus front end all show the same card.
- Optional later: an **interactive** mode (zoom, pan) drawn by plotly.js in the browser from the
  same Mneme data, behind a toggle on the card. The SVG stays the reference view.
- Polyidus shows what it is given. Access control is the catalogue's job (Mneme
  `viewer_groups`); a card for a non-open item carries its level and groups on the front too.

## 7. Print view and provenance in files

Every output carries the item id, the record head (last log hash), the Phaedra preset and hash,
and the Polyidus, matplotlib and mplhep versions, invisibly, through matplotlib's `metadata`:

- SVG: `<metadata>` (RDF: description field);
- PDF: the document info dictionary (and XMP later);
- PNG: a text chunk.

No dates, so files stay byte-identical (R8). That lets Ariadne trace a figure back to its item
even after it is pasted into a document, and it is what Mneme's planned blob items can build on.

**Watermarking (left open, as asked).** Options to decide later: a thin footer strip with the
short id, stage and level; a QR code linking to the catalogue entry; a diagonal "INTERNAL" or
"RESTRICTED" mark for non-open items; or invisible only (the metadata above).

## 8. Overlays for Rhadamanthys (plan only)

Rhadamanthys reviews and signs off what Lynceus extracted. Polyidus gives it these views:

1. **Item over item.** Several Mneme items on the same axes, each with a role that Phaedra
   styles: `reference` (generated or read truth), `candidate` (extracted), `other`. Axes must
   agree in quantity and unit (checked from the descriptions). An optional residual or ratio
   panel is computed where the x values or bins match, and marked as interpolated where they do
   not.
   ```python
   polyidus.overlay(truth, [(extracted, "candidate")], residuals=True, style="hep")
   ```
2. **Item over its source figure.** The page region of the source document (Mneme source
   `document` + locator) rendered to an image and placed under the axes with `imshow(extent=…)`
   using the axis calibration Lynceus found, so the re-drawn data should land exactly on the
   original drawing. Needs: Lynceus's calibration (page↔data per axis) stored with the extracted
   item. Proposal for Mneme: a structured `core.method.calibration`, next to today's free-text
   `detail`. Rendering the PDF page: a permissively licensed renderer (pypdfium2, or hayro through
   Lynceus); not PyMuPDF (AGPL).
3. **Web review modes**: side by side, overlay with an opacity slider, blink, and swipe; points
   that differ by more than a tolerance highlighted.
4. **Review notes pinned in data coordinates**: stored by Rhadamanthys (as Mneme links or its own
   records); Polyidus only draws them.

None of this is built until Rhadamanthys exists; the figure code keeps layers and roles from
the start so nothing has to be redone.

## 9. Repository, CI, site and look

```
polyidus/
  pyproject.toml
  src/polyidus/                 # figure, phaedra, render, card, worker, cli
  src/polyidus/phaedra/*.toml   # the presets
  src/polyidus/fonts/           # bundled OFL fonts + licences
  src/polyidus/web/             # polyidus-card.{js,css}
  crates/polyidus/              # Rust client for the render worker
  tests/                        # goldens: SVG text + PNG/PDF hashes; worker protocol tests
  tools/build_site.py           # GitHub Pages
  site/assets/                  # logos from niaux-dev/daedalus logos/{light,dark}
  spike/                        # milestone-0 spike, removed in milestone 2
  uv.lock                       # the pinned render environment
  PLAN.md  README.md
```

- **Tests**: every Mneme conformance item rendered in every preset; goldens are the SVG text
  (line-oriented, readable diffs, no big JSON) plus hashes of PNG and PDF, valid for the pinned
  environment. A determinism test renders twice and compares bytes. Rust tests start a real
  worker and render through it.
- **Cross-check (tests only)**: Lynceus can read Polyidus's own PDFs back; numbers in, numbers
  out is an independent check of both. Perdix items can be used as fixtures, but Polyidus has no
  dependency on Perdix.
- **CI** (`ci.yml`): ruff + pytest, `cargo fmt --check`, `clippy -D warnings`, `cargo test`
  (with a worker), and the `pages` job on push to `main`, same shape as Perdix, Lynceus and
  Mneme.
- **Site** (niaux-dev.github.io/polyidus): the flip-card gallery: every conformance item in every
  preset, with downloads. Today it shows the spike output.
- **Logo**: `polyidus-logo.svg` and `polyidus-icon.svg` from the niaux-dev/daedalus logo pack, in
  `site/assets/`, inlined in README and site. The icon is also the flip button on the card.

## 10. Milestones (one PR each)

1. **Plan + scaffold** (this PR): PLAN, README, logos, `.gitignore`, spike (matplotlib renderer,
   worker, Rust client), site with the flip-card demo, Pages workflow.
2. **Core package**: `polyidus.figure` for one panel, marks `line`, `step`, `markers`, `hist`,
   `band`; Phaedra presets `daedalus` and `hep` from TOML; deterministic SVG, PNG, PDF with
   provenance metadata; bundled fonts; label conversion; CLI; goldens on the Mneme conformance
   items.
3. **Render worker + Rust client**: protocol `polyidus/worker/1`, pool, restarts, timeouts, typed
   errors; pinned environment (`uv.lock`); Rust tests through a real worker.
4. **Web card**: `<polyidus-card>`, `polyidus card`, hover read-out, the site gallery built from
   it.
   *Started early (2026-12-07)*: `polyidus.card` (server-side card HTML, CSS, icon, flip script)
   so the Perdix gallery can show its figures as flip cards. Since 2026-12-08 it reads items
   through the pinned `mneme` package (`polyidus.items.view`) and verifies them; Polyidus keeps
   no copy of the Mneme format. Bumping the pin is how Polyidus follows a Mneme change.
5. **All marks**: `bar`, `cells` + colour bar, `contour`, `wedge`; multi-panel, ratio, twin y.
6. **More presets**: `print-bw`, `office`, user presets from a file, palette checks
   (colour-blind, greyscale).
7. **Overlays** (Rhadamanthys groundwork): layers, roles, residual panel, source underlay.
   *Started early (2026-12-10)*: `polyidus.overlay` lays a redraw of an extracted item over its
   source page with a fader (section 8, points 2 and 3). The placement comes from the item's
   document source `locator`, which Lynceus writes (page size; per panel the frame box, each
   axis's page direction, scale and values at the frame edges), so Mneme needs no change.
8. Optional: interactive card mode (plotly.js), HTTP mode for the worker.

Tables follow when Mneme has `mneme/table/1`. Until then there are no table items to show:
`polyidus.items.view` refuses any content schema other than `mneme/plot/1`.

## 11. Needs from other components

- **Mneme**: `$…$` in labels or a `label_tex` field (3.4); structured calibration on extracted
  items (8); blob items for rendered figures (7); tables (`mneme/table/1`).
- **Lynceus**: write its axis calibration into the extracted item's record (8). *Done
  2026-12-10* as the document source's `locator` (page size and frames).
- **Rhadamanthys**: which sign-off tags are required per stage, so the card can show what is
  missing.

## 12. Choices

Decided (2026-12-07):
- **Rendering engine**: matplotlib (+ mplhep); Rust applications call a render worker in a
  separate process (Andi).
- **Name of the style presets**: Phaedra, not Iris (clash with IRIS-HEP) (Andi).

Open, for Andi:

1. **Worker transport**: JSON lines over stdin/stdout (recommended; simplest, no ports), or
   HTTP from the start.
2. **Worker environment**: a pinned `uv` environment that Polyidus ships (recommended), or
   whatever Python the host application provides.
3. **Fonts bundled** (recommended) or taken from the system.
4. **First presets**: `daedalus` and `hep` (recommended), then `print-bw`, `office`.
5. **Interactive card mode** with plotly.js later, or SVG only.
6. **Watermark for print**: left open (section 7).
