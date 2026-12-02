#!/usr/bin/env python3
"""Verification script for R06-T056 (crypto-square two approaches)."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/crypto-square")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
WORK_DIR = Path(__file__).resolve().parent

NAMED_CASES = [
    {
        "name": "empty plaintext results in an empty ciphertext",
        "input": "",
        "expected": "",
    },
    {
        "name": "normalization results in empty plaintext",
        "input": "... --- ...",
        "expected": "",
    },
    {
        "name": "Lowercase",
        "input": "A",
        "expected": "a",
    },
    {
        "name": "8 character plaintext results in 3 chunks, the last one with a trailing space",
        "input": "Chill out.",
        "expected": "clu hlt io ",
    },
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_validator_isolated(impl_path: Path | None, empty_tests: bool = False) -> dict:
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    stub_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"].get("example", config["files"].get("exemplar", []))[0]

    with tempfile.TemporaryDirectory(prefix="r06-t056-") as tmp:
        tmp_root = Path(tmp)
        tmp_bin = tmp_root / "bin"
        tmp_bin.mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "bin/validate_one_exercise", tmp_bin / "validate_one_exercise")

        tmp_ex = tmp_root / EXERCISE_REL
        shutil.copytree(EXERCISE_DIR, tmp_ex, symlinks=True)

        # Ensure declared paths exist inside the isolated exercise copy.
        for rel in (stub_rel, test_rel, example_rel):
            if not (tmp_ex / rel).is_file():
                raise AssertionError(f"Missing declared file in config.json: {rel}")

        if impl_path is not None:
            shutil.copy2(impl_path, tmp_ex / example_rel)

        if empty_tests:
            test_file = tmp_ex / test_rel
            test_file.write_text(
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


def run_awk_case(awk_script: Path, text_input: str) -> dict:
    proc = subprocess.run(
        ["gawk", "-f", str(awk_script)],
        input=text_input + "\n",
        capture_output=True,
        text=True,
        check=False,
    )
    actual = proc.stdout[:-1] if proc.stdout.endswith("\n") else proc.stdout
    return {
        "returncode": proc.returncode,
        "actual": actual,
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
    alt_path = WORK_DIR / "alternative.awk"
    hints_path = EXERCISE_DIR / ".docs/hints.md"

    stub_hash_before = sha256_file(stub_path)

    # 1. Verify learner stub is still unsolved.
    stub_probe = subprocess.run(
        ["gawk", "-f", str(stub_path)],
        input="A\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert stub_probe.returncode != 0, "Learner stub must remain unsolved (non-zero exit)"
    assert "Implement this solution" in stub_probe.stderr, "Learner stub prompt missing"

    # 2. Run validator against maintained reference and alternative.
    ref_run = run_validator_isolated(example_path)
    alt_run = run_validator_isolated(alt_path)

    for label, run in (("reference", ref_run), ("alternative", alt_run)):
        assert run["returncode"] == 0, f"{label} validator failed:\n{run['stdout']}\n{run['stderr']}"
        assert run["planned"] > 0, f"{label} executed 0 tests"
        assert run["passed_count"] == run["planned"], (
            f"{label} passed {run['passed_count']}/{run['planned']}"
        )
        assert run["failed_count"] == 0, f"{label} had failed cases: {run['not_ok_cases']}"

    assert ref_run["ok_cases"] == alt_run["ok_cases"], "Reference and alternative case lists differ"

    # 3. Verify named cases directly on both implementations.
    comparisons = []
    for case in NAMED_CASES:
        assert case["name"] in ref_run["ok_cases"], f"Missing named case in Bats run: {case['name']}"
        ref_case = run_awk_case(example_path, case["input"])
        alt_case = run_awk_case(alt_path, case["input"])
        assert ref_case["returncode"] == 0 and ref_case["actual"] == case["expected"], (
            f"Reference mismatch on {case['name']}: {ref_case}"
        )
        assert alt_case["returncode"] == 0 and alt_case["actual"] == case["expected"], (
            f"Alternative mismatch on {case['name']}: {alt_case}"
        )
        comparisons.append(
            {
                "case": case["name"],
                "input": case["input"],
                "expected": case["expected"],
                "reference_actual": ref_case["actual"],
                "alternative_actual": alt_case["actual"],
                "match": True,
            }
        )

    # 4. Negative checks: failing implementation and zero-test run must fail.
    with tempfile.NamedTemporaryFile("w", suffix=".awk", delete=False) as bad_f:
        bad_f.write('{ print "WRONG" }\n')
        bad_path = Path(bad_f.name)
    try:
        bad_run = run_validator_isolated(bad_path)
    finally:
        bad_path.unlink(missing_ok=True)
    assert bad_run["returncode"] != 0, "Failing implementation unexpectedly exited 0"

    zero_run = run_validator_isolated(example_path, empty_tests=True)
    assert zero_run["returncode"] != 0 or zero_run["planned"] == 0, "Zero-test guard failed"
    assert zero_run["planned"] == 0, "Zero-test fixture unexpectedly had planned tests"

    # 5. Verify hints.md content and learner stub immutability.
    hints_text = hints_path.read_text(encoding="utf-8")
    for required in ("NF=0", "Chill out.", "clu hlt io ", "OFS"):
        assert required in hints_text, f"hints.md missing expected guidance detail: {required}"
    assert "function " not in hints_text and "gensub(" not in hints_text, (
        "hints.md should avoid a full solution listing"
    )

    stub_hash_after = sha256_file(stub_path)
    assert stub_hash_before == stub_hash_after, "Learner stub hash changed!"

    # 6. Persist evidence.
    tool_versions = collect_tool_versions()
    (WORK_DIR / "tool-versions.json").write_text(json.dumps(tool_versions, indent=2) + "\n", encoding="utf-8")
    (WORK_DIR / "validator-reference.tap").write_text(ref_run["stdout"], encoding="utf-8")
    (WORK_DIR / "validator-alternative.tap").write_text(alt_run["stdout"], encoding="utf-8")
    (WORK_DIR / "comparison.json").write_text(json.dumps(comparisons, indent=2) + "\n", encoding="utf-8")
    summary = {
        "task": "R06-T056",
        "exercise": str(EXERCISE_REL),
        "reference_cases_passed": ref_run["passed_count"],
        "reference_cases_planned": ref_run["planned"],
        "alternative_cases_passed": alt_run["passed_count"],
        "alternative_cases_planned": alt_run["planned"],
        "negative_guards": {
            "failing_impl_exit_nonzero": bad_run["returncode"] != 0,
            "zero_test_detected": zero_run["planned"] == 0,
        },
        "learner_stub_unsolved": True,
        "learner_stub_sha256": stub_hash_after,
    }
    (WORK_DIR / "results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(
        f"R06-T056 OK: reference {ref_run['passed_count']}/{ref_run['planned']} cases, "
        f"alternative {alt_run['passed_count']}/{alt_run['planned']} cases, "
        f"named comparisons {len(comparisons)}/{len(comparisons)}, negative guards 2/2."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
