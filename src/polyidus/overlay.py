"""Overlay: an extracted item redrawn on top of the source figure it was read from, with a fader.

Lynceus reads numbers out of a figure and writes them as a Mneme item (stage ``extracted``). To
check such an item by eye, Polyidus redraws its data exactly where the source drew it and lays
the redraw over the source; a fader moves between the two:

    import polyidus
    from polyidus import overlay

    png = overlay.render_source("fig01.pdf")                 # the source page as PNG bytes
    Path("fig01.png").write_bytes(png)
    html = polyidus.assets() + overlay.view("fig01.mneme.json", source="fig01.png")
    # or on a flip card, the record on the back:
    html = polyidus.assets() + polyidus.card(item, figure_html=overlay.view(item, source="fig01.png"))

The placement comes from the item's record: the document source's ``locator`` holds the page
size and, for each panel, the frame box on the page and each axis's direction, scale and values
at the frame edges (written by Lynceus). The redraw is a transparent page of the same size, so
image and redraw line up when both are scaled to the same box. Fader left: the source alone;
middle: both; right: the redraw alone.

``composite()`` writes the same overlay as a static PNG, SVG or PDF (source under the redraw).

What is drawn, in one colour (``color``): lines and contour lines as lines, markers as open
circles with their error bars, histograms as outlined steps (stacked histograms stacked), bands
as a light fill with edge lines, bars as outlines (a grouped bar chart's values as lines across
the category), 2D cells as outlines with their values when there are few. Pies have no axes to
place them by, and marks the drawing has no frame for are skipped; ``redraw()`` names them.

Needs matplotlib, and pypdfium2 to render a PDF source (``pip install "polyidus[overlay]"``).
"""

from __future__ import annotations

import base64
import html
import io
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from os import PathLike
from pathlib import Path
from typing import Any

from .items import item_with_data

#: The redraw's colour: a magenta that few plotting styles use for data.
COLOR = "#D6006F"


class OverlayError(ValueError):
    """The item cannot be laid over its source (no locator, nothing that can be placed)."""


# --- placement ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class AxisPlace:
    """One item axis on the page: along the page's "x" or "y", its scale and its values at the
    frame's lower and upper edge in that direction."""
    along: str
    scale: str
    edges: tuple[float, float]


@dataclass(frozen=True)
class Frame:
    panel: int
    bbox: tuple[float, float, float, float]      # page points, origin bottom-left
    x: AxisPlace
    y: AxisPlace
    y2: AxisPlace | None = None


@dataclass(frozen=True)
class Placement:
    page: int
    page_size: tuple[float, float]
    frames: tuple[Frame, ...]


def _axis(d: Mapping, where: str) -> AxisPlace:
    try:
        along, scale = d["along"], d.get("scale", "linear")
        e0, e1 = (float(v) for v in d["edges"])
    except (KeyError, TypeError, ValueError) as err:
        raise OverlayError(f"{where}: needs along and two edges") from err
    if along not in ("x", "y") or scale not in ("linear", "log"):
        raise OverlayError(f"{where}: along {along!r}, scale {scale!r}")
    if e0 == e1 or (scale == "log" and (e0 <= 0 or e1 <= 0)):
        raise OverlayError(f"{where}: edges {e0}, {e1} span nothing")
    return AxisPlace(along, scale, (e0, e1))


def placement(record: Mapping) -> Placement:
    """Where the item's panels sit on its source page, from the first document source that has
    a locator with frames (Lynceus writes one)."""
    for s in record.get("core", {}).get("sources", []):
        loc = s.get("locator") if s.get("kind") == "document" else None
        if not isinstance(loc, Mapping) or "page_size" not in loc:
            continue
        frames = []
        for i, f in enumerate(loc.get("frames") or []):
            where = f"locator frame {i}"
            x, y = _axis(f["x"], where + " x"), _axis(f["y"], where + " y")
            if x.along == y.along:
                raise OverlayError(f"{where}: x and y both along {x.along}")
            y2 = _axis(f["y2"], where + " y2") if f.get("y2") else None
            b = tuple(float(v) for v in f["bbox"])
            if not (b[0] < b[2] and b[1] < b[3]):
                raise OverlayError(f"{where}: empty box {b}")
            frames.append(Frame(int(f["panel"]), b, x, y, y2))
        w, h = (float(v) for v in loc["page_size"])
        return Placement(int(loc.get("page", s.get("page", 0))), (w, h), tuple(frames))
    raise OverlayError("the item's record has no document source with a locator: it does not say "
                       "where its data sits on a source page (extract it with Lynceus)")


