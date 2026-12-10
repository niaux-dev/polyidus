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
middle: both; right: the redraw alone, with its own axes (frames, ticks, tick labels and axis
titles, drawn from the locator and the description; they come in as the source goes out). At
the right end a click on the fader's handle switches the redraw to the original figure's
colours, dashes and markers (as far as the item's series styles record them) and back; the
handle is filled while the original style is on.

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


#: Ink of the redrawn axes and of series without a colour in the original style.
INK = "#14171A"

#: What the redraw holds: the data in the check colour ("data"), the frames with ticks, tick
#: labels and axis titles ("axes"), or the data in the original figure's colours, dashes and
#: markers ("styled", as far as the item's series styles say).
LAYERS = ("data", "axes", "styled")


@dataclass(frozen=True)
class _Look:
    """How one series is drawn: colour, dash (points), markers, fills."""
    color: str
    dash: tuple | None = None
    marker: bool = False
    filled: bool = False        # stacked histograms and bars as filled areas
    styled: bool = False


def _look(series: Mapping, desc: Mapping, color: str, styled: bool) -> _Look:
    if not styled:
        return _Look(color)
    st = series.get("style") or {}
    dash = st.get("dash")
    extra = desc.get("extra") or {}
    filled = series.get("mark") == "bar" or (series.get("mark") == "hist" and bool(extra.get("stacked")))
    return _Look(st.get("color") or INK, (0, tuple(dash)) if dash else None, bool(st.get("marker")),
                 filled, True)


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

    def __init__(self, ax, ax2, frame: Frame):
        self.ax, self.ax2, self.frame = ax, ax2, frame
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


def _line(p: _Panel, rows, y_axis, k: _Look):
    ax = p.axes(y_axis)
    pts = [(r["x"], r["y"]) for r in rows if r.get("x") is not None and r.get("y") is not None]
    if not pts:
        return
    xs, ys = zip(*pts)
    h, v = p.hv(xs, ys)
    ax.plot(h, v, color=k.color, lw=1.5 if k.styled else 1.3, solid_capstyle="round",
            linestyle=k.dash or "-", marker="o" if k.marker else None, ms=4, mec=k.color, mfc=k.color)


def _markers(p: _Panel, rows, y_axis, k: _Look):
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
            ax.plot([h0, h1], [v0, v1], color=k.color, lw=lw)
        if any(e is not None for e in ex):
            (h0, v0), (h1, v1) = p.hv(x - (ex[0] or 0), y), p.hv(x + (ex[1] or 0), y)
            ax.plot([h0, h1], [v0, v1], color=k.color, lw=lw)
        h, v = p.hv(x, y)
        if k.styled:
            ax.plot([h], [v], marker="o", ms=4.5, mfc=k.color, mec=k.color, ls="none")
        else:
            ax.plot([h], [v], marker="o", ms=5, mfc="none", mec=k.color, mew=1.1, ls="none")


def _hist(p: _Panel, rows, y_axis, k: _Look, base=None):
    """Outlined steps (filled in the original style of a stack); ``base`` maps (x_lo, x_hi) to
    the top of the stack below (stacked)."""
    from matplotlib.patches import Rectangle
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
        if k.filled:
            b0 = _clean(b if base is not None else 0.0, fl)
            (h0, v0), (h1, v1) = p.hv(lo, b0), p.hv(hi, t)
            ax.add_patch(Rectangle((h0, v0), h1 - h0, v1 - v0, fc=k.color, ec="none", lw=0))
        (h0, v0), (h1, v1) = p.hv(lo, t), p.hv(hi, t)
        ax.plot([h0, h1], [v0, v1], color=k.color, lw=1.3, linestyle=k.dash or "-")
        # the riser from the previous bin (or the floor) to this one
        start = prev[1] if prev is not None and math.isclose(prev[0], lo, rel_tol=1e-9, abs_tol=1e-12) \
            else _clean(b if base is not None else (fl if fl is not None else 0.0), fl)
        (h0, v0), (h1, v1) = p.hv(lo, start), p.hv(lo, t)
        ax.plot([h0, h1], [v0, v1], color=k.color, lw=1.3, linestyle=k.dash or "-")
        prev = (hi, t)
        ey = (r.get("ey_lo"), r.get("ey_hi"))
        if any(e is not None for e in ey):
            c = 0.5 * (lo + hi) if p.frame.x.scale == "linear" else math.sqrt(lo * hi)
            (h0, v0), (h1, v1) = p.hv(c, _clean(top - (ey[0] or 0), fl)), p.hv(c, _clean(top + (ey[1] or 0), fl))
            ax.plot([h0, h1], [v0, v1], color=k.color, lw=0.9)
    if prev is not None:
        floor = _clean(fl if fl is not None else 0.0, fl)
        (h0, v0), (h1, v1) = p.hv(prev[0], prev[1]), p.hv(prev[0], floor)
        ax.plot([h0, h1], [v0, v1], color=k.color, lw=1.3, linestyle=k.dash or "-")
    return tops


def _band(p: _Panel, rows, y_axis, k: _Look):
    ax = p.axes(y_axis)
    pts = sorted((r["x"], r["y_lo"], r["y_hi"]) for r in rows
                 if None not in (r.get("x"), r.get("y_lo"), r.get("y_hi")))
    if not pts:
        return
    xs, lo, hi = zip(*pts)
    alpha = 0.3 if k.styled else 0.18
    if p.swap:
        ax.fill_betweenx(xs, lo, hi, color=k.color, alpha=alpha, lw=0)
    else:
        ax.fill_between(xs, lo, hi, color=k.color, alpha=alpha, lw=0)
    if not k.styled:
        for edge in (lo, hi):
            h, v = p.hv(xs, edge)
            ax.plot(h, v, color=k.color, lw=0.9, ls=(0, (3, 2)))


def _bars(p: _Panel, rows, categories, mode, base, k: _Look):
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
            ax.plot([h0, h1], [v0, v1], color=k.color, lw=1.3)
            continue
        base[pos] = b + y
        h0, v0 = p.hv(pos - 0.4, b)
        w, hgt = p.hv(0.8, y)
        if k.filled:
            ax.add_patch(Rectangle((h0, v0), w, hgt, fc=k.color, ec="none", lw=0))
        else:
            ax.add_patch(Rectangle((h0, v0), w, hgt, fill=False, ec=k.color, lw=1.3))


def _cells(p: _Panel, rows, label_values: bool, k: _Look):
    from matplotlib.patches import Rectangle
    ax = p.axes("y")
    cells = [r for r in rows if None not in (r.get("x_lo"), r.get("x_hi"), r.get("y_lo"), r.get("y_hi"))]
    drawn = [r for r in cells if r.get("z") not in (None, 0, 0.0)] or cells
    show = label_values or len(drawn) <= 120
    for r in drawn:
        (h0, v0), (h1, v1) = p.hv(r["x_lo"], r["y_lo"]), p.hv(r["x_hi"], r["y_hi"])
        ax.add_patch(Rectangle((h0, v0), h1 - h0, v1 - v0, fill=False, ec=k.color, lw=0.6))
        if show and r.get("z") is not None:
            hc, vc = 0.5 * (h0 + h1), 0.5 * (v0 + v1)
            ax.text(hc, vc, f"{r['z']:.3g}", color=k.color, fontsize=5.5, ha="center", va="center")


def _frame_axes(fig, f: Frame, W: float, H: float):
    x0, y0, x1, y1 = f.bbox
    rect = [x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H]
    horiz, vert = (f.x, f.y) if f.x.along == "x" else (f.y, f.x)
    ax = fig.add_axes(rect)
    _set(ax, horiz, vert)
    ax2 = None
    if f.y2 is not None:
        ax2 = fig.add_axes(rect)
        if f.x.along == "x":
            _set(ax2, horiz, f.y2)
        else:
            _set(ax2, f.y2, vert)
    return ax, ax2


def _draw_axes(place: Placement, desc: dict, fig) -> None:
    """Frames with ticks, tick labels and axis titles, from the locator and the description."""
    W, H = place.page_size
    panels = desc.get("panels") or []

    def stacked_on(f: Frame) -> bool:
        """Another frame right below with the same horizontal span (a ratio panel): the two
        share the horizontal axis, labelled on the lower one only."""
        return any(g is not f and abs(g.bbox[0] - f.bbox[0]) < 0.5 and abs(g.bbox[2] - f.bbox[2]) < 0.5
                   and g.bbox[3] <= f.bbox[1] + 0.5 for g in place.frames)

    for f in place.frames:
        pd = panels[f.panel] if f.panel < len(panels) else {}
        ax, ax2 = _frame_axes(fig, f, W, H)
        shared = stacked_on(f)
        ax.set_axis_on()
        ax.patch.set_visible(False)
        for sp in ax.spines.values():
            sp.set_color(INK)
            sp.set_linewidth(0.8)
        ax.tick_params(colors=INK, labelcolor=INK, direction="in", labelsize=8, width=0.8,
                       which="both", top=True, right=ax2 is None)
        for item_axis, along in (("x", f.x.along), ("y", f.y.along)):
            a = pd.get(item_axis) or {}
            label = a.get("label") or ""
            cats = a.get("categories")
            if along == "x":
                ax.set_xlabel("" if shared else label, color=INK, fontsize=9)
                if cats:
                    ax.set_xticks(range(len(cats)), cats)
                    ax.minorticks_off()
                if shared:
                    ax.tick_params(axis="x", which="both", labelbottom=False)
            else:
                ax.set_ylabel(label, color=INK, fontsize=9)
                if cats:
                    ax.set_yticks(range(len(cats)), cats)
                    ax.minorticks_off()
        if ax2 is not None:
            ax2.set_axis_on()
            ax2.patch.set_visible(False)
            for name, sp in ax2.spines.items():
                sp.set_visible(name == "right")
                sp.set_color(INK)
                sp.set_linewidth(0.8)
            ax2.xaxis.set_visible(False)
            ax2.yaxis.tick_right()
            ax2.yaxis.set_label_position("right")
            ax2.tick_params(colors=INK, labelcolor=INK, direction="in", labelsize=8, width=0.8, which="both")
            ax2.set_ylabel((pd.get("y2") or {}).get("label") or "", color=INK, fontsize=9)


def _draw(placement_: Placement, desc: dict, data: Mapping[str, list], color: str, fig,
          styled: bool = False) -> list[str]:
    W, H = placement_.page_size
    panels = {}
    skipped: list[str] = []
    for f in placement_.frames:
        ax, ax2 = _frame_axes(fig, f, W, H)
        panels[f.panel] = _Panel(ax, ax2, f)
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
        k = _look(s, desc, color, styled)
        rows = _rows(data, si)
        y_axis = s.get("y_axis", "y")
        if mark in ("line", "step"):
            if not styled and (s.get("style") or {}).get("dash"):
                k = _Look(k.color, (0, (4, 2)))
            _line(p, rows, y_axis, k)
        elif mark == "markers":
            _markers(p, rows, y_axis, k)
        elif mark == "hist":
            if extra.get("stacked"):
                stacks[pi] = _hist(p, rows, y_axis, k, stacks.get(pi, {}))
            else:
                _hist(p, rows, y_axis, k)
        elif mark == "band":
            _band(p, rows, y_axis, k)
        elif mark == "bar":
            panel = (desc.get("panels") or [{}])[pi]
            cats = (panel.get("x") or {}).get("categories") or []
            _bars(p, rows, cats, extra.get("mode", "single"), bar_base.setdefault(pi, {}), k)
        elif mark == "cells":
            _cells(p, rows, desc.get("kind") == "matrix", _Look(INK if styled else color))
        else:
            skipped.append(f"{name!r} ({mark}): no placement for this mark")
    if not panels:
        skipped.append("no frame on the page (a drawing without axes, e.g. a pie)")
    if styled and extra.get("stacked"):
        # a stack is drawn bottom up; later parts cover the earlier parts' fills only above them
        pass
    return skipped


_RC = {"svg.hashsalt": "polyidus-overlay", "svg.fonttype": "none", "path.simplify": False,
       "lines.scale_dashes": False}


def redraw(item: Any, *, fmt: str = "svg", color: str = COLOR, layer: str = "data",
           verify: bool = True) -> Redraw:
    """The item drawn where its source drew it, on a transparent page of the source's size
    (``fmt`` "svg", "png" or "pdf"). ``layer``: "data" (the numbers in the check colour),
    "axes" (frames, ticks, tick labels, axis titles) or "styled" (the numbers in the original
    figure's colours, dashes and markers). Deterministic: no dates, fixed SVG ids."""
    if layer not in LAYERS:
        raise ValueError(f"layer {layer!r} not in {LAYERS}")
    it = item_with_data(item, verify=verify)
    place = placement(it.record)
    if not place.frames:
        raise OverlayError("the item has no frame on its source page to place a redraw on "
                           "(a drawing without axes, e.g. a pie)")
    plt = _plt()
    W, H = place.page_size
    with plt.rc_context(_RC):
        fig = plt.figure(figsize=(W / 72, H / 72), dpi=144 if fmt == "png" else 72)
        fig.patch.set_alpha(0)
        try:
            if layer == "axes":
                _draw_axes(place, it.description, fig)
                skipped = []
            else:
                skipped = _draw(place, it.description, it.data, color, fig, styled=layer == "styled")
            out = io.BytesIO()
            meta = {"svg": {"Date": None}, "pdf": {"CreationDate": None, "ModDate": None},
                    "png": {}}[fmt]
            fig.savefig(out, format=fmt, transparent=True, metadata=meta)
        finally:
            plt.close(fig)
    return Redraw(out.getvalue(), fmt, place.page_size, skipped)


def composite(item: Any, source: str | PathLike, out: str | PathLike, *, fade: float = 0.5,
              color: str = COLOR, styled: bool = False, page: int | None = None,
              verify: bool = True) -> Path:
    """A static overlay: the source page under the redraw, written to ``out`` (.png/.svg/.pdf).
    ``fade`` as on the web fader: 0 the source alone, 0.5 both, 1 the redraw alone with its own
    axes (they come in as the source fades out). ``styled``: the redraw in the original's
    colours, dashes and markers instead of the check colour. The source is a PDF (rendered with
    pypdfium2) or a PNG of the whole page."""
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
    src_a, red_a, axes_a = _alphas(fade)
    plt = _plt()
    W, H = place.page_size
    out = Path(out)
    with plt.rc_context(_RC):
        fig = plt.figure(figsize=(W / 72, H / 72), dpi=216)
        try:
            bg = fig.add_axes([0, 0, 1, 1])
            bg.set_axis_off()
            if src_a > 0:
                bg.imshow(np.asarray(img.convert("RGBA")), extent=(0, W, 0, H), alpha=src_a,
                          interpolation="lanczos", aspect="auto")
            bg.set_xlim(0, W)
            bg.set_ylim(0, H)
            fig.patch.set_facecolor("white")
            if axes_a > 0:
                n = len(fig.axes)
                _draw_axes(place, it.description, fig)
                for ax in fig.axes[n:]:
                    for a in ax.findobj(include_self=False):
                        if hasattr(a, "set_alpha"):
                            a.set_alpha(axes_a)
            n = len(fig.axes)
            _draw(place, it.description, it.data, color, fig, styled=styled)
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


def _alphas(fade: float) -> tuple[float, float, float]:
    """Opacity of source, redraw and redrawn axes at fader position ``fade`` (0..1): source and
    redraw both full in the middle; the redraw's own axes come in as the source goes out."""
    t = min(max(float(fade), 0.0), 1.0)
    src = min(1.0, 2.0 - 2.0 * t)
    return src, min(1.0, 2.0 * t), 1.0 - src


# --- the web view -------------------------------------------------------------------------------

def _e(s: Any) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def view(item: Any, *, source: str, redraw_src: str | None = None, axes_src: str | None = None,
         styled_src: str | None = None, color: str = COLOR, fade: float = 0.5, alt: str | None = None,
         verify: bool = True) -> str:
    """HTML of the overlay: the source image (``source``: URL of a PNG/SVG of the whole page)
    under the redraw, and a fader. Left: the source alone; middle: both; right: the redraw alone
    with its own axes. At the right end a click on the fader's handle (or Enter/Space) switches
    the redraw to the original's colours, dashes and markers and back; the handle shows which.

    ``redraw_src``, ``axes_src``, ``styled_src``: URLs of the layers written with
    ``redraw(layer="data" | "axes" | "styled")``; default: each inline as a data URI. Put it on
    a page with ``polyidus.assets()``, alone or as a card's ``figure_html``."""
    it = item_with_data(item, verify=verify)
    place = placement(it.record)
    W, H = place.page_size
    skipped: list[str] = []
    if redraw_src is None:
        r = redraw(it, color=color, verify=False)
        redraw_src, skipped = r.data_uri(), r.skipped
    if axes_src is None:
        axes_src = redraw(it, layer="axes", verify=False).data_uri()
    if styled_src is None:
        styled_src = redraw(it, layer="styled", verify=False).data_uri()
    s_a, r_a, a_a = _alphas(fade)
    pos = round(100 * min(max(float(fade), 0.0), 1.0))
    title = alt or "source figure"
    note = (f'<p class="pover-note">Not redrawn: {_e("; ".join(skipped))}</p>' if skipped else "")
    return (f'<div class="pover" style="--pover-color:{_e(color)}" data-styled="false" data-end="{str(pos >= 100).lower()}">'
            f'<div class="pover-stage" style="aspect-ratio:{W:g} / {H:g}">'
            f'<img class="pover-src" src="{_e(source)}" alt="{_e(title)}" style="opacity:{s_a:g}">'
            f'<img class="pover-axes" src="{_e(axes_src)}" alt="" style="opacity:{a_a:g}">'
            f'<img class="pover-redraw" src="{_e(redraw_src)}" alt="redraw of the extracted data" '
            f'style="opacity:{r_a:g}">'
            f'<img class="pover-styled" src="{_e(styled_src)}" alt="redraw of the extracted data in '
            f'the original style" style="opacity:0"></div>'
            f'<div class="pover-ctl"><span>source</span>'
            f'<input class="pover-fader" type="range" min="0" max="100" step="1" value="{pos}" '
            f'aria-label="Fade between the source figure and the redraw of the extracted data; '
            f'at the redraw end, click the handle or press Enter for the original style">'
            f'<span class="pover-r">redraw</span>'
            f'<span class="pover-mode" aria-live="polite">overlay</span></div>{note}</div>')
