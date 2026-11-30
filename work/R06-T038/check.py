#!/usr/bin/env python3
"""
R06-T038 metadata mapping and validation script for exercises/practice/rotational-cipher.

Performs:
1. Non-heuristic parsing of the `files` object in exercises/practice/rotational-cipher/.meta/config.json:
   - Resolves every declared file path (`solution`, `test`, `example`/`exemplar`, `editor`) against the
     exercise root directory.
   - Rejects parent traversal (`..`), absolute paths, or symlinks that resolve outside the exercise root
     using `os.path.realpath` and `os.path.commonpath`.
   - Verifies that every declared file exists as a regular file inside the exercise directory.
2. Temporary-directory testing of three deliberately invalid metadata fixtures:
   - Fixture A (`missing_reference`): `files.example[0]` points to `.meta/nonexistent-example.awk`
   - Fixture B (`missing_test`): `files.test[0]` points to `nonexistent-test.bats`
   - Fixture C (`outside_exercise_path`): `files.example[0]` uses parent traversal `../../../bin/validate_one_exercise`
   Asserts that each invalid fixture fails with the exact expected failure reason, while the real config passes.
3. Verification that the learner stub (`rotational-cipher.awk`) is unsolved and untouched in the working tree.
4. Temporary directory copy of the exercise (including dotfiles via `shutil.copytree`), substituting the
   maintained reference (`.meta/example.awk`) for the learner solution in the temporary copy only, and running
   `bin/validate_one_exercise exercises/practice/rotational-cipher`:
   - Asserts child return code == 0
   - Parses Bats TAP output and reports the number of executed test cases (10 enabled cases)
   - Asserts that the named cases ("rotate a by 0, same output as input", "rotate a by 1",
     "rotate a by 26, same output as input") and all other enabled cases in `.meta/tests.toml` pass.
5. Saves inputs, expected vs actual results, metadata mapping, fixture test results, and tool versions into
   `work/R06-T038/results.json`, `work/R06-T038/evidence.md`, and `work/R06-T038/MAINTENANCE.md`.
"""

import argparse
import copy
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/rotational-cipher")
EXERCISE_DIR = ROOT / EXERCISE_REL
VALIDATOR = ROOT / "bin/validate_one_exercise"
WORK_DIR = Path(__file__).resolve().parent
RESULTS_JSON = WORK_DIR / "results.json"
EVIDENCE_MD = WORK_DIR / "evidence.md"
MAINTENANCE_MD = WORK_DIR / "MAINTENANCE.md"

NAMED_REQUIRED_CASES = [
    "rotate a by 0, same output as input",
    "rotate a by 1",
    "rotate a by 26, same output as input",
]


def run_cmd(command, **kwargs):
    return subprocess.run(
        command,
        text=True,
        capture_output=True,
        **kwargs,
    )


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def get_tool_version(command) -> str:
    res = run_cmd(command)
    out = (res.stdout or res.stderr or "").strip()
    return out.splitlines()[0] if out else "unknown"


