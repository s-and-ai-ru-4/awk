#!/usr/bin/env python3

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXERCISE = ROOT / "exercises/practice/alphametics"
VALIDATOR = ROOT / "bin/validate_one_exercise"
EVIDENCE = Path(__file__).resolve().parent / "evidence.json"


def run(command, **kwargs):
    return subprocess.run(
        command,
        text=True,
        capture_output=True,
        **kwargs,
    )


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def version(command):
    result = run(command)
    return (result.stdout or result.stderr).splitlines()[0]


def main():
    config_path = EXERCISE / ".meta/config.json"
    config = json.loads(config_path.read_text())

    stub = config["files"]["solution"][0]
    test_file = config["files"]["test"][0]
    example = config["files"]["example"][0]

    stub_path = EXERCISE / stub
    test_path = EXERCISE / test_file
    example_path = EXERCISE / example

    for path in (stub_path, test_path, example_path, VALIDATOR):
        if not path.is_file():
            raise FileNotFoundError(path)

    # GNU AWK is required because the reference uses its \s regex syntax.
    gawk = shutil.which("gawk")
    if not gawk:
        raise RuntimeError("GNU AWK (gawk) is required but was not found.")

    required_tools = ("bash", "jq", "bats", "python3", "git")
    tools = {}

    for name in required_tools:
        executable = shutil.which(name)
        if not executable:
            raise RuntimeError(f"Required tool not found: {name}")
        tools[name] = executable

    tools["gawk"] = gawk

    versions = {
        name: version([executable, "--version"])
        for name, executable in tools.items()
    }

    original_stub_hash = sha256(stub_path)
    original_example_hash = sha256(example_path)

    # Determine the expected number of Bats tests from the test file.
    test_source = test_path.read_text()
    expected_tests = len(
        re.findall(r"^\s*@test\b", test_source, flags=re.MULTILINE)
    )

    with tempfile.TemporaryDirectory(prefix="R06-T034-") as temp:
        temp_root = Path(temp)
        temp_exercise = (
            temp_root / "exercises/practice/alphametics"
        )

        # copytree includes hidden files such as .meta/config.json.
        shutil.copytree(EXERCISE, temp_exercise)

        # Replace the learner solution ONLY in the temporary copy.
        shutil.copy2(
            temp_exercise / example,
            temp_exercise / stub,
        )

        # Verify the hidden configuration and reference were copied.
        assert (temp_exercise / ".meta/config.json").is_file()
        assert (temp_exercise / example).is_file()

        # Put GNU AWK first in PATH under the command name "awk".
        temp_bin = temp_root / "bin"
        temp_bin.mkdir()
        os.symlink(gawk, temp_bin / "awk")

        # Copy the repository validator into the temporary repository.
        temp_validator = temp_root / "bin-validator"
        shutil.copy2(VALIDATOR, temp_validator)

        env = os.environ.copy()
        env["PATH"] = str(temp_bin) + os.pathsep + env["PATH"]

        result = run(
            [
                tools["bash"],
                str(temp_validator),
                "exercises/practice/alphametics",
            ],
            cwd=temp_root,
            env=env,
        )

        output = (result.stdout or "") + (result.stderr or "")
        print(output, end="")

    # Parse Bats TAP output.
    plan = re.search(r"(?m)^1\.\.(\d+)\s*$", output)
    results = re.findall(r"(?m)^(ok|not ok)\s+\d+\b", output)

    passed = sum(item == "ok" for item in results)
    failed = sum(item == "not ok" for item in results)

    evidence = {
        "task": "R06-T034",
        "exercise": "alphametics",
        "branch": run(
            ["git", "branch", "--show-current"], cwd=ROOT
        ).stdout.strip(),
        "commit": run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT
        ).stdout.strip(),
        "interpreter": "GNU AWK",
        "versions": versions,
        "expected_tests": expected_tests,
        "reported_test_plan": int(plan.group(1)) if plan else None,
        "passed": passed,
        "failed": failed,
        "validator_return_code": result.returncode,
        "learner_stub_unchanged": (
            sha256(stub_path) == original_stub_hash
        ),
        "reference_hash_before": original_example_hash,
        "reference_hash_after": sha256(example_path),
    }

    EVIDENCE.write_text(json.dumps(evidence, indent=2) + "\n")

    print("\nEvidence:")
    print(json.dumps(evidence, indent=2))
    print(f"\nSaved evidence to: {EVIDENCE}")

    if result.returncode != 0:
        return 1

    if not plan or int(plan.group(1)) != expected_tests:
        print("ERROR: Bats test plan does not match expected count.")
        return 1

    if len(results) != expected_tests or passed != expected_tests or failed:
        print("ERROR: Not all expected tests passed.")
        return 1

    if not evidence["learner_stub_unchanged"]:
        print("ERROR: Original learner stub was modified.")
        return 1

    if evidence["reference_hash_before"] != evidence["reference_hash_after"]:
        print("ERROR: Original reference file changed during checking.")
        return 1

    print(f"\nSUCCESS: All {expected_tests} tests passed.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
