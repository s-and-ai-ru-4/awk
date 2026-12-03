#!/usr/bin/env python3
"""Coursework verification script for R06-T029 (robot-simulator isolated runner)."""

from __future__ import annotations

import hashlib
import json
import platform
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/robot-simulator")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
RUNNER = REPO_ROOT / "tools/course_checks/r06-t029.py"
MAINT_DOC = REPO_ROOT / "docs/maintenance/robot-simulator.md"
WORK_DIR = Path(__file__).resolve().parent

NAMED_CASES = [
    "Robots are created with a position and direction",
    "Robots are created with a default position and direction",
    "Negative positions are allowed",
]


def learner_hashes() -> dict[str, str]:
    files = [
        "robot-simulator.awk",
        "test-robot-simulator.bats",
        ".meta/example.awk",
        ".meta/config.json",
    ]
    return {rel: hashlib.sha256((EXERCISE_DIR / rel).read_bytes()).hexdigest() for rel in files}


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_runner(extra_args: list[str]) -> tuple[subprocess.CompletedProcess[str], str]:
    with tempfile.NamedTemporaryFile("r", suffix=".txt", delete=False) as tf:
        report_path = Path(tf.name)
    try:
        proc = subprocess.run(
            [sys.executable, str(RUNNER), "--temp-dir-report", str(report_path), *extra_args],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        temp_path = report_path.read_text(encoding="utf-8").strip()
    finally:
        report_path.unlink(missing_ok=True)
    return proc, temp_path


def collect_tool_versions() -> dict[str, str]:
    def first_line(cmd: list[str]) -> str:
        res = subprocess.run(cmd, text=True, capture_output=True, check=False)
        return (res.stdout or res.stderr).strip().splitlines()[0]

    return {
        "python": platform.python_version(),
        "gawk": first_line(["gawk", "--version"]),
        "bats": first_line(["bats", "--version"]),
        "bash": first_line(["bash", "--version"]),
        "jq": first_line(["jq", "--version"]),
        "git_head": first_line(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"]),
    }


def main() -> int:
    stub_text = (EXERCISE_DIR / "robot-simulator.awk").read_text(encoding="utf-8")
    assert "Implement this solution" in stub_text, "Learner stub must stay unsolved"

    baseline_hashes = learner_hashes()
    scenarios: list[dict[str, object]] = []

    # Scenario 1: Real reference must pass all cases including the 3 named cases.
    real_proc, real_tmp = run_runner([])
    assert real_proc.returncode == 0, f"Real reference failed:\n{real_proc.stdout}\n{real_proc.stderr}"
    assert real_tmp and not Path(real_tmp).exists(), f"Temp dir not cleaned up: {real_tmp}"
    planned, ok_cases, not_ok_cases = parse_tap(real_proc.stdout)
    assert planned > 0 and len(ok_cases) == planned and not not_ok_cases
    for case_name in NAMED_CASES:
        assert case_name in ok_cases, f"Missing named case {case_name!r}"
    assert learner_hashes() == baseline_hashes
    scenarios.append(
        {
            "scenario": "real_reference",
            "exit": real_proc.returncode,
            "planned": planned,
            "passed": len(ok_cases),
            "temp_cleaned": True,
            "hashes_unchanged": True,
        }
    )

    # Scenario 2: Deliberately failing reference must exit 1 and clean up temp dir.
    fail_proc, fail_tmp = run_runner(["--reference", str(WORK_DIR / "failing-reference.awk")])
    assert fail_proc.returncode == 1, f"Expected exit 1, got {fail_proc.returncode}"
    assert fail_tmp and not Path(fail_tmp).exists(), f"Temp dir not cleaned up: {fail_tmp}"
    assert learner_hashes() == baseline_hashes
    scenarios.append(
        {
            "scenario": "failing_reference",
            "exit": fail_proc.returncode,
            "temp_cleaned": True,
            "hashes_unchanged": True,
        }
    )

    # Scenario 3: Empty test selection must exit 3 and clean up temp dir.
    empty_proc, empty_tmp = run_runner(["--empty-tests"])
    assert empty_proc.returncode == 3, f"Expected exit 3, got {empty_proc.returncode}"
    assert empty_tmp and not Path(empty_tmp).exists(), f"Temp dir not cleaned up: {empty_tmp}"
    assert learner_hashes() == baseline_hashes
    scenarios.append(
        {
            "scenario": "empty_tests",
            "exit": empty_proc.returncode,
            "temp_cleaned": True,
            "hashes_unchanged": True,
        }
    )

    # Scenario 4: SIGINT interruption must exit 130, clean up temp dir, and keep hashes unchanged.
    with tempfile.NamedTemporaryFile("r", suffix=".txt", delete=False) as tf:
        int_report = Path(tf.name)
    try:
        proc = subprocess.Popen(
            [
                sys.executable,
                str(RUNNER),
                "--reference",
                str(WORK_DIR / "slow-reference.awk"),
                "--temp-dir-report",
                str(int_report),
            ],
            cwd=REPO_ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for _ in range(40):
            if int_report.read_text(encoding="utf-8").strip():
                break
            time.sleep(0.05)
        time.sleep(0.3)
        proc.send_signal(signal.SIGINT)
        proc.communicate(timeout=10)
        int_tmp = int_report.read_text(encoding="utf-8").strip()
    finally:
        int_report.unlink(missing_ok=True)

    assert proc.returncode == 130, f"Expected exit 130 on SIGINT, got {proc.returncode}"
    assert int_tmp and not Path(int_tmp).exists(), f"Temp dir not cleaned up on SIGINT: {int_tmp}"
    assert learner_hashes() == baseline_hashes
    scenarios.append(
        {
            "scenario": "interrupted_sigint",
            "exit": proc.returncode,
            "temp_cleaned": True,
            "hashes_unchanged": True,
        }
    )

    # Verify maintenance doc exists and mentions runner and required tools.
    doc_text = MAINT_DOC.read_text(encoding="utf-8")
    for required in ("r06-t029.py", "gawk", "bats", "jq", "bash"):
        assert required in doc_text, f"Maintenance doc missing {required!r}"

    # Save evidence.
    (WORK_DIR / "tool-versions.json").write_text(
        json.dumps(collect_tool_versions(), indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "validator-reference.tap").write_text(real_proc.stdout, encoding="utf-8")
    (WORK_DIR / "scenarios.json").write_text(json.dumps(scenarios, indent=2) + "\n", encoding="utf-8")
    (WORK_DIR / "results.json").write_text(
        json.dumps(
            {
                "task": "R06-T029",
                "exercise": str(EXERCISE_REL),
                "cases_passed": len(ok_cases),
                "cases_planned": planned,
                "named_cases_verified": NAMED_CASES,
                "scenarios": scenarios,
                "learner_stub_unsolved": True,
                "learner_hashes": baseline_hashes,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"R06-T029 OK: {len(ok_cases)}/{planned} Bats cases passed; "
        f"all {len(scenarios)} runner scenarios verified (temp cleaned & hashes unchanged)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
