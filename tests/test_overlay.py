"""polyidus.overlay: an extracted item redrawn over its source figure.

The source figures are drawn here with matplotlib, and their items made with mneme.plot_item
carrying the locator Lynceus writes (page size, frame box, axis directions and edge values), so
the redraw must land on the drawing: the test compares pixels of the rendered source page with
the redraw. Shifting the locator by a few points must break that, so the check has teeth.
"""
import io
import re

import mneme
import pytest

pytest.importorskip("matplotlib")
pytest.importorskip("pypdfium2")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

import polyidus
from polyidus import overlay

XS = [1.0, 2.0, 3.0, 5.0, 7.0, 9.0]
YS = [0.3, 2.0, 15.0, 40.0, 120.0, 600.0]
EDGES = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0]
COUNTS = [3.0, 8.0, 20.0, 9.0, 2.0]


def _place(fig, ax, swap=False):
    W, H = (float(v) * 72 for v in fig.get_size_inches())
    b = ax.get_position()
    hx = {"along": "x", "scale": ax.get_xscale(), "edges": list(ax.get_xlim())}
    vy = {"along": "y", "scale": ax.get_yscale(), "edges": list(ax.get_ylim())}
    x, y = (vy, hx) if swap else (hx, vy)
    return {"page": 0, "page_size": [W, H],
            "frames": [{"panel": 0, "bbox": [b.x0 * W, b.y0 * H, b.x1 * W, b.y1 * H], "x": x, "y": y}]}


def _item(desc, data, locator):
    return mneme.plot_item(
        desc, data, stage="extracted", method={"name": "direct", "detail": "test"},
        producer={"tool": "lynceus", "version": "0.1.0"}, confidentiality={"level": "open"},
        sources=[{"kind": "document", "format": "pdf", "page": 0, "locator": locator}],
        at="2026-12-10T00:00:00Z")


def _line_figure(tmp_path):
    """A log-y line with markers; returns (pdf path, item)."""
    fig, ax = plt.subplots(figsize=(4, 3))
    ax.plot(XS, YS, color="black", lw=1.5, marker="o", ms=5)
    ax.set_yscale("log")
    ax.set_xlim(0, 10)
    ax.set_ylim(0.1, 1000)
    pdf = tmp_path / "line.pdf"
    fig.savefig(pdf)
    loc = _place(fig, ax)
    plt.close(fig)
    desc = {"schema": "mneme/plot/1", "kind": "line",
            "panels": [{"x": {"label": "x", "scale": "linear", "lim": [0, 10]},
                        "y": {"label": "y", "scale": "log", "lim": [0.1, 1000]}}],
            "series": [{"name": "curve", "mark": "line"}]}
    return pdf, _item(desc, {"series": [0] * len(XS), "x": XS, "y": YS}, loc)


def _hbar_figure(tmp_path):
    """Horizontal bars: the item's category axis x runs along the page's y."""
    fig, ax = plt.subplots(figsize=(4, 3))
    cats, vals = ["A", "B", "C"], [4.0, 9.0, 6.0]
    ax.barh(range(3), vals, height=0.8, color="none", edgecolor="black", lw=1.5)
    ax.set_yticks(range(3), cats)
    ax.set_xlim(0, 10)
    pdf = tmp_path / "hbar.pdf"
    fig.savefig(pdf)
    loc = _place(fig, ax, swap=True)
    plt.close(fig)
    desc = {"schema": "mneme/plot/1", "kind": "bar",
            "panels": [{"x": {"label": "", "scale": "category", "categories": cats},
                        "y": {"label": "rate", "scale": "linear", "lim": [0, 10]}}],
            "series": [{"name": "rate", "mark": "bar"}], "extra": {"mode": "single"}}
    return pdf, _item(desc, {"series": [0, 0, 0], "label": cats, "y": vals}, loc)


