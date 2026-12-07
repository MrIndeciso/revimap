#!/usr/bin/env python3
"""Generate a GNU Parallel jobfile for the paper figures, or replay one run."""
import argparse
import json
import shlex
import sqlite3
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TEN_B = 10_000_000_000
SIZE_INPUTS = ("bfs_newds", "bfs_small", "cc_newds", "cc_small")
WORKLOADS = (
    "stressng512", "stressng2048", "stressng8192", "bfs_newds", "bfs_small",
    "cc_newds", "cc_small", "pagerank_newds", "rebatch", "xsbench", "sqlite",
)
TRACE_ENDS = {"bfs_small": 2_335_042_704, "cc_small": 2_343_438_667, "rebatch": 4_304_807_839}
NATIVE = ("base", "utopia", "ech", "revimap", "revimap_64k")
NESTED = ("base.virt", "revimap.virt", "revimap.virt-13", "revimap.virt-135")
FIGURES = ("native", "size", "segments", "virt")


def figure_runs(figure):
    if figure == "all":
        return list(dict.fromkeys(run for name in FIGURES for run in figure_runs(name)))
    if figure == "native":
        return [(w, d, TEN_B) for w in WORKLOADS for d in NATIVE]
    if figure == "size":
        return [(w, d, n) for w in SIZE_INPUTS for n in (100_000_000, 1_000_000_000, TEN_B)
                for d in ("base", "utopia", "ech", "revimap_64k")]
    if figure == "segments":
        return [(w, "revimap_64k", TEN_B) for w in WORKLOADS]
    if figure == "virt":
        return [(w, d, TEN_B) for w in WORKLOADS for d in NESTED]
    raise ValueError(f"Unknown figure: {figure}")


def sniper_command(run, traces, output, smoke):
    workload, design, target = run
    cfg = HERE / "configs" / (design + ".cfg")
    prefix = HERE / "mappings" / workload
    for path in (cfg, prefix.with_suffix(".mmap"), prefix.with_suffix(".mmap_initial")):
        if not path.is_file():
            raise FileNotFoundError(path)
    if design in ("revimap", "revimap_64k"):
        options = ["-n", "1", "-g", "--general/inst_mode_init=detailed"]
        hook = HERE / "stop.py"
    else:
        options = ["--no-cache-warming", "--genstats"]
        hook = "stop-by-icount"
    limit = 1_000_000 if smoke else target
    return [str(ROOT / "virtuoso/simulator/sniper/run-sniper"), *options, "-c", str(cfg),
            "-s", f"{hook}:{limit}", "-d", str(output), "--traces=" + str(traces / (workload + ".sift")),
            "-g", "--traceinput/offline_mapping_prefix=" + str(prefix)]


def replay(run, traces, output, smoke):
    command = sniper_command(run, traces, output, smoke)
    trace = traces / (run[0] + ".sift")
    if not trace.is_file():
        raise FileNotFoundError(trace)
    if not (ROOT / "virtuoso/simulator/sniper/lib/sniper").is_file():
        raise ValueError("Build the Virtuoso simulator first.")
    output.mkdir(parents=True, exist_ok=False)
    (output / "command.json").write_text(json.dumps(command, indent=2) + "\n")
    log = output / "run.log"
    with log.open("w") as stream:
        print("[run_paper] Starting Sniper", file=stream, flush=True)
        result = subprocess.run(command, cwd=output, stdout=stream, stderr=subprocess.STDOUT)
        print(f"\n[run_paper] Sniper exit status: {result.returncode}", file=stream)
    if result.returncode:
        raise RuntimeError(f"Sniper exited with {result.returncode}. See {log}")
    count = completed_instructions(output, run[0], 1_000_000 if smoke else run[2])
    print(f"{output}  ({count:,} frontend instructions)", flush=True)


