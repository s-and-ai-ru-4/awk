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
EXERCISE_REL = Path("exercises/practice/word-count")
WORK_DIR = REPO_ROOT / "work" / "R06-T046"
CASES = [
    {"name": "count one word", "input": "word\n", "expected": {"word": 1}},
    {
        "name": "count one of each word",
        "input": "one of each\n",
        "expected": {"one": 1, "of": 1, "each": 1},
    },
    {
        "name": "multiple occurrences of a word",
        "input": "one fish two fish red fish blue fish\n",
        "expected": {"one": 1, "fish": 4, "two": 1, "red": 1, "blue": 1},
    },
]


def version(command, env):
    result = subprocess.run(
        command, env=env, capture_output=True, text=True, check=True
    )
    return (result.stdout or result.stderr).strip().splitlines()[0]


def count_tests(output, required_names):
    passed = re.findall(r"^ok\s+\d+\s+(.+?)\s*$", output, flags=re.MULTILINE)
    if not passed:
        raise RuntimeError("Validator completed without executing any Bats tests")
    missing = required_names - set(passed)
    if missing:
        raise RuntimeError(f"Missing required passing Bats cases: {sorted(missing)}")
    return passed


def run_validator(implementation, config_paths, env, label):
    with tempfile.TemporaryDirectory(prefix=f"r06-t046-{label}-") as temp_dir:
        temp_root = Path(temp_dir)
        temp_exercise = temp_root / EXERCISE_REL
        temp_exercise.parent.mkdir(parents=True)
        shutil.copytree(REPO_ROOT / EXERCISE_REL, temp_exercise)
        (temp_root / "bin").mkdir()
        shutil.copy2(REPO_ROOT / "bin" / "validate_one_exercise",
                     temp_root / "bin" / "validate_one_exercise")
        temp_solution = temp_exercise / config_paths["solution"]
        shutil.copy2(implementation, temp_solution)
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
                f"{label} validator exited {result.returncode}:\n{output}"
            )
        names = count_tests(output, {case["name"] for case in CASES})
        return result.returncode, names


def parse_word_counts(output):
    counts = {}
    for line in output.splitlines():
        word, separator, count = line.partition(": ")
        if not separator or word in counts:
            raise AssertionError(f"Unexpected word-count output line: {line!r}")
        counts[word] = int(count)
    return counts


def run_cases(implementation, env, label):
    results = []
    for case in CASES:
        result = subprocess.run(
            ["gawk", "-f", str(implementation)],
            input=case["input"],
            env=env,
            capture_output=True,
            text=True,
        )
        if result.returncode:
            raise RuntimeError(f"{label} failed for {case['name']}: {result.stderr}")
        actual = parse_word_counts(result.stdout)
        if actual != case["expected"]:
            raise AssertionError(
                f"{label} mismatch for {case['name']}: "
                f"expected {case['expected']}, got {actual}"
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
    alternate = WORK_DIR / "alternate.awk"
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    homebrew_bin = Path("/opt/homebrew/bin")
    if homebrew_bin.is_dir():
        env["PATH"] = f"{homebrew_bin}:{env.get('PATH', '')}"

    reference_validation = run_validator(
        reference, config_paths, env, "reference"
    )
    alternate_validation = run_validator(
        alternate, config_paths, env, "alternate"
    )
    reference_cases = run_cases(reference, env, "reference")
    alternate_cases = run_cases(alternate, env, "alternate")
    stub_hash_after = hashlib.sha256(stub.read_bytes()).hexdigest()
    if stub_hash_before != stub_hash_after:
        raise AssertionError("Learner solution changed during the checks")

    report = {
        "task": "R06-T046",
        "exercise": str(EXERCISE_REL),
        "resolved_paths": config_paths,
        "validation": {
            "reference_exit_code": reference_validation[0],
            "reference_executed_cases": len(reference_validation[1]),
            "reference_case_names": reference_validation[1],
            "alternate_exit_code": alternate_validation[0],
            "alternate_executed_cases": len(alternate_validation[1]),
            "alternate_case_names": alternate_validation[1],
        },
        "case_results": {
            "reference": reference_cases,
            "alternate": alternate_cases,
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
        f"PASS: reference and alternate each passed "
        f"{len(reference_validation[1])} Bats cases; evidence: "
        f"{report_path.relative_to(REPO_ROOT)}"
    )


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