def _hist_figure(tmp_path):
    fig, ax = plt.subplots(figsize=(4, 3))
    ax.stairs(COUNTS, EDGES, color="black", lw=1.5)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 25)
    pdf = tmp_path / "hist.pdf"
    fig.savefig(pdf)
    loc = _place(fig, ax)
    plt.close(fig)
    desc = {"schema": "mneme/plot/1", "kind": "hist1d",
            "panels": [{"x": {"label": "Q", "scale": "linear", "lim": [0, 10]},
                        "y": {"label": "N", "scale": "linear", "lim": [0, 25]}}],
            "series": [{"name": "h", "mark": "hist"}]}
    data = {"series": [0] * 5, "x_lo": EDGES[:-1], "x_hi": EDGES[1:], "y": COUNTS}
    return pdf, _item(desc, data, loc)


def _on_ink(pdf, item, scale=2):
    """Fraction of the redraw's pixels that lie on the source's ink (within 2 pixels)."""
    src = np.asarray(Image.open(io.BytesIO(overlay.render_source(pdf, scale=scale))).convert("L"))
    red = overlay.redraw(item, fmt="png")
    assert red.fmt == "png" and not red.skipped
    rgba = np.asarray(Image.open(io.BytesIO(red.data)).convert("RGBA"))
    assert rgba.shape[:2] == src.shape, "redraw and source page differ in size"
    ink = src < 160
    near = ink.copy()
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            near |= np.roll(np.roll(ink, dy, 0), dx, 1)
    drawn = rgba[..., 3] > 200
    assert drawn.sum() > 200, "the redraw drew nothing"
    return float(near[drawn].mean())


@pytest.mark.parametrize("make", [_line_figure, _hbar_figure, _hist_figure], ids=["log-line", "hbar", "hist"])
def test_redraw_lands_on_the_source(make, tmp_path):
    pdf, item = make(tmp_path)
    assert _on_ink(pdf, item) > 0.97


def test_misplaced_locator_misses_the_source(tmp_path):
    pdf, item = _line_figure(tmp_path)
    rec = item.record
    loc = rec["core"]["sources"][0]["locator"]
    bad = {**loc, "frames": [{**loc["frames"][0], "bbox": [v + 6 for v in loc["frames"][0]["bbox"]]}]}
    shifted = _item(item.description, item.data, bad)
    assert _on_ink(pdf, shifted) < 0.7


def test_placement_reads_the_locator(tmp_path):
    _, item = _hbar_figure(tmp_path)
    p = overlay.placement(item.record)
    assert p.page == 0 and p.page_size == (288.0, 216.0)
    (f,) = p.frames
    assert f.x.along == "y" and f.y.along == "x" and f.y.edges == (0.0, 10.0)


def test_no_locator_is_refused():
    item = mneme.plot_item(
        {"schema": "mneme/plot/1", "kind": "line",
         "panels": [{"x": {"label": "x", "scale": "linear"}, "y": {"label": "y", "scale": "linear"}}],
         "series": [{"name": "s", "mark": "line"}]},
        {"series": [0, 0], "x": [0.0, 1.0], "y": [0.0, 1.0]}, stage="extracted", method="direct",
        producer={"tool": "lynceus"}, confidentiality={"level": "open"},
        sources=[{"kind": "document", "locator": {"page": 3, "figure": "2"}}])
    with pytest.raises(overlay.OverlayError, match="locator"):
        overlay.redraw(item)


def test_bad_frame_is_refused(tmp_path):
    _, item = _line_figure(tmp_path)
    loc = item.record["core"]["sources"][0]["locator"]
    f = loc["frames"][0]
    for bad in ({**f, "y": {**f["y"], "edges": [0, 1000]}},       # log edge at 0
                {**f, "x": {**f["x"], "along": "y"}},               # x and y parallel
                {**f, "bbox": [10, 10, 10, 50]}):                   # empty box
        with pytest.raises(overlay.OverlayError):
            overlay.placement(_item(item.description, item.data, {**loc, "frames": [bad]}).record)


def test_no_frame_is_refused(tmp_path):
    _, item = _line_figure(tmp_path)
    loc = {**item.record["core"]["sources"][0]["locator"], "frames": []}
    with pytest.raises(overlay.OverlayError, match="no frame"):
        overlay.redraw(_item(item.description, item.data, loc))


