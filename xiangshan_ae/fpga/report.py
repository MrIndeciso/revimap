"""Read the routed utilization and timing reports and compare with the paper."""
import csv
import json
import math
import re
from pathlib import Path

COMPONENTS = {'Overall': 'u_cpu',
              'Backend': 'u_cpu/core_with_l2/core/backend',
              'Frontend': 'u_cpu/core_with_l2/core/frontend',
              'MMU (memory block)': 'u_cpu/core_with_l2/core/memBlock',
              'Page Walker': 'u_cpu/core_with_l2/core/memBlock/inner_ptw',
              'L2': 'u_cpu/core_with_l2/l2top', 'L3': 'u_cpu/l3cacheOpt'}
METRICS = ['LUT', 'Logic_LUT', 'LUTRAM', 'SRL', 'FF', 'RAMB36', 'RAMB18', 'URAM', 'DSP']

def hierarchy(path):
    rows, stack = {}, []
    for line in path.read_text().splitlines():
        c = line.split('|')[1:-1]
        if len(c) != 11 or not c[2].strip().isdigit():
            continue
        name = c[0].strip()
        if name.startswith('('):
            continue
        indent = len(c[0]) - len(c[0].lstrip())
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack.append((indent, name))
        names = [x[1] for x in stack]
        if 'u_cpu' not in names:
            continue
        key = '/'.join(names[names.index('u_cpu'):])
        values = {k: int(v.strip()) for k, v in zip(METRICS, c[2:])}
        values['BRAM36_equiv'] = values['RAMB36'] + values['RAMB18']/2
        rows[key] = values
    return {label: rows[p] for label, p in COMPONENTS.items() if p in rows}

def timing_summary(path):
    if not path.exists():
        return {}
    text = path.read_text()
    m = re.search(r'WNS\(ns\).*?WPWS\(ns\).*?\n\s*-+[^\n]*\n\s*([^\n]+)', text, re.S)
    if not m:
        return {}
    try:
        v = m.group(1).split()
        return dict(wns_ns=float(v[0]), tns_ns=float(v[1]), setup_failing=int(v[2]),
                    whs_ns=float(v[4]), ths_ns=float(v[5]), hold_failing=int(v[6]),
                    wpws_ns=float(v[8]), tpws_ns=float(v[9]), pulse_failing=int(v[10]))
    except (ValueError, IndexError):
        return {}

def routing_complete(text):
    def count(label):
        m = re.search(re.escape(label)+r'\.*\s*:\s*(\d+)', text, re.I)
        return int(m.group(1)) if m else None
    routable=count('of routable nets')
    fully=count('of fully routed nets')
    errors=count('of nets with routing errors')
    return routable is not None and routable > 0 and fully == routable and errors == 0


PAPER = Path(__file__).with_name("paper-results.csv")


DESIGNS = {
    "radix48": ("Radix", "Baseline (4-level)"),
    "radix57": ("5-level Radix", "57-bit VA"),
    "radix64": ("6-level Radix", "64-bit VA"),
    "revimap55-64k": ("REVIMAP 2-segment", "55-bit VA"),
    "revimap64-ecpt-64k": ("REVIMAP 3-segment", "64 KiB"),
    "revimap64-ecpt-2m": ("REVIMAP 3-segment", "2 MiB"),
}


def print_table(results):
    variants = list(results)
    headers = [
        ["Component", "Resource", *(DESIGNS[v][0] for v in variants)],
        ["", "", *(DESIGNS[v][1] for v in variants)],
    ]
    rows = []
    for component in ("Overall", "Backend", "Frontend", "MMU (memory block)", "Page Walker", "Fmax"):
        metrics = ("MHz",) if component == "Fmax" else ("LUT", "FF")
        for metric in metrics:
            values = {}
            for variant, (resources, mhz) in results.items():
                values[variant] = round(mhz, 2) if metric == "MHz" else resources[component][metric]
            cells = []
            for variant, value in values.items():
                cell = f"{value:.2f}" if metric == "MHz" else str(value)
                if variant != "radix48" and values.get("radix48"):
                    change = 100 * (value - values["radix48"]) / values["radix48"]
                    cell += f" ({change:+.2f}%)"
                cells.append(cell)
            label = "MMU" if component == "MMU (memory block)" else component
            rows.append([label if metric != "FF" else "", metric, *cells])

    widths = [max(map(len, column)) for column in zip(*headers, *rows)]
    for row in headers + [["-" * w for w in widths]] + rows:
        print("  ".join(cell.ljust(w) if i < 2 else cell.rjust(w)
                        for i, (cell, w) in enumerate(zip(row, widths))).rstrip())


