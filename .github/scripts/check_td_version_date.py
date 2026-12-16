#!/usr/bin/env python3
"""Fail if an existing Test Description changed without Version and Date update."""

import os
import re
import subprocess
import sys

BASE_REF = os.environ["BASE_REF"]


def git(*args):
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout


def meta(text):
    """Return (Version, Date) from the '## Comments' section."""
    m = re.search(r"^## Comments\s*$(.*?)(?=^## |\Z)", text, re.S | re.M)
    block = m.group(1) if m else ""
    v = re.search(r"^Version:\s*(\S.*?)\s*$", block, re.M)
    d = re.search(r"^Date:\s*(\S+)\s*$", block, re.M)
    return (v.group(1) if v else None, d.group(1) if d else None)


def main():
    base = git("merge-base", f"origin/{BASE_REF}", "HEAD").strip()
    # M = modified existing files only (new/deleted/renamed TDs are skipped)
    files = git(
        "diff",
        "--name-only",
        "--diff-filter=M",
        base,
        "HEAD",
        "--",
        ":(glob)test_descriptions/**/TD_*.md",
        ":(exclude)test_descriptions/_old/**",
    ).split()

    failed = False
    for path in files:
        old_v, old_d = meta(git("show", f"{base}:{path}"))
        new_v, new_d = meta(git("show", f"HEAD:{path}"))
        problems = []
        if new_v == old_v:
            problems.append(f"Version not updated (still '{old_v}')")
        if new_d == old_d:
            problems.append(f"Date not updated (still '{old_d}')")
        if problems:
            failed = True
            print(f"::error file={path}::TD changed but " + "; ".join(problems))
        else:
            print(f"OK {path}: {old_v} / {old_d} -> {new_v} / {new_d}")

    if not files:
        print("No modified TD files.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