def test_redraw_svg_is_deterministic_and_transparent(tmp_path):
    _, item = _line_figure(tmp_path)
    a, b = overlay.redraw(item).data, overlay.redraw(item).data
    assert a == b
    svg = a.decode()
    assert 'width="288pt" height="216pt"' in svg
    assert overlay.COLOR.lower() in svg.lower()
    assert "<dc:date>" not in svg


def test_view_html(tmp_path):
    _, item = _line_figure(tmp_path)
    html = overlay.view(item, source="fig.png")
    assert html.startswith('<div class="pover"') and html.endswith("</div>")
    assert 'class="pover-src" src="fig.png"' in html
    assert 'src="data:image/svg+xml;base64,' in html
    assert re.search(r'aspect-ratio:288 / 216', html)
    assert 'type="range"' in html and 'value="50"' in html
    # the redraw's own axes and its original-style version, hidden in the middle
    assert re.search(r'class="pover-axes" src="data:image/svg\+xml;base64,[^"]+" alt="" style="opacity:0"', html)
    assert re.search(r'class="pover-styled" src="data:image/svg\+xml;base64,[^"]+"[^>]*style="opacity:0"', html)
    assert 'data-styled="false"' in html and 'data-end="false"' in html
    # both at full opacity in the middle; ends show one of them
    assert 'style="opacity:1"' in html
    ends = overlay.view(item, source="fig.png", redraw_src="red.svg", axes_src="axes.svg",
                        styled_src="styled.svg", fade=0)
    assert 'src="red.svg"' in ends and 'src="axes.svg"' in ends and 'src="styled.svg"' in ends
    assert 'value="0"' in ends
    assert re.search(r'class="pover-redraw"[^>]*style="opacity:0"', ends)
    end = overlay.view(item, source="fig.png", fade=1)
    assert 'data-end="true"' in end
    assert re.search(r'class="pover-src"[^>]*style="opacity:0"', end)
    assert re.search(r'class="pover-axes"[^>]*style="opacity:1"', end)


def test_view_on_a_card(tmp_path):
    _, item = _line_figure(tmp_path)
    html = polyidus.card(item, figure_html=overlay.view(item, source="fig.png"))
    assert 'class="pover"' in html and "pover-fader" in html
    # the back says the item is placed on its source page, without dumping the numbers
    assert "placed on the page (1 frame)" in html
    assert "page_size" not in html
    assets = polyidus.assets()
    assert ".pover-stage" in assets and "pover-fader" in assets


def test_composite(tmp_path):
    pdf, item = _hist_figure(tmp_path)
    for suffix in (".png", ".pdf", ".svg"):
        out = overlay.composite(item, pdf, tmp_path / f"over{suffix}")
        assert out.stat().st_size > 1000
    img = np.asarray(Image.open(tmp_path / "over.png").convert("RGB")).astype(int)
    magenta = (img[..., 0] > 150) & (img[..., 1] < 80) & (img[..., 2] > 60)
    assert magenta.sum() > 100
    src_only = overlay.composite(item, pdf, tmp_path / "src.png", fade=0)
    img = np.asarray(Image.open(src_only).convert("RGB")).astype(int)
    assert ((img[..., 0] > 150) & (img[..., 1] < 80) & (img[..., 2] > 60)).sum() == 0


def _rgba(red):
    return np.asarray(Image.open(io.BytesIO(red.data)).convert("RGBA"))


def test_axes_layer_draws_frame_ticks_and_titles(tmp_path):
    """The redraw's axes: the frame on the source's frame, tick labels and axis titles."""
    pdf, item = _line_figure(tmp_path)
    svg = overlay.redraw(item, layer="axes").data.decode()
    assert ">x<" in svg and ">y<" in svg                     # axis titles from the description
    assert "10^{" in svg or "10<" in svg or "mathdefault" in svg   # log tick labels
    assert overlay.COLOR.lower() not in svg.lower()           # no data in this layer
    # the frame sits on the source's frame: its pixels lie on the source's ink
    src = np.asarray(Image.open(io.BytesIO(overlay.render_source(pdf))).convert("L")) < 160
    rgba = _rgba(overlay.redraw(item, layer="axes", fmt="png"))
    loc = item.record["core"]["sources"][0]["locator"]["frames"][0]["bbox"]
    H = rgba.shape[0]
    x0, x1 = round(loc[0] * 2), round(loc[2] * 2)
    row = H - round(loc[1] * 2)                                 # bottom spine, page y up
    spine = rgba[row - 1:row + 2, x0 + 10:x1 - 10, 3] > 128
    assert spine.any(axis=0).mean() > 0.95
    assert src[row - 2:row + 3, x0 + 10:x1 - 10].any(axis=0).mean() > 0.95