# --- source -------------------------------------------------------------------------------------

def render_source(path: str | PathLike, *, page: int = 0, scale: float = 2.0) -> bytes:
    """The source page as PNG bytes, ``scale`` pixels per point (PDF via pypdfium2).

    An SVG source needs no rendering: use the file itself as the view's ``source``.
    """
    try:
        import pypdfium2 as pdfium
    except ImportError as err:  # pragma: no cover - optional dependency
        raise ImportError('rendering a PDF needs pypdfium2: pip install "polyidus[overlay]"') from err
    doc = pdfium.PdfDocument(str(path))
    try:
        img = doc[page].render(scale=scale).to_pil()
    finally:
        doc.close()
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


# --- the redraw ---------------------------------------------------------------------------------

@dataclass
class Redraw:
    """The redraw as a file (``data``, ``fmt``), with the marks that could not be placed."""
    data: bytes
    fmt: str
    page_size: tuple[float, float]
    skipped: list[str] = field(default_factory=list)

    def data_uri(self) -> str:
        mime = {"svg": "image/svg+xml", "png": "image/png", "pdf": "application/pdf"}[self.fmt]
        return f"data:{mime};base64,{base64.b64encode(self.data).decode('ascii')}"


def _plt():
    try:
        import matplotlib
    except ImportError as err:  # pragma: no cover - optional dependency
        raise ImportError('the overlay needs matplotlib: pip install "polyidus[overlay]"') from err
    matplotlib.use("Agg", force=False)
    import matplotlib.pyplot as plt
    return plt


def _rows(data: Mapping[str, list], si: int) -> list[dict]:
    n = len(data["series"])
    cols = [c for c in data if c != "series"]
    return [{c: data[c][i] for c in cols} for i in range(n) if data["series"][i] == si]


def _set(ax, horizontal: AxisPlace, vertical: AxisPlace) -> None:
    ax.set_axis_off()
    ax.set_xscale(horizontal.scale)
    ax.set_yscale(vertical.scale)
    ax.set_xlim(*horizontal.edges)
    ax.set_ylim(*vertical.edges)
    ax.margins(0)


class _Panel:
    """Draws item coordinates (x, y) on a frame: swaps them when the item's x runs along the
    page's y (a horizontal bar chart)."""

    def __init__(self, ax, ax2, frame: Frame, color: str):
        self.ax, self.ax2, self.frame, self.color = ax, ax2, frame, color
        self.swap = frame.x.along == "y"

    def axes(self, y_axis: str):
        return self.ax2 if y_axis == "y2" and self.ax2 is not None else self.ax

    def hv(self, x, y):
        return (y, x) if self.swap else (x, y)

    def floor(self, y_axis: str) -> float | None:
        """Lowest value drawable on a log value axis (zero is drawn on the frame's floor)."""
        a = self.frame.y2 if y_axis == "y2" and self.frame.y2 else self.frame.y
        return min(a.edges) if a.scale == "log" else None


def _clean(v, floor):
    if v is None:
        return math.nan
    return max(v, floor) if floor is not None else v


def _line(p: _Panel, rows, y_axis, dash=None):
    ax = p.axes(y_axis)
    pts = [(r["x"], r["y"]) for r in rows if r.get("x") is not None and r.get("y") is not None]
    if not pts:
        return
    xs, ys = zip(*pts)
    h, v = p.hv(xs, ys)
    ax.plot(h, v, color=p.color, lw=1.3, solid_capstyle="round", linestyle=dash or "-")


def _markers(p: _Panel, rows, y_axis):
    ax = p.axes(y_axis)
    lw = 0.9
    for r in rows:
        x, y = r.get("x"), r.get("y")
        if x is None or y is None:
            continue
        ey = (r.get("ey_lo"), r.get("ey_hi"))
        ex = (r.get("ex_lo"), r.get("ex_hi"))
        if any(e is not None for e in ey):
            lo, hi = y - (ey[0] or 0), y + (ey[1] or 0)
            fl = p.floor(y_axis)
            if fl is not None:
                lo = max(lo, fl)
            (h0, v0), (h1, v1) = p.hv(x, lo), p.hv(x, hi)
            ax.plot([h0, h1], [v0, v1], color=p.color, lw=lw)
        if any(e is not None for e in ex):
            (h0, v0), (h1, v1) = p.hv(x - (ex[0] or 0), y), p.hv(x + (ex[1] or 0), y)
            ax.plot([h0, h1], [v0, v1], color=p.color, lw=lw)
        h, v = p.hv(x, y)
        ax.plot([h], [v], marker="o", ms=5, mfc="none", mec=p.color, mew=1.1, ls="none")