def validate_exercise_metadata(exercise_dir: Path) -> dict:
    """
    Parse `.meta/config.json` inside `exercise_dir`, inspect its `files` object without
    filename heuristics, reject parent traversal or paths resolving outside `exercise_dir`,
    and verify that every declared file exists.
    Returns a dictionary with `valid` (bool), `reason` (str), and `resolved_files` (dict).
    """
    exercise_real = os.path.realpath(exercise_dir)
    config_path = exercise_dir / ".meta/config.json"

    if not config_path.is_file():
        return {
            "valid": False,
            "reason": f"missing_config: .meta/config.json does not exist in {exercise_dir}",
            "resolved_files": {},
        }

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "valid": False,
            "reason": f"invalid_json: {exc}",
            "resolved_files": {},
        }

    files_obj = config.get("files")
    if not isinstance(files_obj, dict):
        return {
            "valid": False,
            "reason": "missing_files_object: 'files' key is missing or not an object in .meta/config.json",
            "resolved_files": {},
        }

    required_roles = ["solution", "test"]
    example_role = "example" if "example" in files_obj else ("exemplar" if "exemplar" in files_obj else "example")
    required_roles.append(example_role)

    for req_role in required_roles:
        entries = files_obj.get(req_role)
        if not isinstance(entries, list) or len(entries) == 0:
            return {
                "valid": False,
                "reason": f"missing_role_{req_role}: required role '{req_role}' is missing or empty in files object",
                "resolved_files": {},
            }

    resolved_files = {}
    # Validate all declared roles in files_obj (solution, test, example/exemplar, editor, etc.)
    for role, raw_list in files_obj.items():
        if not isinstance(raw_list, list):
            return {
                "valid": False,
                "reason": f"invalid_role_type_{role}: files['{role}'] must be a list",
                "resolved_files": {},
            }

        resolved_files[role] = []
        for rel_entry in raw_list:
            if not isinstance(rel_entry, str) or not rel_entry.strip():
                return {
                    "valid": False,
                    "reason": f"empty_path_in_{role}: empty or non-string path in files['{role}']",
                    "resolved_files": {},
                }

            entry_path = Path(rel_entry)
            # Check for explicit absolute path or parent traversal segment '..'
            if entry_path.is_absolute() or ".." in entry_path.parts:
                return {
                    "valid": False,
                    "reason": (
                        f"outside_exercise_path ({role}): declared path '{rel_entry}' uses parent traversal "
                        "or absolute path escaping the exercise directory"
                    ),
                    "resolved_files": {},
                }

            candidate = exercise_dir / entry_path
            candidate_real = os.path.realpath(candidate)

            # Verify via os.path.commonpath that the realpath stays strictly inside exercise_real
            try:
                common = os.path.commonpath([exercise_real, candidate_real])
            except ValueError:
                common = ""

            if common != exercise_real or candidate_real == exercise_real:
                return {
                    "valid": False,
                    "reason": (
                        f"outside_exercise_path ({role}): declared path '{rel_entry}' resolves to "
                        f"'{candidate_real}', outside exercise root '{exercise_real}'"
                    ),
                    "resolved_files": {},
                }

            if not os.path.isfile(candidate_real):
                if role in ("example", "exemplar"):
                    reason_tag = "missing_reference"
                elif role == "test":
                    reason_tag = "missing_test"
                elif role == "solution":
                    reason_tag = "missing_solution"
                else:
                    reason_tag = f"missing_{role}"
                return {
                    "valid": False,
                    "reason": (
                        f"{reason_tag} ({role}): declared file '{rel_entry}' does not exist at '{candidate_real}'"
                    ),
                    "resolved_files": {},
                }

            resolved_files[role].append(
                {
                    "declared": rel_entry,
                    "resolved_relative_to_exercise": os.path.relpath(candidate_real, exercise_real),
                    "exists": True,
                    "inside_exercise_dir": True,
                }
            )

    if "editor" not in resolved_files:
        resolved_files["editor"] = []

    return {
        "valid": True,
        "reason": "ok: all declared files resolve inside the exercise directory and exist",
        "resolved_files": resolved_files,
    }


def run_invalid_metadata_fixtures(source_exercise_dir: Path) -> list:
    """
    Create three temporary copies of the exercise and mutate ONLY the temporary
    `.meta/config.json` in each copy to test:
      1. missing_reference: example points to a non-existent file
      2. missing_test: test points to a non-existent file
      3. outside_exercise_path: example points to '../../../bin/validate_one_exercise'
    Verify that `validate_exercise_metadata` fails on each for the intended reason.
    """
    base_config = json.loads((source_exercise_dir / ".meta/config.json").read_text(encoding="utf-8"))

    fixture_specs = [
        {
            "name": "missing_reference",
            "description": "config.json points files.example[0] to non-existent '.meta/missing-example.awk'",
            "mutate": lambda cfg: cfg["files"].__setitem__("example", [".meta/missing-example.awk"]),
            "expected_reason_prefix": "missing_reference (example):",
        },
        {
            "name": "missing_test",
            "description": "config.json points files.test[0] to non-existent 'missing-test-rotational-cipher.bats'",
            "mutate": lambda cfg: cfg["files"].__setitem__("test", ["missing-test-rotational-cipher.bats"]),
            "expected_reason_prefix": "missing_test (test):",
        },
        {
            "name": "outside_exercise_path",
            "description": "config.json points files.example[0] to '../../../bin/validate_one_exercise' (parent traversal)",
            "mutate": lambda cfg: cfg["files"].__setitem__("example", ["../../../bin/validate_one_exercise"]),
            "expected_reason_prefix": "outside_exercise_path (example):",
        },
    ]

    fixture_results = []
    for spec in fixture_specs:
        with tempfile.TemporaryDirectory(prefix=f"R06-T038-fixture-{spec['name']}-") as tmp:
            tmp_exercise = Path(tmp) / "rotational-cipher"
            shutil.copytree(source_exercise_dir, tmp_exercise)

            mutated_cfg = copy.deepcopy(base_config)
            spec["mutate"](mutated_cfg)
            (tmp_exercise / ".meta/config.json").write_text(
                json.dumps(mutated_cfg, indent=2) + "\n",
                encoding="utf-8",
            )

            res = validate_exercise_metadata(tmp_exercise)
            failed_as_intended = (not res["valid"]) and res["reason"].startswith(spec["expected_reason_prefix"])
            fixture_results.append(
                {
                    "fixture": spec["name"],
                    "description": spec["description"],
                    "mutated_files_config": mutated_cfg["files"],
                    "checker_valid": res["valid"],
                    "expected_reason_prefix": spec["expected_reason_prefix"],
                    "actual_reason": res["reason"],
                    "failed_for_intended_reason": failed_as_intended,
                }
            )

    return fixture_results


