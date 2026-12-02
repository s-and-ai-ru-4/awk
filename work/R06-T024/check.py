#!/usr/bin/env python3
"""Check that the suffix refactor preserves the line-up reference's tested behavior."""
from pathlib import Path
from shutil import copytree, ignore_patterns
import json
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent
EXERCISE = "exercises/practice/line-up"
BEFORE_FILE = WORK_DIR / "example.before.awk"

ALL_CASES = [
    ("7760d1b8-4864-4db4-953b-0fa7c047dbc0", "format smallest non-exceptional ordinal numeral 4", "Gianna 4", "Gianna, you are the 4th customer we serve today. Thank you!"),
    ("e8b7c715-6baa-4f7b-8fb3-2fa48044ab7a", "format greatest single digit non-exceptional ordinal numeral 9", "Maarten 9", "Maarten, you are the 9th customer we serve today. Thank you!"),
    ("f370aae9-7ae7-4247-90ce-e8ff8c6934df", "format non-exceptional ordinal numeral 5", "Petronila 5", "Petronila, you are the 5th customer we serve today. Thank you!"),
    ("37f10dea-42a2-49de-bb92-0b690b677908", "format non-exceptional ordinal numeral 6", "Attakullakulla 6", "Attakullakulla, you are the 6th customer we serve today. Thank you!"),
    ("d8dfb9a2-3a1f-4fee-9dae-01af3600054e", "format non-exceptional ordinal numeral 7", "Kate 7", "Kate, you are the 7th customer we serve today. Thank you!"),
    ("505ec372-1803-42b1-9377-6934890fd055", "format non-exceptional ordinal numeral 8", "Maximiliano 8", "Maximiliano, you are the 8th customer we serve today. Thank you!"),
    ("8267072d-be1f-4f70-b34a-76b7557a47b9", "format exceptional ordinal numeral 1", "Mary 1", "Mary, you are the 1st customer we serve today. Thank you!"),
    ("4d8753cb-0364-4b29-84b8-4374a4fa2e3f", "format exceptional ordinal numeral 2", "Haruto 2", "Haruto, you are the 2nd customer we serve today. Thank you!"),
    ("8d44c223-3a7e-4f48-a0ca-78e67bf98aa7", "format exceptional ordinal numeral 3", "Henriette 3", "Henriette, you are the 3rd customer we serve today. Thank you!"),
    ("6c4f6c88-b306-4f40-bc78-97cdd583c21a", "format smallest two digit non-exceptional ordinal numeral 10", "Alvarez 10", "Alvarez, you are the 10th customer we serve today. Thank you!"),
    ("e257a43f-d2b1-457a-97df-25f0923fc62a", "format non-exceptional ordinal numeral 11", "Jacqueline 11", "Jacqueline, you are the 11th customer we serve today. Thank you!"),
    ("bb1db695-4d64-457f-81b8-4f5a2107e3f4", "format non-exceptional ordinal numeral 12", "Juan 12", "Juan, you are the 12th customer we serve today. Thank you!"),
    ("60a3187c-9403-4835-97de-4f10ebfd63e2", "format non-exceptional ordinal numeral 13", "Patricia 13", "Patricia, you are the 13th customer we serve today. Thank you!"),
    ("2bdcebc5-c029-4874-b6cc-e9bec80d603a", "format exceptional ordinal numeral 21", "Washi 21", "Washi, you are the 21st customer we serve today. Thank you!"),
    ("a98e2e22-ab41-4557-a7c2-efedc19c16da", "format exceptional ordinal numeral 22 ending in nd even though it is a multiple of 11", "Ingrid 22", "Ingrid, you are the 22nd customer we serve today. Thank you!"),
    ("ab45d2fb-e0ee-4016-b605-76917584db0a", "format exceptional ordinal numeral 33 ending in rd even though it is a multiple of 11", "Mario 33", "Mario, you are the 33rd customer we serve today. Thank you!"),
    ("c9243603-9f17-45b3-9a41-db9ebdbf08e1", "format exceptional ordinal numeral 52 ending in nd even though it is a multiple of 13", "Quentin 52", "Quentin, you are the 52nd customer we serve today. Thank you!"),
    ("74ee2317-0295-49d2-baf0-d56bcefa14e3", "format exceptional ordinal numeral 62", "Nayra 62", "Nayra, you are the 62nd customer we serve today. Thank you!"),
    ("3f6c408c-4331-42b6-bb6c-3ad0823e568a", "format non-exceptional ordinal numeral 72 ending in nd even though it is a multiple of 12", "Ugo 72", "Ugo, you are the 72nd customer we serve today. Thank you!"),
    ("8db52cd9-9689-413f-a812-6c36fcfd0d07", "format exceptional ordinal numeral 91 ending in st even though it is a multiple of 13", "Boris 91", "Boris, you are the 91st customer we serve today. Thank you!"),
    ("b37c332d-7f68-40e3-8503-e43cbd67a0c4", "format exceptional ordinal numeral 100", "John 100", "John, you are the 100th customer we serve today. Thank you!"),
    ("0375f250-ce92-4195-9555-00e28ccc4d99", "format exceptional ordinal numeral 101", "Zeinab 101", "Zeinab, you are the 101st customer we serve today. Thank you!"),
    ("0d8a4974-9a8a-45a4-aca7-a9fb473c9836", "format non-exceptional ordinal numeral 112", "Knud 112", "Knud, you are the 112th customer we serve today. Thank you!"),
    ("06b62efe-199e-4ce7-970d-4bf73945713f", "format exceptional ordinal numeral 123", "Yma 123", "Yma, you are the 123rd customer we serve today. Thank you!"),
    ("6792c54e-59a7-4faf-839a-c4bb61014229", "format large number 972 ending in nd even though it is a multiple of 12", "Elias 972", "Elias, you are the 972nd customer we serve today. Thank you!"),
]


