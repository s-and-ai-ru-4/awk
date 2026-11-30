#!/usr/bin/env python3
"""Isolated test runner for exercises/practice/pythagorean-triplet.

Tests a reference solution without touching the learner files:

1. reads solution/test/example paths from the exercise's .meta/config.json;
2. copies the exercise (dotfiles included) and bin/validate_one_exercise into a
   fresh temporary directory, and substitutes the reference only there;
3. runs the track entry point ``bin/validate_one_exercise
   exercises/practice/pythagorean-triplet`` in that copy, parses the Bats TAP
   output and reports the real number of executed cases;
4. removes the temporary directory and checks, by SHA-256, that the learner
   files are byte-for-byte unchanged, even after a failure or interruption.

Exit status
    0  every selected case ran and passed
    1  an assertion failed or the validator exited non-zero
    2  setup error (missing tool, bad path)
    3  zero tests were executed (e.g. an empty --filter selection)
    4  learner files changed during the run
    130/143  interrupted by SIGINT/SIGTERM (cleanup still performed)

Usage
    python3 tools/course_checks/r06-t039.py [--reference FILE] [--filter REGEX]
                                            [--timeout SECONDS] [--json OUT]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[2]
SLUG = "pythagorean-triplet"
EXERCISE = REPO / "exercises" / "practice" / SLUG

TAP_PLAN = re.compile(r"^1\.\.(\d+)\s*$")
TAP_LINE = re.compile(r"^(ok|not ok) (\d+) (.*?)(?: # (?:skip|SKIP)\b.*)?$")


class Interrupted(Exception):
    def __init__(self, signum: int):
        super().__init__(signal.Signals(signum).name)
        self.signum = signum


def find_bash4() -> str:
    for cand in (shutil.which("bash"), "/opt/homebrew/bin/bash", "/usr/local/bin/bash",
                 "/usr/bin/bash", "/bin/bash"):
        if cand and os.path.exists(cand):
            out = subprocess.run([cand, "-c", "echo ${BASH_VERSINFO[0]}"],
                                 capture_output=True, text=True)
            if out.stdout.strip().isdigit() and int(out.stdout) >= 4:
                return cand
    raise FileNotFoundError("bash >= 4 is required (validate_one_exercise uses readarray)")


def config() -> dict:
    files = json.loads((EXERCISE / ".meta" / "config.json").read_text())["files"]
    return {
        "solution": files["solution"][0],
        "test": files["test"][0],
        "example": (files.get("example") or files.get("exemplar"))[0],
        "editor": list(files.get("editor", [])),
    }


def learner_hashes(cfg: dict) -> dict:
    paths = [cfg["solution"], cfg["test"], *cfg["editor"]]
    return {p: hashlib.sha256((EXERCISE / p).read_bytes()).hexdigest() for p in paths}


def parse_tap(text: str) -> dict:
    plan, tests = None, []
    for line in text.splitlines():
        if m := TAP_PLAN.match(line):
            plan = int(m.group(1))
        elif m := TAP_LINE.match(line):
            tests.append({"ok": m.group(1) == "ok", "name": m.group(3).strip(),
                          "skipped": " # skip" in line.lower()})
    run = [t for t in tests if not t["skipped"]]
    return {"plan": plan, "executed": len(run), "passed": sum(t["ok"] for t in run),
            "failed": [t["name"] for t in run if not t["ok"]],
            "skipped": sum(t["skipped"] for t in tests), "tests": tests}


def run(reference: pathlib.Path, bats_filter: str | None, timeout: float) -> dict:
    cfg = config()
    before = learner_hashes(cfg)
    root = pathlib.Path(tempfile.mkdtemp(prefix=f"{SLUG}-"))
    proc = None
    result = {"reference": str(reference), "filter": bats_filter, "tmpdir": str(root),
              "learner_hashes_before": before}

    def on_signal(signum, _frame):
        raise Interrupted(signum)

    old = {s: signal.signal(s, on_signal) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        (root / "bin").mkdir()
        shutil.copy2(REPO / "bin" / "validate_one_exercise", root / "bin")
        copy = root / "exercises" / "practice" / SLUG
        shutil.copytree(EXERCISE, copy)                  # includes .meta/ and .docs/
        shutil.copy2(reference, copy / cfg["example"])   # substitute only in the copy
        shutil.copy2(reference, copy / cfg["solution"])
        child_tmp = root / "tmp"                          # validator's mktemp lands here
        child_tmp.mkdir()
        path = [os.path.dirname(find_bash4())]
        if bats_filter is not None:
            shim = root / "shim"
            shim.mkdir()
            (shim / "bats").write_text(
                f"#!/bin/sh\nexec {json.dumps(shutil.which('bats'))} "
                f"--filter {json.dumps(bats_filter)} \"$@\"\n")
            (shim / "bats").chmod(0o755)
            path.insert(0, str(shim))
        env = dict(os.environ, TMPDIR=str(child_tmp),
                   PATH=os.pathsep.join(path + [os.environ.get("PATH", "")]))
        env.pop("BATS_RUN_SKIPPED", None)
        proc = subprocess.Popen(
            [find_bash4(), "bin/validate_one_exercise", f"exercises/practice/{SLUG}"],
            cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            start_new_session=True)  # own process group, so it can be stopped as a unit
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            raise Interrupted(signal.SIGALRM)
        result.update(parse_tap(out))
        result.update({"returncode": proc.returncode, "stdout": out, "stderr": err})
    except Interrupted as exc:
        result.update({"interrupted": str(exc), "returncode": None})
    finally:
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=5)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
        shutil.rmtree(root, ignore_errors=True)
        for s, h in old.items():
            signal.signal(s, h)
        result["tmpdir_removed"] = not root.exists()
        result["learner_hashes_after"] = learner_hashes(cfg)
        result["learner_files_unchanged"] = result["learner_hashes_after"] == before
    return result


def exit_status(result: dict) -> int:
    if not result["learner_files_unchanged"]:
        return 4
    if "interrupted" in result:
        return 143 if result["interrupted"] == "SIGTERM" else 130
    if result.get("returncode") != 0 or result["failed"]:
        # an empty selection makes bats itself fail; report it as zero tests
        return 3 if result["executed"] == 0 and not result["failed"] else 1
    if not result["plan"] or result["executed"] == 0:
        return 3
    if result["skipped"] or result["plan"] != len(result["tests"]):
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reference", type=pathlib.Path,
                        help="solution to test (default: example from .meta/config.json)")
    parser.add_argument("--filter", help="only run tests whose name matches this regex")
    parser.add_argument("--timeout", type=float, default=300, help="seconds (default 300)")
    parser.add_argument("--json", type=pathlib.Path, help="write a JSON report here")
    args = parser.parse_args()

    for tool in ("gawk", "bats", "jq"):
        if shutil.which(tool) is None:
            print(f"missing required tool: {tool}", file=sys.stderr)
            return 2
    reference = (args.reference or EXERCISE / config()["example"]).resolve()
    if not reference.is_file():
        print(f"reference not found: {reference}", file=sys.stderr)
        return 2
    try:
        result = run(reference, args.filter, args.timeout)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2

    status = exit_status(result)
    result["exit_status"] = status
    if "interrupted" in result:
        print(f"interrupted ({result['interrupted']}); temporary files removed: "
              f"{result['tmpdir_removed']}", file=sys.stderr)
    else:
        print(result["stdout"], end="")
        print(result["stderr"], end="", file=sys.stderr)
        print(f"executed {result['executed']} case(s): {result['passed']} passed, "
              f"{len(result['failed'])} failed, {result['skipped']} skipped")
    print(f"learner files unchanged: {result['learner_files_unchanged']}")
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
