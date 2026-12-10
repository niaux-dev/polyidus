"""How Polyidus takes Mneme items: through the mneme package, verified.

Polyidus does not keep its own copy of the Mneme format. Whatever it is given is read and checked
by mneme (github.com/niaux-dev/mneme) before anything is drawn, so a card never shows a record
that mneme itself would refuse: a broken hash chain, labels that differ from the log, an extracted
item without its method, content that does not match the id.

Accepted forms, all of them verified unless ``verify=False``:

* a ``mneme.Item`` (from ``mneme.read``, ``mneme.plot_item``, ``Catalogue.open``);
* the path of an item file, ``.mneme.json`` or ``.mneme.parquet`` (read with ``mneme.read``);
* the parsed JSON of a ``.mneme.json`` file (a mapping with ``"mneme": "mneme/file/1"``);
* a record and description without data: a mapping ``{"record": ..., "description": ...}`` or
  any object with ``record`` and ``description`` attributes. This is the catalogue's view
  (``{"record": cat.record(id), "description": cat.description(id)}``), which holds the newest
  record. Without the data the content hash cannot be checked; the record is still verified
  (``mneme.record.verify``), and the description must be a normalised ``mneme/plot/1``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from os import PathLike
from typing import Any

import mneme
from mneme import item as _mitem
from mneme import plot as _mplot
from mneme import record as _mrec

ItemError = mneme.ItemError


def _check_description(rec: dict, desc: dict) -> None:
    if desc.get("schema") != _mplot.PLOT_SCHEMA:
        raise ItemError(f"unsupported content schema {desc.get('schema')!r}")
    if _mplot.PlotDescription.from_dict(desc).to_dict() != desc:
        raise ItemError("description is not in normal form (write it with mneme)")
    if rec.get("core", {}).get("content_schema") != desc["schema"]:
        raise ItemError("record core.content_schema does not match the description")


def view(item: Any, *, verify: bool = True) -> tuple[dict, dict]:
    """(record, description) of a Mneme item in any accepted form; verified by mneme by default.

    Raises mneme.ItemError, mneme.RecordError or mneme.PlotError for an item mneme refuses.
    """
    if isinstance(item, (str, PathLike)):
        item = mneme.read(item, verify=verify)
    elif isinstance(item, Mapping) and "mneme" in item:
        # A whole JSON item file, parsed: let mneme read it, as it would read the file.
        item = _mitem.from_json(json.dumps(item))
        if verify:
            item.verify()
    elif isinstance(item, mneme.Item):
        if verify:
            item.verify()
    if isinstance(item, mneme.Item):
        return item.record, item.description
    if isinstance(item, Mapping):
        rec, desc = item.get("record"), item.get("description")
    else:
        rec, desc = getattr(item, "record", None), getattr(item, "description", None)
    if not isinstance(rec, Mapping):
        raise ItemError("not a Mneme item: it carries no record (the data has been separated "
                        "from its record)")
    desc = desc or {}
    if verify:
        _mrec.verify(rec)
        _check_description(rec, desc)
    return rec, desc


def method_meaning(stage: str, name: str) -> str | None:
    """What a method name means, from mneme's vocabulary (mneme.METHODS)."""
    return mneme.METHODS.get(stage, {}).get(name)


def item_with_data(item: Any, *, verify: bool = True) -> mneme.Item:
    """The whole item, data included (a ``mneme.Item``, an item file's path, or its parsed JSON),
    verified by mneme by default. For views that draw the numbers, not just the record."""
    if isinstance(item, (str, PathLike)):
        return mneme.read(item, verify=verify)
    if isinstance(item, Mapping) and "mneme" in item:
        item = _mitem.from_json(json.dumps(item))
    if not isinstance(item, mneme.Item):
        raise ItemError("drawing needs the item's data: give a mneme.Item, an item file or its "
                        "parsed JSON (a record and description alone have no numbers)")
    if verify:
        item.verify()
    return item