def validate(root: Path) -> subprocess.CompletedProcess[str]:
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
        input=stdin_text + "\n",
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def count_tests(output: str) -> int:
    found = re.findall(r"(?m)^1[.][.]([0-9]+)$", output)
    return max(map(int, found), default=0)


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
    if not BEFORE_FILE.is_file():
        raise SystemExit("Missing work/R06-T024/example.before.awk")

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
    stub_run = run_gawk(ROOT, ROOT / EXERCISE / solution_rel, "Gianna 4")
    if stub_run.returncode == 0:
        raise SystemExit("Learner stub unexpectedly succeeded; expected unsolved stub to fail.")

    tool_versions = collect_tool_versions(ROOT)
    after_source = (ROOT / EXERCISE / example_rel).read_text()
    before_source = BEFORE_FILE.read_text()

    with tempfile.TemporaryDirectory(prefix="line-up-check-") as temp:
        scratch = Path(temp) / "repo"
        copytree(ROOT, scratch, ignore=ignore_patterns(".git", "__pycache__", "work"))
        ref = scratch / EXERCISE / example_rel

        ref.write_text(before_source)
        before = validate(scratch)
        print("=== original reference ===")
        print(before.stdout)
        before_count = count_tests(before.stdout)
        if before.returncode != 0 or before_count == 0:
            raise SystemExit("Original reference failed or reported zero tests.")

        ref.write_text(after_source)
        after = validate(scratch)
        print("=== refactored reference ===")
        print(after.stdout)
        after_count = count_tests(after.stdout)
        if after.returncode != 0 or after_count != before_count:
            raise SystemExit("Refactored reference failed or ran a different test count.")

        before_script = Path(temp) / "before.awk"
        after_script = Path(temp) / "after.awk"
        before_script.write_text(before_source)
        after_script.write_text(after_source)

        comparisons = []
        for test_id, name, stdin_val, expected_out in ALL_CASES:
            b = run_gawk(scratch, before_script, stdin_val)
            a = run_gawk(scratch, after_script, stdin_val)
            b_out = b.stdout.strip()
            a_out = a.stdout.strip()
            if (b.returncode, b_out, b.stderr) != (a.returncode, a_out, a.stderr) or a.returncode != 0 or a_out != expected_out:
                raise SystemExit(f"Before/after mismatch on case {name!r}: before={b_out!r}, after={a_out!r}, expected={expected_out!r}")
            comparisons.append({
                "id": test_id,
                "name": name,
                "input": stdin_val,
                "expected": expected_out,
                "before_actual": b_out,
                "after_actual": a_out,
                "returncode": a.returncode,
            })

    (WORK_DIR / "validator-before.tap").write_text(before.stdout)
    (WORK_DIR / "validator-after.tap").write_text(after.stdout)
    (WORK_DIR / "tool-versions.json").write_text(json.dumps(tool_versions, indent=2) + "\n")
    (WORK_DIR / "before-after-outputs.json").write_text(json.dumps(comparisons, indent=2) + "\n")
    (WORK_DIR / "results.json").write_text(json.dumps({
        "task": "R06-T024",
        "exercise": EXERCISE,
        "resolved_paths": {
            "example": example_rel,
            "solution": solution_rel,
            "test": test_rel,
        },
        "stub_unsolved": True,
        "before_returncode": before.returncode,
        "before_test_count": before_count,
        "after_returncode": after.returncode,
        "after_test_count": after_count,
        "cases_verified": len(comparisons),
        "status": "PASS",
    }, indent=2) + "\n")
    print(f"PASS: original and refactored references pass all {after_count} tests with identical outputs; evidence saved in work/R06-T024/.")


if __name__ == "__main__":
    main()
