#!/usr/bin/env python3
"""Verification script for R06-T057 (armstrong-numbers AWK guidance)."""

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
EXERCISE_REL = Path("exercises/practice/armstrong-numbers")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
WORK_DIR = Path(__file__).resolve().parent

NAMED_CASES = [
    ("Zero is an Armstrong number", "0", "true"),
    ("Single-digit numbers are Armstrong numbers", "5", "true"),
    ("There are no two-digit Armstrong numbers", "10", "false"),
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
    example_rel = config["files"].get("example", config["files"].get("exemplar", []))[0]

    with tempfile.TemporaryDirectory(prefix="r06-t057-") as tmp:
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


def run_gawk(args: list[str]) -> dict:
    proc = subprocess.run(["gawk", *args], capture_output=True, text=True, check=False)
    return {
        "cmd": ["gawk", *args],
        "returncode": proc.returncode,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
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
    micro_coercion = WORK_DIR / "micro-coercion.awk"
    micro_pitfall = WORK_DIR / "micro-pitfall.awk"

    stub_hash_before = sha256_file(stub_path)

    # 1. Learner stub must remain unsolved.
    stub_probe = run_gawk(["-v", "num=0", "-f", str(stub_path)])
    assert stub_probe["returncode"] != 0, "Learner stub must remain unsolved"
    assert "Implement this solution" in stub_probe["stderr"]

    # 2. Validate all enabled Bats cases in isolated temp copy.
    ref_run = run_validator_isolated(example_path)
    assert ref_run["returncode"] == 0, f"Validator failed:\n{ref_run['stdout']}\n{ref_run['stderr']}"
    assert ref_run["planned"] > 0, "Zero tests executed"
    assert ref_run["passed_count"] == ref_run["planned"]
    assert ref_run["failed_count"] == 0

    named_results = []
    for name, num, expected in NAMED_CASES:
        assert name in ref_run["ok_cases"], f"Missing named case: {name}"
        res = run_gawk(["-v", f"num={num}", "-f", str(example_path)])
        assert res["returncode"] == 0 and res["stdout"] == expected, f"Mismatch on {name}: {res}"
        named_results.append({"case": name, "input": num, "expected": expected, "actual": res["stdout"]})

    # 3. Verify both micro-examples and assert their exact outputs match hints.md.
    coercion_res = run_gawk(["-v", "num=35", "-f", str(micro_coercion)])
    assert coercion_res["returncode"] == 0 and coercion_res["stdout"] == "2 3 25 numeric-eq", coercion_res

    pitfall_no_m = run_gawk(["-f", str(micro_pitfall)])
    pitfall_with_m = run_gawk(["-M", "-f", str(micro_pitfall)])
    assert pitfall_no_m["returncode"] == 0 and pitfall_no_m["stdout"] == "equal", pitfall_no_m
    assert pitfall_with_m["returncode"] == 0 and pitfall_with_m["stdout"] == "different", pitfall_with_m

    hints_text = hints_path.read_text(encoding="utf-8")
    for expected_snippet in (
        "split(num, digits, \"\")",
        "2 3 25 numeric-eq",
        "equal",
        "different",
        "https://www.gnu.org/software/gawk/manual/",
    ):
        assert expected_snippet in hints_text, f"hints.md missing: {expected_snippet}"

    # 4. Negative guards.
    with tempfile.NamedTemporaryFile("w", suffix=".awk", delete=False) as bad_f:
        bad_f.write('BEGIN { print "wrong" }\n')
        bad_path = Path(bad_f.name)
    try:
        bad_run = run_validator_isolated(bad_path)
    finally:
        bad_path.unlink(missing_ok=True)
    assert bad_run["returncode"] != 0

    zero_run = run_validator_isolated(example_path, empty_tests=True)
    assert zero_run["planned"] == 0

    stub_hash_after = sha256_file(stub_path)
    assert stub_hash_before == stub_hash_after, "Learner stub changed!"

    # 5. Save evidence.
    (WORK_DIR / "tool-versions.json").write_text(
        json.dumps(collect_tool_versions(), indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "validator-reference.tap").write_text(ref_run["stdout"], encoding="utf-8")
    (WORK_DIR / "results.json").write_text(
        json.dumps(
            {
                "task": "R06-T057",
                "exercise": str(EXERCISE_REL),
                "cases_passed": ref_run["passed_count"],
                "cases_planned": ref_run["planned"],
                "named_cases": named_results,
                "micro_examples": {
                    "coercion": coercion_res,
                    "pitfall_without_M": pitfall_no_m,
                    "pitfall_with_M": pitfall_with_m,
                },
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
        f"R06-T057 OK: {ref_run['passed_count']}/{ref_run['planned']} Bats cases, "
        f"named {len(named_results)}/{len(named_results)}, micro-examples 3/3, negative guards 2/2."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
