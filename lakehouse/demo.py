"""Run the full correction story on a clean tiny warehouse each time."""

import argparse
import sys
import tempfile
from pathlib import Path

from .fixture import SEED, write_fixture
from .serialization import canonical
from .warehouse import build, snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="demo-", dir=args.out)).resolve()
    inputs = work / "input"
    before, after = work / "before", work / "after"
    initial, correction = write_fixture(inputs, 2, SEED)
    build(before, [initial])
    build(after, [initial])
    corrected = build(after, [correction, correction])
    replay = build(after, [initial, correction])
    evidence = {
        "before": str(before), "after": str(after),
        "daily_before": snapshot(before)["daily_revenue"], "daily_after": snapshot(after)["daily_revenue"],
        "correction": corrected, "replay": replay,
    }
    (work / "demo.json").write_bytes(canonical(evidence))
    sys.stdout.buffer.write(canonical(evidence))


if __name__ == "__main__":
    main()