def parse_tests_toml(toml_path: Path):
    text = toml_path.read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^\[([0-9a-fA-F-]+)\]\s*$", text)
    enabled = []
    for i in range(1, len(blocks), 2):
        uuid = blocks[i].strip()
        body = blocks[i + 1]
        include_match = re.search(r"(?m)^\s*include\s*=\s*(true|false)\s*$", body)
        if include_match and include_match.group(1) == "false":
            continue
        desc_match = re.search(r'(?m)^\s*description\s*=\s*"([^"]+)"\s*$', body)
        desc = desc_match.group(1) if desc_match else ""
        short_desc = desc.split(" -> ")[-1].strip() if " -> " in desc else desc
        enabled.append({"uuid": uuid, "description": desc, "test_name": short_desc})
    return enabled


def parse_bats_cases(bats_path: Path):
    text = bats_path.read_text(encoding="utf-8")
    pattern = re.compile(
        r'@test\s+"([^"]+)"\s*\{(.*?)\n\}',
        re.DOTALL,
    )
    cases = []
    for match in pattern.finditer(text):
        name = match.group(1)
        body = match.group(2)
        dist_match = re.search(r"-v\s+distance=(\d+)", body)
        distance = int(dist_match.group(1)) if dist_match else 0
        inp_match = re.search(r'<<<\s*"([^"]*)"', body)
        inp = inp_match.group(1) if inp_match else ""
        out_match = re.search(r'assert_output\s+"([^"]*)"', body)
        expected_out = out_match.group(1) if out_match else ""
        cases.append(
            {
                "name": name,
                "distance": distance,
                "input": inp,
                "expected_output": expected_out,
            }
        )
    return cases


