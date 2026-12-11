"""Public checks for the crash report deduplication ledger.

The export is generated deterministically, so a failure is reproducible.  These
checks pin the contract the counted targets rest on: what a batch reports about
itself, what a row looks like, how the floor and the cap trim a row list, and that a
broken line never reaches the ledger.
"""

from __future__ import annotations

import json
import random
import re

from crdd import GRADES, pipeline

CORPUS = 360
BAD = 16
QUERIES = 30
CAPACITY = 5

LARGE_CORPUS = 3600
LARGE_BAD = 160
LARGE_QUERIES = 300

ACCEPTED = CORPUS - BAD
LARGE_ACCEPTED = LARGE_CORPUS - LARGE_BAD

SCOPES = (
    "bkt-0101",
    "bkt-0102",
    "bkt-0103",
    "bkt-0104",
    "bkt-0105",
    "bkt-0106",
    "bkt-0107",
    "bkt-0108",
    "bkt-0109",
    "bkt-0110",
    "bkt-0111",
    "bkt-0112",
    "bkt-0113",
    "bkt-0114",
    "bkt-0115",
    "bkt-0116",
    "bkt-0117",
    "bkt-0118",
    "bkt-0119",
    "bkt-0120",
)
SIGNALS = (
    "render_draw+01af",
    "gc_mark+00e2",
    "mesh_load+1c30",
    "audio_mix+07d1",
    "net_poll+00aa",
    "cache_put+2f4b",
    "io_wait+0b19",
    "ui_layout+1e77",
)
FLOORS = (0, 1, 2, 3, 5)
LIMITS = (1, 2, 3, 5, 8)
CAPACITIES = (0, 1, 2, 5)

EXPECTED_FIELDS = {
    "accepted",
    "rejected",
    "reject_reasons",
    "records",
    "buckets",
    "frames",
    "requests",
    "served",
    "memo_hits",
    "memo_misses",
    "grade_split",
    "top_buckets",
    "version",
}

_SCOPE_RE = re.compile("^bkt-[0-9]{4}$")
_SIGNAL_RE = re.compile("^[a-z][a-z0-9_]{2,12}\\+[0-9a-f]{4}$")


def make_lines(seed, n):
    """Deterministic export for the checks: buckets first, then a seeded spread."""
    rng = random.Random(seed)
    other = [name for name in GRADES if name != "fresh"]
    out = []
    for position in range(n):
        if position < len(SCOPES):
            scope = SCOPES[position]
        else:
            scope = rng.choice(SCOPES)
        signal = rng.choice(SIGNALS)
        grade = "fresh" if rng.random() < 0.55 else rng.choice(other)
        out.append(";".join([
            scope,
            signal,
            str(rng.randint(1, 24)),
            grade,
        ]))
    return out


def bad_lines():
    """Sixteen broken crash filings, spread over the five refusal codes."""
    return [
        "only;three;parts",
        "bkt-0101;render_draw+01af;7;fresh;extra",
        "bkt-0101;render_draw+01af;7",
        "BKT-0101;render_draw+01af;7;fresh",
        "bkt-101;render_draw+01af;7;fresh",
        "bkt-0101x;render_draw+01af;7;fresh",
        "bkt-0101;Render_draw+01af;7;fresh",
        "bkt-0101;render_draw+01AF;7;fresh",
        "bkt-0101;render_draw;7;fresh",
        "bkt-0101;render_draw+01af;0;fresh",
        "bkt-0101;render_draw+01af;25;fresh",
        "bkt-0101;render_draw+01af;x;fresh",
        "bkt-0101;render_draw+01af;-3;fresh",
        "bkt-0101;render_draw+01af;7;FRESH",
        "bkt-0101;render_draw+01af;7;new",
        "bkt-0101;render_draw+01af;7;fres",
    ]


def malformed_24():
    """Twenty four broken lines spread over the five refusal codes."""
    return [
        "only;three;parts",
        "bkt-0101;render_draw+01af;7",
        "bkt-0101;render_draw+01af;7;fresh;extra",
        "",
        "   ",
        "bkt-0101;render_draw+01af;7;fresh;",
        "BKT-0101;render_draw+01af;7;fresh",
        "bkt-101;render_draw+01af;7;fresh",
        "bkt_0101;render_draw+01af;7;fresh",
        "bkt-0101x;render_draw+01af;7;fresh",
        "bkt-01011;render_draw+01af;7;fresh",
        "bkt-0101;Render_draw+01af;7;fresh",
        "bkt-0101;render_draw+01AF;7;fresh",
        "bkt-0101;render_draw;7;fresh",
        "bkt-0101;render_draw+01af;0;fresh",
        "bkt-0101;render_draw+01af;25;fresh",
        "bkt-0101;render_draw+01af;x;fresh",
        "bkt-0101;render_draw+01af;-3;fresh",
        "bkt-0101;render_draw+01af; 7;fresh",
        "bkt-0101;render_draw+01af;7;FRESH",
        "bkt-0101;render_draw+01af;7;new",
        "bkt-0101;render_draw+01af;7;fres",
        "bkt-0101;render_draw+01af;7;",
        "bkt-0101;render_draw+01af;7;freshh",
    ]