def _hist(p: _Panel, rows, y_axis, base=None):
    """Outlined steps; ``base`` maps (x_lo, x_hi) to the top of the stack below (stacked)."""
    ax = p.axes(y_axis)
    fl = p.floor(y_axis)
    bins = sorted((r["x_lo"], r["x_hi"], r["y"], r) for r in rows
                  if None not in (r.get("x_lo"), r.get("x_hi"), r.get("y")))
    tops = {}
    prev = None
    for lo, hi, y, r in bins:
        b = base.get((lo, hi), 0.0) if base is not None else 0.0
        top = b + y
        tops[(lo, hi)] = top
        t = _clean(top, fl)
        (h0, v0), (h1, v1) = p.hv(lo, t), p.hv(hi, t)
        ax.plot([h0, h1], [v0, v1], color=p.color, lw=1.3)
        # the riser from the previous bin (or the floor) to this one
        start = prev[1] if prev is not None and math.isclose(prev[0], lo, rel_tol=1e-9, abs_tol=1e-12) \
            else _clean(b if base is not None else (fl if fl is not None else 0.0), fl)
        (h0, v0), (h1, v1) = p.hv(lo, start), p.hv(lo, t)
        ax.plot([h0, h1], [v0, v1], color=p.color, lw=1.3)
        prev = (hi, t)
        ey = (r.get("ey_lo"), r.get("ey_hi"))
        if any(e is not None for e in ey):
            c = 0.5 * (lo + hi) if p.frame.x.scale == "linear" else math.sqrt(lo * hi)
            (h0, v0), (h1, v1) = p.hv(c, _clean(top - (ey[0] or 0), fl)), p.hv(c, _clean(top + (ey[1] or 0), fl))
            ax.plot([h0, h1], [v0, v1], color=p.color, lw=0.9)
    if prev is not None:
        floor = _clean(fl if fl is not None else 0.0, fl)
        (h0, v0), (h1, v1) = p.hv(prev[0], prev[1]), p.hv(prev[0], floor)
        ax.plot([h0, h1], [v0, v1], color=p.color, lw=1.3)
    return tops


def _band(p: _Panel, rows, y_axis):
    ax = p.axes(y_axis)
    pts = sorted((r["x"], r["y_lo"], r["y_hi"]) for r in rows
                 if None not in (r.get("x"), r.get("y_lo"), r.get("y_hi")))
    if not pts:
        return
    xs, lo, hi = zip(*pts)
    if p.swap:
        ax.fill_betweenx(xs, lo, hi, color=p.color, alpha=0.18, lw=0)
    else:
        ax.fill_between(xs, lo, hi, color=p.color, alpha=0.18, lw=0)
    for edge in (lo, hi):
        h, v = p.hv(xs, edge)
        ax.plot(h, v, color=p.color, lw=0.9, ls=(0, (3, 2)))


def _bars(p: _Panel, rows, categories, mode, base):
    from matplotlib.patches import Rectangle
    ax = p.axes("y")
    for r in rows:
        y = r.get("y")
        pos = categories.index(r["label"]) if r.get("label") in categories else r.get("x")
        if y is None or pos is None:
            continue
        b = base.get(pos, 0.0) if mode == "stacked" else 0.0
        if mode == "grouped":
            # where each group member sits is the renderer's choice: show the value across
            # the category's slot
            (h0, v0), (h1, v1) = p.hv(pos - 0.4, y), p.hv(pos + 0.4, y)
            ax.plot([h0, h1], [v0, v1], color=p.color, lw=1.3)
            continue
        base[pos] = b + y
        h0, v0 = p.hv(pos - 0.4, b)
        w, hgt = p.hv(0.8, y)
        ax.add_patch(Rectangle((h0, v0), w, hgt, fill=False, ec=p.color, lw=1.3))


