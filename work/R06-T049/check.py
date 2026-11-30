import copy
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/yacht")
WORK_DIR = REPO_ROOT / "work" / "R06-T049"
TOOL_PATH = REPO_ROOT / "tools" / "course_checks" / "r06-t049.py"
NAMED_CASES = [
    {"name": "Yacht", "input": "5,5,5,5,5,yacht\n", "expected": "50"},
    {"name": "Not Yacht", "input": "1,3,3,2,5,yacht\n", "expected": "0"},
    {"name": "Ones", "input": "1,1,1,3,5,ones\n", "expected": "3"},
]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def version(command, env):
    result = subprocess.run(
        command, env=env, capture_output=True, text=True, check=True
    )
    return (result.stdout or result.stderr).strip().splitlines()[0]


def load_runner():
    spec = importlib.util.spec_from_file_location("r06_t049", TOOL_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load yacht runner: {TOOL_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_fixture_repo(root):
    fixture_root = root / "repo"
    exercise_root = fixture_root / EXERCISE_REL
    exercise_root.parent.mkdir(parents=True)
    shutil.copytree(REPO_ROOT / EXERCISE_REL, exercise_root)
    (fixture_root / "bin").mkdir()
    shutil.copy2(
        REPO_ROOT / "bin" / "validate_one_exercise",
        fixture_root / "bin" / "validate_one_exercise",
    )
    return fixture_root


def run_expected_failure(runner, label, test_file_contents=None, bad_reference=False):
    with tempfile.TemporaryDirectory(prefix=f"r06-t049-{label}-") as temp_dir:
        fixture_root = make_fixture_repo(Path(temp_dir))
        exercise_root, paths = runner.configured_paths(fixture_root)
        stub = exercise_root / paths["solution"]
        stub_hash_before = sha256(stub)
        if bad_reference:
            (exercise_root / paths["example"]).write_text(
                'BEGIN { print 0 }\n', encoding="utf-8"
            )
        if test_file_contents is not None:
            (exercise_root / paths["test"]).write_text(
                test_file_contents, encoding="utf-8"
            )
        result = subprocess.run(
            [
                sys.executable,
                str(TOOL_PATH),
                "--repo-root",
                str(fixture_root),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            raise AssertionError(f"{label} scenario unexpectedly passed")
        error = result.stderr.strip()
        expected_error = (
            "Validator exited 1" if bad_reference else "Zero executed Bats tests"
        )
        if expected_error not in error:
            raise AssertionError(
                f"{label} had the wrong failure: {error}"
            )
        stub_hash_after = sha256(stub)
        if stub_hash_before != stub_hash_after:
            raise AssertionError(f"Learner stub changed during {label} scenario")
        return {
            "scenario": label,
            "expected_to_fail": True,
            "exit_code": result.returncode,
            "failure": error,
            "learner_stub_unchanged": True,
        }


def run_named_examples(reference, env):
    results = []
    for case in NAMED_CASES:
        result = subprocess.run(
            ["gawk", "-f", str(reference)],
            input=case["input"],
            env=env,
            capture_output=True,
            text=True,
        )
        if result.returncode:
            raise RuntimeError(
                f"{case['name']} exited {result.returncode}: {result.stderr}"
            )
        actual = result.stdout.strip()
        if actual != case["expected"]:
            raise AssertionError(
                f"{case['name']}: expected {case['expected']!r}, got {actual!r}"
            )
        results.append(
            {
                "name": case["name"],
                "input": case["input"].rstrip("\n"),
                "expected": case["expected"],
                "actual": actual,
            }
        )
    return results


def main():
    runner = load_runner()
    real_run = subprocess.run(
        [sys.executable, str(TOOL_PATH)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    if real_run.returncode:
        raise RuntimeError(
            f"Real runner exited {real_run.returncode}:\n"
            f"{real_run.stdout}\n{real_run.stderr}"
        )
    success_report = json.loads(real_run.stdout)
    if success_report["executed_cases"] <= 0:
        raise AssertionError("Real runner reported no executed cases")
    if not {"Yacht", "Not Yacht", "Ones"}.issubset(
        success_report["executed_case_names"]
    ):
        raise AssertionError("Real runner omitted a required named case")

    exercise_root, paths = runner.configured_paths(REPO_ROOT)
    stub = exercise_root / paths["solution"]
    initial_stub_hash = sha256(stub)
    reference = exercise_root / paths["example"]
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    homebrew_bin = Path("/opt/homebrew/bin")
    if homebrew_bin.is_dir():
        env["PATH"] = f"{homebrew_bin}:{env.get('PATH', '')}"
    named_results = run_named_examples(reference, env)

    failing_reference = run_expected_failure(
        runner, "failing-reference", bad_reference=True
    )
    empty_selection = run_expected_failure(
        runner,
        "empty-selection",
        test_file_contents=(
            "#!/usr/bin/env bats\n"
            "# [[ $BATS_RUN_SKIPPED == \"true\" ]] || skip\n"
            "@test \"deliberately excluded\" {\n"
            "    skip \"empty selection fixture\"\n"
            "}\n"
        ),
    )
    final_stub_hash = sha256(stub)
    if initial_stub_hash != final_stub_hash:
        raise AssertionError("Learner solution changed during the complete check")

    report = {
        "task": "R06-T049",
        "exercise": str(EXERCISE_REL),
        "resolved_paths": paths,
        "success_scenario": success_report,
        "named_case_results": named_results,
        "failure_scenarios": [failing_reference, empty_selection],
        "learner_stub_sha256_before_and_after": {
            "before": initial_stub_hash,
            "after": final_stub_hash,
        },
        "temporary_files_cleaned": True,
        "tool_versions": {
            "gawk": version(["gawk", "--version"], env),
            "bats": version(["bats", "--version"], env),
            "bash": version(["bash", "--version"], env),
            "jq": version(["jq", "--version"], env),
            "python": version([sys.executable, "--version"], env),
        },
    }
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    report_path = WORK_DIR / "results.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"PASS: runner counted {success_report['executed_cases']} cases; "
        "failure and zero-test runs rejected; evidence: "
        f"{report_path.relative_to(REPO_ROOT)}"
    )


if __name__ == "__main__":
    try:
        main()
    except (
        AssertionError,
        OSError,
        RuntimeError,
        subprocess.CalledProcessError,
        json.JSONDecodeError,
    ) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
