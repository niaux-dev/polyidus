"""polyidus.card on the demo items (the Mneme conformance items in site/demo/)."""
import importlib
import json
import re
from pathlib import Path

import pytest

import polyidus
pc = importlib.import_module("polyidus.card")  # the module; polyidus.card is the function

DEMO = Path(__file__).resolve().parent.parent / "site" / "demo"
ITEMS = sorted(DEMO.glob("*.mneme.json"))


def load(path):
    return json.loads(path.read_text())


@pytest.mark.parametrize("path", ITEMS, ids=lambda p: p.name)
def test_card_shows_figure_and_record(path):
    item = load(path)
    html = polyidus.card(item, figure="fig.svg", downloads=[("Mneme", path.name)])
    rec = item["record"]
    assert html.startswith('<article class="pcard"') and html.endswith("</article>")
    assert html.count("<article") == html.count("</article>") == 1
    assert html.count('class="pcard-flip"') == 2          # one per face
    assert 'src="fig.svg"' in html
    assert f'data-id="{rec["id"]}"' in html
    assert f'data-level="{rec["labels"]["confidentiality"]["level"]}"' in html
    assert rec["core"]["stage"] in html
    assert f'href="{path.name}" download' in html
    # the back starts hidden and inert, so its links are not tabbable before the flip
    assert re.search(r'class="pcard-face pcard-back" aria-hidden="true" inert', html)
    for entry in rec["log"]:
        assert entry["action"] in html


def test_mapping_or_object():
    item = load(ITEMS[0])

    class Obj:
        record, description = item["record"], item["description"]

    assert polyidus.card(item, figure="a.png") == polyidus.card(Obj(), figure="a.png")


def test_escaping_and_link_href():
    # A real record (made by mneme, so it verifies) with a hostile title and two links.
    import mneme
    d = load(ITEMS[0])
    item = mneme.plot_item(d["description"], d["data"], stage="generated", producer={"tool": "test"},
                           confidentiality={"level": "open"}, title='<script>alert("x")</script>',
                           links=[{"rel": "rendered_as", "target": "b/fig.png"},
                                  {"rel": "derived_from", "target": "mneme:sha256:" + "ab" * 32}])
    html = polyidus.card(item, figure='x".svg', link_href=lambda rel, t: t if rel == "rendered_as" else None)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'src="x&quot;.svg"' in html
    assert '<a href="b/fig.png"><code title="b/fig.png">b/fig.png</code></a>' in html
    assert "abababababab…" in html                       # item ids shortened, not linked


def test_assets_once_per_page():
    a = polyidus.assets()
    assert a.count("<style>") == 1 and a.count("<script>") == 1
    assert f'<symbol id="{pc.ICON_ID}"' in a
    assert ".pcard-back" in a and "is-flipped" in a
    assert {p.name for p in pc.web_dir().iterdir()} >= {"polyidus-card.css", "polyidus-card.js",
                                                        "polyidus-icon.svg"}
