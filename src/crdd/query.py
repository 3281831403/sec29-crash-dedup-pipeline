"""Question screening and row assembly.

A question names one bucket, one grade, a floor on hits and a cap on rows.
Screening is strict: exactly those four keys, the bucket shaped like the
``bkt-####`` grammar, a known grade, a floor inside ``0..12`` and a cap inside
``1..16``, with booleans rejected even though ``bool`` is an ``int`` in
Python.  A refused question never reaches the assembly stage, so it moves no
counter, spends no unit and warms no shelf.

Only lines of the named grade count.  The hits column is how many of them a
frame carries, the peak column is the largest depth among them, the share
column is that count in integer permille of the bucket/grade total (the total
covers every frame, including ones the floor later drops), rows below the
floor are removed, and the survivors come out by hits, then peak, then frame
name and are capped.  The index already holds that canonical order, so one
question is a filter plus a prefix slice.
"""

from __future__ import annotations

import re

from . import Ledger, GRADES, FLOOR_MAX, LIMIT_MAX

_SCOPE = re.compile(r"^bkt-[0-9]{4}$")

SPEC_KEYS = frozenset(("bucket", "state", "floor", "limit"))


def valid(spec):
    """Return ``(ok, reason)`` for a question without touching any store."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if frozenset(spec.keys()) != SPEC_KEYS:
        return False, "spec_keys"
    scope = spec["bucket"]
    if not isinstance(scope, str) or not _SCOPE.match(scope):
        return False, "spec_bucket"
    grade = spec["state"]
    if not isinstance(grade, str) or grade not in GRADES:
        return False, "spec_state"
    floor = spec["floor"]
    if isinstance(floor, bool) or not isinstance(floor, int):
        return False, "spec_floor"
    if not 0 <= floor <= FLOOR_MAX:
        return False, "spec_floor"
    limit = spec["limit"]
    if isinstance(limit, bool) or not isinstance(limit, int):
        return False, "spec_limit"
    if not 1 <= limit <= LIMIT_MAX:
        return False, "spec_limit"
    return True, ""


def run(index, shelf, spec, ledger=None):
    """Assemble the row list for an already screened question.

    The shelf key is the full question quadruple.  A resident answer is served
    as fresh row dicts and charges nothing, so a repeated question costs only
    the lookup.  A miss charges one unit for the question plus one unit per row
    handed out.
    """
    ledger = Ledger() if ledger is None else ledger
    scope = spec["bucket"]
    grade = spec["state"]
    floor = spec["floor"]
    limit = spec["limit"]
    key = (scope, grade, floor, limit)

    cached = shelf.fetch(key)
    if cached is not None:
        return [dict(row) for row in cached]

    view = index["views"].get((scope, grade))
    full_rows = view["rows"] if view is not None else ()
    chosen = [row for row in full_rows if row["hits"] >= floor][:limit]
    rows = [dict(row) for row in chosen]
    shelf.keep(key, rows)
    ledger.charge(1)
    ledger.charge(len(rows))
    return rows