def test_shared_axis_labelled_once(tmp_path):
    """A ratio panel under the main one: the x tick labels and title only on the lower one."""
    fig, (a, b) = plt.subplots(2, 1, figsize=(4, 4), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    a.set_xlim(0, 10), a.set_ylim(0, 25), b.set_ylim(0.5, 1.5)
    W, H = 288.0, 288.0
    frames = []
    for i, ax in enumerate((a, b)):
        bb = ax.get_position()
        frames.append({"panel": i, "bbox": [bb.x0 * W, bb.y0 * H, bb.x1 * W, bb.y1 * H],
                       "x": {"along": "x", "scale": "linear", "edges": [0, 10]},
                       "y": {"along": "y", "scale": "linear", "edges": list(ax.get_ylim())}})
    plt.close(fig)
    desc = {"schema": "mneme/plot/1", "kind": "ratio",
            "panels": [{"x": {"label": "Qmain", "scale": "linear"}, "y": {"label": "N", "scale": "linear"}},
                       {"x": {"label": "Qratio", "scale": "linear"}, "y": {"label": "r", "scale": "linear"}}],
            "series": [{"name": "h", "mark": "hist"}, {"name": "r", "mark": "markers", "panel": 1}]}
    data = {"series": [0, 1], "x": [None, 5.0], "x_lo": [0.0, None], "x_hi": [10.0, None], "y": [3.0, 1.0]}
    item = _item(desc, data, {"page": 0, "page_size": [W, H], "frames": frames})
    svg = overlay.redraw(item, layer="axes").data.decode()
    assert ">Qratio<" in svg and ">Qmain<" not in svg


def test_styled_layer_uses_the_original_style(tmp_path):
    pdf, item = _line_figure(tmp_path)
    desc = dict(item.description)
    desc["series"] = [{"name": "curve", "mark": "line",
                       "style": {"color": "#1b9e77", "dash": [5.55, 2.4], "marker": True}}]
    styled = _item(desc, item.data, item.record["core"]["sources"][0]["locator"])
    svg = overlay.redraw(styled, layer="styled").data.decode()
    assert "#1b9e77" in svg.lower() and overlay.COLOR.lower() not in svg.lower()
    assert "stroke-dasharray: 5.55,2.4" in svg                 # dashes in points, as drawn
    # and still on the source's drawing
    src = np.asarray(Image.open(io.BytesIO(overlay.render_source(pdf))).convert("L")) < 160
    drawn = _rgba(overlay.redraw(styled, layer="styled", fmt="png"))[..., 3] > 200
    near = src.copy()
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            near |= np.roll(np.roll(src, dy, 0), dx, 1)
    assert near[drawn].mean() > 0.97
    # no style recorded: the ink colour
    plain = overlay.redraw(item, layer="styled").data.decode()
    assert overlay.INK.lower() in plain.lower()


def test_unknown_layer(tmp_path):
    _, item = _line_figure(tmp_path)
    with pytest.raises(ValueError, match="layer"):
        overlay.redraw(item, layer="colours")


def test_composite_end_has_axes_and_style(tmp_path):
    pdf, item = _hist_figure(tmp_path)
    out = overlay.composite(item, pdf, tmp_path / "end.png", fade=1)
    img = np.asarray(Image.open(out).convert("RGB")).astype(int)
    dark = (img.sum(axis=2) < 150)
    assert dark.sum() > 500                      # the redrawn frame, ticks and labels
    styled = overlay.composite(item, pdf, tmp_path / "styled.png", fade=1, styled=True)
    img = np.asarray(Image.open(styled).convert("RGB")).astype(int)
    assert ((img[..., 0] > 150) & (img[..., 1] < 80) & (img[..., 2] > 60)).sum() == 0   # no check colour
