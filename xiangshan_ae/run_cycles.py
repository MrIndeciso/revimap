#!/usr/bin/env python3
"""Measure and display XiangShan translation latency, or print a saved measurement table."""
import argparse
import csv
import json
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "xiangshan"
SCRIPTS = SOURCE / "scripts"
CONFIGURATIONS = {
    "radix48": "Baseline",
    "radix57": "5-level Radix (57-bit VA)",
    "radix64": "6-level Radix (64-bit VA)",
    "revimap55-64k": "REVIMAP two-segment",
    "revimap64-ecpt-64k": "REVIMAP 64K",
    "revimap64-ecpt-2m": "REVIMAP 2MB",
}
SEGMENTS = {"radix": "N/A", "legacy": "Legacy", "middle": "Performance", "ecpt": "Security"}
OPERATIONS = {
    "warm-hit": "l1",
    "warm-caches-l1-evicted": "cached",
    "warm-memory-fenced": "warm",
    "warm-memory-cold-pwc": "full",
    "cold": "cold",
}
KEY = ("variant", "region", "page_bytes", "operation", "kind")
VALUES = ("mean", "n", "minimum", "maximum", "samples")


def stage(name, variant, args):
    command = [sys.executable, str(SCRIPTS / "revimap_eval.py"), "--stage", name,
               "--output", str(args.work), "--variants", variant, "--controlled-cold",
               "--seed", "1", "--cold-samples", "8", "--workers", "1",
               "--jobs", str(args.jobs), "--run-jobs", str(args.run_jobs)]
    print(f"{variant}: {name}", flush=True)
    subprocess.run(command, cwd=SOURCE, check=True)


def measure(variant, args):
    from revimap_baremetal import PROFILES
    from revimap_eval import cases
    from revimap_image_check import Machine
    from revimap_latency_images import COLD_PWC, generate

    stage("build", variant, args)
    stage("images", variant, args)
    images = args.work / "images"
    for region, size, kind, condition, va in cases(variant):
        if condition == "warm-memory-fenced":
            manifest = generate(variant, kind, COLD_PWC, images, table_variant=variant,
                                mode=PROFILES[variant]["mode"], target=va, region=region, page_bytes=size)
            Machine(images / (manifest["experiment"] + ".bin")).run()
    stage("run", variant, args)

    return collect(variant, args.work)


def collect(variant, work):
    from revimap_latency_analyze import analyze
    from revimap_latency_report import validate

    groups = {}
    images = work / "images"
    logs = work / "runs" / variant / "seed-1"
    for path in sorted(images.glob(f"{variant}-*.json")):
        m = json.loads(path.read_text())
        name = m["experiment"]
        log = logs / (name + ".log")
        row = validate(analyze(log, m), m)
        op = OPERATIONS[m["condition"]]
        reads = row["selected_pte_memory_reads"]
        ram_reads = row["selected_pte_ram_reads"]
        if op == "l1":
            histogram = row["l1_hit_cycles"]
            if len(histogram) != 1 or min(histogram.values()) <= 0:
                raise ValueError(f"{name}: ambiguous L1 hit latency {histogram}")
            cycles = int(next(iter(histogram)))
        else:
            cycles = row["selected_refill_cycles"]
            if op == "cached" and reads != 0:
                raise ValueError(f"{name}: cached translation issued a PTE read")
            if op == "cold" and not reads == ram_reads > 0:
                raise ValueError(f"{name}: cold PTE reads did not all reach RAM")
            if op == "full" and (ram_reads or reads != len(m["target_pte_path"]) or not reads):
                raise ValueError(f"{name}: full walk did not read every PTE from cache")
        key = (variant, m["region"], m["page_bytes"], op, m["kind"])
        samples = groups.setdefault(key, {})
        if m["sample"] in samples or not isinstance(cycles, int) or cycles <= 0:
            raise ValueError(f"{name}: duplicate sample or invalid cycle count {cycles}")
        samples[m["sample"]] = cycles

    if not groups:
        raise ValueError(f"No translation measurements for {variant} in {images}")
    for key, samples in groups.items():
        n = 8 if key[-2:] == ("cold", "data") else 1
        if sorted(samples) != list(range(n)):
            raise ValueError(f"{key}: incomplete sample set {sorted(samples)}")
        values = [samples[i] for i in range(n)]
        yield dict(zip(KEY, key), status="measured", source="verilator", mean=sum(values) / n,
                   n=n, minimum=min(values), maximum=max(values), samples=json.dumps(values))


