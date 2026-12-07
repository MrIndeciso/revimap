#!/usr/bin/env python3
import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description="Boot stock and REVIMAP Linux on REVIMAP QEMU.")
    parser.add_argument("inputs", type=Path)
    parser.add_argument("logs", type=Path, help="new directory for the two serial logs")
    args = parser.parse_args()
    inputs = args.inputs.resolve()
    package = inputs / "linux-image-6.8.0-149-generic_6.8.0-149.149_amd64.deb"
    args.logs.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as temp:
        subprocess.run(["dpkg-deb", "-x", package, temp], check=True)
        kernels = {
            "stock": Path(temp) / "boot/vmlinuz-6.8.0-149-generic",
            "revimap": inputs / "bzImage",
        }
        for label, kernel in kernels.items():
            command = [
                inputs / "qemu-system-revimap",
                "-accel", "tcg", "-cpu", "max,la57=off", "-m", "2048", "-smp", "1",
                "-L", inputs / "pc-bios", "-kernel", kernel, "-initrd", inputs / "initrd.gz",
                "-append", "console=ttyS0 rdinit=/init nokaslr no5lvl earlyprintk=serial panic=-1",
                "-nographic", "-no-reboot", "-nic", "none",
            ]
            log = args.logs / f"{label}.log"
            with log.open("wb") as stream:
                try:
                    result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=180)
                except subprocess.TimeoutExpired:
                    raise SystemExit(f"{label} timed out. See {log}") from None
            output = log.read_text(errors="replace")
            marker = "COMPAT_PASS:5000050000"
            if (result.returncode or marker not in output.splitlines()
                    or any(error in output for error in ("Kernel panic", "BUG:", "COMPAT_FAIL"))):
                raise SystemExit(f"{label} failed. See {log}")
            print(f"{label}: {marker} (exit 0)", flush=True)


if __name__ == "__main__":
    main()
