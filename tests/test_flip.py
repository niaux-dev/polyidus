"""Flip real Mneme cards in a browser: the record on the back is the one mneme verified.

Needs Playwright and a Chromium (`pip install -e ".[dev,browser]"` and
`python -m playwright install chromium`, or set POLYIDUS_CHROME to a Chrome binary). Skips
otherwise. When matplotlib and mplhep are installed the fronts carry figures drawn by the spike
renderer from the same items.
"""
import importlib.util
import os
from pathlib import Path

import mneme
import pytest

import polyidus
from test_mneme import extracted, generated

sync_api = pytest.importorskip("playwright.sync_api")
ROOT = Path(__file__).resolve().parent.parent


def _figure(item: mneme.Item) -> str | None:
    """Inline SVG drawn by the spike from the item's own numbers, if matplotlib is there."""
    if importlib.util.find_spec("matplotlib") is None or importlib.util.find_spec("mplhep") is None:
        return None
    spec = importlib.util.spec_from_file_location("polyidus_spike", ROOT / "spike" / "polyidus_spike.py")
    spike = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(spike)
    svg = spike.render({"record": item.record, "description": item.description, "data": item.data}, "hep", "svg")
    return svg.decode()[svg.decode().index("<svg"):]


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        exe = os.environ.get("POLYIDUS_CHROME")
        try:
            b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        except Exception as err:  # no browser installed
            pytest.skip(f"no Chromium for Playwright: {err}")
        yield b
        b.close()


def test_flip_shows_the_verified_record(browser, tmp_path):
    gen = generated()
    ext = extracted("estimated", truth=gen.id).signoff("extraction-reviewed", by="a.reviewer",
                                                       at="2026-12-07T10:30:00Z")
    cards = []
    for i, item in enumerate((gen, ext)):
        fig = _figure(item)
        kw = {"figure_html": fig} if fig else {"figure": "missing.svg"}
        cards.append(polyidus.card(item, attrs={"id": f"c{i}"}, **kw))
    page_html = f"<!DOCTYPE html><html><body>{polyidus.assets()}{''.join(cards)}</body></html>"
    (tmp_path / "page.html").write_text(page_html, encoding="utf-8")

    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((tmp_path / "page.html").as_uri())

    for cid, item in (("c0", gen), ("c1", ext)):
        card = page.locator(f"#{cid}")
        back = card.locator(".pcard-back")
        assert card.get_attribute("data-id") == item.id
        assert back.get_attribute("inert") is not None and back.get_attribute("aria-hidden") == "true"
        if _figure(item):
            assert card.locator(".pcard-front svg").count() >= 1

        card.locator(".pcard-front .pcard-flip").click()
        assert "is-flipped" in card.get_attribute("class")
        assert back.get_attribute("inert") is None and back.get_attribute("aria-hidden") == "false"
        assert card.locator(".pcard-front").get_attribute("inert") is not None
        text = back.inner_text()
        assert item.id[13:25] in text
        assert item.record["core"]["stage"] in text
        assert item.record["log"][-1]["hash"][7:19] in text          # the head mneme computed
        # the whole record fits: the turned card is at least as tall as its back
        assert card.evaluate("c => c.querySelector('.pcard-inner').getBoundingClientRect().height + 1 "
                             ">= c.querySelector('.pcard-back').scrollHeight")

        page.keyboard.press("Escape")
        assert "is-flipped" not in card.get_attribute("class")
        assert back.get_attribute("inert") is not None

    card = page.locator("#c1")
    card.locator(".pcard-front .pcard-flip").click()
    back_text = card.locator(".pcard-back").inner_text()
    assert "extracted · estimated" in back_text and "extraction-reviewed" in back_text
    assert errors == []


def test_overlay_fader(browser, tmp_path):
    """The fader moves between the source figure and the redraw; the card still flips."""
    pytest.importorskip("matplotlib")
    pytest.importorskip("pypdfium2")
    from polyidus import overlay
    from test_overlay import _hist_figure

    pdf, item = _hist_figure(tmp_path)
    (tmp_path / "src.png").write_bytes(overlay.render_source(pdf))
    card = polyidus.card(item, figure_html=overlay.view(item, source="src.png"), attrs={"id": "ov"})
    (tmp_path / "ov.html").write_text(
        f"<!DOCTYPE html><html><body style='width:520px'>{polyidus.assets()}{card}</body></html>",
        encoding="utf-8")
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((tmp_path / "ov.html").as_uri())

    def opacities():
        return page.evaluate("""() => [".pover-src", ".pover-redraw"].map(
            s => Number(getComputedStyle(document.querySelector(s)).opacity))""")

    src, red = page.locator(".pover-src"), page.locator(".pover-redraw")
    assert opacities() == [1, 1]
    # image and redraw cover the same box, so the redraw lines up with the source
    assert src.bounding_box() == red.bounding_box()
    assert page.evaluate("() => document.querySelector('.pover-src').naturalWidth") > 0
    fader = page.locator(".pover-fader")
    fader.fill("0")
    assert opacities() == [1, 0]
    fader.fill("100")
    assert opacities() == [0, 1]
    fader.fill("75")
    assert opacities() == [0.5, 1]
    fader.focus()
    page.keyboard.press("Home")
    assert opacities() == [1, 0]
    page.locator("#ov .pcard-front .pcard-flip").click()
    assert "is-flipped" in page.locator("#ov").get_attribute("class")
    assert errors == []
