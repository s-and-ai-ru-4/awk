import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/poker")
WORK_DIR = REPO_ROOT / "work" / "R06-T048"
TOOL_PATH = REPO_ROOT / "tools" / "course_checks" / "r06-t048.py"
REQUIRED_CASES = {
    "single hand always wins",
    "highest card out of all hands wins",
    "a tie has multiple winners",
}
NAMED_CASES = [
    {
        "name": "single hand always wins",
        "input": "4S 5S 7H 8D JC\n",
        "expected": "4S 5S 7H 8D JC",
    },
    {
        "name": "highest card out of all hands wins",
        "input": (
            "4D 5S 6S 8D 3C\n"
            "2S 4C 7S 9H 10H\n"
            "3S 4S 5D 6H JH\n"
        ),
        "expected": "3S 4S 5D 6H JH",
    },
    {
        "name": "a tie has multiple winners",
        "input": (
            "4D 5S 6S 8D 3C\n"
            "2S 4C 7S 9H 10H\n"
            "3S 4S 5D 6H JH\n"
            "3H 4H 5C 6C JD\n"
        ),
        "expected": "3S 4S 5D 6H JH\n3H 4H 5C 6C JD",
    },
]


def version(command, env):
    result = subprocess.run(
        command, env=env, capture_output=True, text=True, check=True
    )
    return (result.stdout or result.stderr).strip().splitlines()[0]


def load_metadata_checker():
    spec = importlib.util.spec_from_file_location("r06_t048", TOOL_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load metadata checker: {TOOL_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_fixture_files(config, root):
    for paths in config["files"].values():
        for value in paths:
            target = root / value
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture\n", encoding="utf-8")


def expect_fixture_failure(checker, config, label, mutate, reason):
    fixture = copy.deepcopy(config)
    with tempfile.TemporaryDirectory(prefix=f"r06-t048-{label}-") as temp_dir:
        root = Path(temp_dir)
        make_fixture_files(fixture, root)
        mutate(fixture)
        try:
            checker.validate_files(fixture, root)
        except ValueError as exc:
            message = str(exc)
            if reason not in message:
                raise AssertionError(
                    f"{label} failed for the wrong reason: {message}"
                ) from exc
            return {"fixture": label, "expected_error": reason, "actual_error": message}
        raise AssertionError(f"{label} fixture unexpectedly passed")


def run_validator(config_paths, reference, env):
    with tempfile.TemporaryDirectory(prefix="r06-t048-poker-") as temp_dir:
        temp_root = Path(temp_dir)
        temp_exercise = temp_root / EXERCISE_REL
        temp_exercise.parent.mkdir(parents=True)
        shutil.copytree(REPO_ROOT / EXERCISE_REL, temp_exercise)
        (temp_root / "bin").mkdir()
        shutil.copy2(
            REPO_ROOT / "bin" / "validate_one_exercise",
            temp_root / "bin" / "validate_one_exercise",
        )
        shutil.copy2(reference, temp_exercise / config_paths["solution"])
        result = subprocess.run(
            ["bin/validate_one_exercise", str(EXERCISE_REL)],
            cwd=temp_root,
            env=env,
            capture_output=True,
            text=True,
        )
        output = result.stdout + "\n" + result.stderr
        if result.returncode:
            raise RuntimeError(
                f"Reference validator exited {result.returncode}:\n{output}"
            )
        names = re.findall(r"^ok\s+\d+\s+(.+?)\s*$", output, flags=re.MULTILINE)
        if not names:
            raise RuntimeError("Validator completed without executing Bats tests")
        missing = REQUIRED_CASES - set(names)
        if missing:
            raise RuntimeError(f"Missing required passing cases: {sorted(missing)}")
        return result.returncode, names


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
        actual = result.stdout.rstrip("\n")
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
    exercise_root = REPO_ROOT / EXERCISE_REL
    config_path = exercise_root / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    checker = load_metadata_checker()
    resolved = checker.validate_files(config, exercise_root)

    cli_check = subprocess.run(
        [sys.executable, str(TOOL_PATH)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    if cli_check.returncode:
        raise RuntimeError(
            f"Metadata checker exited {cli_check.returncode}:\n"
            f"{cli_check.stdout}\n{cli_check.stderr}"
        )
    cli_report = json.loads(cli_check.stdout)
    if cli_report["resolved_files"] != resolved:
        raise AssertionError("CLI and in-process metadata resolutions differ")

    fixture_results = [
        expect_fixture_failure(
            checker,
            config,
            "missing-reference",
            lambda fixture: fixture["files"].update(
                example=[".meta/missing-example.awk"]
            ),
            "example file does not exist",
        ),
        expect_fixture_failure(
            checker,
            config,
            "missing-test",
            lambda fixture: fixture["files"].update(
                test=["missing-test-poker.bats"]
            ),
            "test file does not exist",
        ),
        expect_fixture_failure(
            checker,
            config,
            "outside-exercise",
            lambda fixture: fixture["files"].update(
                example=["../outside-example.awk"]
            ),
            "path escapes exercise root",
        ),
    ]

    config_paths = {
        role: paths[0] for role, paths in resolved.items() if role in ("solution", "test", "example")
    }
    stub = exercise_root / config_paths["solution"]
    stub_hash_before = hashlib.sha256(stub.read_bytes()).hexdigest()
    reference = exercise_root / config_paths["example"]
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    homebrew_bin = Path("/opt/homebrew/bin")
    if homebrew_bin.is_dir():
        env["PATH"] = f"{homebrew_bin}:{env.get('PATH', '')}"
    validation_exit, test_names = run_validator(config_paths, reference, env)
    case_results = run_named_examples(reference, env)
    stub_hash_after = hashlib.sha256(stub.read_bytes()).hexdigest()
    if stub_hash_before != stub_hash_after:
        raise AssertionError("Learner solution changed during the checks")

    report = {
        "task": "R06-T048",
        "exercise": str(EXERCISE_REL),
        "resolved_paths": resolved,
        "validator_exit_code": validation_exit,
        "executed_bats_cases": len(test_names),
        "passed_case_names": test_names,
        "named_case_results": case_results,
        "invalid_metadata_fixtures": fixture_results,
        "learner_stub_sha256": stub_hash_after,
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
        f"PASS: metadata and 3 invalid fixtures; {len(test_names)} Bats cases; "
        f"evidence: {report_path.relative_to(REPO_ROOT)}"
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
