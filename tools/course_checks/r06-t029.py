#!/usr/bin/env python3
"""Isolated runner for exercises/practice/robot-simulator without altering learner files."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE_DIR = REPO_ROOT / "exercises/practice/robot-simulator"


def hash_files(exercise_dir: Path, rel_paths: list[str]) -> dict[str, str]:
    """Compute SHA-256 digests for tracked exercise files."""
    return {
        rel: hashlib.sha256((exercise_dir / rel).read_bytes()).hexdigest()
        for rel in rel_paths
    }


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    """Parse Bats TAP output into (planned_count, ok_cases, not_ok_cases)."""
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_isolated(
    exercise_dir: Path,
    reference_override: Path | None = None,
    empty_tests: bool = False,
    temp_dir_report: Path | None = None,
) -> int:
    """Run bin/validate_one_exercise in a temp copy and return status code."""
    exercise_dir = exercise_dir.resolve()
    config_path = exercise_dir / ".meta/config.json"
    if not config_path.is_file():
        print(f"ERROR: Missing {config_path}", file=sys.stderr)
        return 2

    config = json.loads(config_path.read_text(encoding="utf-8"))
    files = config.get("files", {})
    try:
        stub_rel = files["solution"][0]
        test_rel = files["test"][0]
        example_rel = (files.get("example") or files.get("exemplar"))[0]
    except (KeyError, IndexError, TypeError) as exc:
        print(f"ERROR: Invalid files config in {config_path}: {exc}", file=sys.stderr)
        return 2

    tracked_rels = [stub_rel, test_rel, example_rel, ".meta/config.json"]
    hashes_before = hash_files(exercise_dir, tracked_rels)

    tmp_dir = Path(tempfile.mkdtemp(prefix="r06-t029-runner-"))
    if temp_dir_report is not None:
        temp_dir_report.write_text(str(tmp_dir), encoding="utf-8")

    interrupted_code: list[int] = []
    child_proc: list[subprocess.Popen[str]] = []

    def handle_signal(signum: int, _frame: object) -> None:
        interrupted_code.append(128 + signum)
        for proc in child_proc:
            if proc.poll() is None:
                proc.terminate()
        raise KeyboardInterrupt

    old_sigint = signal.signal(signal.SIGINT, handle_signal)
    old_sigterm = signal.signal(signal.SIGTERM, handle_signal)

    try:
        tmp_bin = tmp_dir / "bin"
        tmp_bin.mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "bin/validate_one_exercise", tmp_bin / "validate_one_exercise")

        ex_rel = Path("exercises/practice") / exercise_dir.name
        tmp_ex = tmp_dir / ex_rel
        shutil.copytree(exercise_dir, tmp_ex, symlinks=True)

        if reference_override is not None:
            shutil.copy2(reference_override, tmp_ex / example_rel)

        if empty_tests:
            (tmp_ex / test_rel).write_text(
                "#!/usr/bin/env bats\nload bats-extra\n\n# [[ $BATS_RUN_SKIPPED == \"true\" ]] || skip\n",
                encoding="utf-8",
            )

        proc = subprocess.Popen(
            [str(tmp_bin / "validate_one_exercise"), str(ex_rel)],
            cwd=tmp_dir,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        child_proc.append(proc)
        stdout, stderr = proc.communicate()

        if stdout:
            print(stdout, end="")
        if stderr:
            print(stderr, end="", file=sys.stderr)

        hashes_after = hash_files(exercise_dir, tracked_rels)
        if hashes_before != hashes_after:
            print("ERROR: Learner/source file hashes changed during run!", file=sys.stderr)
            return 4

        planned, ok_cases, not_ok_cases = parse_tap(stdout)
        if planned == 0 or (len(ok_cases) + len(not_ok_cases)) == 0:
            print("ERROR: Zero-test run detected (0 cases executed).", file=sys.stderr)
            return 3

        if proc.returncode != 0 or not_ok_cases or len(ok_cases) != planned:
            print(
                f"FAIL: {len(ok_cases)}/{planned} cases passed, {len(not_ok_cases)} failed "
                f"(child exit {proc.returncode}).",
                file=sys.stderr,
            )
            return 1

        print(f"PASS: {len(ok_cases)}/{planned} cases passed (learner files untouched).")
        return 0
    except KeyboardInterrupt:
        return interrupted_code[0] if interrupted_code else 130
    finally:
        signal.signal(signal.SIGINT, old_sigint)
        signal.signal(signal.SIGTERM, old_sigterm)
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exercise-dir", type=Path, default=DEFAULT_EXERCISE_DIR)
    parser.add_argument("--reference", type=Path, default=None)
    parser.add_argument("--empty-tests", action="store_true")
    parser.add_argument("--temp-dir-report", type=Path, default=None)
    args = parser.parse_args()
    return run_isolated(
        args.exercise_dir,
        reference_override=args.reference,
        empty_tests=args.empty_tests,
        temp_dir_report=args.temp_dir_report,
    )


if __name__ == "__main__":
    sys.exit(main())