def main():
    parser = argparse.ArgumentParser(description="Validate rotational-cipher metadata and tests.")
    parser.add_argument(
        "--simulate-failure",
        choices=[
            "zero-tests",
            "nonzero-exit",
            "assertion-failure",
            "fixture-unexpected-pass",
            "stub-modified",
        ],
        default=None,
        help="Simulate a specific failure mode to verify non-zero exit.",
    )
    args = parser.parse_args()

    # 1. Validate real exercise metadata and resolve solution, test, example, and editor paths
    real_meta_check = validate_exercise_metadata(EXERCISE_DIR)
    if not real_meta_check["valid"]:
        print(f"ERROR: Real exercise metadata failed validation: {real_meta_check['reason']}", file=sys.stderr)
        return 1

    resolved = real_meta_check["resolved_files"]
    stub_rel = resolved["solution"][0]["declared"]
    test_rel = resolved["test"][0]["declared"]
    example_role = "example" if "example" in resolved else "exemplar"
    example_rel = resolved[example_role][0]["declared"]
    editor_rels = [item["declared"] for item in resolved.get("editor", [])]

    stub_path = EXERCISE_DIR / stub_rel
    test_path = EXERCISE_DIR / test_rel
    example_path = EXERCISE_DIR / example_rel
    toml_path = EXERCISE_DIR / ".meta/tests.toml"

    for p in (stub_path, test_path, example_path, toml_path, VALIDATOR):
        if not p.is_file():
            raise FileNotFoundError(f"Required file missing: {p}")

    # 2. Check tool versions
    tool_names = ("python3", "gawk", "awk", "bats", "bash", "jq", "git")
    tool_paths = {}
    for name in tool_names:
        exe = shutil.which(name)
        if not exe:
            raise RuntimeError(f"Required tool missing from PATH: {name}")
        tool_paths[name] = exe

    tool_versions = {
        "python3": get_tool_version([tool_paths["python3"], "--version"]),
        "gawk": get_tool_version([tool_paths["gawk"], "--version"]),
        "awk": get_tool_version([tool_paths["awk"], "--version"]),
        "bats": get_tool_version([tool_paths["bats"], "--version"]),
        "bash": get_tool_version([tool_paths["bash"], "--version"]),
        "jq": get_tool_version([tool_paths["jq"], "--version"]),
        "git": get_tool_version([tool_paths["git"], "--version"]),
        "os": f"{platform.system()} {platform.release()} ({platform.machine()}) - {platform.platform()}",
    }

    # 3. Verify learner stub is unsolved and untouched
    stub_hash_before = sha256_file(stub_path)
    example_hash_before = sha256_file(example_path)

    git_diff_stub = run_cmd(
        ["git", "diff", "--", str(EXERCISE_REL / stub_rel)],
        cwd=ROOT,
    )
    git_status_stub = run_cmd(
        ["git", "status", "--porcelain", "--", str(EXERCISE_REL / stub_rel)],
        cwd=ROOT,
    )
    stub_git_clean = (
        (git_diff_stub.returncode == 0)
        and (git_diff_stub.stdout.strip() == "")
        and (git_status_stub.stdout.strip() == "")
    )
    if args.simulate_failure == "stub-modified":
        stub_git_clean = False

    if not stub_git_clean:
        print("ERROR: Learner solution file has modifications in git working tree.", file=sys.stderr)
        return 1

    stub_run = run_cmd(
        [tool_paths["gawk"], "-f", str(stub_path), "-v", "distance=0"],
        input="a\n",
        cwd=EXERCISE_DIR,
    )
    stub_is_unsolved = (stub_run.returncode != 0) or ("Implement this solution" in (stub_run.stderr or ""))
    if not stub_is_unsolved:
        print("ERROR: Learner stub appears to be solved instead of unsolved.", file=sys.stderr)
        return 1

    # 4. Run the three deliberately invalid metadata fixtures in temporary directories
    fixture_results = run_invalid_metadata_fixtures(EXERCISE_DIR)
    if args.simulate_failure == "fixture-unexpected-pass":
        fixture_results[0]["failed_for_intended_reason"] = False

    for fr in fixture_results:
        print(
            f"[Fixture {fr['fixture']}] valid={fr['checker_valid']} | "
            f"failed_for_intended_reason={fr['failed_for_intended_reason']} | reason={fr['actual_reason']}"
        )
        if not fr["failed_for_intended_reason"]:
            print(
                f"ERROR: Invalid metadata fixture '{fr['fixture']}' did not fail for the intended reason.",
                file=sys.stderr,
            )
            return 1

    # 5. Parse tests.toml and test-rotational-cipher.bats
    enabled_toml_cases = parse_tests_toml(toml_path)
    bats_cases = parse_bats_cases(test_path)
    expected_count = len(enabled_toml_cases)
    if expected_count == 0 or len(bats_cases) != expected_count:
        print(
            f"ERROR: Mismatch between enabled tests.toml count ({expected_count}) and bats count ({len(bats_cases)}).",
            file=sys.stderr,
        )
        return 1

    # 6. Copy exercise into temporary directory (including dotfiles), substitute example.awk,
    #    and run bin/validate_one_exercise exercises/practice/rotational-cipher
    with tempfile.TemporaryDirectory(prefix="R06-T038-") as temp_dir:
        temp_root = Path(temp_dir)
        temp_exercise = temp_root / EXERCISE_REL

        shutil.copytree(EXERCISE_DIR, temp_exercise)
        if not (temp_exercise / ".meta/config.json").is_file():
            print("ERROR: Dotfiles (.meta/config.json) were not copied to temporary directory.", file=sys.stderr)
            return 1

        # Substitute reference for learner solution only in the temporary copy
        shutil.copy2(temp_exercise / example_rel, temp_exercise / stub_rel)

        temp_bin_dir = temp_root / "bin"
        temp_bin_dir.mkdir(parents=True, exist_ok=True)
        temp_validator = temp_bin_dir / "validate_one_exercise"
        shutil.copy2(VALIDATOR, temp_validator)
        os.chmod(temp_validator, 0o755)

        if args.simulate_failure == "nonzero-exit":
            (temp_exercise / example_rel).write_text("BEGIN { exit 1 }\n", encoding="utf-8")
            (temp_exercise / stub_rel).write_text("BEGIN { exit 1 }\n", encoding="utf-8")
        elif args.simulate_failure == "zero-tests":
            (temp_exercise / test_rel).write_text(
                '#!/usr/bin/env bats\nload bats-extra\n# [[ $BATS_RUN_SKIPPED == "true" ]] || skip\n',
                encoding="utf-8",
            )

        val_res = run_cmd(
            [tool_paths["bash"], str(temp_validator), str(EXERCISE_REL)],
            cwd=temp_root,
        )
        val_output = (val_res.stdout or "") + (val_res.stderr or "")
        print(val_output, end="")

        # Capture expected vs actual results for each canonical case in the temp copy
        case_results = []
        for bc in bats_cases:
            c_res = run_cmd(
                [
                    tool_paths["gawk"],
                    "-f",
                    str(temp_exercise / stub_rel),
                    "-v",
                    f"distance={bc['distance']}",
                ],
                input=bc["input"] + "\n",
                cwd=temp_exercise,
            )
            actual_out = (c_res.stdout or "").rstrip("\n")
            passed = (c_res.returncode == 0) and (actual_out == bc["expected_output"])
            case_results.append(
                {
                    "name": bc["name"],
                    "distance": bc["distance"],
                    "input": bc["input"],
                    "expected_output": bc["expected_output"],
                    "actual_output": actual_out,
                    "returncode": c_res.returncode,
                    "passed": passed,
                }
            )

    plan_match = re.search(r"(?m)^1\.\.(\d+)\s*$", val_output)
    tap_lines = re.findall(r"(?m)^(ok|not ok)\s+(\d+)\s+(.*)$", val_output)
    executed_count = len(tap_lines)
    passed_names = [title.strip() for status, _num, title in tap_lines if status == "ok"]
    failed_names = [title.strip() for status, _num, title in tap_lines if status == "not ok"]

    print(
        f"Executed test cases: {executed_count} "
        f"(passed: {len(passed_names)}, failed: {len(failed_names)}, returncode: {val_res.returncode})"
    )

    if args.simulate_failure == "assertion-failure":
        failed_names.append("simulated assertion failure")

    if val_res.returncode != 0:
        print(f"ERROR: Validator child process exited with non-zero code {val_res.returncode}.", file=sys.stderr)
        return 1

    if executed_count == 0 or not plan_match or int(plan_match.group(1)) == 0:
        print("ERROR: Zero tests were executed.", file=sys.stderr)
        return 1

    if executed_count != expected_count or len(passed_names) != expected_count or len(failed_names) != 0:
        print(
            f"ERROR: Expected {expected_count} passing tests, got {len(passed_names)} passed and {len(failed_names)} failed.",
            file=sys.stderr,
        )
        return 1

    for req_case in NAMED_REQUIRED_CASES:
        if req_case not in passed_names:
            print(f"ERROR: Required named case '{req_case}' did not pass.", file=sys.stderr)
            return 1

    for tc in enabled_toml_cases:
        if tc["test_name"] not in passed_names:
            print(f"ERROR: Enabled tests.toml case '{tc['test_name']}' did not pass.", file=sys.stderr)
            return 1

    if not all(cr["passed"] for cr in case_results):
        print("ERROR: Direct input-output verification failed on one or more canonical test cases.", file=sys.stderr)
        return 1

    # 7. Confirm working tree files were not touched
    stub_hash_after = sha256_file(stub_path)
    example_hash_after = sha256_file(example_path)
    if stub_hash_before != stub_hash_after or example_hash_before != example_hash_after:
        print("ERROR: Working tree solution or reference file changed during execution.", file=sys.stderr)
        return 1

    # 8. Save results.json, evidence.md, and MAINTENANCE.md
    results_payload = {
        "task": "R06-T038",
        "student": {"name": "Yash Jit", "roll_no": "2601010399"},
        "exercise": "exercises/practice/rotational-cipher",
        "metadata_validation": {
            "config_path": "exercises/practice/rotational-cipher/.meta/config.json",
            "valid": real_meta_check["valid"],
            "reason": real_meta_check["reason"],
            "declared_roles": {
                "solution": [stub_rel],
                "test": [test_rel],
                "example": [example_rel],
                "editor": editor_rels,
            },
            "resolved_files": resolved,
        },
        "invalid_metadata_fixtures": fixture_results,
        "tool_versions": tool_versions,
        "validation": {
            "validator_command": "bin/validate_one_exercise exercises/practice/rotational-cipher",
            "validator_returncode": val_res.returncode,
            "expected_enabled_cases": expected_count,
            "executed_cases": executed_count,
            "passed_cases_count": len(passed_names),
            "failed_cases_count": len(failed_names),
            "named_cases_verified": {name: (name in passed_names) for name in NAMED_REQUIRED_CASES},
            "learner_stub_unsolved": stub_is_unsolved,
            "learner_stub_unchanged": stub_git_clean and (stub_hash_before == stub_hash_after),
            "stub_sha256": stub_hash_after,
            "example_sha256": example_hash_after,
            "cases": case_results,
        },
    }

    RESULTS_JSON.write_text(json.dumps(results_payload, indent=2) + "\n", encoding="utf-8")
    write_evidence_md(results_payload)
    write_maintenance_md(results_payload)

    print(
        f"Saved artifacts: {RESULTS_JSON.relative_to(ROOT)}, "
        f"{EVIDENCE_MD.relative_to(ROOT)}, {MAINTENANCE_MD.relative_to(ROOT)}"
    )
    return 0


