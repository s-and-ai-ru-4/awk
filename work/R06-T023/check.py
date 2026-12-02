#!/usr/bin/env python3
"""Prove that the existing OCR zero test rejects a behavioral reference mutant."""
from pathlib import Path
from shutil import copytree, ignore_patterns
import json
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent
EXERCISE = "exercises/practice/ocr-numbers"
OLD = 'digit[" _ | ||_|"] = "0"'
MUTANT = 'digit[" _ | ||_|"] = "9"'

NAMED_PROBES = [
    {
        "id": "5ee54e1a-b554-4bf3-a056-9a7976c3f7e8",
        "name": "Recognizes 0",
        "input": " _ \n| |\n|_|\n   \n",
        "expected": "0",
    },
    {
        "id": "027ada25-17fd-4d78-aee6-35a19623639d",
        "name": "Recognizes 1",
        "input": "   \n  |\n  |\n   \n",
        "expected": "1",
    },
    {
        "id": "3cce2dbd-01d9-4f94-8fae-419a822e89bb",
        "name": "Unreadable but correctly sized inputs return ?",
        "input": "   \n  _\n  |\n   \n",
        "expected": "?",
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


def run_gawk(root: Path, script: Path, stdin_text: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gawk", "-f", str(script)],
        cwd=root,
        input=stdin_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def test_count(output: str) -> int:
    counts = [int(value) for value in re.findall(r"(?m)^1\.\.(\d+)$", output)]
    return max(counts, default=0)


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


def main() -> None:
    config_path = ROOT / EXERCISE / ".meta" / "config.json"
    config = json.loads(config_path.read_text())
    example_rel = config["files"]["example"][0]
    solution_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]

    for rel in (example_rel, solution_rel, test_rel):
        if not (ROOT / EXERCISE / rel).is_file():
            raise SystemExit(f"Missing configured exercise file: {rel}")

    stub_text = (ROOT / EXERCISE / solution_rel).read_text()
    if "Implement this solution" not in stub_text:
        raise SystemExit(f"Learner stub {solution_rel} appears modified; expected unsolved stub.")
    stub_run = run_gawk(ROOT, ROOT / EXERCISE / solution_rel, " _ \n| |\n|_|\n   \n")
    if stub_run.returncode == 0:
        raise SystemExit("Learner stub unexpectedly succeeded; expected unsolved stub to fail.")

    tool_versions = collect_tool_versions(ROOT)

    with tempfile.TemporaryDirectory(prefix="ocr-mutation-") as temp:
        scratch = Path(temp) / "repo"
        copytree(ROOT, scratch, ignore=ignore_patterns(".git", "__pycache__", "work"))

        reference = scratch / EXERCISE / example_rel
        baseline = run_validator(scratch)
        print("=== canonical reference ===")
        print(baseline.stdout)
        baseline_count = test_count(baseline.stdout)
        if baseline.returncode != 0:
            raise SystemExit("Canonical reference did not pass; mutant result is inconclusive.")
        if baseline_count == 0:
            raise SystemExit("Validator reported zero Bats tests.")
        for case in NAMED_PROBES:
            if f"ok " not in baseline.stdout or case["name"] not in baseline.stdout:
                raise SystemExit(f"Named case missing from baseline output: {case['name']}")

        source = reference.read_text()
        if source.count(OLD) != 1:
            raise SystemExit("Expected exactly one zero mapping to mutate.")

        original_probe_results = []
        for probe in NAMED_PROBES:
            proc = run_gawk(scratch, reference, probe["input"])
            actual = proc.stdout.strip()
            if proc.returncode != 0 or actual != probe["expected"]:
                raise SystemExit(f"Original reference failed probe {probe['name']}: got {actual!r}")
            original_probe_results.append({
                "id": probe["id"],
                "name": probe["name"],
                "input": probe["input"],
                "expected": probe["expected"],
                "original_actual": actual,
                "original_returncode": proc.returncode,
            })

        reference.write_text(source.replace(OLD, MUTANT, 1))

        mutated = run_validator(scratch)
        print("=== mutated reference ===")
        print(mutated.stdout)
        mutated_count = test_count(mutated.stdout)
        if mutated.returncode == 0:
            raise SystemExit("Mutant survived: the existing tests did not reject it.")
        if "not ok 1 Recognizes 0" not in mutated.stdout:
            raise SystemExit("Expected 'Recognizes 0' to fail against the mutant.")

        probe_records = []
        for record in original_probe_results:
            proc = run_gawk(scratch, reference, record["input"])
            mutant_actual = proc.stdout.strip()
            record["mutant_actual"] = mutant_actual
            record["mutant_returncode"] = proc.returncode
            probe_records.append(record)

        if probe_records[0]["mutant_actual"] != "9":
            raise SystemExit(f"Expected mutant on Recognizes 0 to produce '9', got {probe_records[0]['mutant_actual']!r}")

    (WORK_DIR / "validator-reference.tap").write_text(baseline.stdout)
    (WORK_DIR / "validator-mutant.tap").write_text(mutated.stdout)
    (WORK_DIR / "tool-versions.json").write_text(json.dumps(tool_versions, indent=2) + "\n")
    (WORK_DIR / "inputs-expected-actual.json").write_text(json.dumps({
        "exercise": EXERCISE,
        "mutant": {"old": OLD, "new": MUTANT},
        "probes": probe_records,
    }, indent=2) + "\n")
    (WORK_DIR / "results.json").write_text(json.dumps({
        "task": "R06-T023",
        "exercise": EXERCISE,
        "resolved_paths": {
            "example": example_rel,
            "solution": solution_rel,
            "test": test_rel,
        },
        "stub_unsolved": True,
        "baseline_returncode": baseline.returncode,
        "baseline_test_count": baseline_count,
        "mutant_returncode": mutated.returncode,
        "mutant_test_count": mutated_count,
        "rejecting_test": {
            "id": "5ee54e1a-b554-4bf3-a056-9a7976c3f7e8",
            "name": "Recognizes 0",
        },
        "status": "PASS",
    }, indent=2) + "\n")
    print(f"PASS: Recognizes 0 rejects the temporary mutant ({baseline_count} tests executed); evidence saved in work/R06-T023/.")


if __name__ == "__main__":
    main()
