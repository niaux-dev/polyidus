"""The flip card: a figure on the front, the Mneme record on the back (PLAN.md section 6).

Server-side HTML, no dependencies. A page includes `assets()` once (CSS, the icon symbol and the
flip script) and then any number of `card()`s:

    import mneme, polyidus
    item = mneme.read("hist.mneme.json")
    html = polyidus.assets() + polyidus.card(item, figure="hist.svg",
                                             downloads=[("Mneme", "hist.mneme.json")])

The item is anything `polyidus.items.view()` takes: a `mneme.Item`, the path of a `.mneme.json`
or `.mneme.parquet` file, the parsed JSON of one, or a record and description from the catalogue.
mneme verifies it first (`verify=False` skips that), so a card never shows a record mneme would
refuse. Polyidus shows what it is given; access control is the catalogue's job.

The CSS and JS are also plain files in `polyidus/web/` (`web_dir()`), for pages that link them
instead of inlining. The planned `<polyidus-card>` web component will use the same markup.
"""

from __future__ import annotations

import html
from collections.abc import Callable, Iterable, Mapping
from importlib import resources
from typing import Any

from .items import method_meaning, view

ICON_ID = "polyidus-icon"


def _e(s: Any) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _web(name: str) -> str:
    return resources.files("polyidus").joinpath("web", name).read_text(encoding="utf-8")


def web_dir():
    """The folder with polyidus-card.css, polyidus-card.js and polyidus-icon.svg."""
    return resources.files("polyidus").joinpath("web")


def css() -> str:
    return _web("polyidus-card.css")


def js() -> str:
    return _web("polyidus-card.js")


def icon_symbol() -> str:
    """The Polyidus icon as a hidden SVG <symbol>; the flip buttons <use> it."""
    svg = _web("polyidus-icon.svg")
    inner = svg[svg.index(">", svg.index("<svg")) + 1: svg.rindex("</svg>")]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" style="position:absolute" '
            f'aria-hidden="true" focusable="false"><symbol id="{ICON_ID}" viewBox="0 0 120 120" '
            f'fill="none" stroke-linecap="round" stroke-linejoin="round">{inner}</symbol></svg>')


def assets() -> str:
    """Everything a page needs once for its cards and overlays: <style>, the icon symbol and
    <script>."""
    return (f"<style>\n{css()}{_web('polyidus-overlay.css')}</style>\n{icon_symbol()}\n"
            f"<script>\n{js()}{_web('polyidus-overlay.js')}</script>\n")


# --- the record, for the back ------------------------------------------------------------------

# mneme's own default for an item whose level was never set (mneme.record.empty_labels). Only
# reached with verify=False: a verified record always carries its level. Never "open".
_UNKNOWN_LEVEL = {"level": "internal", "groups": []}


def _when(s: str | None) -> str:
    return _e(s[:16].replace("T", " ")) if s else ""


def _short(target: str) -> str:
    """Item ids shortened (mneme:sha256:abcd…), anything else as is."""
    if target.startswith("mneme:sha256:"):
        return target[13:25] + "…"
    return target


def _locator(loc: dict) -> str:
    """The locator in words: page, figure, ...; a placement on the page (page_size, frames,
    written by Lynceus for overlays) as a count, not as numbers."""
    bits = [f"{k} {v}" for k, v in loc.items() if k not in ("page_size", "frames")]
    if loc.get("frames"):
        n = len(loc["frames"])
        bits.append(f"placed on the page ({n} frame{'s' if n > 1 else ''})")
    return ", ".join(bits)


def _source(s: dict) -> str:
    loc = _locator(s.get("locator") or {})
    loc = f' <span class="pcard-detail">{_e(loc)}</span>' if loc else ""
    if s.get("hash"):
        loc += f' <span class="pcard-detail pcard-more" title="{_e(s["hash"])}">{_e(s["hash"][7:19])}…</span>'
    if s.get("kind") == "generator":
        seed = f' · seed {_e(s["seed"])}' if "seed" in s else ""
        return f'generator <b>{_e(s.get("tool", ""))}</b> {_e(s.get("version", ""))}{seed}{loc}'
    ident = s.get("id") or s.get("uri", "")
    return f'{_e(s.get("kind", "source"))} <code title="{_e(ident)}">{_e(_short(ident))}</code>{loc}'


