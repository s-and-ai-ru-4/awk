#!/usr/bin/env python3
"""Verification script for R06-T058 (knapsack metadata map and checker)."""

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
EXERCISE_REL = Path("exercises/practice/knapsack")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
CHECKER = REPO_ROOT / "tools/course_checks/r06-t058.py"
MAINT_DOC = REPO_ROOT / "docs/maintenance/knapsack.md"
WORK_DIR = Path(__file__).resolve().parent

NAMED_CASES = [
    "no items",
    "one item, too heavy",
    "five items (cannot be greedy by weight)",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_checker(ex_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECKER), "--exercise-dir", str(ex_dir)],
        capture_output=True,
        text=True,
        check=False,
    )


def run_validator_isolated(impl_path: Path | None = None, empty_tests: bool = False) -> dict:
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    stub_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

    with tempfile.TemporaryDirectory(prefix="r06-t058-val-") as tmp:
        tmp_root = Path(tmp)
        tmp_bin = tmp_root / "bin"
        tmp_bin.mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "bin/validate_one_exercise", tmp_bin / "validate_one_exercise")

        tmp_ex = tmp_root / EXERCISE_REL
        shutil.copytree(EXERCISE_DIR, tmp_ex, symlinks=True)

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


def test_invalid_fixtures() -> list[dict]:
    fixtures = []
    specs = [
        ("missing_reference", lambda cfg: cfg["files"].__setitem__("example", [".meta/missing.awk"]), "does not exist"),
        ("missing_test", lambda cfg: cfg["files"].__setitem__("test", ["missing-test.bats"]), "does not exist"),
        ("outside_exercise_path", lambda cfg: cfg["files"].__setitem__("editor", ["../other/helper.awk"]), "parent traversal"),
    ]
    for name, mutator, expected_reason in specs:
        with tempfile.TemporaryDirectory(prefix=f"r06-t058-{name}-") as tmp:
            ex_copy = Path(tmp) / "knapsack"
            shutil.copytree(EXERCISE_DIR, ex_copy, symlinks=True)
            cfg_path = ex_copy / ".meta/config.json"
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            mutator(cfg)
            cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

            res = run_checker(ex_copy)
            assert res.returncode != 0, f"Invalid fixture {name} unexpectedly passed"
            assert expected_reason in res.stderr, (
                f"Fixture {name} failed for unexpected reason: {res.stderr}"
            )
            fixtures.append(
                {
                    "fixture": name,
                    "returncode": res.returncode,
                    "expected_reason": expected_reason,
                    "stderr": res.stderr.strip(),
                }
            )
    return fixtures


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
    stub_hash_before = sha256_file(stub_path)

    # 1. Learner stub remains unsolved.
    stub_probe = subprocess.run(
        ["gawk", "-f", str(stub_path)],
        input="limit:10\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert stub_probe.returncode != 0 and "Implement this solution" in stub_probe.stderr

    # 2. Real config must pass metadata checker; 3 invalid fixtures must fail.
    real_check = run_checker(EXERCISE_DIR)
    assert real_check.returncode == 0, f"Real config check failed: {real_check.stderr}"
    invalid_results = test_invalid_fixtures()

    # 3. Validate all enabled Bats cases against reference in isolated copy.
    val_run = run_validator_isolated(example_path)
    assert val_run["returncode"] == 0, f"Validator failed:\n{val_run['stdout']}\n{val_run['stderr']}"
    assert val_run["planned"] > 0 and val_run["passed_count"] == val_run["planned"]
    assert val_run["failed_count"] == 0
    for name in NAMED_CASES:
        assert name in val_run["ok_cases"], f"Named case missing: {name}"

    # 4. Negative validator guards.
    with tempfile.NamedTemporaryFile("w", suffix=".awk", delete=False) as bad_f:
        bad_f.write('END { print "999999" }\n')
        bad_path = Path(bad_f.name)
    try:
        bad_run = run_validator_isolated(bad_path)
    finally:
        bad_path.unlink(missing_ok=True)
    assert bad_run["returncode"] != 0

    zero_run = run_validator_isolated(example_path, empty_tests=True)
    assert zero_run["planned"] == 0

    # 5. Check maintenance doc names real paths & generated artifacts.
    doc_text = MAINT_DOC.read_text(encoding="utf-8")
    for required in ("knapsack.awk", ".meta/example.awk", "test-knapsack.bats", ".meta/template.j2", "configlet sync"):
        assert required in doc_text, f"Maintenance doc missing {required}"

    stub_hash_after = sha256_file(stub_path)
    assert stub_hash_before == stub_hash_after

    # 6. Persist evidence.
    (WORK_DIR / "tool-versions.json").write_text(
        json.dumps(collect_tool_versions(), indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "validator-reference.tap").write_text(val_run["stdout"], encoding="utf-8")
    (WORK_DIR / "fixtures.json").write_text(json.dumps(invalid_results, indent=2) + "\n", encoding="utf-8")
    (WORK_DIR / "results.json").write_text(
        json.dumps(
            {
                "task": "R06-T058",
                "exercise": str(EXERCISE_REL),
                "real_config_check": real_check.stdout.strip(),
                "invalid_fixtures_failed": len(invalid_results),
                "cases_passed": val_run["passed_count"],
                "cases_planned": val_run["planned"],
                "named_cases_verified": NAMED_CASES,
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
        f"R06-T058 OK: real config passed, {len(invalid_results)}/3 invalid fixtures failed as expected, "
        f"{val_run['passed_count']}/{val_run['planned']} Bats cases passed."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
