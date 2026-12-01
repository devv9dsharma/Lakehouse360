"""Reconcile and benchmark paired correction builds on an identical prior state."""

import argparse
import json
import platform
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from .fixture import DEFAULT_ORDERS, SEED, write_fixture
from .oracle import expected
from .serialization import canonical, digest
from .warehouse import MARTS, ROOT, snapshot


@dataclass
class Run:
    report: dict
    wall_seconds: float


def measured_build(work, *paths, full=False):
    args = [sys.executable, "-m", "lakehouse", "build", "--measure-rss", "--work", str(work)]
    if full:
        args.append("--full-refresh")
    args.extend(map(str, paths))
    start = perf_counter()
    result = subprocess.run(args, capture_output=True, text=True, cwd=ROOT)
    duration = perf_counter() - start
    if result.returncode:
        raise ValueError(result.stderr)
    return Run(json.loads(result.stdout), round(duration, 4)).__dict__


def source_hash():
    files = [ROOT / "Makefile", ROOT / "requirements.lock"]
    for folder, suffixes in (("dbt", {".sql", ".yml"}), ("lakehouse", {".py", ".css"})):
        files.extend(path for path in (ROOT / folder).rglob("*")
                     if path.suffix in suffixes and not any(part.startswith(".") for part in path.relative_to(ROOT).parts))
    return digest(canonical([(path.relative_to(ROOT).as_posix(), digest(path.read_bytes()))
                             for path in sorted(files)]))


def reconcile(work, oracle):
    actual = snapshot(work)
    for name in MARTS:
        if actual[name] != oracle[name]:
            raise ValueError(f"{name} differs from Python oracle in {work}")
    return {name: {"rows": len(rows), "sha256": digest(canonical(rows))}
            for name, rows in actual.items()}


def cpu_name():
    if platform.system() == "Darwin":
        result = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"],
                                capture_output=True, text=True)
        if result.returncode == 0:
            return result.stdout.strip()
    return platform.processor() or platform.machine()


def write_manifest(out, orders, seed, trials, command):
    if trials < 1:
        raise ValueError("trials must be at least 1")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="evaluation-", dir=out) as temp:
        work = Path(temp)
        initial, correction = write_fixture(work / "input", orders, seed)
        batches = [json.loads(path.read_bytes()) for path in (initial, correction)]
        baseline = expected(batches[:1])
        oracle = expected(batches)
        prior = work / "prior"
        before_build = measured_build(prior, initial)
        before = reconcile(prior, baseline)
        samples = []
        for index in range(trials):
            sample = {}
            modes = ["incremental", "full-refresh"]
            if index % 2:
                modes.reverse()
            for mode in modes:
                target = shutil.copytree(prior, work / f"trial-{index}-{mode}")
                sample[mode] = measured_build(target, correction, full=mode == "full-refresh")
                sample[mode]["outputs"] = reconcile(target, oracle)
                shutil.rmtree(target)
            samples.append({"sequence": modes, **sample})
        repeat_dir = work / "clean-repeat"
        repeat_initial = measured_build(repeat_dir, initial)
        repeat_before = reconcile(repeat_dir, baseline)
        repeat_late = measured_build(repeat_dir, correction)
        after = reconcile(repeat_dir, oracle)
        replay = measured_build(repeat_dir, initial, correction, correction)
        if replay["report"]["status"] != "replay" or reconcile(repeat_dir, oracle) != after:
            raise ValueError("Replay changed the corrected marts")
        blank = work / "blank-full"
        blank_build = measured_build(blank, correction, initial, full=True)
        blank_outputs = reconcile(blank, oracle)
        trial_runs = [sample[mode] for sample in samples for mode in sample["sequence"]]
        all_runs = [before_build, repeat_initial, repeat_late, blank_build, *trial_runs]
        media = {
            mode: statistics.median(sample[mode]["wall_seconds"] for sample in samples)
            for mode in ("incremental", "full-refresh")
        }
        if not (before == repeat_before and after == blank_outputs
                and all(run["outputs"] == after for run in trial_runs)):
            raise ValueError("Clean build or paired outputs differ")
        baseline_days = {row[0]: row for row in baseline["daily_revenue"]}
        metrics = {
            "wall_median_seconds": media,
            "max_build_cli_plus_child_rss_upper_bound_bytes": max(
                sum(run["report"]["rss_bytes"].values()) for run in [*all_runs, replay]
            ),
            "evaluator_peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            * (1 if platform.system() == "Darwin" else 1024),
            "max_sampled_workspace_bytes": max(
                run["report"]["generated_bytes_before_publish"] for run in all_runs
            ),
            "net_cents_before": sum(row[-1] for row in baseline["daily_revenue"]),
            "net_cents_after": sum(row[-1] for row in oracle["daily_revenue"]),
            "days_changed_in_kpi": [row[0] for row in oracle["daily_revenue"]
                                    if row != baseline_days.get(row[0])],
        }
        manifest = {
            "schema_version": 1,
            "command": command,
            "source_sha256": source_hash(),
            "platform": {"os": platform.mac_ver()[0], "arch": platform.machine(),
                         "python": platform.python_version(), "cpu": cpu_name()},
            "dependencies": (ROOT / "requirements.lock").read_text().splitlines(),
            "configuration": {"orders": orders, "seed": seed, "trials": trials,
                              "duckdb_threads": 1, "dbt_threads": 1, "duckdb_memory_limit": "512MB"},
            "inputs": [{"id": batch["id"], "arrived_on": batch["arrived_on"],
                        "sha256": digest(path.read_bytes()),
                        "rows": {name: len(batch[name]) for name in ("orders", "customers", "returns")}}
                       for path, batch in zip((initial, correction), batches)],
            "oracle": {"implementation": "lakehouse/oracle.py", "comparison": "all rows, exact cents",
                       "before": before, "after": after},
            "results": {"initial": before_build, "paired_trials": samples, "repeat_initial": repeat_initial,
                        "repeat_correction": repeat_late, "replay": replay, "blank_full_refresh": blank_build,
                        "clean_repeat_equal": True, "full_refresh_equal": True, "summary": metrics},
            "measurement": {
                "wall": "fresh CLI process at each measurement, includes dbt startup and publication",
                "rss": "getrusage ru_maxrss for the build CLI and its dbt child; their summed peaks bound concurrent RSS",
                "disk": "sum of regular file lengths below one warehouse immediately before atomic publish",
                "limits": ["synthetic data", "OS file cache not flushed", "paired modes alternate order",
                           "workspace samples exclude virtualenv, input copies and evaluation orchestration"],
            },
        }
        prepared = out / "run-manifest.pending"
        prepared.write_bytes(canonical(manifest))
        prepared.replace(out / "run-manifest.json")
        return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--orders", default=DEFAULT_ORDERS, type=int)
    parser.add_argument("--seed", default=SEED, type=int)
    parser.add_argument("--trials", default=3, type=int)
    args = parser.parse_args()
    metrics = write_manifest(args.out.resolve(), args.orders, args.seed, args.trials,
                             ["python", "-m", "lakehouse.evaluate", *sys.argv[1:]])
    sys.stdout.buffer.write(canonical(metrics))


if __name__ == "__main__":
    main()
