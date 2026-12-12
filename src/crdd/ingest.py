"""Intake for the crash report deduplication export.

One line is four ``;`` separated facts: which bucket it belongs to, which
frame raised it, its weight (the stack depth, one to twenty four) and its
grade.  A line is taken whole or refused under the first rule it broke, and a
refused line never reaches the ledger.

The grammar and the rule order are the same as the independent reference
reader used by the checks: field count first, then bucket, then signature
frame, then the depth text and its window, then the grade.
"""

from __future__ import annotations

import re

from . import Ledger, GRADES, SLOT, REJECT_CODES

_SCOPE = re.compile(r"^bkt-[0-9]{4}$")
_SIGNAL = re.compile(r"^[a-z][a-z0-9_]{2,12}\+[0-9a-f]{4}$")

DEPTH_MIN = 1
DEPTH_MAX = 24


def read(lines, ledger=None):
    """Split raw lines into records; returns ``(records, refused)``.

    ``refused`` always maps each of the five :data:`REJECT_CODES` to a count.
    Each raw line costs one unit to touch and each accepted line costs one more
    unit to materialise as a record.
    """
    ledger = Ledger() if ledger is None else ledger
    records = []
    refused = {code: 0 for code in REJECT_CODES}

    # The generated vocabulary is tiny.  Canonical strings let every record
    # reference the same bucket/frame/grade object instead of retaining a fresh
    # slice of its raw line, which keeps the tenfold footprint flat.
    string_pool = {}

    def canonical(value):
        return string_pool.setdefault(value, value)

    for line in lines:
        ledger.charge(1)
        if not isinstance(line, str):
            refused["bad_shape"] += 1
            continue
        parts = line.strip().split(";")
        if len(parts) != 4:
            refused["bad_shape"] += 1
            continue
        scope, signal, weight_text, grade = parts
        if not _SCOPE.match(scope):
            refused["bad_bucket"] += 1
            continue
        if not _SIGNAL.match(signal):
            refused["bad_frame"] += 1
            continue
        if not weight_text.isdigit():
            refused["bad_depth"] += 1
            continue
        weight = int(weight_text)
        if not DEPTH_MIN <= weight <= DEPTH_MAX:
            refused["bad_depth"] += 1
            continue
        if grade not in SLOT:
            refused["bad_state"] += 1
            continue

        scope = canonical(scope)
        signal = canonical(signal)
        grade = GRADES[SLOT[grade]]
        ledger.charge(1)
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
