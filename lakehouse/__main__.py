"""Project-local entry points for fixture generation, ingestion and inspection."""

import argparse
import platform
import resource
import sys
from pathlib import Path

import duckdb

from .fixture import DEFAULT_ORDERS, SEED, write_fixture
from .serialization import canonical
from .warehouse import build, snapshot


def main():
    parser = argparse.ArgumentParser(prog="python -m lakehouse")
    commands = parser.add_subparsers(dest="command", required=True)
    fixture = commands.add_parser("fixture", help="generate two dated synthetic batches")
    fixture.add_argument("--out", type=Path, required=True)
    fixture.add_argument("--orders", type=int, default=DEFAULT_ORDERS)
    fixture.add_argument("--seed", type=int, default=SEED)
    load = commands.add_parser("build", help="land batches and publish a checked dbt build")
    load.add_argument("--work", type=Path, required=True)
    load.add_argument("--full-refresh", action="store_true")
    load.add_argument("--measure-rss", action="store_true")
    load.add_argument("inputs", type=Path, nargs="*")
    inspect = commands.add_parser("snapshot", help="export sorted mart rows as JSON")
    inspect.add_argument("--work", type=Path, required=True)
    show = commands.add_parser("serve", help="serve the dashboard and read-only JSON endpoints")
    show.add_argument("--work", type=Path, required=True)
    show.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        if args.command == "fixture":
            result = [str(path) for path in write_fixture(args.out, args.orders, args.seed)]
        elif args.command == "build":
            result = build(args.work, args.inputs, args.full_refresh)
            if args.measure_rss:
                scale = 1 if platform.system() == "Darwin" else 1024
                result["rss_bytes"] = {
                    "cli": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale,
                    "largest_child": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * scale,
                }
        elif args.command == "serve":
            from .dashboard import serve

            serve(args.work, args.port)
            return 0
        else:
            result = snapshot(args.work)
    except (ValueError, OSError, duckdb.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    sys.stdout.buffer.write(canonical(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
