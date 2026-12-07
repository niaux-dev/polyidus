#!/usr/bin/env python3
"""Polyidus spike: Mneme item + Phaedra preset -> matplotlib -> SVG / PNG / PDF.

Two ways in:
  polyidus_spike.py render ITEM.mneme.json OUTDIR [--preset hep] [--formats svg,png,pdf]
  polyidus_spike.py serve        # render worker: one JSON request per line on stdin,
                                 # one JSON response per line on stdout (for Rust apps)

Throwaway: proves the route in PLAN.md section 2. Reads the Mneme JSON file form directly
(no mneme import) so it runs with matplotlib and mplhep only.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("agg")
import matplotlib.pyplot as plt  # noqa: E402
import mplhep  # noqa: E402

FIGSIZE = (4.8, 3.6)  # inches; the print width is a render option later

# Phaedra presets (PLAN.md section 5): rcParams on top of an optional base style.
# In the real package these come from styles/*.toml.
BASE_SMALL = {"figure.figsize": FIGSIZE, "savefig.bbox": "tight", "savefig.pad_inches": 0.03,
              "svg.hashsalt": "polyidus", "svg.fonttype": "path", "pdf.fonttype": 42}
PRESETS = {
    "daedalus": {
        "base": None,
        "rc": {"font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans"], "font.size": 9,
               "axes.edgecolor": "#14171A", "axes.labelcolor": "#14171A", "text.color": "#14171A",
               "xtick.color": "#14171A", "ytick.color": "#14171A",
               "axes.spines.top": False, "axes.spines.right": False,
               "axes.grid": True, "grid.color": "#D5D9DD", "grid.linewidth": 0.6,
               "axes.prop_cycle": matplotlib.cycler(color=["#E5531A", "#4E545B", "#1F77B4", "#2CA02C"]),
               "legend.frameon": False, "lines.linewidth": 1.5},
    },
    "hep": {
        "base": mplhep.style.ROOT,       # inward mirrored ticks, minor ticks, TeX Gyre Heros
        "rc": {"font.size": 11, "xtick.major.size": 5, "xtick.minor.size": 2.5, "ytick.major.size": 5,
               "ytick.minor.size": 2.5, "axes.linewidth": 1.0, "lines.linewidth": 1.4,
               "xtick.major.pad": 4, "ytick.major.pad": 4, "legend.frameon": False,
               "axes.prop_cycle": matplotlib.cycler(color=["#5790fc", "#f89c20", "#e42536", "#964a8b",
                                                           "#9c9ca1", "#7a21dd"])},  # Petroff 6
    },
}

SUB = re.compile(r"(?<![\\$\w])([A-Za-zͰ-Ͽ]+)_(\{[^}]*\}|[A-Za-z0-9]+)")


def label(text: str) -> str:
    """Tiny TeX subset: `p_T` -> $p_{T}$ (Mneme labels are plain text today)."""
    if not text or "$" in text:
        return text or ""
    return SUB.sub(lambda m: f"${m.group(1)}_{{{m.group(2).strip('{}')}}}$", text)


def _rows(data: dict, si: int, name: str):
    col = data.get(name)
    return None if col is None else [v for s, v in zip(data["series"], col) if s == si]


def styles(preset: str) -> list:
    p = PRESETS[preset]
    return ([p["base"]] if p["base"] else []) + [BASE_SMALL, p["rc"]]


def draw(item: dict, preset: str = "hep"):
    """Call inside plt.style.context(styles(preset)): matplotlib reads rcParams when it saves too."""
    fig, ax = plt.subplots()
    desc, data = item["description"], item["data"]
    panel = desc["panels"][0]
    for si, s in enumerate(desc["series"]):
        r = lambda n: _rows(data, si, n)  # noqa: E731
        cycle = plt.rcParams["axes.prop_cycle"].by_key()["color"]
        kw = {"label": s["name"], "color": s.get("style", {}).get("color") or cycle[si % len(cycle)]}
        mark = s["mark"]
        if mark == "hist":
            lo, hi, y = r("x_lo"), r("x_hi"), r("y")
            mplhep.histplot(y, lo[:1] + hi, ax=ax, histtype=s.get("style", {}).get("mode", "step")
                            if s.get("style", {}).get("mode") in ("step", "fill") else "step", **kw)
        elif mark in ("line", "step"):
            ls = s.get("style", {}).get("linestyle", "-")
            ax.plot(r("x"), r("y"), ls=ls, drawstyle="steps-mid" if mark == "step" else "default", **kw)
        elif mark == "markers":
            ey = r("ey_lo"), r("ey_hi")
            yerr = None if ey[0] is None else [[v or 0 for v in ey[0]], [v or 0 for v in ey[1]]]
            ax.errorbar(r("x"), r("y"), yerr=yerr, fmt="o", ms=4, capsize=0, zorder=3, **kw)
        elif mark == "band":
            ax.fill_between(r("x"), r("y_lo"), r("y_hi"), alpha=s.get("style", {}).get("alpha", 0.3),
                            lw=0, zorder=1, **kw)
    for name, setter in (("x", ax.set_xscale), ("y", ax.set_yscale)):
        if panel[name].get("scale") == "log":
            setter("log")
    if panel["x"].get("lim"):
        ax.set_xlim(*panel["x"]["lim"])
    if panel["y"].get("lim"):
        ax.set_ylim(*panel["y"]["lim"])
    elif desc["kind"].startswith("hist"):
        ax.set_ylim(bottom=0)
    ax.set_xlabel(label(panel["x"].get("label", "")))
    ax.set_ylabel(label(panel["y"].get("label", "")))
    ax.legend()
    return fig


def render(item: dict, preset: str = "hep", fmt: str = "pdf") -> bytes:
    """Deterministic: no dates or software versions in the files."""
    rec = item.get("record", {})
    meta = {"svg": {"Date": None, "Creator": None,
                    "Description": json.dumps({"mneme_id": rec.get("id"), "phaedra": preset})},
            "pdf": {"CreationDate": None, "ModDate": None, "Creator": None, "Producer": None,
                    "Subject": json.dumps({"mneme_id": rec.get("id"), "phaedra": preset})},
            "png": {"Software": None, "Description": json.dumps({"mneme_id": rec.get("id"), "phaedra": preset})}}[fmt]
    buf = io.BytesIO()
    with plt.style.context(styles(preset)):
        fig = draw(item, preset)
        fig.savefig(buf, format=fmt, dpi=200, metadata=meta)
    plt.close(fig)
    return buf.getvalue()


def serve() -> int:
    """Render worker: {"id", "item" (object) or "path", "preset", "format", "out"?} per line."""
    for line in sys.stdin:
        if not line.strip():
            continue
        t0 = time.perf_counter()
        try:
            req = json.loads(line)
            item = req.get("item") or json.loads(Path(req["path"]).read_text())
            data = render(item, req.get("preset", "hep"), req.get("format", "pdf"))
            resp = {"id": req.get("id"), "ok": True, "sha256": hashlib.sha256(data).hexdigest()}
            if req.get("out"):
                Path(req["out"]).write_bytes(data)
                resp["out"] = req["out"]
            else:
                resp["data"] = base64.b64encode(data).decode()
        except Exception as exc:  # report, keep serving
            resp = {"id": None, "ok": False, "error": f"{type(exc).__name__}: {exc}"}
        resp["ms"] = round((time.perf_counter() - t0) * 1000, 1)
        print(json.dumps(resp), flush=True)
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["serve"]:
        return serve()
    if argv[:1] == ["render"] and len(argv) >= 3:
        src, out = Path(argv[1]), Path(argv[2])
        presets = [argv[argv.index("--preset") + 1]] if "--preset" in argv else list(PRESETS)
        formats = argv[argv.index("--formats") + 1].split(",") if "--formats" in argv else ["svg", "png", "pdf"]
        item = json.loads(src.read_text())
        out.mkdir(parents=True, exist_ok=True)
        stem = src.name.removesuffix(".mneme.json")
        for p in presets:
            for f in formats:
                (out / f"{stem}-{p}.{f}").write_bytes(render(item, p, f))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
