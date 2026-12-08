"""Polyidus takes Mneme items through mneme itself.

The items here are made fresh by mneme (mneme.plot_item), the way Perdix makes its generated
figures and Lynceus its extracted ones, saved as JSON and Parquet, catalogued and amended, and
then put on cards. Nothing below builds a record by hand: if Mneme's format moves, these tests
follow the pinned mneme, not a copy of it.
"""
import importlib
import json
import re
from pathlib import Path

import mneme
import pytest
from mneme import record as mrec

import polyidus

pc = importlib.import_module("polyidus.card")
DEMO = Path(__file__).resolve().parent.parent / "site" / "demo"


def demo(name):
    return json.loads((DEMO / f"{name}.mneme.json").read_text())


def generated(seed=7):
    d = demo("hist1d_generated")
    return mneme.plot_item(
        d["description"], d["data"], stage="generated", producer={"tool": "perdix", "version": "0.3.0"},
        confidentiality={"level": "open"},
        sources=[{"kind": "generator", "tool": "perdix", "version": "0.3.0", "seed": seed}],
        links=[{"rel": "rendered_as", "target": "bundle/fig1.svg"}],
        title="paper-0007 figure 1", at="2026-12-07T09:00:00Z")


def extracted(method="direct", truth=None):
    d = demo("markers_extracted")
    return mneme.plot_item(
        d["description"], d["data"], stage="extracted",
        method={"name": method, "detail": "vector PDF, axes calibrated from tick labels"},
        producer={"tool": "lynceus", "version": "0.1.0", "run": "eval-1"},
        confidentiality={"level": "internal", "groups": ["itk-strips", "itk-pixel"]},
        sources=[{"kind": "document", "id": "ITK-TB-2026-004", "hash": "sha256:" + "0" * 64,
                  "locator": {"page": 12, "figure": "7"}}],
        links=[{"rel": "compared_with", "target": truth}] if truth else None,
        licence="CC-BY-4.0", retention={"until": "2031-12-31", "policy": "TDR archive"},
        at="2026-12-07T09:30:00Z")


def records_shown(html):
    """The card's record id, stage chip and log lines, for comparing two cards."""
    return (re.search(r'data-id="([^"]+)"', html).group(1),
            re.search(r'class="pcard-chip s-[^"]+"[^>]*>([^<]+)<', html).group(1),
            re.findall(r'<ol class="pcard-log">(.*?)</ol>', html))


# --- every form mneme hands out gives the same card ----------------------------------------------

@pytest.mark.parametrize("make", [generated, extracted], ids=["generated", "extracted"])
def test_every_form_same_card(make, tmp_path):
    item = make()
    j = mneme.save(item, tmp_path, fmt="json")
    p = mneme.save(item, tmp_path, fmt="parquet")
    forms = {"Item": item, "json path": j, "parquet path": p, "str path": str(p),
             "parsed json": json.loads(j.read_text()),
             "read back": mneme.read(p),
             "catalogue view": {"record": item.record, "description": item.description}}
    cards = {k: polyidus.card(v, figure="f.svg") for k, v in forms.items()}
    assert len(set(cards.values())) == 1, {k: records_shown(v) for k, v in cards.items()}
    assert f'data-id="{item.id}"' in cards["Item"]


def test_generated_card():
    item = generated()
    html = polyidus.card(item, figure="f.svg")
    assert 'class="pcard-chip s-generated">generated</span>' in html   # no method for generated yet
    assert "generator <b>perdix</b> 0.3.0 · seed 7" in html
    assert 'data-level="open"' in html and "lvl-open" in html
    assert "rendered_as" in html and "bundle/fig1.svg" in html
    assert "paper-0007 figure 1" in html


@pytest.mark.parametrize("method", sorted(mneme.METHODS["extracted"]))
def test_extracted_card_names_its_method(method):
    item = extracted(method)
    html = polyidus.card(item, figure="f.svg")
    meaning = mneme.METHODS["extracted"][method]
    # stage chip names the method; its meaning comes from mneme's vocabulary, the detail is shown
    assert re.search(rf'class="pcard-chip s-extracted" title="{re.escape(pc._e(meaning))}">'
                     rf'extracted · {method}</span>', html)
    assert "vector PDF, axes calibrated from tick labels" in html
    # groups as mneme sorted them; licence and both retention fields
    assert "internal · itk-pixel, itk-strips" in html
    assert "licence CC-BY-4.0" in html and "keep until 2031-12-31" in html and "retention TDR archive" in html
    assert "document <code" in html and "page 12, figure 7" in html


def test_extracted_links_to_its_truth():
    truth = generated()
    ext = extracted(truth=truth.id)
    html = polyidus.card(ext, link_href=lambda rel, t: f"#{t[13:25]}" if t.startswith("mneme:") else None)
    assert f'<a href="#{truth.id[13:25]}"><code title="{truth.id}">{truth.id[13:25]}…</code></a>' in html


# --- the catalogue holds the newest record --------------------------------------------------------

