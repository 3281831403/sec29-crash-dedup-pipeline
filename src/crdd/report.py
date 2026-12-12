"""Batch summary.

Thirteen fixed keys and nothing else: what was taken, what was refused and
why (all five codes, zero filled), how many buckets and frames the batch
covers, the request/row counters, the two shelf counters, the grade split,
the busiest buckets and a version.  The text form is the same document with
sorted keys and carries no wall-clock or millisecond field, so two passes
over one batch render byte-for-byte the same summary.
"""

from __future__ import annotations

import json

from . import GRADES, REJECT_CODES, __version__


def _busiest(index):
    """The up to three freshest buckets by fresh-crash count, name tie-break."""
    counts = {}
    for record in index["records"]:
        if record["state"] != "fresh":
            continue
        key = record["bucket"]
        counts[key] = counts.get(key, 0) + 1
    return sorted(counts, key=lambda key: (-counts[key], key))[:3]


def build(state):
    """Collect the thirteen counters for a batch state."""
    stats = state["stats"]
    store = state["shelf"].stats()
    index = state["index"]
    split = {grade: 0 for grade in GRADES}
    for record in index["records"]:
        split[record["state"]] += 1
    reasons = stats.get("reject_reasons", {})
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": {
            code: int(reasons.get(code, 0)) for code in sorted(REJECT_CODES)
        },
        "records": int(stats.get("accepted", 0)),
        "buckets": len(index["keys"]),
        "frames": len(index.get("signal_keys") or []),
        "requests": int(stats.get("requests", 0)),
        "served": int(stats.get("served", 0)),
        "memo_hits": int(store["hits"]),
        "memo_misses": int(store["misses"]),
        "grade_split": split,
        "top_buckets": _busiest(index),
        "version": __version__,
    }


def render(report):
    """Render a summary as deterministic JSON text."""
    return json.dumps(report, indent=1, sort_keys=True)