def write_evidence_md(data: dict):
    tv = data["tool_versions"]
    val = data["validation"]
    mv = data["metadata_validation"]

    lines = [
        "# R06-T038 Evidence: `exercises/practice/rotational-cipher`",
        "",
        "- **Student:** Yash Jit (`2601010399`)",
        "- **Task:** R06-T038 (Task 5 of 5)",
        "- **Exercise:** `exercises/practice/rotational-cipher`",
        f"- **Metadata config:** `{mv['config_path']}` (`valid={mv['valid']}`)",
        f"- **Resolved paths from `.meta/config.json`:** solution=`{mv['declared_roles']['solution'][0]}`, test=`{mv['declared_roles']['test'][0]}`, example=`{mv['declared_roles']['example'][0]}`, editor=`{mv['declared_roles']['editor']}`",
        f"- **Validator command:** `{val['validator_command']}` (in temporary copy)",
        f"- **Validator return code:** `{val['validator_returncode']}`",
        f"- **Executed cases:** `{val['executed_cases']}` / `{val['expected_enabled_cases']}` (`{val['passed_cases_count']}` passed, `{val['failed_cases_count']}` failed)",
        f"- **Learner stub unsolved & unchanged:** `unsolved={val['learner_stub_unsolved']}`, `unchanged={val['learner_stub_unchanged']}` (SHA-256: `{val['stub_sha256']}`)",
        "",
        "## 1. Deliberately Invalid Metadata Fixtures (Temporary Copies Only)",
        "",
        "| Fixture Name | Mutation Description | Checker `valid` | Expected Reason Prefix | Actual Failure Reason | Failed as Intended |",
        "|--------------|----------------------|-----------------|------------------------|-----------------------|--------------------|",
    ]

    for fr in data["invalid_metadata_fixtures"]:
        lines.append(
            f"| `{fr['fixture']}` | {fr['description']} | `{fr['checker_valid']}` | "
            f"`{fr['expected_reason_prefix']}` | `{fr['actual_reason']}` | "
            f"{'PASS' if fr['failed_for_intended_reason'] else 'FAIL'} |"
        )

    lines.extend(
        [
            "",
            "## 2. Canonical Test Cases (Inputs, Expected vs. Actual)",
            "",
            "| # | Test Case | Distance (`-v distance=`) | Input Text | Return Code | Expected Output | Actual Output | Result |",
            "|---|-----------|---------------------------|------------|-------------|-----------------|---------------|--------|",
        ]
    )

    for idx, c in enumerate(val["cases"], start=1):
        lines.append(
            f"| {idx} | `{c['name']}` | `{c['distance']}` | `{c['input']}` | `{c['returncode']}` | "
            f"`{c['expected_output']}` | `{c['actual_output']}` | {'PASS' if c['passed'] else 'FAIL'} |"
        )

    lines.extend(
        [
            "",
            "## 3. Environment & Tool Versions",
            "",
            f"- **OS:** `{tv['os']}`",
            f"- **Python 3:** `{tv['python3']}`",
            f"- **GNU Awk (`gawk`):** `{tv['gawk']}`",
            f"- **System `awk`:** `{tv['awk']}`",
            f"- **Bats:** `{tv['bats']}`",
            f"- **Bash:** `{tv['bash']}`",
            f"- **jq:** `{tv['jq']}`",
            f"- **Git:** `{tv['git']}`",
            "",
        ]
    )

    EVIDENCE_MD.write_text("\n".join(lines), encoding="utf-8")


