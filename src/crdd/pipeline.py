"""End to end wiring for one crash report deduplication export.

``open_batch`` turns raw lines into the state later calls work against;
``ask`` answers one question; ``summary`` and ``text`` expose the batch
summary.  A refused question never reaches the question stage, so it cannot
move a counter, spend a unit or warm the shelf.  The shelf capacity handed to
``open_batch`` is a hard tier including ``0``.
"""

from __future__ import annotations

from . import Ledger
from .cache import Shelf
from . import index as index_mod
from . import ingest as ingest_mod
from . import query as query_mod
from . import report as report_mod

DEFAULT_CAPACITY = 5


def open_batch(lines, capacity=DEFAULT_CAPACITY, ledger=None):
    """Build the state for a batch of raw lines."""
    ledger = Ledger() if ledger is None else ledger
    records, refused = ingest_mod.read(lines, ledger)
    table = index_mod.build(records, ledger)
    cap = max(0, int(capacity))
    return {
        "capacity": cap,
        "records": records,
        "index": table,
        "shelf": Shelf(cap),
        # The query stage keeps its own meter; the intake ledger handed in by
        # the caller (or the throw-away one above) only covers read + build.
        "ledger": Ledger(),
        "stats": {
            "seen": len(lines),
            "accepted": len(records),
            "rejected": sum(refused.values()),
            "reject_reasons": refused,
            "requests": 0,
            "served": 0,
        },
    }


def ask(state, spec):
    """Answer one question; ``{"ok": bool, "reason": str, "rows": [...]}``.

    Invalid questions are rejected at the door: no assembly work, no request
    or served tally, no ledger spend and no shelf counter movement.
    """
    ok, reason = query_mod.valid(spec)
    if not ok:
        return {"ok": False, "reason": reason, "rows": []}
    ledger = state.get("ledger")
    if ledger is None:
        ledger = Ledger()
    rows = query_mod.run(state["index"], state["shelf"], spec, ledger)
    stats = state.get("stats")
    if stats is None:
        stats = {
            "seen": len(state["index"].get("records", [])),
            "accepted": len(state["index"].get("records", [])),
            "rejected": 0,
            "reject_reasons": {},
            "requests": 0,
            "served": 0,
        }
        state["stats"] = stats
    stats["requests"] = int(stats.get("requests", 0)) + 1
    stats["served"] = int(stats.get("served", 0)) + len(rows)
    return {"ok": True, "reason": "", "rows": rows}


def summary(state):
    """Return the batch summary for a state."""
    return report_mod.build(state)


def text(state):
    """Return the rendered batch summary for a state."""
    return report_mod.render(report_mod.build(state))
