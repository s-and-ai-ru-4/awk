#!/usr/bin/env python3
"""Validate the Collatz reference and assert both AWK coercion micro-examples."""
from pathlib import Path
from shutil import copytree, ignore_patterns
import json
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent
EXERCISE = "exercises/practice/collatz-conjecture"

MICRO_EXAMPLES = [
    {
        "name": "numeric_coercion_valid",
        "program": 'BEGIN { field = "16"; print field / 2 }',
        "expected": "8",
    },
    {
        "name": "numeric_coercion_pitfall_trailing_text",
        "program": 'BEGIN { field = "16abc"; print (field < 1), field / 2 }',
        "expected": "0 8",
    },
]

REFERENCE_CASES = [
    ("540a3d51-e7a6-47a5-92a3-4ad1838f0bfd", "zero steps for one", "1", 0, "0"),
    ("3d76a0a6-ea84-444a-821a-f7857c2c1859", "divide if even", "16", 0, "4"),
    ("754dea81-123c-429e-b8bc-db20b05a87b9", "even and odd steps", "12", 0, "9"),
    ("ecfd0210-6f85-44f6-8280-f65534892ff6", "large number of even and odd steps", "1000000", 0, "152"),
    ("2187673d-77d6-4543-975e-66df6c50e2da", "zero is an error", "0", 1, ""),
    ("ec11f479-56bc-47fd-a434-bcd7a31a7a2e", "negative value is an error", "-15", 1, ""),
]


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
        ["gawk", "-f", str(ROOT / EXERCISE / solution_rel)],
        cwd=ROOT,
        input="16\n",
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if stub_run.returncode == 0:
        raise SystemExit("Learner stub unexpectedly succeeded; expected unsolved stub to fail.")

    hints_text = (ROOT / EXERCISE / ".docs" / "hints.md").read_text()
    for ex in MICRO_EXAMPLES:
        if ex["program"] not in hints_text or ex["expected"] not in hints_text:
            raise SystemExit(f"Published hints.md does not match micro-example {ex['name']}")

    tool_versions = collect_tool_versions(ROOT)

    with tempfile.TemporaryDirectory(prefix="collatz-check-") as temp:
        scratch = Path(temp) / "repo"
        copytree(ROOT, scratch, ignore=ignore_patterns(".git", "__pycache__", "work"))
        result = subprocess.run(
            ["bash", "bin/validate_one_exercise", EXERCISE],
            cwd=scratch,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        print(result.stdout)
        counts = [int(n) for n in re.findall(r"(?m)^1\.\.(\d+)$", result.stdout)]
        if result.returncode != 0:
            raise SystemExit("Collatz reference tests failed.")
        if not counts or max(counts) == 0:
            raise SystemExit("Validator reported zero tests.")
        test_count = max(counts)

        example_script = scratch / EXERCISE / example_rel
        ref_records = []
        for test_id, name, inp, exp_rc, exp_out in REFERENCE_CASES:
            proc = subprocess.run(
                ["gawk", "-f", str(example_script)],
                cwd=scratch,
                input=inp + "\n",
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            actual = proc.stdout.strip()
            if proc.returncode != exp_rc or actual != exp_out:
                raise SystemExit(f"Reference failed case {name!r}: rc={proc.returncode}, out={actual!r}")
            ref_records.append({
                "id": test_id,
                "name": name,
                "input": inp,
                "expected_returncode": exp_rc,
                "expected_stdout": exp_out,
                "actual_returncode": proc.returncode,
                "actual_stdout": actual,
            })

        micro_records = []
        for ex in MICRO_EXAMPLES:
            demo = subprocess.run(
                ["gawk", ex["program"]],
                cwd=scratch,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            actual = demo.stdout.strip()
            if demo.returncode != 0 or actual != ex["expected"]:
                raise SystemExit(f"Micro-example {ex['name']} produced {actual!r}, expected {ex['expected']!r}.")
            print(f"PASS micro-example {ex['name']}: {actual!r}")
            micro_records.append({
                "name": ex["name"],
                "program": ex["program"],
                "expected": ex["expected"],
                "actual": actual,
                "returncode": demo.returncode,
            })

    (WORK_DIR / "validator-reference.tap").write_text(result.stdout)
    (WORK_DIR / "tool-versions.json").write_text(json.dumps(tool_versions, indent=2) + "\n")
    (WORK_DIR / "inputs-expected-actual.json").write_text(json.dumps({
        "reference_cases": ref_records,
        "micro_examples": micro_records,
    }, indent=2) + "\n")
    (WORK_DIR / "results.json").write_text(json.dumps({
        "task": "R06-T027",
        "exercise": EXERCISE,
        "resolved_paths": {
            "example": example_rel,
            "solution": solution_rel,
            "test": test_rel,
        },
        "stub_unsolved": True,
        "validator_returncode": result.returncode,
        "validator_test_count": test_count,
        "micro_examples_passed": len(micro_records),
        "status": "PASS",
    }, indent=2) + "\n")
    print(f"PASS: Collatz validator ran {test_count} tests and both micro-examples matched hints.md; evidence saved in work/R06-T027/.")


if __name__ == "__main__":
    main()
