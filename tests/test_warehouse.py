import json
import subprocess
import sys
from copy import deepcopy
from datetime import date

import pytest

from lakehouse.dashboard import daily, render, trace
from lakehouse.fixture import batches
from lakehouse.ingest import parse
from lakehouse.oracle import expected
from lakehouse.serialization import canonical, digest
from lakehouse.warehouse import DB_NAME, build, connect, snapshot


def command(*args):
    result = subprocess.run([sys.executable, "-m", "lakehouse", *map(str, args)],
                            check=True, capture_output=True)
    return json.loads(result.stdout)


def test_cli_replay_and_full_refresh(tmp_path):
    source = tmp_path / "source"
    work = tmp_path / "published"
    first, late = command("fixture", "--out", source, "--orders", 2)
    initial, correction = batches()
    assert command("build", "--work", work, first)["dbt_tests"] == 12
    assert snapshot(work) == expected([initial])
    report = command("build", "--work", work, late, late)
    assert report["affected_by_pending_batches"] == {
        "order_lines": 1, "return_events": 1, "activity_days": 2,
    }
    after = snapshot(work)
    assert after == expected([initial, correction])
    with connect(work / DB_NAME, read_only=True) as connection:
        detail = trace(connection, date(2025, 1, 15))
        refund, = detail["returns"]
        assert detail["kpi"]["net_cents"] == -1700
        assert refund["return_id"] == "R000001" and refund["version"] == 2
        assert refund["source_sha256"] == digest((work / "raw" / "2025-02-08-correction.json").read_bytes())
        assert refund["customer_batch_id"] == refund["order_batch_id"] == "2025-02-08-correction"
        assert refund["segment"] == "Plus"
        assert "R000001" in render(daily(connection), detail, [correction["id"]])
    before_bytes = (work / DB_NAME).read_bytes()
    assert command("build", "--work", work, first, late)["status"] == "replay"
    assert (work / DB_NAME).read_bytes() == before_bytes
    full = tmp_path / "full"
    command("build", "--work", full, "--full-refresh", late, first)
    assert snapshot(full) == after


@pytest.mark.parametrize("field,value", [("quantity", True), ("unit_cents", -1),
                                         ("sold_on", "20250110"), ("sold_on", "2025-03-01")])
def test_invalid_order_fields(field, value):
    initial, _ = batches()
    initial["orders"][0][field] = value
    with pytest.raises(ValueError):
        parse(canonical(initial))


def test_duplicate_keys_and_excess_discount():
    with pytest.raises(ValueError, match="Duplicate JSON field"):
        parse(b'{"id": "a", "id": "b"}')
    initial, _ = batches()
    initial["orders"].append(deepcopy(initial["orders"][0]))
    with pytest.raises(ValueError, match="Duplicate orders version"):
        parse(canonical(initial))
    initial["orders"].pop()
    initial["orders"][0]["discount_cents"] = 9999
    with pytest.raises(ValueError, match="Discount exceeds"):
        parse(canonical(initial))


def store(path, batch):
    path.write_bytes(canonical(batch))
    return path


def test_failed_ingest_keeps_published_state(tmp_path):
    initial, correction = batches()
    work = tmp_path / "warehouse"
    path = store(tmp_path / "initial.json", initial)
    build(work, [path])
    before = (work / DB_NAME).read_bytes()

    tampered = deepcopy(initial)
    tampered["orders"][0]["unit_cents"] += 1
    with pytest.raises(ValueError, match="Immutable raw batch ID"):
        build(work, [store(tmp_path / "tampered.json", tampered)])

    conflicting = dict(correction, id="conflict", customers=[], returns=[])
    conflicting["orders"] = [dict(correction["orders"][0], version=1)]
    with pytest.raises(ValueError, match="Conflicting payload"):
        build(work, [store(tmp_path / "conflicting.json", conflicting)])

    moving = dict(conflicting, id="moved-sale")
    moving["orders"] = [dict(correction["orders"][0], sold_on="2025-01-11")]
    with pytest.raises(ValueError, match="Immutable business identity"):
        build(work, [store(tmp_path / "moving.json", moving)])

    excess = dict(correction, id="excess", returns=[dict(correction["returns"][0], quantity=4)])
    with pytest.raises(ValueError, match="return_limits"):
        build(work, [store(tmp_path / "excess.json", excess)])
    orphan = dict(correction, id="orphan", returns=[
        dict(correction["returns"][0], return_id="orphan", line_id="missing")
    ])
    with pytest.raises(ValueError, match="relationships"):
        build(work, [store(tmp_path / "orphan.json", orphan)])
    assert (work / DB_NAME).read_bytes() == before
    build(work, [store(tmp_path / "late.json", correction)])
    assert snapshot(work) == expected([initial, correction])


def test_late_dimension_only_and_stale_version(tmp_path):
    initial, correction = batches()
    work = tmp_path / "warehouse"
    build(work, [store(tmp_path / "initial.json", initial)])
    dimension = dict(correction, id="dimension-only", orders=[], returns=[])
    build(work, [store(tmp_path / "dimension.json", dimension)])
    assert snapshot(work) == expected([initial, dimension])
    newest = dict(correction, id="newest", customers=[])
    build(work, [store(tmp_path / "newest.json", newest)])
    stale = dict(newest, id="stale", orders=[initial["orders"][0]], returns=[initial["returns"][0]])
    build(work, [store(tmp_path / "stale.json", stale)])
    assert snapshot(work) == expected([initial, dimension, newest, stale])