def test_catalogue_record_is_newer_than_the_file(tmp_path):
    item = extracted()
    path = mneme.save(item, tmp_path)
    with mneme.Catalogue(tmp_path / "cat.sqlite") as cat:
        cat.add(path)
        cat.amend(item.id, "signoff", {"tag": "extraction-reviewed", "role": "tracking convener",
                                       "note": "checked against the PDF"}, by="a.reviewer",
                  at="2026-12-07T10:30:00Z")
        cat.amend(item.id, "classify", {"level": "restricted", "groups": ["itk-pixel"]}, by="b.chair",
                  at="2026-12-07T11:00:00Z")
        from_file = polyidus.card(path)
        newest = polyidus.card(cat.open(path))
        view = polyidus.card({"record": cat.record(item.id), "description": cat.description(item.id)})
    assert newest == view
    assert "extraction-reviewed" not in from_file and "none yet" in from_file
    assert "✓ extraction-reviewed</b> · a.reviewer (tracking convener)" in newest
    assert "checked against the PDF" in newest
    assert 'data-level="restricted"' in newest and "restricted · itk-pixel" in newest
    # the log names what each entry changed
    assert "signoff extraction-reviewed · a.reviewer" in newest and "classify restricted · b.chair" in newest


def test_revoked_signoff_is_gone():
    item = generated().signoff("approved", by="x", at="2026-12-07T10:00:00Z")
    item = item.with_record(mrec.amend(item.record, "revoke", {"tag": "approved"}, by="x",
                                       at="2026-12-07T10:05:00Z"))
    html = polyidus.card(item)
    assert "✓ approved" not in html and "none yet" in html
    assert "revoke approved · x" in html


# --- what mneme refuses, Polyidus does not show ---------------------------------------------------

def test_refuses_tampered_labels():
    d = json.loads(mneme.item.to_json(extracted()))
    d["record"]["labels"]["confidentiality"] = {"level": "open", "groups": []}   # not via the log
    with pytest.raises(mneme.RecordError, match="labels differ"):
        polyidus.card(d)
    with pytest.raises(mneme.RecordError):
        polyidus.card({"record": d["record"], "description": d["description"]})


def test_refuses_changed_numbers():
    d = json.loads(mneme.item.to_json(generated()))
    d["data"]["y"][0] += 1
    with pytest.raises(mneme.ItemError, match="does not match record id"):
        polyidus.card(d)


def test_refuses_extracted_without_method():
    d = demo("markers_extracted")
    with pytest.raises(mneme.RecordError, match="needs a method"):
        mneme.plot_item(d["description"], d["data"], stage="extracted", producer={"tool": "lynceus"},
                        confidentiality={"level": "open"})
    d = json.loads(mneme.item.to_json(extracted()))
    del d["record"]["core"]["method"]
    with pytest.raises(mneme.RecordError, match="needs a method"):
        polyidus.card(d)


def test_refuses_data_without_record(tmp_path):
    d = json.loads(mneme.item.to_json(generated()))
    with pytest.raises(mneme.ItemError, match="separated from its record"):
        polyidus.card({"description": d["description"]})
    with pytest.raises(mneme.ItemError):
        polyidus.card({**d, "mneme": "mneme/file/0"})


def test_refuses_description_not_matching_record():
    item = generated()
    with pytest.raises(mneme.ItemError, match="content schema"):
        polyidus.card({"record": item.record, "description": {**item.description, "schema": "mneme/plot/0"}})


def test_unverified_never_falls_back_to_open():
    d = json.loads(mneme.item.to_json(generated()))
    del d["record"]["labels"]["confidentiality"]
    html = polyidus.card({"record": d["record"], "description": d["description"]}, verify=False)
    assert 'data-level="internal"' in html and "lvl-open" not in html


# --- the demo items and the schemas ---------------------------------------------------------------

@pytest.mark.parametrize("path", sorted(DEMO.glob("*.mneme.json")), ids=lambda p: p.name)
def test_demo_items_verify_with_pinned_mneme(path):
    mneme.read(path)   # verifies: hash, normal form, record chain, method


def _file_validator():
    jsonschema = pytest.importorskip("jsonschema")
    from mneme.schemas import NAMES, schema
    from referencing import Registry, Resource
    res = [(schema(n), Resource.from_contents(schema(n))) for n in NAMES]
    reg = Registry().with_resources([(s["$id"], r) for s, r in res] +
                                    [(s["$id"].rsplit("/", 1)[-1], r) for s, r in res])
    return jsonschema.Draft202012Validator(schema("file"), registry=reg)


def test_items_follow_mnemes_json_schema():
    v = _file_validator()
    docs = [json.loads(p.read_text()) for p in sorted(DEMO.glob("*.mneme.json"))]
    docs += [json.loads(mneme.item.to_json(i)) for i in (generated(), extracted("direct"), extracted("estimated"))]
    for doc in docs:
        errors = [e.message for e in v.iter_errors(doc)]
        assert not errors, (doc["record"]["id"], errors[:3])
