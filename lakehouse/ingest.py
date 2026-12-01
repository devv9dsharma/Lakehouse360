"""Validate the input envelope and append typed, versioned raw records."""

import json
import re
from datetime import date

from .serialization import digest

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
COLUMNS = {
    "customers": dict(customer_id="VARCHAR", effective_on="DATE", version="BIGINT", segment="VARCHAR"),
    "orders": dict(line_id="VARCHAR", version="BIGINT", customer_id="VARCHAR", sold_on="DATE",
                   quantity="BIGINT", unit_cents="BIGINT", discount_cents="BIGINT", tax_cents="BIGINT"),
    "returns": dict(return_id="VARCHAR", version="BIGINT", line_id="VARCHAR", returned_on="DATE",
                    quantity="BIGINT", refund_cents="BIGINT", tax_refund_cents="BIGINT"),
}
KEYS = {"customers": ("customer_id", "effective_on"), "orders": ("line_id",), "returns": ("return_id",)}


def iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"Expected YYYY-MM-DD, got {value!r}")
    return date.fromisoformat(value)


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field {key!r}")
        result[key] = value
    return result


def parse(payload):
    batch = json.loads(payload, object_pairs_hook=unique_fields)
    if not isinstance(batch, dict) or set(batch) != {"id", "arrived_on", *COLUMNS}:
        raise ValueError("Batch must provide id, arrived_on, customers, orders and returns")
    batch_id = batch["id"]
    arrival = iso_date(batch["arrived_on"])
    if not isinstance(batch_id, str) or not TOKEN.fullmatch(batch_id):
        raise ValueError("Invalid batch ID")
    for table, columns in COLUMNS.items():
        seen = set()
        if not isinstance(batch[table], list):
            raise ValueError(f"{table} must be an array")
        for row in batch[table]:
            if not isinstance(row, dict) or set(row) != set(columns):
                raise ValueError(f"Unexpected fields in {table} row")
            for name, data_type in columns.items():
                value = row[name]
                if data_type == "DATE" and iso_date(value) > arrival:
                    raise ValueError(f"{table}.{name} occurs after batch arrival")
                if data_type == "VARCHAR" and (not isinstance(value, str) or not TOKEN.fullmatch(value)):
                    raise ValueError(f"Invalid {table}.{name}")
                if data_type == "BIGINT" and (type(value) is not int or not 0 <= value <= 1_000_000_000):
                    raise ValueError(f"Invalid {table}.{name}")
            if row["version"] == 0 or row.get("quantity") == 0:
                raise ValueError("Version and quantity must be positive")
            if table == "orders" and row["discount_cents"] > row["quantity"] * row["unit_cents"]:
                raise ValueError("Discount exceeds pre-tax gross")
            key = (*[row[field] for field in KEYS[table]], row["version"])
            if key in seen:
                raise ValueError(f"Duplicate {table} version {key}")
            seen.add(key)
    if not any(batch[table] for table in COLUMNS):
        raise ValueError("Batch must contain at least one row")
    return batch


def load_inputs(paths):
    unique = {}
    for path in paths:
        payload = path.read_bytes()
        batch = parse(payload)
        batch_id = batch["id"]
        fingerprint = digest(payload)
        if batch_id in unique and unique[batch_id][2] != fingerprint:
            raise ValueError(f"Conflicting input bytes for batch ID {batch_id}")
        unique[batch_id] = (batch, payload, fingerprint)
    return sorted(unique.values(), key=lambda item: item[0]["id"])


def prepare(connection, batches, raw_dir):
    connection.execute("create schema if not exists raw")
    connection.execute("""create table if not exists raw.batch_ledger
                          (batch_id varchar primary key, arrived_on date, sha256 varchar)""")
    connection.execute("create or replace table raw.pending_batches (batch_id varchar primary key)")
    ledger = dict(connection.execute("select batch_id, sha256 from raw.batch_ledger").fetchall())
    for table, columns in COLUMNS.items():
        definitions = ", ".join(f"{name} {kind} not null" for name, kind in columns.items())
        connection.execute(f"create table if not exists raw.{table} (batch_id varchar not null, {definitions})")
    for batch, payload, fingerprint in batches:
        batch_id = batch["id"]
        path = raw_dir / (batch_id + ".json")
        if path.exists() and digest(path.read_bytes()) != fingerprint:
            raise ValueError(f"Immutable raw batch ID conflict for {batch_id}")
        if batch_id in ledger:
            if ledger[batch_id] != fingerprint or not path.exists():
                raise ValueError(f"Raw file and warehouse ledger disagree for {batch_id}")
            continue
        if not path.exists():
            temporary = path.with_suffix(".pending")
            temporary.write_bytes(payload)
            temporary.replace(path)
        connection.execute("insert into raw.batch_ledger values (?, ?, ?)",
                           [batch_id, batch["arrived_on"], fingerprint])
        connection.execute("insert into raw.pending_batches values (?)", [batch_id])
        for table, columns in COLUMNS.items():
            if batch[table]:
                fields = ", ".join(f"item.{name}" for name in columns)
                connection.execute(f"""insert into raw.{table}
                    select ?, {fields} from unnest(from_json(?, ?)) as rows(item)""",
                    [batch_id, json.dumps(batch[table]), json.dumps([columns])])
    validate_versions(connection)


def validate_versions(connection):
    for table, key in KEYS.items():
        keys = ", ".join((*key, "version"))
        payload = ", ".join(name for name in COLUMNS[table] if name not in (*key, "version"))
        if connection.execute(f"""select 1 from raw.{table} group by {keys}
                                   having count(distinct row({payload})) > 1 limit 1""").fetchone():
            raise ValueError(f"Conflicting payload for {table} business key and version")
    for table, key, identity in [
        ("orders", "line_id", "customer_id, sold_on"),
        ("returns", "return_id", "line_id, returned_on"),
    ]:
        if connection.execute(f"""select 1 from raw.{table} group by {key}
                                having count(distinct row({identity})) > 1 limit 1""").fetchone():
            raise ValueError(f"Immutable business identity changed in {table}")
