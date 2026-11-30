import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/space-age")
WORK_DIR = REPO_ROOT / "work" / "R06-T045"

TEST_CASES = [
    {"name": "age on Earth", "input": "Earth 1000000000\n", "expected": "31.69", "ops": 13},
    {"name": "age on Mercury", "input": "Mercury 2134835688\n", "expected": "280.88", "ops": 13},
    {"name": "age on Venus", "input": "Venus 189839836\n", "expected": "9.78", "ops": 13},
]
REPETITIONS = 5


def get_tool_version(cmd, env):
    try:
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
        return (res.stdout or res.stderr).strip().splitlines()[0]
    except Exception as exc:
        return f"unavailable ({exc})"


def main():
    config_path = REPO_ROOT / EXERCISE_REL / ".meta" / "config.json"
    with config_path.open("r", encoding="utf-8") as f:
        config = json.load(f)

    files_cfg = config["files"]
    solution_rel = files_cfg["solution"][0]
    test_rel = files_cfg["test"][0]
    example_rel = files_cfg["example"][0]

    learner_stub_path = REPO_ROOT / EXERCISE_REL / solution_rel
    stub_before = learner_stub_path.read_text(encoding="utf-8")

    env = os.environ.copy()
    env["LC_ALL"] = "C"
    if "/opt/homebrew/bin" not in env.get("PATH", ""):
        env["PATH"] = "/opt/homebrew/bin:" + env.get("PATH", "")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_repo = Path(tmpdir) / "awk"
        shutil.copytree(REPO_ROOT, tmp_repo, symlinks=True)

        tmp_ex_dir = tmp_repo / EXERCISE_REL
        tmp_solution = tmp_ex_dir / solution_rel
        tmp_example = tmp_ex_dir / example_rel

        shutil.copy2(tmp_example, tmp_solution)

        val_proc = subprocess.run(
            ["bin/validate_one_exercise", str(EXERCISE_REL)],
            cwd=tmp_repo,
            env=env,
            capture_output=True,
            text=True,
        )

        combined_output = val_proc.stdout + "\n" + val_proc.stderr
        if val_proc.returncode != 0:
            print("Validator failed:", combined_output, file=sys.stderr)
            sys.exit(1)

        tap_matches = re.findall(r"^ok\s+(\d+)\s+(.+)$", combined_output, flags=re.MULTILINE)
        executed_count = len(tap_matches)
        if executed_count == 0:
            print("Zero Bats tests executed!", file=sys.stderr)
            sys.exit(1)

        passed_names = {name.strip() for _, name in tap_matches}
        required_names = {"age on Earth", "age on Mercury", "age on Venus"}
        missing = required_names - passed_names
        if missing:
            print(f"Missing required passing test cases: {missing}", file=sys.stderr)
            sys.exit(1)

        startup_times_ms = []
        for _ in range(REPETITIONS):
            t0 = time.perf_counter()
            p = subprocess.run(["gawk", "BEGIN {}"], env=env, capture_output=True, text=True)
            t1 = time.perf_counter()
            if p.returncode != 0:
                sys.exit(1)
            startup_times_ms.append((t1 - t0) * 1000.0)

        median_startup_ms = statistics.median(startup_times_ms)

        measurements = []
        for case in TEST_CASES:
            timings_ms = []
            actual_out = ""
            for _ in range(REPETITIONS):
                t0 = time.perf_counter()
                proc = subprocess.run(
                    ["gawk", "-f", str(tmp_solution)],
                    input=case["input"],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                t1 = time.perf_counter()

                if proc.returncode != 0:
                    print(f"Non-zero exit for {case['name']}: {proc.stderr}", file=sys.stderr)
                    sys.exit(1)

                actual_out = proc.stdout.strip()
                if actual_out != case["expected"]:
                    print(
                        f"Assertion failed for {case['name']}: expected {case['expected']!r}, got {actual_out!r}",
                        file=sys.stderr,
                    )
                    sys.exit(1)

                timings_ms.append((t1 - t0) * 1000.0)

            median_ms = statistics.median(timings_ms)
            measurements.append(
                {
                    "case": case["name"],
                    "input": case["input"].strip(),
                    "expected": case["expected"],
                    "actual": actual_out,
                    "executed_awk_ops": case["ops"],
                    "repetitions": REPETITIONS,
                    "timings_ms": [round(x, 4) for x in timings_ms],
                    "median_total_ms": round(median_ms, 4),
                    "estimated_net_over_empty_gawk_ms": round(max(0.0, median_ms - median_startup_ms), 4),
                }
            )

    if stub_before != learner_stub_path.read_text(encoding="utf-8"):
        print("ERROR: Learner solution stub was modified!", file=sys.stderr)
        sys.exit(1)

    report = {
        "task": "R06-T045",
        "exercise": str(EXERCISE_REL),
        "resolved_paths": {
            "solution": solution_rel,
            "test": test_rel,
            "example": example_rel,
        },
        "validator_exit_code": val_proc.returncode,
        "executed_bats_tests": executed_count,
        "passed_test_names": sorted(passed_names),
        "tool_versions": {
            "gawk": get_tool_version(["gawk", "--version"], env),
            "bats": get_tool_version(["bats", "--version"], env),
            "bash": get_tool_version(["bash", "--version"], env),
            "python3": get_tool_version(["python3", "--version"], env),
            "jq": get_tool_version(["jq", "--version"], env),
        },
        "baseline_empty_gawk_median_ms": round(median_startup_ms, 4),
        "measurements": measurements,
    }

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    out_file = WORK_DIR / "results.json"
    out_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"SUCCESS: {executed_count} Bats tests passed. Results saved to {out_file.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
