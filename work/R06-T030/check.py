#!/usr/bin/env python3
"""Coursework verification script for R06-T030 (resistor-color-trio contract cases)."""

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
EXERCISE_REL = Path("exercises/practice/resistor-color-trio")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
HINTS_DOC = EXERCISE_DIR / ".docs/hints.md"
WORK_DIR = Path(__file__).resolve().parent

NAMED_CASES = [
    {
        "case": "Orange and orange and black",
        "input": "orange orange black",
        "expected": "33 ohms",
    },
    {
        "case": "Blue and grey and brown",
        "input": "blue grey brown",
        "expected": "680 ohms",
    },
    {
        "case": "Red and black and red",
        "input": "red black red",
        "expected": "2 kiloohms",
    },
]

UNSPECIFIED_PROBES = [
    ("zero_byte_eof", ""),
    ("uppercase_color", "Orange orange black\n"),
    ("missing_third_band", "orange orange\n"),
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_validator_isolated(impl_override: Path | None = None, empty_tests: bool = False) -> dict[str, object]:
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    test_rel = config["files"]["test"][0]
    example_rel = (config["files"].get("example") or config["files"].get("exemplar"))[0]

    with tempfile.TemporaryDirectory(prefix="r06-t030-val-") as tmp:
        tmp_root = Path(tmp)
        tmp_bin = tmp_root / "bin"
        tmp_bin.mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "bin/validate_one_exercise", tmp_bin / "validate_one_exercise")

        tmp_ex = tmp_root / EXERCISE_REL
        shutil.copytree(EXERCISE_DIR, tmp_ex, symlinks=True)

        if impl_override is not None:
            shutil.copy2(impl_override, tmp_ex / example_rel)

        if empty_tests:
            (tmp_ex / test_rel).write_text(
                "#!/usr/bin/env bats\nload bats-extra\n\n# [[ $BATS_RUN_SKIPPED == \"true\" ]] || skip\n",
                encoding="utf-8",
            )

        proc = subprocess.run(
            [str(tmp_bin / "validate_one_exercise"), str(EXERCISE_REL)],
            cwd=tmp_root,
            text=True,
            capture_output=True,
            check=False,
        )
        planned, ok_cases, not_ok_cases = parse_tap(proc.stdout)
        return {
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "planned": planned,
            "passed_count": len(ok_cases),
            "ok_cases": ok_cases,
            "not_ok_cases": not_ok_cases,
        }


def run_gawk(example_path: Path, stdin_text: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gawk", "-f", str(example_path)],
        input=stdin_text,
        text=True,
        capture_output=True,
        check=False,
    )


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
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    stub_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = (config["files"].get("example") or config["files"].get("exemplar"))[0]

    stub_path = EXERCISE_DIR / stub_rel
    example_path = EXERCISE_DIR / example_rel

    assert "Implement this solution" in stub_path.read_text(encoding="utf-8"), "Learner stub must stay unsolved"
    stub_hash_before = sha256_file(stub_path)

    # 1. Validate all enabled Bats cases in isolated temp copy.
    val_run = run_validator_isolated()
    assert val_run["returncode"] == 0, f"Validator failed:\n{val_run['stdout']}\n{val_run['stderr']}"
    assert val_run["planned"] > 0 and val_run["passed_count"] == val_run["planned"]
    assert not val_run["not_ok_cases"]
    for item in NAMED_CASES:
        assert item["case"] in val_run["ok_cases"], f"Missing named case {item['case']!r}"

    # 2. Reproduce named cases directly with gawk against .meta/example.awk.
    named_results = []
    for item in NAMED_CASES:
        res = run_gawk(example_path, item["input"] + "\n")
        actual = res.stdout.strip()
        assert res.returncode == 0 and actual == item["expected"], (
            f"Case {item['case']!r} mismatch: expected {item['expected']!r}, got {actual!r}"
        )
        named_results.append(
            {
                "case": item["case"],
                "input": item["input"],
                "expected": item["expected"],
                "actual": actual,
                "exit": res.returncode,
            }
        )

    # 3. Probe unspecified inputs directly against .meta/example.awk.
    probe_results = []
    for probe_name, stdin_data in UNSPECIFIED_PROBES:
        res = run_gawk(example_path, stdin_data)
        probe_results.append(
            {
                "probe": probe_name,
                "stdin": stdin_data,
                "exit": res.returncode,
                "stdout": res.stdout,
                "stderr": res.stderr,
            }
        )

    # 4. Verify hints.md documents all named cases, decision table, and unspecified boundary.
    hints_text = HINTS_DOC.read_text(encoding="utf-8")
    for required in (
        "Orange and orange and black",
        "Blue and grey and brown",
        "Red and black and red",
        "33 ohms",
        "680 ohms",
        "2 kiloohms",
        "Decision table",
        "Unspecified behavior",
    ):
        assert required in hints_text, f"hints.md missing {required!r}"

    # 5. Negative guards: failing implementation and zero-test run.
    with tempfile.NamedTemporaryFile("w", suffix=".awk", delete=False, encoding="utf-8") as bad_f:
        bad_f.write('{ print "0 ohms" }\n')
        bad_path = Path(bad_f.name)
    try:
        bad_run = run_validator_isolated(impl_override=bad_path)
    finally:
        bad_path.unlink(missing_ok=True)
    assert bad_run["returncode"] != 0

    zero_run = run_validator_isolated(empty_tests=True)
    assert zero_run["planned"] == 0

    stub_hash_after = sha256_file(stub_path)
    assert stub_hash_before == stub_hash_after, "Learner stub changed!"

    # 6. Persist evidence.
    (WORK_DIR / "tool-versions.json").write_text(
        json.dumps(collect_tool_versions(), indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "validator-reference.tap").write_text(str(val_run["stdout"]), encoding="utf-8")
    (WORK_DIR / "named-cases.json").write_text(json.dumps(named_results, indent=2) + "\n", encoding="utf-8")
    (WORK_DIR / "unspecified-probes.json").write_text(
        json.dumps(probe_results, indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "results.json").write_text(
        json.dumps(
            {
                "task": "R06-T030",
                "exercise": str(EXERCISE_REL),
                "resolved_paths": {
                    "solution": stub_rel,
                    "test": test_rel,
                    "example": example_rel,
                },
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
        f"R06-T030 OK: {val_run['passed_count']}/{val_run['planned']} Bats cases, "
        f"named {len(named_results)}/{len(named_results)}, negative guards 2/2."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
