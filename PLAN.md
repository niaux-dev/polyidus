# Polyidus — plan for the Daedalus viewer library

*Draft 2026-12-07, for review. The key decision is the rendering engine (section 2).*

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

Requirements, from the request:

| # | Requirement |
|---|---|
| R1 | Callable from Rust applications (the orchestrator, Lynceus, later Rhadamanthys) |
| R2 | Callable from Python (agents, notebooks, Perdix-style tools) |
| R3 | Print-ready SVG, PNG and PDF: vector, fonts embedded, exact sizes |
| R4 | Web view with the flip card that reveals the Mneme record |
| R5 | Covers every Mneme mark: line, step, markers, hist, band, bar, cells, contour, wedge; multi-panel and twin axes |
| R6 | Pluggable styles (Phaedra), at least a house look and a ROOT-like HEP look |
| R7 | Overlays of items and of source figures (plan only) |

Two more that follow from how Daedalus works:

| # | Requirement |
|---|---|
| R8 | Deterministic: the same item, style and Polyidus version give byte-identical files, so a rendered figure can itself be hashed and recorded (Mneme `rendered_as` link) |
| R9 | No heavy runtime: no Python interpreter, browser or JavaScript engine inside a Rust application |

Out of scope for now: interactive data exploration (zoom, pan, brushing), 3D, animation, and
event displays.

## 2. Key decision: the rendering engine

### 2.1 Options

| Option | R1 Rust | R2 Python | R3 print | R4 web | R5/R6 HEP look | R8/R9 | Verdict |
|---|---|---|---|---|---|---|---|
| **A. Own layout in Rust → SVG; resvg → PNG; svg2pdf/krilla → PDF** | native | PyO3 wheel | vector PDF, embedded font subsets | same SVG inline | we write it, so we get exactly what HEP wants | yes; no runtime | **recommended** |
| B. Vega-Lite spec + vl-convert (Rust) + vega-embed (web) | yes, but embeds Deno/V8 | `vl-convert-python` | via svg2pdf (the same crate as A) | best: interactive out of the box | step hists, caps, minor log ticks, ratio panels, ROOT look all fight the grammar | V8 in every Rust app | strong for dashboards, weak for HEP figures |
| C. Typst + Lilaq (Typst plotting package) | `typst` crate | via Typst CLI or bindings | excellent, with real math typesetting | static SVG only | themes, but Lilaq is a young package we would drive by generating Typst source | yes | keep as the **math label** engine (section 3.4), not the plot engine |
| D. matplotlib + mplhep (as Perdix) | only by embedding Python | native | very good | separate path needed | best HEP look today | Python inside Rust apps | no: fails R1/R9 |
| E. Young Rust plotting crates (ruviz 0.15, charton 0.9, plotters 0.3) | native | partly | ruviz/charton have PDF features | partly | general-purpose, not HEP; one maintainer each; plotters has no PDF and no release since 2024 | yes | watch; do not build on them |

### 2.2 Recommendation: option A

Polyidus does its own **layout** (axes, ticks, labels, legend, panels: the part that decides
whether a plot looks like a HEP plot) and writes **SVG** as its one native output. Everything
else is done by mature, pure-Rust crates from the resvg / Typst family that are already used in
production by millions of downloads:

```
Mneme item ─────┐
                ├─▶ Figure (layout, in Rust) ──▶ SVG ──┬─▶ web card (inline SVG + record)
Phaedra style ──┘                                      ├─▶ PNG  (resvg + tiny-skia)
                                                       └─▶ PDF  (krilla-svg / svg2pdf, fonts subset and embedded)
```

Why:

- **One engine for all consumers.** The web card and the PDF show the same SVG, drawn by the
  same code, from Rust, Python and the CLI alike. No second renderer that drifts.
- **HEP look is under our control.** ROOT-style ticks inside on all four sides, minor log ticks,
  step histograms with √N bars, ratio panels, experiment-style labels: these are layout choices,
  and in option A they are ours, not a fight with someone else's grammar.
- **Overlays need exact transforms.** Rhadamanthys must place a source figure under re-drawn data
  (section 8). Polyidus owns the page↔data transform of every axis, so it can do that exactly.
- **Light and deterministic.** No V8, no Python, no browser. Pure Rust, so it also compiles to
  WebAssembly later.
- **Licences.** resvg, usvg, tiny-skia, svg2pdf, krilla: MIT OR Apache-2.0; same as Daedalus.

The cost is that we write the layout ourselves: tick finding, label placement, legend placement,
colour bars, multi-panel grids. That is a few thousand lines, and it is exactly the part where
every general-purpose library would need fighting anyway.

### 2.3 Spike (done today)