def completed_instructions(output, workload, limit):
    log = output / "run.log"
    ended = False
    waiting_for_exit = False
    with log.open(errors="replace") as stream:
        for line in stream:
            if "Traceback (most recent call last)" in line or "Assertion failed" in line:
                raise RuntimeError(f"Simulator error. See {log}")
            if line.rstrip() == "[run_paper] Starting Sniper":
                waiting_for_exit = True
            if line.startswith("[run_paper] Sniper exit status:"):
                if line.rstrip() != "[run_paper] Sniper exit status: 0":
                    raise RuntimeError(line.strip())
                waiting_for_exit = False
            ended |= "[SNIPER] End" in line
    if waiting_for_exit:
        raise RuntimeError(f"Sniper has not exited successfully. See {log}")
    if not ended:
        raise RuntimeError(f"Missing end marker. See {log}")
    stats = output / "sim.stats.sqlite3"
    with sqlite3.connect(stats.as_uri() + "?mode=ro", uri=True) as db:
        count = db.execute("""
            SELECT v.value FROM "values" v JOIN names USING(nameid) JOIN prefixes USING(prefixid)
            WHERE prefixname='stop' AND objectname='core' AND metricname='instructions' AND core=0
        """).fetchone()
    expected = min(limit, TRACE_ENDS.get(workload, TEN_B))
    if not count or abs(count[0] - expected) > 100_032:
        raise RuntimeError(f"Incomplete instruction interval (expected {expected}, stop={count}). See {log}")
    return count[0]


def job_path(path):
    path = path.resolve()
    if any(c in str(path) for c in "\r\n"):
        raise ValueError("Jobfile paths must fit on one line.")
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path


def write_jobfile(figure, runs, traces, output, smoke):
    name = f"paper-{figure}" + ("-smoke" if smoke else "")
    directory = ROOT / "jobfiles"
    directory.mkdir(exist_ok=True)
    jobfile = directory / f"{name}.sh"
    lines = []
    for workload, design, target in runs:
        out = output / f"{workload}-{design}-{target}"
        command = ["python3", "simulator_ae/run_paper.py", workload, design,
                   str(traces), str(out), "--instructions", str(target)]
        if smoke:
            command.append("--smoke")
        lines.append(shlex.join(command))
    jobfile.write_text("\n".join(lines) + "\n")
    launcher = directory / f"parallel-{name}.sh"
    launcher.write_text(
        '#!/usr/bin/env bash\nset -eu\ncd -- "$(dirname -- "$0")/.."\n'
        f'exec parallel --jobs "${{JOBS:-16}}" --bar --joblog {name}.log < jobfiles/{name}.sh\n'
    )
    launcher.chmod(0o755)
    print(f"Wrote {len(lines)} jobs to {jobfile}\nLauncher: {launcher}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workload", choices=("figure", *WORKLOADS))
    parser.add_argument("design", help="design for a single run, or native/size/segments/virt/all after 'figure'")
    parser.add_argument("traces", nargs="?", type=Path)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--instructions", type=int, help="stop instruction for a single run")
    parser.add_argument("--list", action="store_true", help="list selected workload, design and stop instruction")
    parser.add_argument("--dry-run", action="store_true", help="print the resolved Sniper commands")
    parser.add_argument("--smoke", action="store_true", help="stop at 1M instructions")
    args = parser.parse_args()
    batch = args.workload == "figure"
    if batch:
        if args.design not in (*FIGURES, "all") or args.instructions is not None:
            parser.error("select figure native, size, segments, virt or all with its recorded intervals")
        runs = figure_runs(args.design)
    else:
        candidates = [r for r in figure_runs("all") if r[:2] == (args.workload, args.design)]
        if not candidates:
            parser.error("no paper run for this workload and design")
        target = max(r[2] for r in candidates) if args.instructions is None else args.instructions
        runs = [r for r in candidates if r[2] == target]
        if not runs:
            parser.error(f"available targets: {sorted(r[2] for r in candidates)}")
    if args.list:
        for run in runs:
            print(*run)
        return
    if args.traces is None or args.output is None:
        parser.error("supply the trace and output directories, or use --list")
    traces, output = args.traces.resolve(), args.output.resolve()
    try:
        if args.dry_run:
            for run in runs:
                out = output / "-".join(map(str, run)) if batch else output
                print(shlex.join(sniper_command(run, traces, out, args.smoke)))
        elif batch:
            write_jobfile(args.design, runs, job_path(traces), job_path(output), args.smoke)
        else:
            replay(runs[0], traces, output, args.smoke)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
