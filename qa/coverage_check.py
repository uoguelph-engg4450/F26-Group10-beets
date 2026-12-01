#!/usr/bin/env python3
"""Measure test coverage of the lines we changed (SCRUM-180).

Overall coverage of a big plugin hides how well *our* change is tested, so this
script reports coverage for the changed lines only. It

1. runs pytest with coverage (statement and branch) on the chosen tests,
2. finds the source lines added or changed since a base git ref, and
3. reports which of those lines (and branches) the tests execute.

Usage, from the repository root, inside the project environment::

    uv run python qa/coverage_check.py
    uv run python qa/coverage_check.py --base 29c667a --min 90
    uv run python qa/coverage_check.py --tests test/plugins/test_lyrics.py
    uv run python qa/coverage_check.py --all          # whole test suite
    uv run python qa/coverage_check.py --no-run       # reuse the last run

The exit code is 1 when changed-line coverage is below ``--min``.
"""

from __future__ import annotations

import argparse
import glob
import json
import re
import subprocess
import sys
from pathlib import Path

SOURCE_DIRS = ("beets/", "beetsplug/")
REPORT = Path(".reports/coverage-changed.json")
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout


def changed_lines(base: str) -> dict[str, set[int]]:
    """Return {path: added or changed line numbers} for source files."""
    out = git(
        "diff", "-U0", "--ignore-cr-at-eol", "--no-color", base, "--", "*.py"
    )
    result: dict[str, set[int]] = {}
    path = None
    new_line = 0
    for line in out.splitlines():
        if line.startswith("+++ "):
            name = line[4:].strip()
            path = name[2:] if name.startswith("b/") else None
            if path and not path.startswith(SOURCE_DIRS):
                path = None
        elif path and (m := HUNK.match(line)):
            new_line = int(m.group(1))
        elif path and line.startswith("+") and not line.startswith("+++"):
            result.setdefault(path, set()).add(new_line)
            new_line += 1
    return result


def changed_test_files(base: str) -> list[str]:
    """Test files with real changes (line-ending-only changes are ignored)."""
    out = git(
        "diff", "--numstat", "--ignore-cr-at-eol", base, "--", "test/*.py"
    )
    files = []
    for line in out.splitlines():
        added, deleted, name = line.split("\t", 2)
        if added != "0" or deleted != "0":
            files.append(name)
    return files


def run_tests(tests: list[str], run_all: bool) -> int:
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--no-header",
        "--cov=beets",
        "--cov=beetsplug",
        "--cov-branch",
        f"--cov-report=json:{REPORT}",
        "--cov-report=",
    ]
    cmd += [] if run_all else tests
    REPORT.parent.mkdir(exist_ok=True)
    print("Running:", " ".join(cmd[2:]), flush=True)
    return subprocess.run(cmd).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", default="29c667a", help="git ref to diff")
    ap.add_argument("--min", type=float, default=90.0, help="pass mark in %%")
    ap.add_argument("--tests", nargs="*", help="test files to run")
    ap.add_argument("--all", action="store_true", help="run the full suite")
    ap.add_argument("--no-run", action="store_true", help="reuse last run")
    args = ap.parse_args()

    changed = changed_lines(args.base)
    if not changed:
        print(
            f"No changed source lines in beets/ or beetsplug/ since {args.base}."
        )
        return 0

    if not args.no_run:
        tests = args.tests or sorted(
            {
                Path(f).as_posix()
                for f in (
                    *glob.glob("test/plugins/test_lyrics*.py"),
                    *changed_test_files(args.base),
                )
            }
        )
        code = run_tests(tests, args.all)
        if code not in (0, 5):
            print(f"pytest exited with {code}: fix failing tests first.")
            return 2

    # On Windows coverage.py writes paths with backslashes, but git uses
    # forward slashes, so normalise before matching.
    data = {
        name.replace("\\", "/"): info
        for name, info in json.loads(REPORT.read_text())["files"].items()
    }
    tot_cov = tot_stmt = 0
    rows = []
    for path, lines in sorted(changed.items()):
        info = data.get(path)
        if info is None:
            rows.append(
                (
                    path,
                    0,
                    0,
                    [],
                    [],
                    "no coverage data (types only, or not imported by tests)",
                )
            )
            continue
        executed = set(info["executed_lines"])
        missing = set(info["missing_lines"])
        stmts = lines & (executed | missing)
        cov = stmts & executed
        miss = sorted(stmts & missing)
        partial = sorted(
            {a for a, _ in map(tuple, info.get("missing_branches", []))} & lines
        )
        tot_cov += len(cov)
        tot_stmt += len(stmts)
        rows.append((path, len(cov), len(stmts), miss, partial, ""))

    print(f"\nChanged-line coverage since {args.base}\n")
    print(
        "| File | Covered | Executable | % | Uncovered lines | Partial branches |"
    )
    print("| --- | --- | --- | --- | --- | --- |")
    for path, cov, stmts, miss, partial, note in rows:
        pct = 100.0 * cov / stmts if stmts else 100.0
        print(
            f"| {path} | {cov} | {stmts} | {pct:.1f} | "
            f"{', '.join(map(str, miss)) or '-'}{' ' + note if note else ''} | "
            f"{', '.join(map(str, partial)) or '-'} |"
        )
    if tot_stmt == 0:
        print(
            "\nNothing was measured: no changed executable lines matched the "
            "coverage data. Check that the changed files are imported by the "
            "tests you ran (or pass --tests / --all). Not a pass."
        )
        return 2
    pct = 100.0 * tot_cov / tot_stmt
    verdict = "PASS" if pct >= args.min else "FAIL"
    print(
        f"\nTotal: {tot_cov}/{tot_stmt} changed executable lines covered "
        f"= {pct:.1f}% (pass mark {args.min:.0f}%): {verdict}"
    )
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
