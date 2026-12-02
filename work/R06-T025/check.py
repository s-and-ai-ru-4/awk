#!/usr/bin/env python3
"""Validate anagram behavior, verify measured inputs, then benchmark encode in-process."""
from pathlib import Path
from shutil import copytree, ignore_patterns
import json
import re
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent
EXERCISE = "exercises/practice/anagram"
REPETITIONS = 5
LOOP_COUNT = 5000
SIZES = (32, 128, 512)

NAMED_PROBES = [
    {
        "id": "dd40c4d2-3c8b-44e5-992a-f42b393ec373",
        "name": "no matches",
        "key": "diaper",
        "candidates": ["hello", "world", "zombies", "pants"],
        "expected": "",
    },
    {
        "id": "03eb9bbe-8906-4ea0-84fa-ffe711b52c8b",
        "name": "detects two anagrams",
        "key": "solemn",
        "candidates": ["lemons", "cherry", "melons"],
        "expected": "lemons\nmelons",
    },
    {
        "id": "a27558ee-9ba0-4552-96b1-ecf665b06556",
        "name": "does not detect anagram subsets",
        "key": "good",
        "candidates": ["dog", "goody"],
        "expected": "",
    },
]


def run_validator(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "bin/validate_one_exercise", EXERCISE],
        cwd=root,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def count_tests(output: str) -> int:
    matches = re.findall(r"(?m)^1\.\.(\d+)$", output)
    return max(map(int, matches), default=0)


