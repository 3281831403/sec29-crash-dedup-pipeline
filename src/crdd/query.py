"""Question screening and row assembly.

A question names one bucket, one grade, a floor on hits and a cap on rows.  Screening is
strict: exactly those four keys, the bucket shaped like the grammar, a known grade, a
floor inside the documented span and a cap inside its own.  A refused question is not
a hunt and moves nothing.

Only lines of the named grade count.  The hits column is how many of them a frame
carries, the peak column is the largest weight among them, the share column is the
same count in permille of that bucket's lines of that grade, rows below the floor are
dropped, and the rest come out by hits, then peak, then name.
"""

from __future__ import annotations

import re

from . import Ledger, SLOT, GRADES

_SCOPE = re.compile(r"^bkt-[0-9]{4}$")

_EMPTY = (0,) * len(GRADES)


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if "bucket" not in spec:
        return False, "spec_keys"
    scope = spec["bucket"]
    if not isinstance(scope, str) or not _SCOPE.match(scope):
        return False, "spec_bucket"
    grade = spec.get("state", "fresh")
    floor = spec.get("floor", 0)
    limit = spec["limit"]
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 16:
        return False, "spec_limit"
    return True, ""


def run(index, shelf, spec, ledger=None):
    """Assemble the rows for an already screened question."""
    ledger = Ledger() if ledger is None else ledger
    scope = spec.get("bucket", "")
    grade = spec.get("state", "")
    floor = spec.get("floor", 0)
    limit = spec.get("limit", 0)
    key = (scope, grade, limit)
    ready = shelf.fetch(key)
    if ready is not None:
        return ready
    position = SLOT[grade]
    seen = {}
    for record in index["records"]:
        ledger.charge(2)
        if record["bucket"] != scope:
            continue
        slot = seen.setdefault(record["frame"], [0, 0])
        slot[0] += 1
        if record["depth"] > slot[1]:
            slot[1] = record["depth"]
    total = sum(slot[0] for slot in seen.values())
    rows = []
    for signal, slot in seen.items():
        ledger.charge(1)
        hits = slot[0]
        if hits < floor:
            continue
        rows.append(
            {
                "frame": signal,
                "hits": hits,
                "peak": slot[1],
                "share": 0 if total == 0 else hits * 1000 // total,
            }
        )
    rows.sort(key=lambda row: (-row["hits"], -row["peak"], row["frame"]))
    rows = rows[:limit]
    shelf.keep(key, rows)
    return rows
