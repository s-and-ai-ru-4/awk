#!/usr/bin/env python3
"""Verification script for R06-T059 (isolated runner for isogram)."""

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
EXERCISE_REL = Path("exercises/practice/isogram")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
RUNNER = REPO_ROOT / "tools/course_checks/r06-t059.py"
MAINT_DOC = REPO_ROOT / "docs/maintenance/isogram.md"
WORK_DIR = Path(__file__).resolve().parent

NAMED_CASES = [
    "empty string",
    "isogram with only lower case characters",
    "word with one duplicated character",
]


def learner_hashes() -> dict[str, str]:
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    rels = [
        config["files"]["solution"][0],
        config["files"]["test"][0],
        config["files"]["example"][0],
        ".meta/config.json",
    ]
    return {
        rel: hashlib.sha256((EXERCISE_DIR / rel).read_bytes()).hexdigest()
        for rel in rels
    }


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_runner(extra_args: list[str]) -> dict:
    before = learner_hashes()
    with tempfile.NamedTemporaryFile("w", delete=False) as tf:
        report_file = Path(tf.name)
    try:
        proc = subprocess.run(
            [sys.executable, str(RUNNER), "--temp-dir-report", str(report_file), *extra_args],
            capture_output=True,
            text=True,
            check=False,
        )
        tmp_path_str = report_file.read_text(encoding="utf-8").strip()
        temp_cleaned = bool(tmp_path_str) and not Path(tmp_path_str).exists()
    finally:
        report_file.unlink(missing_ok=True)
    after = learner_hashes()
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "temp_cleaned": temp_cleaned,
        "hashes_unchanged": before == after,
    }


def run_interrupted_scenario() -> dict:
    before = learner_hashes()
    with tempfile.NamedTemporaryFile("w", delete=False) as tf:
        report_file = Path(tf.name)
    try:
        proc = subprocess.Popen(
            [
                sys.executable,
                str(RUNNER),
                "--temp-dir-report",
                str(report_file),
                "--reference",
                str(WORK_DIR / "slow-reference.awk"),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 5.0
        tmp_path_str = ""
        while time.monotonic() < deadline:
            tmp_path_str = report_file.read_text(encoding="utf-8").strip()
            if tmp_path_str:
                break
            time.sleep(0.05)
        time.sleep(0.4)
        proc.send_signal(signal.SIGINT)
        stdout, stderr = proc.communicate(timeout=10)
        temp_cleaned = bool(tmp_path_str) and not Path(tmp_path_str).exists()
    finally:
        report_file.unlink(missing_ok=True)
    after = learner_hashes()
    return {
        "returncode": proc.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "temp_cleaned": temp_cleaned,
        "hashes_unchanged": before == after,
    }


def collect_tool_versions() -> dict:
    def cmd_ver(cmd: list[str]) -> str:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        out = (res.stdout or res.stderr).strip().splitlines()
        return out[0] if out else "unknown"

    return {
        "python": platform.python_version(),
        "gawk": cmd_ver(["gawk", "--version"]),
        "bats": cmd_ver(["bats", "--version"]),
        "bash": cmd_ver(["bash", "--version"]),
        "jq": cmd_ver(["jq", "--version"]),
    }


def main() -> int:
    # 1. Verify learner stub is unsolved.
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    stub_path = EXERCISE_DIR / config["files"]["solution"][0]
    stub_probe = subprocess.run(
        ["gawk", "-f", str(stub_path)],
        input="isogram\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert stub_probe.returncode != 0 and "Implement this solution" in stub_probe.stderr

    # 2. Scenario 1: real reference passes all cases.
    real_res = run_runner([])
    planned, ok_cases, not_ok_cases = parse_tap(real_res["stdout"])
    assert real_res["returncode"] == 0, f"Real run failed:\n{real_res['stdout']}\n{real_res['stderr']}"
    assert planned > 0 and len(ok_cases) == planned and not not_ok_cases
    assert real_res["temp_cleaned"] and real_res["hashes_unchanged"]
    for name in NAMED_CASES:
        assert name in ok_cases, f"Missing named case: {name}"

    # 3. Scenario 2: deliberately failing reference exits non-zero (1).
    fail_res = run_runner(["--reference", str(WORK_DIR / "failing-reference.awk")])
    assert fail_res["returncode"] == 1, f"Expected exit 1, got {fail_res['returncode']}"
    assert fail_res["temp_cleaned"] and fail_res["hashes_unchanged"]

    # 4. Scenario 3: empty test selection exits 3.
    empty_res = run_runner(["--empty-tests"])
    assert empty_res["returncode"] == 3, f"Expected exit 3, got {empty_res['returncode']}"
    assert empty_res["temp_cleaned"] and empty_res["hashes_unchanged"]

    # 5. Scenario 4: interrupted run cleans up temp files and preserves hashes.
    int_res = run_interrupted_scenario()
    assert int_res["returncode"] != 0
    assert int_res["temp_cleaned"] and int_res["hashes_unchanged"]

    # 6. Check maintenance doc mentions runner and tool requirements.
    doc_text = MAINT_DOC.read_text(encoding="utf-8")
    for req in ("tools/course_checks/r06-t059.py", "gawk", "bats", "jq", "Python 3"):
        assert req in doc_text, f"Maintenance doc missing: {req}"

    scenarios = [
        {"scenario": "real_reference", "exit": real_res["returncode"], "planned": planned, "passed": len(ok_cases), "temp_cleaned": real_res["temp_cleaned"], "hashes_unchanged": real_res["hashes_unchanged"]},
        {"scenario": "failing_reference", "exit": fail_res["returncode"], "temp_cleaned": fail_res["temp_cleaned"], "hashes_unchanged": fail_res["hashes_unchanged"]},
        {"scenario": "empty_tests", "exit": empty_res["returncode"], "temp_cleaned": empty_res["temp_cleaned"], "hashes_unchanged": empty_res["hashes_unchanged"]},
        {"scenario": "interrupted_sigint", "exit": int_res["returncode"], "temp_cleaned": int_res["temp_cleaned"], "hashes_unchanged": int_res["hashes_unchanged"]},
    ]
    (WORK_DIR / "tool-versions.json").write_text(
        json.dumps(collect_tool_versions(), indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "validator-reference.tap").write_text(real_res["stdout"], encoding="utf-8")
    (WORK_DIR / "scenarios.json").write_text(json.dumps(scenarios, indent=2) + "\n", encoding="utf-8")
    (WORK_DIR / "results.json").write_text(
        json.dumps(
            {
                "task": "R06-T059",
                "exercise": str(EXERCISE_REL),
                "cases_passed": len(ok_cases),
                "cases_planned": planned,
                "named_cases_verified": NAMED_CASES,
                "scenarios": scenarios,
                "learner_stub_unsolved": True,
                "learner_hashes": learner_hashes(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"R06-T059 OK: {len(ok_cases)}/{planned} Bats cases passed, "
        f"all 4 runner scenarios verified (temp cleaned & hashes unchanged)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