def collect_tool_versions(root: Path) -> dict[str, str]:
    versions = {}
    for name, cmd in (
        ("gawk", ["gawk", "--version"]),
        ("bats", ["bats", "--version"]),
        ("bash", ["bash", "--version"]),
        ("jq", ["jq", "--version"]),
        ("python3", ["python3", "--version"]),
    ):
        proc = subprocess.run(cmd, cwd=root, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        if proc.returncode != 0:
            raise SystemExit(f"Required tool check failed for {name}: {proc.stdout}")
        versions[name] = proc.stdout.splitlines()[0].strip()
    return versions


def make_word(size: int) -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    return (alphabet * ((size + len(alphabet) - 1) // len(alphabet)))[:size]


def verify_encode_and_anagram(root: Path, example_script: Path, word: str) -> dict[str, object]:
    reversed_word = word[::-1]
    expected_encoded = "".join(sorted(word))
    encode_check = r'''
BEGIN {
    PROCINFO["sorted_in"] = "@val_str_asc"
    print encode(word)
}
function encode(word,    letters, i, encoded) {
    split(word, letters, "")
    for (i in letters)
        encoded = encoded letters[i]
    return encoded
}
'''
    proc_enc = subprocess.run(
        ["gawk", "-v", f"word={word}", encode_check],
        cwd=root,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc_enc.returncode != 0 or proc_enc.stdout.strip() != expected_encoded:
        raise SystemExit(f"encode correctness check failed for length={len(word)}: {proc_enc.stdout!r}")

    proc_ana = subprocess.run(
        ["gawk", "-v", f"key={word}", "-f", str(example_script)],
        cwd=root,
        input=f"{word}\n{reversed_word}\n{word[:-1]}\n",
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc_ana.returncode != 0 or proc_ana.stdout.strip() != reversed_word:
        raise SystemExit(f"anagram correctness check failed for length={len(word)}: {proc_ana.stdout!r}")

    return {
        "length": len(word),
        "input_key": word,
        "expected_encoded": expected_encoded,
        "actual_encoded": proc_enc.stdout.strip(),
        "anagram_probe_actual": proc_ana.stdout.strip(),
        "split_entries": len(word),
        "loop_iterations": len(word),
    }


def benchmark(root: Path, word: str) -> float:
    program = r'''
BEGIN {
    PROCINFO["sorted_in"] = "@val_str_asc"
    start = gettimeofday()
    for (r = 0; r < loops; r++)
        result = encode(word)
    printf "%.6f\n", gettimeofday() - start
}
function encode(word,    letters, i, encoded) {
    split(word, letters, "")
    for (i in letters)
        encoded = encoded letters[i]
    return encoded
}
'''
    run = subprocess.run(
        ["gawk", "-l", "time", "-v", f"word={word}", "-v", f"loops={LOOP_COUNT}", program],
        cwd=root,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if run.returncode != 0:
        raise SystemExit(f"gawk benchmark failed: {run.stderr}")
    return float(run.stdout.strip())


def main() -> None:
    config = json.loads((ROOT / EXERCISE / ".meta" / "config.json").read_text())
    example_rel = config["files"]["example"][0]
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    for rel in (example_rel, solution_rel, test_rel):
        if not (ROOT / EXERCISE / rel).is_file():
            raise SystemExit(f"Missing configured exercise file: {rel}")

    stub_text = (ROOT / EXERCISE / solution_rel).read_text()
    if "Implement this solution" not in stub_text:
        raise SystemExit(f"Learner stub {solution_rel} appears modified; expected unsolved stub.")
    stub_run = subprocess.run(
        ["gawk", "-v", "key=solemn", "-f", str(ROOT / EXERCISE / solution_rel)],
        cwd=ROOT,
        input="lemons\n",
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if stub_run.returncode == 0:
        raise SystemExit("Learner stub unexpectedly succeeded; expected unsolved stub to fail.")

    tool_versions = collect_tool_versions(ROOT)

    with tempfile.TemporaryDirectory(prefix="anagram-benchmark-") as temp:
        scratch = Path(temp) / "repo"
        copytree(ROOT, scratch, ignore=ignore_patterns(".git", "__pycache__", "work"))
        example_script = scratch / EXERCISE / example_rel

        checked = run_validator(scratch)
        print("=== correctness suite ===")
        print(checked.stdout)
        test_count = count_tests(checked.stdout)
        if checked.returncode != 0 or test_count == 0:
            raise SystemExit("Correctness suite failed or reported zero tests.")

        probe_records = []
        for probe in NAMED_PROBES:
            proc = subprocess.run(
                ["gawk", "-v", f"key={probe['key']}", "-f", str(example_script)],
                cwd=scratch,
                input="\n".join(probe["candidates"]) + "\n",
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            actual = proc.stdout.strip()
            if proc.returncode != 0 or actual != probe["expected"]:
                raise SystemExit(f"Named probe {probe['name']!r} failed: expected {probe['expected']!r}, got {actual!r}")
            probe_records.append({
                "id": probe["id"],
                "name": probe["name"],
                "key": probe["key"],
                "candidates": probe["candidates"],
                "expected": probe["expected"],
                "actual": actual,
                "returncode": proc.returncode,
            })

        verified_inputs = []
        timings = []
        print(f"=== encode timing: seconds for {LOOP_COUNT} calls per repetition ===")
        for size in SIZES:
            word = make_word(size)
            verified_inputs.append(verify_encode_and_anagram(scratch, example_script, word))
            samples = [benchmark(scratch, word) for _ in range(REPETITIONS)]
            median_sec = round(statistics.median(samples), 6)
            print(f"length={size}: samples={samples}; median={median_sec:.6f} s")
            timings.append({
                "length": size,
                "repetitions": REPETITIONS,
                "calls_per_repetition": LOOP_COUNT,
                "split_entries": size,
                "loop_iterations": size,
                "samples_seconds": samples,
                "median_seconds": median_sec,
                "us_per_call_median": round((median_sec / LOOP_COUNT) * 1_000_000, 3),
            })
        print("Timing uses gawk gettimeofday() inside one gawk process; process startup is excluded.")

    (WORK_DIR / "validator-reference.tap").write_text(checked.stdout)
    (WORK_DIR / "tool-versions.json").write_text(json.dumps(tool_versions, indent=2) + "\n")
    (WORK_DIR / "inputs-expected-actual.json").write_text(json.dumps({
        "named_probes": probe_records,
        "measured_inputs_verified": verified_inputs,
    }, indent=2) + "\n")
    (WORK_DIR / "timings.json").write_text(json.dumps({
        "timer": "gawk -l time gettimeofday()",
        "excludes_process_startup": True,
        "repetitions": REPETITIONS,
        "calls_per_repetition": LOOP_COUNT,
        "measurements": timings,
    }, indent=2) + "\n")
    (WORK_DIR / "results.json").write_text(json.dumps({
        "task": "R06-T025",
        "exercise": EXERCISE,
        "resolved_paths": {
            "example": example_rel,
            "solution": solution_rel,
            "test": test_rel,
        },
        "stub_unsolved": True,
        "validator_returncode": checked.returncode,
        "validator_test_count": test_count,
        "sizes_measured": list(SIZES),
        "status": "PASS",
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
