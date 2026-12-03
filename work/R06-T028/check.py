#!/usr/bin/env python3
"""Coursework verification script for R06-T028 (say maintained files & metadata check)."""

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
EXERCISE_REL = Path("exercises/practice/say")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
CHECKER_SCRIPT = REPO_ROOT / "tools/course_checks/r06-t028.py"
MAINT_DOC = REPO_ROOT / "docs/maintenance/say.md"
WORK_DIR = Path(__file__).resolve().parent

NAMED_CASES = ["zero", "one", "fourteen"]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_checker(exercise_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECKER_SCRIPT), str(exercise_dir)],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def run_validator_isolated(impl_override: Path | None = None, empty_tests: bool = False) -> dict[str, object]:
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    test_rel = config["files"]["test"][0]
    example_rel = (config["files"].get("example") or config["files"].get("exemplar"))[0]

    with tempfile.TemporaryDirectory(prefix="r06-t028-val-") as tmp:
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


def test_invalid_fixture(
    fixture_name: str,
    mutate_config,
    expected_reason: str,
) -> dict[str, object]:
    """Copy say to a temp dir, mutate its config.json, and assert the checker fails."""
    with tempfile.TemporaryDirectory(prefix=f"r06-t028-{fixture_name}-") as tmp:
        tmp_ex = Path(tmp) / "say"
        shutil.copytree(EXERCISE_DIR, tmp_ex, symlinks=True)
        cfg_path = tmp_ex / ".meta/config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        mutate_config(cfg, tmp_ex)
        cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

        res = run_checker(tmp_ex)
        assert res.returncode != 0, f"{fixture_name} unexpectedly passed!"
        assert expected_reason in res.stderr, (
            f"{fixture_name} failed for wrong reason: {res.stderr!r} (expected {expected_reason!r})"
        )
        return {
            "fixture": fixture_name,
            "returncode": res.returncode,
            "expected_reason": expected_reason,
            "stderr": res.stderr.strip(),
        }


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
    assert "Implement this solution" in stub_path.read_text(encoding="utf-8"), "Learner stub must stay unsolved"
    stub_hash_before = sha256_file(stub_path)

    # 1. Real metadata must pass.
    real_check = run_checker(EXERCISE_DIR)
    assert real_check.returncode == 0, f"Real config failed: {real_check.stderr}"

    # 2. Three deliberately invalid metadata fixtures must fail for intended reasons.
    invalid_results = [
        test_invalid_fixture(
            "missing_reference",
            lambda cfg, _d: cfg["files"].__setitem__("example", [".meta/missing.awk"]),
            "example: declared file does not exist",
        ),
        test_invalid_fixture(
            "missing_test",
            lambda cfg, _d: cfg["files"].__setitem__("test", ["missing-test.bats"]),
            "test: declared file does not exist",
        ),
        test_invalid_fixture(
            "outside_exercise_path",
            lambda cfg, _d: cfg["files"].__setitem__("editor", ["../food-chain/food-chain.awk"]),
            "editor: parent traversal '..' is forbidden",
        ),
    ]

    # 3. Run isolated validator on real reference.
    val_run = run_validator_isolated()
    assert val_run["returncode"] == 0, f"Validator failed: {val_run['stderr']}"
    assert val_run["planned"] > 0 and val_run["passed_count"] == val_run["planned"]
    assert not val_run["not_ok_cases"]
    for case_name in NAMED_CASES:
        assert case_name in val_run["ok_cases"], f"Missing named case {case_name!r}"

    # 4. Negative guards: failing implementation and zero-test run.
    with tempfile.NamedTemporaryFile("w", suffix=".awk", delete=False, encoding="utf-8") as bad_f:
        bad_f.write('{ print "invalid" }\n')
        bad_path = Path(bad_f.name)
    try:
        bad_run = run_validator_isolated(impl_override=bad_path)
    finally:
        bad_path.unlink(missing_ok=True)
    assert bad_run["returncode"] != 0

    zero_run = run_validator_isolated(empty_tests=True)
    assert zero_run["planned"] == 0

    # 5. Verify maintenance document names real stub, reference, test paths & generated artifacts.
    doc_text = MAINT_DOC.read_text(encoding="utf-8")
    for required in ("say.awk", ".meta/example.awk", "test-say.bats", ".meta/template.j2", "configlet sync"):
        assert required in doc_text, f"Maintenance doc missing {required!r}"

    stub_hash_after = sha256_file(stub_path)
    assert stub_hash_before == stub_hash_after, "Learner stub changed!"

    # 6. Persist evidence.
    (WORK_DIR / "tool-versions.json").write_text(
        json.dumps(collect_tool_versions(), indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "validator-reference.tap").write_text(str(val_run["stdout"]), encoding="utf-8")
    (WORK_DIR / "fixtures.json").write_text(json.dumps(invalid_results, indent=2) + "\n", encoding="utf-8")
    (WORK_DIR / "results.json").write_text(
        json.dumps(
            {
                "task": "R06-T028",
                "exercise": str(EXERCISE_REL),
                "resolved_paths": {
                    "solution": stub_rel,
                    "test": test_rel,
                    "example": example_rel,
                },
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
        f"R06-T028 OK: real config passed, {len(invalid_results)}/3 invalid fixtures failed as expected, "
        f"{val_run['passed_count']}/{val_run['planned']} Bats cases passed."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