def print_paper_table():
    with PAPER.open(newline="") as stream:
        paper = list(csv.DictReader(stream))
    results = {}
    for variant in DESIGNS:
        rows = {r["component"]: r for r in paper if r["variant"] == variant}
        resources = {name: {"LUT": int(r["lut"]), "FF": int(r["ff"])} for name, r in rows.items()}
        results[variant] = resources, float(rows["Overall"]["fmax_mhz"])
    print_table(results)


def report(design):
    out = design / "postroute"
    if not ((design / "implementation/COMPLETE").is_file() and (out / "COMPLETE").is_file()):
        raise ValueError(f"Incomplete implementation: {design}")
    with PAPER.open(newline="") as stream:
        paper = {r["component"]: r for r in csv.DictReader(stream) if r["variant"] == design.name}
    resources = hierarchy(out / "utilization_hierarchical.rpt")
    if resources.keys() != COMPONENTS.keys() or paper.keys() != COMPONENTS.keys():
        raise ValueError(f"Incomplete component inventory for {design.name}")
    print(f"\n{design.name}   measured / paper")
    keys = ("LUT", "FF", "BRAM36_equiv", "URAM", "DSP")
    print(f"{'Component':20}" + "".join(f"{key:>22}" for key in keys))
    for component, values in resources.items():
        pairs = (f"{values[k]:,} / {float(paper[component][k.lower()]):,.1f}" if k == "BRAM36_equiv"
                 else f"{values[k]:,} / {int(paper[component][k.lower()]):,}" for k in keys)
        print(f"{component:20}" + "".join(f"{v:>22}" for v in pairs))

    freq = json.loads((out / "frequency.json").read_text())
    target = timing_summary(out / "timing_summary.rpt")
    at_estimate = timing_summary(out / "estimated-frequency-timing.rpt")
    if not target or not at_estimate or freq["basis"] != "routed_fixed_implementation":
        raise ValueError(f"Incomplete routed timing reports in {out}")
    if freq["target_period_ns"] != 20 or freq["resolution_ns"] != .01:
        raise ValueError(f"Unexpected timing constraints in {out}")
    period = freq["estimated_period_ns"]
    mhz = 1000 / period
    if not math.isclose(mhz, freq["estimated_frequency_mhz"]):
        raise ValueError(f"Inconsistent frequency and period in {out}")
    ref = paper["Overall"]
    for label, field in (("setup", "wns_ns"), ("hold", "whs_ns"), ("pulse-width", "wpws_ns")):
        print(f"50 MHz worst {label} slack: {target[field]:+.3f} ns")
    print(f"Estimated period (ns): {period:.2f} / {ref['period_ns']}")
    print(f"Estimated Fmax (MHz): {mhz:.2f} / {ref['fmax_mhz']}")
    for kind in ("setup", "hold"):
        print(f"CPU {kind} slack at Fmax (ns): {freq[f'estimated_{kind}_slack_ns']:.3f} / "
              f"{ref[f'fmax_{kind}_slack_ns']}")
    if not routing_complete((out / "route_status.rpt").read_text()):
        raise ValueError(f"Incomplete routing for {design.name}")
    if any(t[k] < 0 for t in (target, at_estimate) for k in ("wns_ns", "whs_ns", "wpws_ns")):
        raise ValueError(f"Timing failed at 50 MHz or the estimated frequency for {design.name}")
    return resources, mhz


if __name__ == "__main__":
    print_paper_table()
