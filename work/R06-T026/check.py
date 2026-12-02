#!/usr/bin/env python3
"""Compare exponentiation reference with a repeated-doubling alternative."""
from pathlib import Path
from shutil import copytree, ignore_patterns
import json
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent
EXERCISE = "exercises/practice/grains"
ALT = Path(__file__).with_name("alternative.awk")
CASES = [
    ("1", 0, "1"),
    ("2", 0, "2"),
    ("3", 0, "4"),
    ("4", 0, "8"),
    ("16", 0, "32768"),
    ("32", 0, "2147483648"),
    ("64", 0, "9223372036854775808"),
    ("0", 1, ""),
    ("-1", 1, ""),
    ("65", 1, ""),
    ("total", 0, "18446744073709551615"),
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


def execute(root: Path, program: Path, value: str) -> subprocess.CompletedProcess[str]:
    command = ["gawk"]
    if value == "total":
        command.append("-M")
    command += ["-f", str(program)]
    return subprocess.run(
        command,
        cwd=root,
        input=value + "\n",
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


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
    if not ALT.is_file():
        raise SystemExit("Missing work/R06-T026/alternative.awk")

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
    stub_run = execute(ROOT, ROOT / EXERCISE / solution_rel, "1")
    if stub_run.returncode == 0:
        raise SystemExit("Learner stub unexpectedly succeeded; expected unsolved stub to fail.")

    tool_versions = collect_tool_versions(ROOT)
    alt_source = ALT.read_text()

    with tempfile.TemporaryDirectory(prefix="grains-approaches-") as temp:
        scratch = Path(temp) / "repo"
        copytree(ROOT, scratch, ignore=ignore_patterns(".git", "__pycache__", "work"))
        reference = scratch / EXERCISE / example_rel

        suite_ref = run_validator(scratch)
        print("=== enabled exercise tests (reference) ===")
        print(suite_ref.stdout)
        ref_count = count_tests(suite_ref.stdout)
        if suite_ref.returncode != 0 or ref_count == 0:
            raise SystemExit("Reference validation failed or reported zero tests.")

        ref_copy = Path(temp) / "reference.awk"
        ref_copy.write_text(reference.read_text())
        alt_copy = Path(temp) / "alternative.awk"
        alt_copy.write_text(alt_source)

        reference.write_text(alt_source)
        suite_alt = run_validator(scratch)
        print("=== enabled exercise tests (alternative) ===")
        print(suite_alt.stdout)
        alt_count = count_tests(suite_alt.stdout)
        if suite_alt.returncode != 0 or alt_count != ref_count:
            raise SystemExit("Alternative validation failed or ran a different test count.")

        comparisons = []
        for value, exp_rc, exp_out in CASES:
            expected = execute(scratch, ref_copy, value)
            actual = execute(scratch, alt_copy, value)
            if (expected.returncode, expected.stdout, expected.stderr) != (
                actual.returncode, actual.stdout, actual.stderr
            ):
                raise SystemExit(f"Approaches disagree for input {value!r}")
            if actual.returncode != exp_rc or actual.stdout.strip() != exp_out:
                raise SystemExit(f"Unexpected result for input {value!r}: rc={actual.returncode}, out={actual.stdout.strip()!r}")
            print(f"PASS input={value!r}: exit={actual.returncode}, stdout={actual.stdout.strip()!r}")
            comparisons.append({
                "input": value,
                "expected_returncode": exp_rc,
                "expected_stdout": exp_out,
                "reference_stdout": expected.stdout.strip(),
                "alternative_stdout": actual.stdout.strip(),
                "returncode": actual.returncode,
            })

    (WORK_DIR / "validator-reference.tap").write_text(suite_ref.stdout)
    (WORK_DIR / "validator-alternative.tap").write_text(suite_alt.stdout)
    (WORK_DIR / "tool-versions.json").write_text(json.dumps(tool_versions, indent=2) + "\n")
    (WORK_DIR / "inputs-expected-actual.json").write_text(json.dumps(comparisons, indent=2) + "\n")
    (WORK_DIR / "results.json").write_text(json.dumps({
        "task": "R06-T026",
        "exercise": EXERCISE,
        "resolved_paths": {
            "example": example_rel,
            "solution": solution_rel,
            "test": test_rel,
        },
        "stub_unsolved": True,
        "reference_returncode": suite_ref.returncode,
        "reference_test_count": ref_count,
        "alternative_returncode": suite_alt.returncode,
        "alternative_test_count": alt_count,
        "cases_compared": len(comparisons),
        "status": "PASS",
    }, indent=2) + "\n")
    print(f"PASS: both approaches pass all {ref_count} enabled tests and agree on all {len(comparisons)} cases; evidence saved in work/R06-T026/.")


if __name__ == "__main__":
    main()