A 270-line Rust program (`spike/`, to be removed in milestone 2) reads three Mneme conformance
items (`hist1d_generated`, `markers_extracted` with a band, `line_generated` with two series and a
dashed line), lays out axes, ticks, labels and legend itself, writes SVG, and converts it with
resvg 0.50 to PNG and with svg2pdf 0.13 to PDF, in two styles (a house look and a ROOT-like look
with inward, mirrored ticks and minor ticks, Petroff palette). Results:

- SVG in under 0.3 ms, PDF in about 10 ms, PNG (2x) in about 30 ms per figure (release build).
- PDF is vector, with the font subset embedded (`pdffonts`: Liberation Sans, CID TrueType,
  embedded, subset, Unicode), and the text is selectable (`pdftotext` returns the labels).
- **Byte-identical** PDF and PNG across runs (same md5).
- Release binary with resvg + svg2pdf: 10.6 MB (unstripped).
- Visible gaps, as expected for a spike: `p_T` is printed literally (needs label markup,
  section 3.4); the band is drawn over the markers (needs z-order by mark).

The spike output is on the scaffold site (section 9) as the flip-card demo.

## 3. Architecture

### 3.1 Crates

| Crate | What |
|---|---|
| `polyidus-figure` | Figure model and layout: panels, axes (linear, log, category), tick finding, label and legend placement, colour bars, marks. Input: Mneme description + data table. Output: a scene of positioned primitives with the page↔data transform per axis. |
| `polyidus-phaedra` | Style presets (section 5): load, inherit, validate. |
| `polyidus-svg` | Scene → SVG. Stable element order, fixed ids, numbers rounded to 0.01 pt. Data attributes on marks (`data-series`, `data-row`) for the web card. |
| `polyidus-raster` | SVG → PNG via resvg, at a given DPI. |
| `polyidus-pdf` | SVG → PDF via krilla-svg (or svg2pdf, see 3.3). |
| `polyidus-text` | Fonts (bundled, section 3.4), text measuring (rustybuzz), label markup. |
| `polyidus` | Facade: `render(&Item, &Style, Format) -> Vec<u8>`, `card(&Item, &Style) -> Html`. |
| `polyidus-cli` | `polyidus render item.mneme.json -o fig.pdf --style hep --size 8.6cm`; `polyidus card`; `polyidus styles`. |
| `polyidus-py` | PyO3 + maturin wheel: `polyidus.render(item, style="hep", fmt="pdf")`, Jupyter `_repr_svg_` / `_repr_html_`. |
| `polyidus-wasm` (later) | The same layout in the browser, for re-styling a card without a server. |

Mneme is used through its Rust crate (`mneme::read`, verified items only), pinned by git commit
like Perdix pins Mneme in Python. Polyidus never renders data that came without its record: that
is Mneme's "never alone" rule carried into the viewer.

### 3.2 Interfaces

```rust
let item  = mneme::read("hist.mneme.json")?;
let style = polyidus::phaedra::preset("hep")?;
let pdf   = polyidus::render(&item, &style, Format::Pdf { width_mm: 86.0 })?;
let card  = polyidus::card(&item, &style)?;   // HTML fragment: inline SVG + record back
```

```python
import mneme, polyidus
item = mneme.read("hist.mneme.json")
polyidus.render(item, style="hep", fmt="pdf", path="fig.pdf")
item                                         # in Jupyter: the flip card
```

### 3.3 Dependencies

| Need | Choice | Notes |
|---|---|---|
| SVG parse/normalise | usvg | One version across the workspace. |
| PNG | resvg + tiny-skia | 2D renderer, pure Rust, anti-aliased, deterministic. |
| PDF | krilla-svg 0.8 (on krilla) | Same authors as svg2pdf; krilla is the newer PDF engine (used by Typst). Pin resvg/usvg to the version krilla-svg uses (0.47) so there is one usvg. Fallback: svg2pdf 0.13 (the spike), which pulls usvg 0.45. |
| Text shaping | rustybuzz + fontdb | Measuring labels for layout; resvg uses the same. |
| Math labels | own TeX subset (3.4); Typst math later, optional | |
| Python | PyO3 + maturin | Same as Lynceus. |

### 3.4 Fonts and labels

- **Fonts are bundled** in the crate (all SIL OFL or GUST licence), never taken from the
  system, so output is the same on every machine: TeX Gyre Heros (Helvetica-like, the ROOT
  look), Archivo + IBM Plex Mono (the Daedalus house look), STIX Two Math (math symbols).
- **Label markup**: Mneme labels are plain text today (`p_T [GeV]`, `σ(d0) [µm]`). Polyidus
  reads a small TeX subset: `_` and `^` with or without braces, `\sqrt`, Greek letters by name,
  `\mathrm`, and `$…$` to switch. That covers HEP axis labels. Full math (fractions, stacked
  limits) can come later through the `typst` crate's math layout as an optional feature.