def write_maintenance_md(data: dict):
    tv = data["tool_versions"]
    mv = data["metadata_validation"]
    roles = mv["declared_roles"]

    lines = [
        "# Maintenance & Metadata Map: `exercises/practice/rotational-cipher`",
        "",
        "## 1. Declared File Map in `exercises/practice/rotational-cipher/.meta/config.json`",
        "",
        "Parsing the `files` object of `exercises/practice/rotational-cipher/.meta/config.json` directly (without filename heuristics) yields the following declared paths, all of which resolve strictly inside `exercises/practice/rotational-cipher/`:",
        "",
        "| Role (`files.<key>`) | Declared Path in `.meta/config.json` | Repository-Relative Path | Exists Inside Exercise Root | Purpose |",
        "|----------------------|--------------------------------------|--------------------------|-----------------------------|---------|",
        f"| `files.solution[0]` | `{roles['solution'][0]}` | `exercises/practice/rotational-cipher/{roles['solution'][0]}` | `True` | Learner starter stub (unsolved in repository; invokes `exit 1` with `\"Implement this solution\"`). |",
        f"| `files.test[0]` | `{roles['test'][0]}` | `exercises/practice/rotational-cipher/{roles['test'][0]}` | `True` | Bats test suite executing `gawk -f rotational-cipher.awk -v distance=<k>` across all 10 cases. |",
        f"| `files.example[0]` | `{roles['example'][0]}` | `exercises/practice/rotational-cipher/{roles['example'][0]}` | `True` | Maintained reference solution using `@load \"ordchr\"`, `FS = \"\"`, `OFS = \"\"`, and modular ASCII shifting. |",
        f"| `files.editor` | `{roles['editor']}` (not declared / empty) | *(none)* | *(n/a — optional)* | Optional additional read-only files copied into the test runner directory when present (`jq -r '.files.editor[]?'`). |",
        "",
        "### Other Committed Exercise Files in `exercises/practice/rotational-cipher/`",
        "- `exercises/practice/rotational-cipher/bats-extra.bash` — Shared Bats assertion helper loaded by `test-rotational-cipher.bats` (`load bats-extra`).",
        "- `exercises/practice/rotational-cipher/.meta/tests.toml` — Canonical test case UUIDs and descriptions synchronized via `configlet`.",
        "- `exercises/practice/rotational-cipher/.meta/template.j2` — Jinja2 template used by the track test generator (`bin/test_generator.py`) to render `test-rotational-cipher.bats` from problem-specifications canonical data.",
        "- `exercises/practice/rotational-cipher/.docs/instructions.md` & `instructions.append.md` — Problem instructions and the track-specific note explaining GNU Awk's `@load \"ordchr\"` extension.",
        "",
        "---",
        "",
        "## 2. How the Runner (`bin/validate_one_exercise`) Finds the Test File and Reference Solution",
        "",
        "Reading `bin/validate_one_exercise` line by line shows that the runner **never guesses filenames by pattern matching**; instead, it changes into the exercise directory and queries `.meta/config.json` using `jq`:",
        "",
        "1. **Enters the exercise directory and locates `.meta/config.json` (lines 15–18):**",
        "   ```bash",
        "   cd \"$1\" || die \"Cannot cd to $1\"",
        "   config=./.meta/config.json",
        "   [[ -f ${config} ]] || die \"no $config file: you're in the wrong directory\"",
        "   ```",
        "2. **Extracts the learner stub path from `.files.solution[0]` (lines 23–24):**",
        "   ```bash",
        "   stub=$(jq -r '.files.solution[0]' \"$config\")",
        "   [[ -f ${stub} ]] || die \"Missing stub file for $exercise\"",
        "   ```",
        "   For `rotational-cipher`, `stub` resolves to `rotational-cipher.awk`.",
        "3. **Extracts the Bats test file path from `.files.test[0]` (lines 26–27):**",
        "   ```bash",
        "   tests=$(jq -r '.files.test[0]' \"$config\")",
        "   [[ -f ${tests} ]] || die \"Missing tests file for $exercise\"",
        "   ```",
        "   For `rotational-cipher`, `tests` resolves to `test-rotational-cipher.bats`.",
        "4. **Extracts the maintained reference path from `.files.example[0] // .files.exemplar[0]` (lines 29–30):**",
        "   ```bash",
        "   solution=$(jq -r '.files.example[0] // .files.exemplar[0]' \"$config\")",
        "   [[ -f ${solution} ]] || die \"Missing solution file for $exercise\"",
        "   ```",
        "   For practice exercises like `rotational-cipher`, `.files.example[0]` is non-null, so `solution` resolves to `.meta/example.awk` (whereas concept exercises use `.files.exemplar[0]`).",
        "5. **Extracts optional editor files from `.files.editor[]?` (line 33):**",
        "   ```bash",
        "   readarray -t editor_files < <(jq -r '.files.editor[]?' \"$config\")",
        "   ```",
        "6. **Verify-and-substitute in an ephemeral `mktemp -d` directory (lines 37–58):**",
        "   - Lines 37–41 verify that `${tests}` contains exactly one commented skip directive (`# [[ $BATS_RUN_SKIPPED == \"true\" ]] || skip`).",
        "   - Lines 51–54 create `dir=$(mktemp -d)` (registered with `trap cleanup EXIT`), copy `${solution}` (`.meta/example.awk`) over `${dir}/${stub}` (`rotational-cipher.awk`), and copy `${tests}`, `bats-extra.bash`, and `${editor_files[@]}` into `${dir}`.",
        "   - Lines 57–58 `cd \"${dir}\"` and execute `BATS_RUN_SKIPPED=true bats \"${tests}\"`, so every test in `test-rotational-cipher.bats` runs `gawk -f rotational-cipher.awk ...` against the copied reference solution without modifying the working tree.",
        "",
        "---",
        "",
        "## 3. Distinction Between Committed Source Files and Generated / Ephemeral Artifacts",
        "",
        "| Category | Files / Paths | Lifecycle & Rules |",
        "|----------|---------------|-------------------|",
        "| **Committed & Maintained Source Files** | `exercises/practice/rotational-cipher/.meta/config.json`<br>`exercises/practice/rotational-cipher/.meta/example.awk`<br>`exercises/practice/rotational-cipher/.meta/template.j2`<br>`exercises/practice/rotational-cipher/.meta/tests.toml`<br>`exercises/practice/rotational-cipher/.docs/instructions.md`<br>`exercises/practice/rotational-cipher/.docs/instructions.append.md`<br>`exercises/practice/rotational-cipher/rotational-cipher.awk` *(unsolved stub)*<br>`exercises/practice/rotational-cipher/bats-extra.bash` | Checked into git and maintained across the track. Learner stub `rotational-cipher.awk` must remain unsolved in git. |",
        "| **Committed Track-Generated Test Suite** | `exercises/practice/rotational-cipher/test-rotational-cipher.bats` | Committed in git (`# generated on ...`), but generated from `.meta/template.j2`, `.meta/tests.toml`, and `problem-specifications` via `bin/test_generator.py` — must be updated through its template/metadata source rather than hand-edited. |",
        "| **Runtime Ephemeral Temp Directories** | `mktemp -d` inside `bin/validate_one_exercise`<br>`tempfile.TemporaryDirectory` (`R06-T038-*`) inside `work/R06-T038/check.py` | Created in `/tmp` (or `$TMPDIR`) during validation where `.meta/example.awk` is copied over `rotational-cipher.awk` and where invalid `config.json` fixtures are tested; automatically deleted on process exit. |",
        "| **Task Verification & Evidence Artifacts** | `work/R06-T038/check.py`<br>`work/R06-T038/MAINTENANCE.md`<br>`work/R06-T038/evidence.md`<br>`work/R06-T038/results.json` | Included in the coursework PR to the `s-and-ai-ru-4/awk` organisation fork for grading verification, and must be removed from any later upstream-bound branch. |",
        "",
        "---",
        "",
        "## 4. Verification of Deliberately Invalid Metadata Fixtures",
        "",
        "To prove that `work/R06-T038/check.py` enforces path containment and file existence strictly from `.meta/config.json`, the checker runs three mutated temporary fixtures (while confirming the real `config.json` passes):",
        "",
        "| Fixture | Mutated `.meta/config.json` Entry | Expected Failure Reason Prefix | Actual Checker Output |",
        "|---------|-----------------------------------|--------------------------------|-----------------------|",
    ]

    for fr in data["invalid_metadata_fixtures"]:
        lines.append(
            f"| `{fr['fixture']}` | {fr['description']} | `{fr['expected_reason_prefix']}` | `{fr['actual_reason']}` |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 5. Tool Versions and Verification Limits",
            "",
            "### Tool Versions",
            f"- **OS / Kernel:** `{tv['os']}`",
            f"- **Python 3:** `{tv['python3']}`",
            f"- **GNU Awk (`gawk`):** `{tv['gawk']}`",
            f"- **System `awk`:** `{tv['awk']}`",
            f"- **Bats:** `{tv['bats']}`",
            f"- **Bash:** `{tv['bash']}`",
            f"- **jq:** `{tv['jq']}`",
            f"- **Git:** `{tv['git']}`",
            "",
            "### What Could Not Be Verified",
            "- **`configlet` regeneration against remote `problem-specifications`:** Because `test-rotational-cipher.bats` is already up to date with `.meta/tests.toml` (all 10 enabled cases present and passing) and network fetching of `configlet` / `problem-specifications` is not required when no canonical test diff is requested, regeneration via `bin/test_generator.py` was inspected statically rather than re-run against an external `problem-specifications` checkout.",
            "",
        ]
    )

    MAINTENANCE_MD.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
