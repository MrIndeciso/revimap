#!/usr/bin/env python3
"""Build a single-core XiangShan FPGA design and report post-route results."""
import argparse
import fcntl
import shutil
import subprocess
import sys
from pathlib import Path

from prepare_rtl import prepare
from report import DESIGNS, print_table, report

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "xiangshan"
VARIANTS = tuple(DESIGNS)


def implement(design):
    if not (design / "inputs/cpu_measure_top.sv").is_file():
        raise ValueError(f"Prepare the Vivado inputs first: {design}")
    if not shutil.which("vivado"):
        raise ValueError("Source Vivado 2022.2.2 settings64.sh on the licensed machine")
    for stage in ("synthesis", "implementation"):
        complete = design / stage / "COMPLETE"
        if complete.is_file():
            continue
        subprocess.run(["vivado", "-mode", "batch", "-source", str(HERE / "implement.tcl"),
                        "-log", stage + ".log", "-journal", stage + ".jou",
                        "-tclargs", str(design), stage], cwd=design, check=True)
        if not complete.is_file():
            raise ValueError(f"Vivado did not finish {stage} for {design.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("rtl", "prepare", "implement", "report", "all"))
    parser.add_argument("--variant", choices=(*VARIANTS, "all"), default="radix48")
    parser.add_argument("--work", type=Path, default=Path("fpga-runs"))
    args = parser.parse_args()
    work = args.work.resolve()
    variants = VARIANTS if args.variant == "all" else (args.variant,)
    if work.is_relative_to(SOURCE) or work.is_relative_to(HERE):
        parser.error("Choose a work directory outside the XiangShan submodule and the FPGA scripts")
    if args.stage in ("rtl", "all") and not (SOURCE / "scripts/revimap_eval.py").is_file():
        parser.error("Initialize the XiangShan submodule and its dependencies as described in the README")
    if args.stage == "report":
        print_table({v: report(work / "vivado" / v) for v in variants})
        return
    work.mkdir(parents=True, exist_ok=True)
    with (work / ".fpga.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        measurements = {}
        for variant in variants:
            design = work / "vivado" / variant
            if args.stage in ("rtl", "all"):
                subprocess.run([sys.executable, "scripts/revimap_eval.py", "--stage", "synthesis",
                                "--variants", variant, "--workers", "1", "--output", str(work / "chisel")],
                               cwd=SOURCE, check=True)
            if args.stage in ("prepare", "all"):
                prepare(work / "chisel/synthesis" / variant / "rtl", design)
            if args.stage in ("implement", "all"):
                implement(design)
            if args.stage in ("implement", "all"):
                measurements[variant] = report(design)
        if measurements:
            print_table(measurements)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
