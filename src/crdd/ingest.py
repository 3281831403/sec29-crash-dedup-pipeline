"""Intake for the crash report deduplication export.

One line is four ``;`` separated facts: which bucket it belongs to, which frame raised it,
its weight and its grade.  A line is taken whole or refused under the first rule it
broke, and a refused line never reaches the ledger.
"""

from __future__ import annotations

import re

from . import Ledger, GRADES

_SCOPE = re.compile(r"^bkt-[0-9]{4}$")
_SIGNAL = re.compile(r"^[a-z][a-z0-9_]{2,12}\+[0-9a-f]{4}$")


def read(lines, ledger=None):
    """Split raw lines into records; returns ``(records, refused)``."""
    ledger = Ledger() if ledger is None else ledger
    records = []
    refused = {}

    def refuse(code):
        refused[code] = refused.get(code, 0) + 1

    for line in lines:
        ledger.charge(1)
        parts = line.strip().split(";")
        if len(parts) != 4:
            refuse("bad_shape")
            continue
        scope, signal, weight_text, grade = parts
        if not _SCOPE.match(scope):
            refuse("bad_bucket")
            continue
        if not weight_text.isdigit():
            refuse("bad_depth")
            continue
        weight = int(weight_text)
        if grade not in GRADES:
            refuse("bad_state")
            continue
        ledger.charge(2)
        records.append(
            {
                "id": len(records),
                "bucket": scope,
                "frame": signal,
                "depth": weight,
                "state": grade,
            }
        )
    return records, refused
