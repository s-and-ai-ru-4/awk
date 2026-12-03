#!/usr/bin/env python3
"""Coursework verification script for R06-T032 (mazy-mice reproducible test path)."""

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
EXERCISE_REL = Path("exercises/practice/mazy-mice")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
MAINT_DOC = REPO_ROOT / "docs/maintenance/mazy-mice.md"
COURSE_CHECK = REPO_ROOT / "tools/course_checks/r06-t032.py"
WORK_DIR = Path(__file__).resolve().parent

NAMED_CASES = [
    "the smallest square maze is perfect",
    "the small rectangular maze is perfect",
    "the square maze is perfect",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_lines(text: str) -> list[str]:
    return [line for line in text.strip().splitlines() if "generated on" not in line]


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_validator_isolated(impl_override: Path | None = None, empty_tests: bool = False) -> dict[str, object]:
    """Run bin/validate_one_exercise in a fresh temp copy of the exercise."""
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    test_rel = config["files"]["test"][0]
    example_rel = (config["files"].get("example") or config["files"].get("exemplar"))[0]

    with tempfile.TemporaryDirectory(prefix="r06-t032-val-") as tmp:
        tmp_root = Path(tmp)
        tmp_bin = tmp_root / "bin"
        tmp_bin.mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "bin/validate_one_exercise", tmp_bin / "validate_one_exercise")

        tmp_ex = tmp_root / EXERCISE_REL
        shutil.copytree(EXERCISE_DIR, tmp_ex, symlinks=True)

        if impl_override is not None:
            shutil.copy2(impl_override, tmp_ex / example_rel)

        if empty_tests:
            test_path = tmp_ex / test_rel
            test_path.write_text(
                "#!/usr/bin/env bats\n\n# [[ $BATS_RUN_SKIPPED == \"true\" ]] || skip\n",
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
            "test_sha256": sha256_file(tmp_ex / test_rel),
            "normalized_test_lines": normalize_lines((tmp_ex / test_rel).read_text(encoding="utf-8")),
        }


