"""Collect a single-threaded REVIMAP trace and its two memory-map files."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from libdebug import debugger


ADDR_NO_RANDOMIZE = 0x0040000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", required=True, type=Path, help="new trace prefix")
    parser.add_argument("-i", "--instructions", type=int, default=10_000_000_000)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command or args.instructions <= 0:
        parser.error("supply a positive instruction limit and a program after --")
    executable = shutil.which(command[0])
    if not executable:
        parser.error(f"cannot find executable: {command[0]}")
    command[0] = os.path.abspath(executable)

    if not int(Path("/proc/self/personality").read_text(), 16) & ADDR_NO_RANDOMIZE:
        parser.error("run under setarch x86_64 -R so the two launches use fixed addresses")
    sniper = Path(__file__).resolve().parents[1] / "virtuoso/simulator/sniper"
    sde = sniper / "sde_kit"
    recorder = sniper / "sift/recorder/obj-intel64/sde_sift_recorder.so"
    if not (sde / "sde64").is_file() or not recorder.is_file():
        parser.error("build Sniper with USE_SDE=1 first")
    sys.path.insert(0, str(sniper / "tools"))
    from run_sniper import setup_env

    prefix = args.output.resolve()
    prefix.parent.mkdir(parents=True, exist_ok=True)
    outputs = [Path(str(prefix) + suffix) for suffix in (".sift", ".mmap", ".mmap_initial")]
    if any(path.exists() for path in outputs):
        parser.error(f"trace prefix already in use: {prefix}")

    with tempfile.TemporaryDirectory(dir=prefix.parent) as tmp:
        staged = Path(tmp) / "trace"
        d = debugger(command, continue_to_binary_entrypoint=False)
        try:
            d.run()
            try:
                proc = Path("/proc") / str(d.pid)
                with staged.with_suffix(".mmap_initial").open("w") as initial:
                    print(os.readlink(proc / "exe"), file=initial)
                    for line in (proc / "maps").read_text().splitlines():
                        print("VMA_DETAILS:", line, file=initial)
            finally:
                d.kill()
        finally:
            d.terminate()

        env = setup_env(str(sniper), str(sde / "pinkit"), "intel64")
        subprocess.run([sde / "sde64", "-t64", recorder, "-sniper:mmap", "1",
                        "-sniper:d", str(args.instructions), "-sniper:o", staged,
                        "--", *command], env=env, check=True)
        for suffix in (".sift", ".mmap", ".mmap_initial"):
            if not staged.with_suffix(suffix).is_file():
                raise SystemExit(f"recorder did not produce {suffix}")
        published = []
        try:
            for output in outputs:
                os.link(staged.with_suffix(output.suffix), output)
                published.append(output)
        except OSError:
            for output in published:
                output.unlink()
            raise
        for output in outputs:
            print(output)


if __name__ == "__main__":
    main()
