"""Crash bucket ledger.

Stages exchange plain dicts; these shapes are the frozen contract:

    Record = {"id": int, "bucket": str, "frame": str, "depth": int,
              "state": str}
    Row    = {"frame": str, "hits": int, "peak": int, "share": int}
    Spec   = {"bucket": str, "state": str, "floor": int, "limit": int}

One line is a crash the deduplication desk filed: which bucket the stack
landed in, which signature frame it named, how deep the stack ran (one to
twenty four), and whether the desk called the crash fresh, a duplicate or a
flaky repeat.

Every stage charges abstract work units for what it touches.  A caller may hand
in a :class:`Ledger`; without one the stage keeps a throw-away counter, so two
passes over one batch read the same.
"""

from __future__ import annotations

__all__ = ["Ledger", "SLOT", "GRADES", "__version__"]

__version__ = "1"

GRADES = (("fresh", "dup", "flaky"))

SLOT = {name: position for position, name in enumerate(GRADES)}


class Ledger:
    """Counts abstract work units charged by the stages that touch a line."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def charge(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def reset(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Ledger(units=%d)" % self.units