def batch_with_rejects(seed, total, bad):
    good = make_lines(seed, total - bad)
    half = len(good) // 2
    noisy = bad_lines() * (bad // len(bad_lines()))
    return good[:half] + noisy + good[half:]


def parse_reference(lines):
    """Independent reading of a batch, used as ground truth."""
    records = []
    for line in lines:
        parts = line.strip().split(";")
        if len(parts) != 4:
            continue
        scope, signal, weight_text, grade = parts
        if not _SCOPE_RE.match(scope):
            continue
        if not _SIGNAL_RE.match(signal):
            continue
        if not weight_text.isdigit():
            continue
        weight = int(weight_text)
        if not 1 <= weight <= 24:
            continue
        if grade not in GRADES:
            continue
        records.append(
            {
                "id": len(records),
                "bucket": scope,
                "frame": signal,
                "depth": weight,
                "state": grade,
            }
        )
    return records


def reference_rows(records, spec):
    """Independent answer to one question, from records only."""
    hits = {}
    peaks = {}
    for record in records:
        if record["bucket"] != spec["bucket"]:
            continue
        if record["state"] != spec["state"]:
            continue
        signal = record["frame"]
        hits[signal] = hits.get(signal, 0) + 1
        if record["depth"] > peaks.get(signal, 0):
            peaks[signal] = record["depth"]
    total = sum(hits.values())
    rows = [
        {
            "frame": signal,
            "hits": count,
            "peak": peaks[signal],
            "share": 0 if total == 0 else count * 1000 // total,
        }
        for signal, count in hits.items()
        if count >= spec["floor"]
    ]
    rows.sort(key=lambda row: (-row["hits"], -row["peak"], row["frame"]))
    return rows[: spec["limit"]]


def spec_at(scope, grade, floor, limit):
    return {"bucket": scope, "state": grade, "floor": floor, "limit": limit}


def make_specs(seed, n, limit=None):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        out.append(spec_at(rng.choice(SCOPES), rng.choice(GRADES), rng.choice(FLOORS),
                           limit if limit is not None else rng.choice(LIMITS)))
    return out


def f1(got, want):
    got_items = {row["frame"] for row in got}
    want_items = {row["frame"] for row in want}
    if not want_items:
        return 1.0 if not got_items else 0.0
    if not got_items:
        return 0.0
    common = len(got_items & want_items)
    if not common:
        return 0.0
    precision = common / len(got_items)
    recall = common / len(want_items)
    return 2 * precision * recall / (precision + recall)


BAD_SPECS = [
    "not a question",
    None,
    9,
    {},
    {"bucket": SCOPES[0], "floor": 1, "limit": 3},
    {"bucket": SCOPES[0], "state": "fresh", "floor": 1, "limit": 3, "hits": 1},
    {"bucket": "", "state": "fresh", "floor": 1, "limit": 3},
    {"bucket": "fresh", "floor": 1, "limit": 3},
    {"bucket": SCOPES[0].upper(), "state": "fresh", "floor": 1, "limit": 3},
    {"bucket": SCOPES[0], "state": "fresh", "floor": -1, "limit": 3},
    {"bucket": SCOPES[0], "state": "fresh", "floor": 12 + 1, "limit": 3},
    {"bucket": SCOPES[0], "state": "fresh", "floor": 1, "limit": 0},
    {"bucket": SCOPES[0], "state": "fresh", "floor": 1, "limit": 16 + 1},
    {"bucket": SCOPES[0], "state": True, "floor": 1, "limit": 3},
    {"bucket": SCOPES[0], "state": "fresh", "floor": True, "limit": 3},
    {"bucket": SCOPES[0], "state": "fresh", "floor": 1, "limit": True},
]



def test_batch_reports_taken_and_refused():
    lines = make_lines(11, 48) + bad_lines()
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == 48
    assert report["rejected"] == BAD
    assert report["records"] == 48
    assert sum(report["reject_reasons"].values()) == BAD


def test_row_shape_and_ranking():
    lines = make_lines(12, 240)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    spec = spec_at(SCOPES[0], "fresh", 1, 5)
    answer = pipeline.ask(state, spec)
    assert answer["ok"] is True
    rows = answer["rows"]
    assert isinstance(rows, list)
    assert rows
    assert len(rows) <= 5
    for row in rows:
        assert set(row) == {"frame", "hits", "peak", "share"}
        assert isinstance(row["hits"], int) and not isinstance(row["hits"], bool)
        assert isinstance(row["peak"], int)
        assert isinstance(row["share"], int)
        assert row["hits"] >= 1
        assert row["peak"] >= 1
        assert 0 <= row["share"] <= 1000
    assert [(row["frame"], row["hits"], row["peak"], row["share"]) for row in rows] == [
        (row["frame"], row["hits"], row["peak"], row["share"]) for row in reference_rows(reference, spec)
    ]
    order = [(-row["hits"], -row["peak"], row["frame"]) for row in rows]
    assert order == sorted(order)


def test_floor_and_limit_trim_the_row_list():
    lines = make_lines(13, 200)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    for floor in FLOORS:
        spec = spec_at(SCOPES[1], "fresh", floor, 16)
        got = pipeline.ask(state, spec)["rows"]
        assert got == reference_rows(reference, spec), floor
        assert all(row["hits"] >= floor for row in got), floor


def test_refused_lines_stay_out_of_the_ledger():
    good = make_lines(14, 32)
    lines = good[:16] + bad_lines() + good[16:]
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == 32
    assert report["rejected"] == BAD
    assert report["records"] == 32
    assert len(state["index"]["records"]) == 32


def test_summary_columns():
    lines = make_lines(15, 64)
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["version"] == "1"
    assert report["accepted"] == 64
    assert isinstance(report["top_buckets"], list)
    assert len(report["top_buckets"]) <= 3
    assert json.loads(pipeline.text(state)) == report
