#!/usr/bin/env python3
"""Run every test_*.py in this directory and report one line per file.

Exits 1 if any file exits nonzero.
"""
import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    failed = 0
    for path in sorted(glob.glob(os.path.join(HERE, "test_*.py"))):
        proc = subprocess.run([sys.executable, path], capture_output=True, text=True)
        m = re.search(r"(\d+) failure\(s\)", proc.stdout)
        detail = m.group(0) if m else "exit %d" % proc.returncode
        ok = proc.returncode == 0
        failed += not ok
        print("%s  %s  %s" % ("PASS" if ok else "FAIL", os.path.basename(path), detail))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