- Proposal for Mneme: an optional `label_tex` (or a rule that `label` may hold `$…$`), so
  producers can say what they mean. Until then Polyidus applies the subset to `label`.

## 4. Figure model and marks

One Mneme description → one figure. Panels are laid out on a grid; each panel has x, y and
optionally y2. Every Mneme mark gets a renderer:

| Mark | Drawn as | Notes |
|---|---|---|
| `line` | polyline | dash, width, optional markers from `style` |
| `step` | stairs | |
| `markers` | symbols + error bars (`ex_*`, `ey_*`) | caps optional (Phaedra) |
| `hist` | step outline, filled, or points with √N bars | from `style.mode`; stacked when several share a panel and `extra.stacked` |
| `band` | filled polygon `y_lo`..`y_hi` | drawn under lines and markers (z-order by mark) |
| `bar` | bars by `label` or `x` | grouped / stacked |
| `cells` | rectangles coloured by `z` + colour bar | hist2d, matrix |
| `contour` | marching squares on the `x, y, z` grid | levels from Phaedra or `extra` |
| `wedge` | pie | office look mainly |

Ratio panels and twin axes come from the description (multi-panel with shared x; `y2`).
Description `style` hints (colour, line style, marker) are honoured; Phaedra fills everything else.

## 5. Phaedra: style presets

Phaedra owns how things look; Polyidus owns what is drawn. A preset is a TOML file:

```toml
[phaedra]
name = "hep"
extends = "base"

[font]
family = "TeX Gyre Heros"
size_pt = 9            # at the figure's print width

[axes]
ticks = "in"           # in | out
mirror = true          # ticks on top and right too
minor = true
frame_width_pt = 0.8
grid = false

[palette]
series = ["#5790fc", "#f89c20", "#e42536", "#964a8b", "#9c9ca1", "#7a21dd"]   # Petroff 6
sequential = "viridis"

[legend]
frame = false
position = "best"

[label]                 # optional experiment-style label, text from the caller
template = "{experiment} {status}"
```

First presets:

| Preset | Look |
|---|---|
| `daedalus` | house look: graphite ink, light grid, one orange accent, Archivo/Plex |
| `hep` | ROOT-like: Helvetica-like font, inward mirrored ticks, minor ticks, Petroff palette (colour-blind safe) |
| `print-bw` | greyscale, series told apart by dash and marker only |
| `office` | slide look: larger fonts, no mirrored ticks, light grid |

Rules: presets inherit (`extends`), are validated against a schema, and their name and a hash
of the resolved preset are written into every output (section 7), so a figure says which style
made it. The same TOML also yields CSS custom properties for the web card, so card chrome and
figure match. Experiment-specific looks (ATLAS, CMS, LHCb) are left to users' own presets, as
their labels are the experiments' to use.

## 6. Web view: the flip card

- **Front**: the figure (inline SVG), title, and a small Polyidus icon in a corner.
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
- Hovering a marker or bin shows the exact table row (`data-row` on each mark).
- Delivered as a framework-free web component (`<polyidus-card>`, one JS and one CSS file, no
  build step), plus server-side HTML from `polyidus card`, so a static page, a notebook and the
  Daedalus front end all show the same card.
- Polyidus shows what it is given. Access control is the catalogue's job (Mneme
  `viewer_groups`); a card for a non-open item carries its level and groups on the front too.

## 7. Print view and provenance in files

Every output carries the item id, the record head (last log hash), the Phaedra preset and hash,
and the Polyidus version, invisibly:

- SVG: `<metadata>` element and `data-mneme-id` on the root;
- PDF: XMP metadata and the document info dictionary;
- PNG: an `iTXt` chunk.

That lets Ariadne trace a figure back to its item even after it is pasted into a document, and it
is what Mneme's planned blob items (`mneme/blob`) can build on.

**Watermarking (left open, as asked).** Options to decide later: a thin footer strip with the
short id, stage and level; a QR code linking to the catalogue entry; a diagonal "INTERNAL" or
"RESTRICTED" mark for non-open items; or invisible only (the metadata above).

## 8. Overlays for Rhadamanthys (plan only)

Rhadamanthys reviews and signs off what Lynceus extracted. Polyidus gives it these views:

1. **Item over item.** Several Mneme items on the same axes, each with a role that Phaedra styles:
   `reference` (generated or read truth), `candidate` (extracted), `other`. Axes must agree in
   quantity and unit (checked from the descriptions). An optional residual or ratio panel is
   computed where the x values or bins match, and marked as interpolated where they do not.
   ```rust
   Figure::from(&truth).layer(&extracted, Role::Candidate).residuals(true)
   ```
