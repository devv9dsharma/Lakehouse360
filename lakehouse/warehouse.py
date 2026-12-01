"""Build and check a private database copy before publishing it atomically."""

import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb

from .ingest import load_inputs, prepare

ROOT = Path(__file__).resolve().parent.parent
DB_NAME = "retail.duckdb"
SETTINGS = {"threads": 1, "memory_limit": "512MB"}
MARTS = {
    "dim_customers": "customer_id, valid_from",
    "fact_orders": "line_id",
    "fact_returns": "return_id",
    "daily_revenue": "day",
}


def connect(path, read_only=False):
    return duckdb.connect(str(path), read_only=read_only, config=SETTINGS)


def build(work, inputs, full=False):
    work = work.resolve()
    loaded = load_inputs(inputs)
    raw = work / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    with (work / "writer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Another writer is building this warehouse") from exc
        with tempfile.TemporaryDirectory(prefix="candidate-", dir=work) as directory:
            return candidate(work, raw, Path(directory), loaded, full)


def candidate(work, raw, directory, loaded, full):
    published = work / DB_NAME
    target = directory / DB_NAME
    if published.exists():
        shutil.copyfile(published, target)
    elif not loaded:
        raise ValueError("The first build requires at least one batch")
    with connect(target) as connection:
        prepare(connection, loaded, raw)
        pending = [row[0] for row in connection.execute(
            "select batch_id from raw.pending_batches order by batch_id"
        ).fetchall()]
    if not pending and not full:
        return {"status": "replay", "new_batches": [], "dbt_tests": 0}

    args = [
        str(Path(sys.executable).with_name("dbt")), "build",
        "--project-dir", str(ROOT / "dbt"), "--profiles-dir", str(ROOT / "dbt"),
        "--target-path", str(directory / "target"), "--log-path", str(directory / "logs"),
        "--no-use-colors", "--no-partial-parse",
    ]
    if full:
        args.append("--full-refresh")
    env = {**os.environ, "LAKEHOUSE_DB": str(target), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    process = subprocess.run(args, env=env, cwd=directory, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
    log = work / "last-dbt.log"
    log.write_text(process.stdout)
    if process.returncode:
        raise ValueError(f"dbt build failed. See {log}\n" + "\n".join(process.stdout.splitlines()[-18:]))
    results = json.loads((directory / "target/run_results.json").read_text())["results"]
    with connect(target) as connection:
        rows = {name: connection.execute(f"select count(*) from mart.{name}").fetchone()[0]
                for name in MARTS}
        changed_orders = connection.execute("select count(*) from mart.changed_orders").fetchone()[0]
        changed_returns = connection.execute("select count(*) from mart.changed_returns").fetchone()[0]
        changed_days = connection.execute("""
            select count(*) from (
                select sold_on as day from mart.fact_orders
                semi join mart.changed_orders using (line_id)
                union
                select returned_on from mart.fact_returns
                semi join mart.changed_returns using (return_id)
            )
        """).fetchone()[0]
        connection.execute("delete from raw.pending_batches")
        connection.execute("checkpoint")
    generated_bytes = sum(path.stat().st_size for path in work.rglob("*") if path.is_file())
    target.replace(published)
    return {
        "status": "published",
        "mode": "full-refresh" if full else "incremental",
        "new_batches": pending,
        "dbt_tests": sum(row["status"] == "pass" for row in results),
        "affected_by_pending_batches": {
            "order_lines": changed_orders, "return_events": changed_returns, "activity_days": changed_days,
        },
        "rows": rows,
        "generated_bytes_before_publish": generated_bytes,
        "dbt_model_seconds": {row["unique_id"].split(".")[-1]: row["execution_time"]
                              for row in results if row["unique_id"].startswith("model.")},
    }


def snapshot(work):
    with connect(work / DB_NAME, read_only=True) as connection:
        return {
            name: [tuple(value.isoformat() if hasattr(value, "isoformat") else value for value in row)
                   for row in connection.execute(f"select * from mart.{name} order by {keys}").fetchall()]
            for name, keys in MARTS.items()
        }