def print_table(rows):
    walks = {}
    hits = {"l1": set(), "cached": set()}
    for row in rows:
        op = row["operation"]
        mean = Decimal(str(row["mean"]))
        if op in hits:
            hits[op].add(mean)
        elif op in ("full", "cold"):
            key = row["variant"], row["region"], int(row["page_bytes"])
            cells = walks.setdefault(key, {})
            kind = row["kind"]
            if op == "cold" and kind == "data":
                cells[op, kind] = str(mean.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
            else:
                cells[op, kind] = format(mean.normalize(), "f")

    if not walks:
        raise ValueError("No hot or cold page walks in the selected measurements")

    layout = "{:<26}  {:<22}  {:>14}  {:>14}"
    header = layout.format("Configuration", "Segment / page size", "Hot PTW", "Cold PTW")
    print("\nAddress-translation latency in cycles (data / instruction)")
    print("Hot PTW: cold translation caches, cached page tables. Cold PTW: cold translation and memory caches.")
    print(header)
    for variant, label in CONFIGURATIONS.items():
        first = True
        for region, segment in SEGMENTS.items():
            sizes = sorted(size for v, r, size in walks if v == variant and r == region)
            for size in sizes:
                if first:
                    print("-" * len(header))
                page = f"{size // 1024} KiB" if size < 2**20 else f"{size // 2**20} MiB"
                cells = walks[variant, region, size]
                pairs = [" / ".join(cells.get((op, kind), "n/a") for kind in ("data", "instruction"))
                         for op in ("full", "cold")]
                print(layout.format(label if first else "", f"{segment}, {page}", *pairs))
                first = False
    print("-" * len(header))
    for op, label in (("l1", "L1 TLB hits"), ("cached", "Complete translation-cache hits")):
        if hits[op]:
            values = ", ".join(format(v.normalize(), "f") for v in sorted(hits[op]))
            print(f"{label} (cycles): {values}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path("cycle-runs"))
    parser.add_argument("--variant", choices=CONFIGURATIONS, help="run a single design (default: all six)")
    parser.add_argument("--jobs", type=int, default=8, help="parallel C++ compilation jobs")
    parser.add_argument("--run-jobs", type=int, default=2, help="concurrent four-thread CPU simulations")
    parser.add_argument("--print-table", metavar="CSV", type=Path,
                        help="print the table from an existing cycle CSV and exit")
    args = parser.parse_args()
    if args.print_table:
        with args.print_table.open(newline="") as stream:
            print_table(row for row in csv.DictReader(stream)
                        if args.variant is None or row["variant"] == args.variant)
        return
    args.work = args.work.resolve()
    if args.jobs < 1 or args.run_jobs < 1 or args.work == SOURCE or SOURCE in args.work.parents:
        parser.error("use positive job counts and a work directory outside the XiangShan submodule")
    if (args.work / "translation_cycles.csv").resolve() == (HERE / "translation_cycles.csv").resolve():
        parser.error("choose a work directory separate from the published translation-cycle table")
    if not (SCRIPTS / "revimap_eval.py").is_file():
        parser.error("initialize the XiangShan submodule as described in xiangshan_ae/README.md")
    if sys.flags.optimize:
        parser.error("run Python with assertions enabled for the RTL measurement checks")
    sys.path.insert(0, str(SCRIPTS))
    variants = [args.variant] if args.variant else CONFIGURATIONS
    rows = [row for variant in variants for row in measure(variant, args)]
    output = args.work / "translation_cycles.csv"
    with output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=(*KEY, "status", "source", *VALUES), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print_table(rows)
    print(f"Measurements saved in {output}")


if __name__ == "__main__":
    main()