def _cells(p: _Panel, rows, label_values: bool):
    from matplotlib.patches import Rectangle
    ax = p.axes("y")
    cells = [r for r in rows if None not in (r.get("x_lo"), r.get("x_hi"), r.get("y_lo"), r.get("y_hi"))]
    drawn = [r for r in cells if r.get("z") not in (None, 0, 0.0)] or cells
    show = label_values or len(drawn) <= 120
    for r in drawn:
        (h0, v0), (h1, v1) = p.hv(r["x_lo"], r["y_lo"]), p.hv(r["x_hi"], r["y_hi"])
        ax.add_patch(Rectangle((h0, v0), h1 - h0, v1 - v0, fill=False, ec=p.color, lw=0.6))
        if show and r.get("z") is not None:
            hc, vc = 0.5 * (h0 + h1), 0.5 * (v0 + v1)
            ax.text(hc, vc, f"{r['z']:.3g}", color=p.color, fontsize=5.5, ha="center", va="center")


def _draw(placement_: Placement, desc: dict, data: Mapping[str, list], color: str, fig) -> list[str]:
    W, H = placement_.page_size
    frames = {f.panel: f for f in placement_.frames}
    panels = {}
    skipped: list[str] = []
    for i, f in frames.items():
        x0, y0, x1, y1 = f.bbox
        rect = [x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H]
        horiz, vert = (f.x, f.y) if f.x.along == "x" else (f.y, f.x)
        ax = fig.add_axes(rect)
        _set(ax, horiz, vert)
        ax2 = None
        if f.y2 is not None:
            ax2 = fig.add_axes(rect)
            _set(ax2, horiz, f.y2) if f.x.along == "x" else _set(ax2, f.y2, vert)
        panels[i] = _Panel(ax, ax2, f, color)
    extra = desc.get("extra") or {}
    stacks: dict[int, dict] = {}
    bar_base: dict[int, dict] = {}
    for si, s in enumerate(desc.get("series") or []):
        name = s.get("name", f"series {si}")
        pi = s.get("panel", 0)
        mark = s.get("mark")
        p = panels.get(pi)
        if p is None:
            skipped.append(f"{name!r} ({mark}): its panel has no frame on the page")
            continue
        rows = _rows(data, si)
        y_axis = s.get("y_axis", "y")
        if mark in ("line", "step"):
            dash = (0, (4, 2)) if (s.get("style") or {}).get("dash") else None
            _line(p, rows, y_axis, dash)
        elif mark == "markers":
            _markers(p, rows, y_axis)
        elif mark == "hist":
            if extra.get("stacked"):
                stacks[pi] = _hist(p, rows, y_axis, stacks.get(pi, {}))
            else:
                _hist(p, rows, y_axis)
        elif mark == "band":
            _band(p, rows, y_axis)
        elif mark == "bar":
            panel = (desc.get("panels") or [{}])[pi]
            cats = (panel.get("x") or {}).get("categories") or []
            _bars(p, rows, cats, extra.get("mode", "single"), bar_base.setdefault(pi, {}))
        elif mark == "cells":
            _cells(p, rows, label_values=desc.get("kind") == "matrix")
        else:
            skipped.append(f"{name!r} ({mark}): no placement for this mark")
    if not panels:
        skipped.append("no frame on the page (a drawing without axes, e.g. a pie)")
    return skipped


def redraw(item: Any, *, fmt: str = "svg", color: str = COLOR, verify: bool = True) -> Redraw:
    """The item's data drawn where its source drew it, on a transparent page of the source's
    size (``fmt`` "svg", "png" or "pdf"). Deterministic: no dates, fixed SVG ids."""
    it = item_with_data(item, verify=verify)
    place = placement(it.record)
    if not place.frames:
        raise OverlayError("the item has no frame on its source page to place a redraw on "
                           "(a drawing without axes, e.g. a pie)")
    plt = _plt()
    W, H = place.page_size
    rc = {"svg.hashsalt": "polyidus-overlay", "svg.fonttype": "none", "path.simplify": False}
    with plt.rc_context(rc):
        fig = plt.figure(figsize=(W / 72, H / 72), dpi=144 if fmt == "png" else 72)
        fig.patch.set_alpha(0)
        try:
            skipped = _draw(place, it.description, it.data, color, fig)
            out = io.BytesIO()
            meta = {"svg": {"Date": None}, "pdf": {"CreationDate": None, "ModDate": None},
                    "png": {}}[fmt]
            fig.savefig(out, format=fmt, transparent=True, metadata=meta)
        finally:
            plt.close(fig)
    return Redraw(out.getvalue(), fmt, place.page_size, skipped)


