#!/usr/bin/env python3
"""Export completed simulator jobfile runs in the paper's create_csv format."""
import argparse
import csv
import json
import math
import sqlite3
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from run_paper import FIGURES, HERE, completed_instructions, figure_runs


def read_run(directory, run, fields):
    workload, design, target = run
    with (directory / "command.json").open() as stream:
        command = json.load(stream)
    if not isinstance(command, list) or not all(isinstance(arg, str) for arg in command):
        raise ValueError("invalid Sniper command")
    hook = command[command.index("-s") + 1]
    if int(hook.rsplit(":", 1)[-1]) != target:
        raise ValueError(f"{hook} does not match the {target} instruction job")
    trace = next((arg.removeprefix("--traces=") for arg in command if arg.startswith("--traces=")), "")
    config = Path(command[command.index("-c") + 1]).stem
    if Path(trace).name != workload + ".sift" or config != design:
        raise ValueError("workload or configuration differs from the job")
    completed_instructions(directory, workload, target)

    config, _, exp = design.partition("-")
    if design in ("revimap", "revimap_64k"):
        config, exp = "revimap", "123" if design == "revimap" else "267"
    row = {"Instruction Count": target, "Trace": workload, "Exp": exp, "Config": config}
    with (directory / "sim.stats").open() as stream:
        for line in stream:
            name, sep, value = line.partition("=")
            name = name.strip()
            if sep and name in fields:
                if not math.isfinite(float(value)) or name in row:
                    raise ValueError(f"invalid or duplicate counter {name}")
                row[name] = value.strip()
    for name in ("performance_model.instruction_count", "mmu.total_translation_latency",
                 "mmu.num_translations", "L2.uncore-time-dram-queue"):
        if not row.get(name):
            raise ValueError(f"missing counter {name}")
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, help="output root used to generate the jobfile")
    parser.add_argument("--figure", choices=(*FIGURES, "all"), default="all")
    args = parser.parse_args()
    root = args.runs.resolve()
    if not root.is_dir() or root == HERE:
        parser.error("supply the simulator job output directory")
    with (HERE / "results.csv").open(newline="") as stream:
        fieldnames = next(csv.reader(stream))
    fields = set(fieldnames[4:])
    rows = []
    runs = figure_runs(args.figure)
    for run in runs:
        directory = root / "-".join(map(str, run))
        if not directory.is_dir():
            print(f"Missing {directory.name}", file=sys.stderr)
            continue
        try:
            rows.append(read_run(directory, run, fields))
        except (OSError, ValueError, IndexError, TypeError, RuntimeError, sqlite3.Error) as exc:
            print(f"Skipped {directory.name}: {exc}", file=sys.stderr)
    if not rows:
        parser.exit(1, "No completed runs to export.\n")
    output = root / "results.csv"
    with NamedTemporaryFile(mode="w", dir=root, newline="", delete=False) as stream:
        temp = Path(stream.name)
        try:
            writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            stream.flush()
            temp.replace(output)
        finally:
            temp.unlink(missing_ok=True)
    print(f"Exported {len(rows)} of {len(runs)} runs to {output}")


if __name__ == "__main__":
    main()