def _content(desc: dict) -> str:
    """One line on what the item holds: kind, panels, series."""
    if not desc:
        return ""
    series = desc.get("series") or []
    names = ", ".join(str(s.get("name", "")) for s in series[:4]) + (" …" if len(series) > 4 else "")
    panels = len(desc.get("panels") or [])
    bits = [f'<code>{_e(desc.get("kind", "?"))}</code>']
    if panels > 1:
        bits.append(f"{panels} panels")
    if series:
        bits.append(f'{len(series)} series <span class="pcard-detail pcard-more">{_e(names)}</span>')
    axes = [p.get(a, {}).get("label") for p in desc.get("panels") or [] for a in ("x", "y")]
    axes = [a for a in axes if a]
    text = " · ".join(bits)
    if axes:
        text += f'<div class="pcard-detail pcard-more">{_e(" vs ".join(reversed(axes[:2])))}</div>'
    return text


def _entry(e: dict) -> str:
    """One log line: seq, action and what it changed (tag, level, link), who and when."""
    d = e.get("data") or {}
    what = {"signoff": d.get("tag"), "revoke": d.get("tag"), "classify": d.get("level"),
            "link": d.get("rel"), "unlink": d.get("rel"),
            "set": ", ".join(sorted(d)) if e["action"] == "set" else None}.get(e["action"])
    what = f" {_e(what)}" if what else ""
    return f'<li><code>{_e(e["seq"])}</code> {_e(e["action"])}{what} · {_e(e["by"])} · {_when(e.get("at"))}</li>'


def back(item, link_href: Callable[[str, str], str | None] | None = None, *, verify: bool = True) -> str:
    """The record as a definition list, in the order of PLAN.md section 6."""
    return _back(*view(item, verify=verify), link_href)


def _back(rec: dict, desc: dict, link_href) -> str:
    core, lab = rec["core"], rec["labels"]
    m = core.get("method")
    meaning = method_meaning(core["stage"], m["name"]) if m else None
    stage = (f'<span class="pcard-chip s-{_e(core["stage"])}"'
             + (f' title="{_e(meaning)}"' if meaning else "") + f'>{_e(core["stage"])}'
             + (f' · {_e(m["name"])}' if m else "") + "</span>")
    if m and m.get("detail"):
        stage += f'<div class="pcard-detail">{_e(m["detail"])}</div>'
    conf = lab.get("confidentiality") or _UNKNOWN_LEVEL
    level = (f'<span class="pcard-chip lvl-{_e(conf["level"])}">{_e(conf["level"])}'
             + (f' · {_e(", ".join(conf["groups"]))}' if conf.get("groups") else "") + "</span>")
    extra = []
    if lab.get("licence"):
        extra.append(f"licence {_e(lab['licence'])}")
    ret = lab.get("retention") or {}
    if ret.get("until"):
        extra.append(f"keep until {_e(ret['until'])}")
    if ret.get("policy"):
        extra.append(f"retention {_e(ret['policy'])}")
    if extra:
        level += f'<div class="pcard-detail">{" · ".join(extra)}</div>'
    prod = core.get("producer") or {}
    producer = " · ".join(_e(prod[k]) for k in ("tool", "version", "run", "agent", "operator") if prod.get(k))
    srcs = "".join(f"<li>{_source(s)}</li>" for s in core.get("sources", [])) or '<li class="pcard-none">none</li>'
    signs = "".join(
        f'<li><b>✓ {_e(s["tag"])}</b> · {_e(s["by"])}' + (f' ({_e(s["role"])})' if s.get("role") else "")
        + f' · {_when(s.get("at"))}'
        + (f'<div class="pcard-detail">{_e(s["note"])}</div>' if s.get("note") else "") + "</li>"
        for s in lab.get("signoffs", [])) or '<li class="pcard-none">none yet</li>'
    links = []
    for x in lab.get("links", []):
        href = link_href(x["rel"], x["target"]) if link_href else None
        shown = f'<code title="{_e(x["target"])}">{_e(_short(x["target"]))}</code>'
        if href:
            shown = f'<a href="{_e(href)}">{shown}</a>'
        links.append(f'<li>{_e(x["rel"])} {shown}</li>')
    log = "".join(_entry(e) for e in rec.get("log", []))
    head = rec["log"][-1]["hash"] if rec.get("log") else ""
    rows = [("id", f'<code title="{_e(rec["id"])}">{_e(_short(rec["id"]))}</code>')]
    content = _content(desc)
    if content:
        rows.append(("content", content))
    rows += [
        ("stage", stage),
        ("producer", producer or '<span class="pcard-none">unknown</span>'),
        ("created", _when(core.get("created"))),
        ("sources", f"<ul>{srcs}</ul>"),
        ("sign-offs", f"<ul>{signs}</ul>"),
        ("access", level),
    ]
    if links:
        rows.append(("links", f"<ul>{''.join(links)}</ul>"))
    if log:
        rows.append(("log", f'<ol class="pcard-log">{log}</ol>'
                            f'<div class="pcard-detail">head <code title="{_e(head)}">{_e(head[7:19])}…</code></div>'))
    return "<dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows if v) + "</dl>"