def composite(item: Any, source: str | PathLike, out: str | PathLike, *, fade: float = 0.5,
              color: str = COLOR, page: int | None = None, verify: bool = True) -> Path:
    """A static overlay: the source page under the redraw, written to ``out`` (.png/.svg/.pdf).
    ``fade`` as on the web fader: 0 the source alone, 0.5 both, 1 the redraw alone. The source
    is a PDF (rendered with pypdfium2) or a PNG of the whole page."""
    import numpy as np
    from PIL import Image

    it = item_with_data(item, verify=verify)
    place = placement(it.record)
    if not place.frames:
        raise OverlayError("the item has no frame on its source page to place a redraw on")
    src = Path(source)
    if src.suffix.lower() == ".pdf":
        png = render_source(src, page=place.page if page is None else page, scale=3.0)
        img = Image.open(io.BytesIO(png))
    else:
        img = Image.open(src)
    src_a, red_a = _alphas(fade)
    plt = _plt()
    W, H = place.page_size
    out = Path(out)
    rc = {"svg.hashsalt": "polyidus-overlay", "path.simplify": False}
    with plt.rc_context(rc):
        fig = plt.figure(figsize=(W / 72, H / 72), dpi=216)
        try:
            bg = fig.add_axes([0, 0, 1, 1])
            bg.set_axis_off()
            bg.imshow(np.asarray(img.convert("RGBA")), extent=(0, W, 0, H), alpha=src_a,
                      interpolation="lanczos", aspect="auto")
            bg.set_xlim(0, W)
            bg.set_ylim(0, H)
            fig.patch.set_facecolor("white")
            n = len(fig.axes)
            _draw(place, it.description, it.data, color, fig)
            # the redraw at the fader's opacity (its fills keep their own lightness)
            for ax in fig.axes[n:]:
                for a in [*ax.lines, *ax.patches, *ax.collections, *ax.texts]:
                    a.set_alpha(red_a * (a.get_alpha() if a.get_alpha() is not None else 1.0))
            meta = {".svg": {"Date": None}, ".pdf": {"CreationDate": None, "ModDate": None}}.get(
                out.suffix.lower(), {})
            fig.savefig(out, metadata=meta)
        finally:
            plt.close(fig)
    return out


def _alphas(fade: float) -> tuple[float, float]:
    """Opacity of source and redraw at fader position ``fade`` (0..1): both full in the middle."""
    t = min(max(float(fade), 0.0), 1.0)
    return min(1.0, 2.0 - 2.0 * t), min(1.0, 2.0 * t)


# --- the web view -------------------------------------------------------------------------------

def _e(s: Any) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def view(item: Any, *, source: str, redraw_src: str | None = None, color: str = COLOR,
         fade: float = 0.5, alt: str | None = None, verify: bool = True) -> str:
    """HTML of the overlay: the source image (``source``: URL of a PNG/SVG of the whole page)
    under the redraw, and a fader. ``redraw_src``: URL of a redraw written with ``redraw()``;
    default: the redraw inline as a data URI. Put it on a page with ``polyidus.assets()``, alone
    or as a card's ``figure_html``."""
    it = item_with_data(item, verify=verify)
    place = placement(it.record)
    W, H = place.page_size
    skipped: list[str] = []
    if redraw_src is None:
        r = redraw(it, color=color, verify=False)
        redraw_src, skipped = r.data_uri(), r.skipped
    s_a, r_a = _alphas(fade)
    pos = round(100 * min(max(float(fade), 0.0), 1.0))
    title = alt or "source figure"
    note = (f'<p class="pover-note">Not redrawn: {_e("; ".join(skipped))}</p>' if skipped else "")
    return (f'<div class="pover" style="--pover-color:{_e(color)}">'
            f'<div class="pover-stage" style="aspect-ratio:{W:g} / {H:g}">'
            f'<img class="pover-src" src="{_e(source)}" alt="{_e(title)}" style="opacity:{s_a:g}">'
            f'<img class="pover-redraw" src="{_e(redraw_src)}" alt="redraw of the extracted data" '
            f'style="opacity:{r_a:g}"></div>'
            f'<div class="pover-ctl"><span>source</span>'
            f'<input class="pover-fader" type="range" min="0" max="100" step="1" value="{pos}" '
            f'aria-label="Fade between the source figure and the redraw of the extracted data">'
            f'<span class="pover-r">redraw</span></div>{note}</div>')