def run_probe_maze(rows: int, cols: int, seed: int | None = None) -> dict[str, object]:
    """Run .meta/example.awk piped into test-maze.awk directly for one named case."""
    example_path = EXERCISE_DIR / ".meta/example.awk"
    verifier_path = EXERCISE_DIR / "test-maze.awk"
    gen_cmd = ["gawk", "--file", str(example_path), "--assign", f"Rows={rows}", "--assign", f"Cols={cols}"]
    if seed is not None:
        gen_cmd.extend(["--assign", f"Seed={seed}"])

    gen_proc = subprocess.run(gen_cmd, text=True, capture_output=True, check=False)
    if gen_proc.returncode != 0:
        raise RuntimeError(f"Generator failed ({rows}x{cols}): {gen_proc.stderr}")

    ver_proc = subprocess.run(
        ["gawk", "--file", str(verifier_path), "--assign", f"Rows={rows}", "--assign", f"Cols={cols}"],
        input=gen_proc.stdout,
        text=True,
        capture_output=True,
        check=False,
    )
    lines = gen_proc.stdout.splitlines()
    return {
        "rows": rows,
        "cols": cols,
        "seed": seed,
        "maze_dimensions": f"{len(lines)}x{len(lines[0]) if lines else 0}",
        "expected": "The maze is perfect.",
        "actual": ver_proc.stdout.strip(),
        "verifier_returncode": ver_proc.returncode,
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
    editor_rel = config["files"]["editor"][0]
    example_rel = (config["files"].get("example") or config["files"].get("exemplar"))[0]

    stub_path = EXERCISE_DIR / stub_rel
    test_path = EXERCISE_DIR / test_rel
    editor_path = EXERCISE_DIR / editor_rel
    example_path = EXERCISE_DIR / example_rel

    assert "Implement this solution" in stub_path.read_text(encoding="utf-8"), "Learner stub must stay unsolved"
    hashes_before = {
        stub_rel: sha256_file(stub_path),
        test_rel: sha256_file(test_path),
        editor_rel: sha256_file(editor_path),
        ".meta/config.json": sha256_file(EXERCISE_DIR / ".meta/config.json"),
    }

    # 1. Run reusable course check.
    course_res = subprocess.run(
        [sys.executable, str(COURSE_CHECK)],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert course_res.returncode == 0, f"Course check failed: {course_res.stderr}"

    # 2. Two independent fresh isolated validator runs.
    copy_a = run_validator_isolated()
    copy_b = run_validator_isolated()
    for label, run in (("copy_a", copy_a), ("copy_b", copy_b)):
        assert run["returncode"] == 0, f"{label} failed: {run['stderr']}"
        assert run["planned"] > 0 and run["passed_count"] == run["planned"], f"{label} incomplete pass"
        assert not run["not_ok_cases"], f"{label} had failing cases"
        for case_name in NAMED_CASES:
            assert case_name in run["ok_cases"], f"{label} missing named case {case_name!r}"

    committed_norm = normalize_lines(test_path.read_text(encoding="utf-8"))
    assert copy_a["normalized_test_lines"] == committed_norm
    assert copy_b["normalized_test_lines"] == committed_norm
    assert copy_a["ok_cases"] == copy_b["ok_cases"]

    # 3. Verify named cases directly via gawk + test-maze.awk.
    named_probes = [
        {"case": "the smallest square maze is perfect", **run_probe_maze(5, 5)},
        {"case": "the small rectangular maze is perfect", **run_probe_maze(5, 10)},
        {"case": "the square maze is perfect", **run_probe_maze(10, 10)},
    ]
    for probe in named_probes:
        assert probe["verifier_returncode"] == 0
        assert probe["actual"] == probe["expected"]

    # 4. Negative guards: failing implementation and zero-test run.
    with tempfile.NamedTemporaryFile("w", suffix=".awk", delete=False) as bad_f:
        bad_f.write('BEGIN { print "Not a maze" }\n')
        bad_path = Path(bad_f.name)
    try:
        bad_run = run_validator_isolated(impl_override=bad_path)
    finally:
        bad_path.unlink(missing_ok=True)
    assert bad_run["returncode"] != 0, "Failing implementation must exit non-zero"

    zero_run = run_validator_isolated(empty_tests=True)
    assert zero_run["planned"] == 0, "Empty test file must yield 0 planned tests"

    # 5. Verify maintenance doc mentions required sources and anchor cases.
    doc_text = MAINT_DOC.read_text(encoding="utf-8")
    for required in (
        "test-mazy-mice.bats",
        "test-maze.awk",
        "bin/validate_one_exercise exercises/practice/mazy-mice",
        *NAMED_CASES,
    ):
        assert required in doc_text, f"Maintenance doc missing {required!r}"

    # 6. Confirm learner and exercise files untouched.
    hashes_after = {
        stub_rel: sha256_file(stub_path),
        test_rel: sha256_file(test_path),
        editor_rel: sha256_file(editor_path),
        ".meta/config.json": sha256_file(EXERCISE_DIR / ".meta/config.json"),
    }
    assert hashes_before == hashes_after, "Exercise files changed unexpectedly!"

    # 7. Save evidence artifacts.
    (WORK_DIR / "tool-versions.json").write_text(
        json.dumps(collect_tool_versions(), indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "validator-reference.tap").write_text(str(copy_a["stdout"]), encoding="utf-8")
    (WORK_DIR / "reproducibility.json").write_text(
        json.dumps(
            {
                "generator_mode": "hand-maintained (no .meta/template.j2 or .meta/tests.toml)",
                "committed_test_sha256": hashes_after[test_rel],
                "copy_a_test_sha256": copy_a["test_sha256"],
                "copy_b_test_sha256": copy_b["test_sha256"],
                "normalized_identical": True,
                "copy_a_cases": copy_a["ok_cases"],
                "copy_b_cases": copy_b["ok_cases"],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (WORK_DIR / "inputs-expected-actual.json").write_text(
        json.dumps(named_probes, indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "results.json").write_text(
        json.dumps(
            {
                "task": "R06-T032",
                "exercise": str(EXERCISE_REL),
                "resolved_paths": {
                    "solution": stub_rel,
                    "test": test_rel,
                    "example": example_rel,
                    "editor": editor_rel,
                },
                "course_check_output": course_res.stdout.strip(),
                "cases_passed": copy_a["passed_count"],
                "cases_planned": copy_a["planned"],
                "named_cases_verified": NAMED_CASES,
                "negative_guards": {
                    "failing_impl_exit_nonzero": bad_run["returncode"] != 0,
                    "zero_test_detected": zero_run["planned"] == 0,
                },
                "learner_stub_unsolved": True,
                "learner_hashes": hashes_after,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"R06-T032 OK: {copy_a['passed_count']}/{copy_a['planned']} Bats cases passed across "
        f"two fresh copies; 3/3 named cases & 2/2 negative guards verified."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
