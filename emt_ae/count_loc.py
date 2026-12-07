"""Count added text lines in the EMT working trees relative to upstream."""
import os
import subprocess
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

EMT = Path(__file__).resolve().parents[1] / "emt"
UPSTREAM = {
    "emt-linux": "12ae8570631e0ee48ac340d32ec6b8b614186b60",
    "qemu-emt": "a417c4ea5cf87a9cce3a95a9e0ddd8feafb4435a",
}
BUILD_AND_LAUNCHER = {("emt-linux", "Makefile"), ("emt-linux", "run_linux_free_cmd")}


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args])


def main():
    totals = Counter()
    for name, base in UPSTREAM.items():
        repo = EMT / name
        if not (repo / ".git").exists():
            raise SystemExit("Initialize the EMT source checkouts as described in emt_ae/README.md")
        changes = git(repo, "diff", "--no-renames", "--ignore-submodules=all",
                      "--name-status", "-z", "--diff-filter=AMT", base, "--")
        fields = iter(changes.split(b"\0")[:-1])
        for status in fields:
            path = os.fsdecode(next(fields))
            file = repo / path
            if file.is_symlink() or not file.is_file():
                continue
            after = file.read_bytes()
            if b"\0" in after:
                continue
            before = b"" if status == b"A" else git(repo, "show", f"{base}:{path}")
            edits = SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False)
            added = sum(end - start for op, _, _, start, end in edits.get_opcodes()
                        if op in {"insert", "replace"})
            scope = "compiler_or_launcher" if (name, path) in BUILD_AND_LAUNCHER else "implementation"
            totals[name, scope] += added

    for (name, scope), count in sorted(totals.items()):
        print(f"{name:10}  {scope:22}  {count:5}")
    print("Implementation total:", sum(n for (_, scope), n in totals.items() if scope == "implementation"))


if __name__ == "__main__":
    main()