2. **Item over its source figure.** The page region of the source document (Mneme source
   `document` + locator) rendered to an image and placed under the axes using the axis
   calibration Lynceus found, so the re-drawn data should land exactly on the original drawing.
   Needs: Lynceus's calibration (page↔data per axis) stored with the extracted item. Proposal for
   Mneme: a structured `core.method.calibration`, next to today's free-text `detail`.
   Rendering the PDF page: hayro (pure Rust, the same family Lynceus uses to read PDFs).
3. **Web review modes**: side by side, overlay with an opacity slider, blink, and swipe; points
   that differ by more than a tolerance highlighted.
4. **Review notes pinned in data coordinates**: stored by Rhadamanthys (as Mneme links or its own
   records); Polyidus only draws them.

None of this is built until Rhadamanthys exists; the figure model keeps layers and per-axis
transforms from the start so nothing has to be redone.

## 9. Repository, CI, site and look

```
polyidus/
  Cargo.toml                    # workspace
  crates/polyidus-figure, -phaedra, -text, -svg, -raster, -pdf, polyidus, -cli, -py
  styles/*.toml                 # Phaedra presets
  fonts/                        # bundled OFL/GUST fonts + licences
  web/polyidus-card.{js,css}    # the flip-card web component
  tests/                        # goldens: SVG (line-oriented text) + PNG/PDF hashes
  tools/build_site.py           # GitHub Pages
  site/assets/                  # logos from niaux-dev/daedalus logos/{light,dark}
  spike/                        # milestone-0 spike, removed in milestone 2
  PLAN.md  README.md
```

- **Tests**: every Mneme conformance item rendered in every preset; goldens are the SVG text
  (line-oriented, readable diffs, no big JSON) plus hashes of PNG and PDF. A determinism test
  renders twice and compares bytes. Python tests through the wheel.
- **Cross-check (tests only)**: Lynceus can read Polyidus's own PDFs back; numbers in, numbers
  out is an independent check of both. Perdix items can be used as fixtures, but Polyidus has no
  dependency on Perdix.
- **CI** (`ci.yml`): `cargo fmt --check`, `clippy -D warnings`, `cargo test`, maturin + pytest,
  and a `pages` job on push to `main`, same shape as Perdix, Lynceus and Mneme.
- **Site** (niaux-dev.github.io/polyidus): the flip-card gallery: every conformance item in every
  preset, with downloads. Today it shows the spike output.
- **Logo**: `polyidus-logo.svg` and `polyidus-icon.svg` from the niaux-dev/daedalus logo pack, in
  `site/assets/`, inlined in README and site. The icon is also the flip button on the card.

## 10. Milestones (one PR each)

1. **Plan + scaffold** (this PR): PLAN, README, logos, `.gitignore`, spike, site with the
   flip-card demo, Pages workflow.
2. **Core**: workspace, figure layout for one panel (linear/log axes, ticks, labels, legend),
   marks `line`, `step`, `markers`, `hist`, `band`; presets `daedalus` and `hep`; SVG, PNG, PDF;
   bundled fonts and label markup; CLI; goldens on the Mneme conformance items.
3. **Web card**: `<polyidus-card>`, `polyidus card`, the site gallery built from it.
4. **All marks**: `bar`, `cells` + colour bar, `contour`, `wedge`; multi-panel, ratio, twin y.
5. **Python**: wheel, Jupyter display; Perdix-style items in notebooks.
6. **Phaedra presets**: `print-bw`, `office`, user presets from a file, palette checks
   (colour-blind, greyscale).
7. **Overlays** (Rhadamanthys groundwork): layers, roles, residual panel, source underlay.
8. **WebAssembly** build for client-side restyling.

Tables follow when Mneme has `mneme/table/1`.

## 11. Needs from other components

- **Mneme**: optional TeX label field or `$…$` convention (3.4); structured calibration on
  extracted items (8); blob items for rendered figures (7); tables (`mneme/table/1`).
- **Lynceus**: write its axis calibration into the extracted item's record (8).
- **Rhadamanthys**: which sign-off tags are required per stage, so the card can show what is
  missing.

## 12. Choices

Decided (2026-12-07):
- **Name of the style presets**: Phaedra (`polyidus-phaedra`), not Iris (clash with IRIS-HEP).

Open, for Andi:

1. **Rendering engine**: A, own Rust layout + resvg/krilla (recommended, section 2), or B,
   Vega-Lite + vl-convert.
2. **Fonts bundled** (recommended) or taken from the system.
3. **First presets**: `daedalus` and `hep` (recommended), then `print-bw`, `office`.
4. **Watermark for print**: left open (section 7).