# --- the card ----------------------------------------------------------------------------------

def _button(title: str) -> str:
    return (f'<button class="pcard-flip" type="button" aria-pressed="false" title="{_e(title)}" '
            f'aria-label="{_e(title)}"><svg aria-hidden="true" focusable="false">'
            f'<use href="#{ICON_ID}"></use></svg></button>')


def card(item, *, figure: str | None = None, figure_html: str | None = None, alt: str | None = None,
         title: str | None = None, href: str | None = None, note: str | None = None,
         downloads: Iterable[tuple[str, str]] = (), link_href: Callable[[str, str], str | None] | None = None,
         attrs: Mapping[str, str] | None = None, verify: bool = True) -> str:
    """HTML for one flip card.

    figure       URL of the rendered figure (SVG or PNG) shown on the front; or
    figure_html  markup to put there instead (an inline SVG, say).
    title        card title; default: the record's title, the description's title, or the kind.
    href         makes the figure a link (e.g. to the full-size image).
    note         HTML for the front footer; default: kind · stage · level. Trusted, not escaped.
    downloads    (label, url) pairs for the back footer (SVG, PNG, PDF, the Mneme file, ...).
    link_href    maps a record link (rel, target) to a URL, or None to show it as text.
    attrs        extra attributes on the card element (id, data-*).
    verify       check the item with mneme first (default); raises mneme's error if it is refused.
    """
    rec, desc = view(item, verify=verify)
    core = rec["core"]
    kind = desc.get("kind") or core.get("type", "item")
    title = title or core.get("title") or desc.get("title") or kind
    level = (rec["labels"].get("confidentiality") or _UNKNOWN_LEVEL)["level"]
    if figure_html is not None:
        fig_inner = figure_html
    elif figure:
        fig_inner = f'<img loading="lazy" src="{_e(figure)}" alt="{_e(alt or title)}">'
    else:
        fig_inner = '<span class="pcard-none">no rendering</span>'
    fig = (f'<a class="pcard-fig" href="{_e(href)}">{fig_inner}</a>' if href
           else f'<div class="pcard-fig">{fig_inner}</div>')
    if note is None:
        note = (f'<span><code>{_e(kind)}</code> · {_e(core["stage"])} · '
                f'<span class="pcard-level">{_e(level)}</span></span>')
    dl = " · ".join(f'<a href="{_e(u)}" download>{_e(lbl)}</a>' for lbl, u in downloads)
    extra = "".join(f' {_e(k)}="{_e(v)}"' for k, v in (attrs or {}).items())
    return (f'<article class="pcard" data-level="{_e(level)}" data-id="{_e(rec["id"])}"{extra}>'
            f'<div class="pcard-inner">'
            f'<section class="pcard-face pcard-front"><header><h3>{_e(title)}</h3>{_button("Show the record")}</header>'
            f'{fig}<footer>{note}</footer></section>'
            f'<section class="pcard-face pcard-back" aria-hidden="true" inert>'
            f'<header><h3>{_e(title)}</h3>{_button("Show the figure")}</header>'
            f'{_back(rec, desc, link_href)}' + (f'<footer>{dl}</footer>' if dl else "") + '</section>'
            f'</div></article>')
