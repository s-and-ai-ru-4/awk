import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/luhn")
WORK_DIR = REPO_ROOT / "work" / "R06-T047"
REQUIRED_CASES = {
    "single digit strings can not be valid",
    "a single zero is invalid",
    "a simple valid SIN that remains valid if reversed",
}
EXPECTED_MICRO_OUTPUT = ["16 7", "0"]
REFERENCE_CASES = [
    {"name": "single digit strings can not be valid", "input": "1\n", "expected": "false"},
    {"name": "a single zero is invalid", "input": "0\n", "expected": "false"},
    {
        "name": "a simple valid SIN that remains valid if reversed",
        "input": "059\n",
        "expected": "true",
    },
]


def version(command, env):
    result = subprocess.run(
        command, env=env, capture_output=True, text=True, check=True
    )
    return (result.stdout or result.stderr).strip().splitlines()[0]


def validate_reference(config_paths, reference, env):
    with tempfile.TemporaryDirectory(prefix="r06-t047-") as temp_dir:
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
    for case in REFERENCE_CASES:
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
    config_path = REPO_ROOT / EXERCISE_REL / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files = config["files"]
    config_paths = {
        "solution": files["solution"][0],
        "test": files["test"][0],
        "example": files["example"][0],
    }
    stub = REPO_ROOT / EXERCISE_REL / config_paths["solution"]
    stub_hash_before = hashlib.sha256(stub.read_bytes()).hexdigest()
    reference = REPO_ROOT / EXERCISE_REL / config_paths["example"]
    micro_example = WORK_DIR / "micro-example.awk"
    hint = (REPO_ROOT / EXERCISE_REL / ".docs" / "hints.md").read_text(
        encoding="utf-8"
    )
    source = micro_example.read_text(encoding="utf-8").strip()
    if source not in hint:
        raise AssertionError("Published hint does not contain the checked example")
    expected_text = "```text\n" + "\n".join(EXPECTED_MICRO_OUTPUT) + "\n```"
    if expected_text not in hint:
        raise AssertionError("Published hint output differs from checker expectation")

    env = os.environ.copy()
    env["LC_ALL"] = "C"
    homebrew_bin = Path("/opt/homebrew/bin")
    if homebrew_bin.is_dir():
        env["PATH"] = f"{homebrew_bin}:{env.get('PATH', '')}"
    validation_exit, test_names = validate_reference(config_paths, reference, env)
    case_results = run_named_examples(reference, env)

    micro_result = subprocess.run(
        ["gawk", "-f", str(micro_example)],
        env=env,
        capture_output=True,
        text=True,
    )
    if micro_result.returncode:
        raise RuntimeError(f"Micro-example exited {micro_result.returncode}")
    actual_output = micro_result.stdout.rstrip("\n").splitlines()
    if actual_output != EXPECTED_MICRO_OUTPUT:
        raise AssertionError(
            f"Micro-example expected {EXPECTED_MICRO_OUTPUT}, got {actual_output}"
        )
    stub_hash_after = hashlib.sha256(stub.read_bytes()).hexdigest()
    if stub_hash_before != stub_hash_after:
        raise AssertionError("Learner solution changed during the checks")

    report = {
        "task": "R06-T047",
        "exercise": str(EXERCISE_REL),
        "resolved_paths": config_paths,
        "validator_exit_code": validation_exit,
        "executed_bats_cases": len(test_names),
        "passed_case_names": test_names,
        "case_results": case_results,
        "micro_example": {
            "input_program": source,
            "expected_output": EXPECTED_MICRO_OUTPUT,
            "actual_output": actual_output,
        },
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
        f"PASS: {len(test_names)} Bats cases and both micro-example outputs; "
        f"evidence: {report_path.relative_to(REPO_ROOT)}"
    )


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
