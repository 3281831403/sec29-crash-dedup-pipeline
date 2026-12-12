"""Grouped ledger over admitted lines.

A question starts at one bucket and names one grade, so the ledger keeps that
bucket's frames and, under each frame, a six slot tally: one count and one
worst depth per grade.  Totals per bucket and grade come out of the same pass.

From the tallies the build also precomputes, for every
``(bucket, grade)`` pair, the canonical ranked row list: every frame that
carried a crash of that grade with its hits, its deepest stack depth and its
permille share of that bucket/grade total, ordered by ``(-hits, -peak,
frame)``.  A question is then a floor filter plus a cap slice of that list, so
the answer is exactly the independent reference reading.

The packed form is one compact deterministic JSON document: scopes and frames
are string tables and each record is a positional four-column array
``[scope_slot, frame_slot, depth, grade_slot]`` (the record id is its
positional index, which is also its intake id).  There is no timestamp and no
indentation, so two writes of one batch are byte-identical and a restored
ledger re-serialises to the same bytes.
"""

from __future__ import annotations

import json

from . import Ledger, SLOT, GRADES

_MAGIC = "CRD1"
_LEDGER_VERSION = 1

#: Column order of a positional record row in the packed payload.
_ROW_COLUMNS = ("bucket", "frame", "depth", "state")


def build(records, ledger=None):
    """Fold admitted lines into per bucket, per frame tallies and answer views."""
    ledger = Ledger() if ledger is None else ledger
    cells = {}
    totals = {}
    for record in records:
        ledger.charge(1)  # touch and fold one admitted line
        scope = record["bucket"]
        slot = cells.get(scope)
        if slot is None:
            slot = {}
            cells[scope] = slot
            totals[scope] = [0] * len(GRADES)
            ledger.charge(1)  # establish a new bucket table
        signal = record["frame"]
        cell = slot.get(signal)
        if cell is None:
            cell = [0] * (2 * len(GRADES))
            slot[signal] = cell
            ledger.charge(1)  # establish a new frame tally
        position = SLOT[record["state"]]
        # Every admitted depth counts: the floor lives on the question, not on
        # the ledger, so stacks shallower than three stay in the conclusions.
        cell[position] += 1
        peak_slot = len(GRADES) + position
        if record["depth"] > cell[peak_slot]:
            cell[peak_slot] = record["depth"]
        totals[scope][position] += 1

    keys = sorted(cells)
    signal_keys = sorted({signal for slot in cells.values() for signal in slot})

    # Canonical full row lists per (bucket, grade); floor and cap are applied
    # by the question stage on top of this stable ordering.
    views = {}
    for scope in keys:
        for position, grade in enumerate(GRADES):
            total = totals[scope][position]
            rows = []
            for signal, cell in cells[scope].items():
                hits = cell[position]
                if hits == 0:
                    continue
                peak = cell[len(GRADES) + position]
                rows.append(
                    {
                        "frame": signal,
                        "hits": hits,
                        "peak": peak,
                        "share": 0 if total == 0 else hits * 1000 // total,
                    }
                )
            rows.sort(key=lambda row: (-row["hits"], -row["peak"], row["frame"]))
            views[(scope, grade)] = {"total": total, "rows": rows}

    return {
        "records": list(records),
        "by_id": {record["id"]: record for record in records},
        "cells": cells,
        "totals": totals,
        "keys": keys,
        "signal_keys": signal_keys,
        "views": views,
    }


def serialize(index, ledger=None):
    """Write the ledger out as compact, deterministic bytes."""
    ledger = Ledger() if ledger is None else ledger
    scopes = index["keys"]
    scope_slot = {name: position for position, name in enumerate(scopes)}
    signals = index.get("signal_keys")
    if not signals:
        signals = sorted(
            {signal for slot in index["cells"].values() for signal in slot}
        )
    signal_slot = {name: position for position, name in enumerate(signals)}
    rows = []
    for record in index["records"]:
        ledger.charge(1)
        rows.append(
            [
                scope_slot[record["bucket"]],
                signal_slot[record["frame"]],
                record["depth"],
                SLOT[record["state"]],
            ]
        )
    payload = {
        "m": _MAGIC,
        "v": _LEDGER_VERSION,
        "s": scopes,
        "n": signals,
        "r": rows,
    }
    return json.dumps(
        payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False
    ).encode("utf-8")


def deserialize(data):
    """Rebuild a ledger index from :func:`serialize` output."""
    if isinstance(data, bytes):
        data = data.decode("utf-8")
    payload = json.loads(data)
    if payload.get("m") != _MAGIC:
        raise ValueError("unknown ledger payload")
    scopes = list(payload["s"])
    signals = list(payload["n"])
    records = []
    for position, row in enumerate(payload["r"]):
        scope_index, signal_index, depth, grade_slot = row
        records.append(
            {
                "id": position,
                "bucket": scopes[scope_index],
                "frame": signals[signal_index],
                "depth": int(depth),
                "state": GRADES[int(grade_slot)],
            }
        )
    return build(records)
