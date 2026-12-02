#!/usr/bin/env python3
"""Verification script for R06-T060 (pangram subtle contract cases)."""

from __future__ import annotations

import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/pangram")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
WORK_DIR = Path(__file__).resolve().parent

NAMED_CASES = [
    {
        "name": "empty sentence",
        "input": "",
        "expected": "false",
    },
    {
        "name": "perfect lower case",
        "input": "abcdefghijklmnopqrstuvwxyz",
        "expected": "true",
    },
    {
        "name": "only lower case",
        "input": "the quick brown fox jumps over the lazy dog",
        "expected": "true",
    },
]

UNSPECIFIED_PROBES = [
    ("zero_byte_eof", ""),
    ("multiline_split", "abcdefghijklm\nnopqrstuvwxyz\n"),
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_validator_isolated(impl_path: Path | None = None, empty_tests: bool = False) -> dict:
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    stub_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    with tempfile.TemporaryDirectory(prefix="r06-t060-") as tmp:
        tmp_root = Path(tmp)
        tmp_bin = tmp_root / "bin"
        tmp_bin.mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "bin/validate_one_exercise", tmp_bin / "validate_one_exercise")

        tmp_ex = tmp_root / EXERCISE_REL
        shutil.copytree(EXERCISE_DIR, tmp_ex, symlinks=True)

        for rel in (stub_rel, test_rel, example_rel):
            if not (tmp_ex / rel).is_file():
                raise AssertionError(f"Missing declared file in config.json: {rel}")

        if impl_path is not None:
            shutil.copy2(impl_path, tmp_ex / example_rel)

        if empty_tests:
            (tmp_ex / test_rel).write_text(
                "#!/usr/bin/env bats\nload bats-extra\n# [[ $BATS_RUN_SKIPPED == \"true\" ]] || skip\n",
                encoding="utf-8",
            )

        proc = subprocess.run(
            [str(tmp_bin / "validate_one_exercise"), str(EXERCISE_REL)],
            cwd=tmp_root,
            capture_output=True,
            text=True,
            check=False,
        )
        planned, ok_cases, not_ok_cases = parse_tap(proc.stdout)
        return {
            "returncode": proc.returncode,
            "planned": planned,
            "passed_count": len(ok_cases),
            "failed_count": len(not_ok_cases),
            "ok_cases": ok_cases,
            "not_ok_cases": not_ok_cases,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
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
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    stub_path = EXERCISE_DIR / config["files"]["solution"][0]
    example_path = EXERCISE_DIR / config["files"]["example"][0]
    hints_path = EXERCISE_DIR / ".docs/hints.md"
    stub_hash_before = sha256_file(stub_path)

    # 1. Learner stub must remain unsolved.
    stub_probe = subprocess.run(
        ["gawk", "-f", str(stub_path)],
        input="abcdefghijklmnopqrstuvwxyz\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert stub_probe.returncode != 0 and "Implement this solution" in stub_probe.stderr

    # 2. Validate all enabled Bats cases in isolated temp copy.
    val_run = run_validator_isolated(example_path)
    assert val_run["returncode"] == 0, f"Validator failed:\n{val_run['stdout']}\n{val_run['stderr']}"
    assert val_run["planned"] > 0 and val_run["passed_count"] == val_run["planned"]
    assert val_run["failed_count"] == 0

    # 3. Verify named cases directly against reference.
    named_results = []
    for case in NAMED_CASES:
        assert case["name"] in val_run["ok_cases"], f"Missing named case: {case['name']}"
        proc = subprocess.run(
            ["gawk", "-f", str(example_path)],
            input=case["input"] + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
        actual = proc.stdout.strip()
        assert proc.returncode == 0 and actual == case["expected"], (
            f"Mismatch on {case['name']}: got {actual!r}, expected {case['expected']!r}"
        )
        named_results.append(
            {
                "case": case["name"],
                "input": case["input"],
                "expected": case["expected"],
                "actual": actual,
                "exit": proc.returncode,
            }
        )

    # 4. Probe unspecified inputs (observed only; no extra contract rule imposed).
    probe_results = []
    for label, stdin_data in UNSPECIFIED_PROBES:
        proc = subprocess.run(
            ["gawk", "-f", str(example_path)],
            input=stdin_data,
            capture_output=True,
            text=True,
            check=False,
        )
        probe_results.append(
            {
                "probe": label,
                "stdin": stdin_data,
                "exit": proc.returncode,
                "stdout": proc.stdout,
            }
        )

    # 5. Verify hints.md covers the selected cases, decision table, and unspecified section.
    hints_text = hints_path.read_text(encoding="utf-8")
    for req in (
        "empty sentence",
        "perfect lower case",
        "only lower case",
        "abcdefghijklmnopqrstuvwxyz",
        "the quick brown fox jumps over the lazy dog",
        "Decision table",
        "Unspecified behavior",
    ):
        assert req in hints_text, f"hints.md missing required section/case: {req}"

    # 6. Negative guards.
    with tempfile.NamedTemporaryFile("w", suffix=".awk", delete=False) as bad_f:
        bad_f.write('{ print "false" }\n')
        bad_path = Path(bad_f.name)
    try:
        bad_run = run_validator_isolated(bad_path)
    finally:
        bad_path.unlink(missing_ok=True)
    assert bad_run["returncode"] != 0

    zero_run = run_validator_isolated(example_path, empty_tests=True)
    assert zero_run["planned"] == 0

    stub_hash_after = sha256_file(stub_path)
    assert stub_hash_before == stub_hash_after

    # 7. Save evidence.
    (WORK_DIR / "tool-versions.json").write_text(
        json.dumps(collect_tool_versions(), indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "validator-reference.tap").write_text(val_run["stdout"], encoding="utf-8")
    (WORK_DIR / "named-cases.json").write_text(json.dumps(named_results, indent=2) + "\n", encoding="utf-8")
    (WORK_DIR / "unspecified-probes.json").write_text(
        json.dumps(probe_results, indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "results.json").write_text(
        json.dumps(
            {
                "task": "R06-T060",
                "exercise": str(EXERCISE_REL),
                "cases_passed": val_run["passed_count"],
                "cases_planned": val_run["planned"],
                "named_cases_verified": len(named_results),
                "unspecified_probes": len(probe_results),
                "negative_guards": {
                    "failing_impl_exit_nonzero": bad_run["returncode"] != 0,
                    "zero_test_detected": zero_run["planned"] == 0,
                },
                "learner_stub_unsolved": True,
                "learner_stub_sha256": stub_hash_after,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"R06-T060 OK: {val_run['passed_count']}/{val_run['planned']} Bats cases, "
        f"named {len(named_results)}/{len(named_results)}, negative guards 2/2."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
