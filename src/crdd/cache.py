"""Bounded LRU store for answered row lists.

Keys are the full four facts a caller asks with
``(bucket, state, floor, limit)``; the floor and the cap are both part of the
key, so two questions that share a bucket and a cap but differ in threshold
can never collide.

The capacity is a hard tier: a store built with capacity ``0`` keeps nothing
and every fetch misses; capacity ``c`` never holds more than ``c`` resident
lists.  A stored list is the store's own canonical property.  :meth:`fetch`
returns the resident list for the query stage, which always hands callers
fresh dicts/lists (see :mod:`crdd.query`); :meth:`keep` stores copies, so a
caller that edits an answer cannot poison the store or a later answer.
"""

from __future__ import annotations

from collections import OrderedDict


class Shelf:
    """A small bounded LRU key/value store for row lists."""

    __slots__ = ("capacity", "_items", "hits", "misses")

    def __init__(self, capacity=5):
        self.capacity = max(0, int(capacity))
        self._items = OrderedDict()
        self.hits = 0
        self.misses = 0

    def fetch(self, key):
        """Return the resident list for ``key`` or ``None`` on a miss.

        A stored empty list is a real hit (it is not ``None``).  A fetch
        refreshes the key's LRU position.
        """
        if key in self._items:
            self.hits += 1
            self._items.move_to_end(key)
            return self._items[key]
        self.misses += 1
        return None

    def keep(self, key, rows):
        """Insert or refresh ``key`` with independent copies of ``rows``."""
        if self.capacity <= 0:
            return
        stored = [dict(row) for row in rows]
        if key in self._items:
            self._items.move_to_end(key)
        while len(self._items) >= self.capacity:
            self._items.popitem(last=False)
        self._items[key] = stored

    def stats(self):
        return {"hits": self.hits, "misses": self.misses,
                "size": len(self._items)}

    def keys(self):
        """Return the resident keys in LRU order (oldest first)."""
        return list(self._items)
