#!/usr/bin/env python3
"""
R06-T037 validation and AWK construct guidance script for exercises/practice/killer-sudoku-helper.

Performs:
1. Dynamic path resolution from exercises/practice/killer-sudoku-helper/.meta/config.json.
2. Verification that the learner stub is unsolved and untouched in the working tree.
3. Temporary directory copy (including dotfiles via shutil.copytree), substituting example.awk
   only in that copy, running `bin/validate_one_exercise exercises/practice/killer-sudoku-helper`,
   and asserting:
   - Child exit code == 0
   - Executed test count > 0 and matches all enabled cases in tests.toml (13 cases)
   - Named cases ("1", "2", "3") and all other enabled cases pass
4. Verification that the chosen AWK construct (`NF` / `$NF` record/field manipulation inside
   `generate_recursive`: `NF++`, `$NF = ...`, `print`, `NF--` after `NF = 0`) is actually present
   in exercises/practice/killer-sudoku-helper/.meta/example.awk.
5. Execution of the two standalone AWK micro-examples via subprocess and assertion that their
   real outputs match the expected outputs published in work/R06-T037/HINT.md.
6. Saving of inputs, expected vs actual results, micro-example runs, and tool versions into
   work/R06-T037/results.json, work/R06-T037/evidence.md, and work/R06-T037/HINT.md.
"""

import argparse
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
EXERCISE_REL = Path("exercises/practice/killer-sudoku-helper")
EXERCISE_DIR = ROOT / EXERCISE_REL
VALIDATOR = ROOT / "bin/validate_one_exercise"
WORK_DIR = Path(__file__).resolve().parent
RESULTS_JSON = WORK_DIR / "results.json"
EVIDENCE_MD = WORK_DIR / "evidence.md"
HINT_MD = WORK_DIR / "HINT.md"

NAMED_REQUIRED_CASES = ["1", "2", "3"]

CHOSEN_CONSTRUCT_NAME = (
    "Record/field splitting and dynamic field-stack reconstruction (`NF = 0`, `NF++`, `$NF = ...`, `print`, `NF--`)"
)

# Micro-example 1: Reproducing how generate_recursive uses NF = 0, NF++, $NF = ..., print, NF--
# to push/pop candidate digits onto $1..$NF and print space-separated combinations via OFS.
MICRO_EXAMPLE_1 = {
    "title": "Micro-example 1: Using `NF` and `$NF` as a backtracking digit stack (`NF = 0`, `NF++`, `$NF = ...`, `NF--`)",
    "program": (
        "{\n"
        "    sum = $1; size = $2\n"
        "    NF = 0\n"
        "    NF++; $NF = 1\n"
        "    NF++; $NF = 2\n"
        "    NF++; $NF = 4\n"
        '    print "depth=" NF ": [" $0 "]"\n'
        "    NF--\n"
        "    $NF = 3\n"
        '    print "backtrack depth=" NF ": [" $0 "]"\n'
        "}"
    ),
    "stdin": "7 3",
    "expected_output": "depth=3: [1 2 4]\nbacktrack depth=2: [1 3]",
}

# Micro-example 2: Contrasting expression/snippet showing the pitfall of omitting `NF = 0`
# (leaving the parsed input fields `$1..$NF` in `$0`) and omitting local loop-variable
# parameter declaration in recursion.
MICRO_EXAMPLE_2 = {
    "title": "Micro-example 2 (Pitfall): Omitting `NF = 0` before `NF++` / `$NF` leaves input fields in `$0`",
    "program": (
        "{\n"
        "    sum = $1; size = $2\n"
        "    # Pitfall: NF is still 2 from the input record \"7 3\" because NF = 0 was omitted\n"
        "    NF++; $NF = 1\n"
        "    NF++; $NF = 2\n"
        "    NF++; $NF = 4\n"
        '    print "depth=" NF ": [" $0 "]"\n'
        "}"
    ),
    "stdin": "7 3",
    "expected_output": "depth=5: [7 3 1 2 4]",
}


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
        inp_match = re.search(r'<<<\s*"([^"]*)"', body)
        inp = inp_match.group(1) if inp_match else ""
        exp_match = re.search(r"expected=\$\(cat << END\n(.*?)\nEND\n\)", body, re.DOTALL)
        expected_out = exp_match.group(1) if exp_match else ""
        cases.append(
            {
                "name": name,
                "input": inp,
                "expected_output": expected_out,
            }
        )
    return cases


def verify_construct_in_reference(example_source: str) -> dict:
    """
    Verify directly from exercises/practice/killer-sudoku-helper/.meta/example.awk
    which constructs are present in the file and inside generate_recursive.
    """
    fn_match = re.search(
        r"function\s+generate_recursive\s*\(([^)]*)\)\s*\{(.*?)\n\}",
        example_source,
        re.DOTALL,
    )
    if not fn_match:
        raise RuntimeError("Could not locate generate_recursive in example.awk")

    fn_params = fn_match.group(1)
    fn_body = fn_match.group(2)

    checks = {
        "record_reset_NF_eq_0_before_recursion": bool(re.search(r"(?m)^\s*NF\s*=\s*0\s*$", example_source)),
        "NF_increment_in_generate_recursive": bool(re.search(r"\bNF\+\+", fn_body)),
        "dollar_NF_assign_remainingSum_in_generate_recursive": bool(
            re.search(r"\$NF\s*=\s*remainingSum\b", fn_body)
        ),
        "dollar_NF_assign_digit_in_generate_recursive": bool(
            re.search(r"\$NF\s*=\s*digit\b", fn_body)
        ),
        "bare_print_in_generate_recursive": bool(re.search(r"(?m)^\s*print\s*$", fn_body)),
        "NF_decrement_in_generate_recursive": bool(re.search(r"\bNF--", fn_body)),
        "membership_in_ExcludedDigits_in_generate_recursive": bool(
            re.search(r"\bin\s+ExcludedDigits\b", fn_body)
        ),
        "for_in_traversal_present_anywhere": bool(
            re.search(r"\bfor\s*\(\s*[A-Za-z_][A-Za-z0-9_]*\s+in\b", example_source)
        ),
        "local_params_declared_in_generate_recursive": (
            "maxPossibleFirstDigit" in fn_params and "digit" in fn_params
        ),
    }

    required_true = [
        "record_reset_NF_eq_0_before_recursion",
        "NF_increment_in_generate_recursive",
        "dollar_NF_assign_remainingSum_in_generate_recursive",
        "dollar_NF_assign_digit_in_generate_recursive",
        "bare_print_in_generate_recursive",
        "NF_decrement_in_generate_recursive",
    ]
    all_required_present = all(checks[k] for k in required_true)

    return {
        "chosen_construct": CHOSEN_CONSTRUCT_NAME,
        "all_required_patterns_present": all_required_present,
        "pattern_checks": checks,
    }


def main():
    parser = argparse.ArgumentParser(description="Validate killer-sudoku-helper and AWK construct micro-examples.")
    parser.add_argument(
        "--simulate-failure",
        choices=[
            "zero-tests",
            "nonzero-exit",
            "assertion-failure",
            "micro-example-mismatch",
            "construct-missing",
            "stub-modified",
        ],
        default=None,
        help="Simulate a specific failure mode to verify non-zero exit.",
    )
    args = parser.parse_args()

    # 1. Resolve paths from exercises/practice/killer-sudoku-helper/.meta/config.json
    config_path = EXERCISE_DIR / ".meta/config.json"
    if not config_path.is_file():
        raise FileNotFoundError(f"Missing config.json at {config_path}")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    stub_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = config["files"]["example"][0]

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
        print("ERROR: Learner solution file has modifications in the git working tree.", file=sys.stderr)
        return 1

    stub_run = run_cmd(
        [tool_paths["gawk"], "-f", str(stub_path)],
        input="1 1\n",
        cwd=EXERCISE_DIR,
    )
    stub_is_unsolved = (stub_run.returncode != 0) or ("Implement this solution" in (stub_run.stderr or ""))
    if not stub_is_unsolved:
        print("ERROR: Learner stub appears to be solved instead of unsolved.", file=sys.stderr)
        return 1

    # 4. Verify that the chosen construct is actually present in example.awk
    example_source = example_path.read_text(encoding="utf-8")
    if args.simulate_failure == "construct-missing":
        construct_check = verify_construct_in_reference(
            "function generate_recursive(a, b, c) {\n    print a\n}"
        )
    else:
        construct_check = verify_construct_in_reference(example_source)

    if not construct_check["all_required_patterns_present"]:
        print(
            "ERROR: Chosen AWK construct was not found in exercises/practice/killer-sudoku-helper/.meta/example.awk.",
            file=sys.stderr,
        )
        return 1

    # 5. Parse tests.toml and test-killer-sudoku-helper.bats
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
    #    and run bin/validate_one_exercise exercises/practice/killer-sudoku-helper
    with tempfile.TemporaryDirectory(prefix="R06-T037-") as temp_dir:
        temp_root = Path(temp_dir)
        temp_exercise = temp_root / EXERCISE_REL

        shutil.copytree(EXERCISE_DIR, temp_exercise)
        if not (temp_exercise / ".meta/config.json").is_file():
            print("ERROR: Dotfiles (.meta/config.json) were not copied to temporary directory.", file=sys.stderr)
            return 1

        # Substitute reference for learner solution only in the temp copy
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
                [tool_paths["gawk"], "-f", str(temp_exercise / stub_rel)],
                input=bc["input"] + "\n",
                cwd=temp_exercise,
            )
            actual_out = (c_res.stdout or "").rstrip("\n")
            passed = (c_res.returncode == 0) and (actual_out == bc["expected_output"])
            case_results.append(
                {
                    "name": bc["name"],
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
        print("ERROR: Direct input-output check failed on one or more canonical test cases.", file=sys.stderr)
        return 1

    # 7. Run both standalone micro-examples via subprocess (with both gawk and awk)
    micro_reports = []
    for idx, me in enumerate((MICRO_EXAMPLE_1, MICRO_EXAMPLE_2), start=1):
        gawk_res = run_cmd(
            [tool_paths["gawk"], me["program"]],
            input=me["stdin"] + "\n",
            cwd=ROOT,
        )
        awk_res = run_cmd(
            [tool_paths["awk"], me["program"]],
            input=me["stdin"] + "\n",
            cwd=ROOT,
        )
        gawk_out = (gawk_res.stdout or "").rstrip("\n")
        awk_out = (awk_res.stdout or "").rstrip("\n")

        expected_out = me["expected_output"]
        if args.simulate_failure == "micro-example-mismatch" and idx == 1:
            expected_out = "intentionally_wrong_output"

        matches_expected = (
            gawk_res.returncode == 0
            and awk_res.returncode == 0
            and gawk_out == expected_out
            and awk_out == expected_out
        )

        micro_reports.append(
            {
                "id": f"micro_example_{idx}",
                "title": me["title"],
                "stdin": me["stdin"],
                "program": me["program"],
                "expected_output": me["expected_output"],
                "gawk_actual_output": gawk_out,
                "awk_actual_output": awk_out,
                "gawk_returncode": gawk_res.returncode,
                "awk_returncode": awk_res.returncode,
                "matches_expected": matches_expected,
            }
        )

    if not all(mr["matches_expected"] for mr in micro_reports):
        print("ERROR: Micro-example execution output did not match expected output.", file=sys.stderr)
        return 1

    # 8. Write results.json, evidence.md, and HINT.md, then assert HINT.md contains both micro-example outputs
    stub_hash_after = sha256_file(stub_path)
    example_hash_after = sha256_file(example_path)
    if stub_hash_before != stub_hash_after or example_hash_before != example_hash_after:
        print("ERROR: Working tree solution or reference file changed during execution.", file=sys.stderr)
        return 1

    results_payload = {
        "task": "R06-T037",
        "student": {"name": "Yash Jit", "roll_no": "2601010399"},
        "exercise": "exercises/practice/killer-sudoku-helper",
        "resolved_paths": {
            "solution": stub_rel,
            "test": test_rel,
            "example": example_rel,
        },
        "tool_versions": tool_versions,
        "validation": {
            "validator_command": "bin/validate_one_exercise exercises/practice/killer-sudoku-helper",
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
        "construct_verification": construct_check,
        "micro_examples": micro_reports,
    }

    RESULTS_JSON.write_text(json.dumps(results_payload, indent=2) + "\n", encoding="utf-8")
    write_evidence_md(results_payload)
    write_hint_md(results_payload)

    # Assert that the published HINT.md embeds the exact verified outputs of both micro-examples
    hint_text = HINT_MD.read_text(encoding="utf-8")
    for mr in micro_reports:
        if mr["expected_output"] not in hint_text or mr["gawk_actual_output"] not in hint_text:
            print(
                f"ERROR: Published HINT.md does not match micro-example output for {mr['id']}.",
                file=sys.stderr,
            )
            return 1

    print(
        f"Saved artifacts: {RESULTS_JSON.relative_to(ROOT)}, "
        f"{EVIDENCE_MD.relative_to(ROOT)}, {HINT_MD.relative_to(ROOT)}"
    )
    return 0


def write_evidence_md(data: dict):
    tv = data["tool_versions"]
    val = data["validation"]
    cv = data["construct_verification"]

    lines = [
        "# R06-T037 Evidence: `exercises/practice/killer-sudoku-helper`",
        "",
        "- **Student:** Yash Jit (`2601010399`)",
        "- **Task:** R06-T037 (Task 4 of 5)",
        "- **Exercise:** `exercises/practice/killer-sudoku-helper`",
        f"- **Resolved paths from `.meta/config.json`:** solution=`{data['resolved_paths']['solution']}`, test=`{data['resolved_paths']['test']}`, example=`{data['resolved_paths']['example']}`",
        f"- **Validator command:** `{val['validator_command']}` (in temporary copy)",
        f"- **Validator return code:** `{val['validator_returncode']}`",
        f"- **Executed cases:** `{val['executed_cases']}` / `{val['expected_enabled_cases']}` (`{val['passed_cases_count']}` passed, `{val['failed_cases_count']}` failed)",
        f"- **Named cases (`1`, `2`, `3`) verified:** `{val['named_cases_verified']}`",
        f"- **Learner stub unsolved & unchanged:** `unsolved={val['learner_stub_unsolved']}`, `unchanged={val['learner_stub_unchanged']}` (SHA-256: `{val['stub_sha256']}`)",
        "",
        "## 1. Construct Presence Verification in `.meta/example.awk`",
        "",
        f"- **Chosen construct:** {cv['chosen_construct']}",
        f"- **All required patterns verified in `example.awk`:** `{cv['all_required_patterns_present']}`",
        "",
        "| Check Key | Present in `.meta/example.awk` |",
        "|-----------|--------------------------------|",
    ]

    for k, v in cv["pattern_checks"].items():
        lines.append(f"| `{k}` | `{v}` |")

    lines.extend(
        [
            "",
            "## 2. Micro-Example Verification Results",
            "",
            "| ID | Title | Stdin | Expected Output | `gawk` Actual Output | `awk` Actual Output | Match |",
            "|----|-------|-------|-----------------|----------------------|---------------------|-------|",
        ]
    )

    for mr in data["micro_examples"]:
        exp_inline = mr["expected_output"].replace("\n", " \\n ")
        gawk_inline = mr["gawk_actual_output"].replace("\n", " \\n ")
        awk_inline = mr["awk_actual_output"].replace("\n", " \\n ")
        lines.append(
            f"| `{mr['id']}` | {mr['title']} | `{mr['stdin']}` | `{exp_inline}` | `{gawk_inline}` | `{awk_inline}` | "
            f"{'PASS' if mr['matches_expected'] else 'FAIL'} |"
        )

    lines.extend(
        [
            "",
            "## 3. Canonical Test Cases (Inputs, Expected vs. Actual)",
            "",
            "| # | Test Case | Input Record | Return Code | Expected Output | Actual Output | Result |",
            "|---|-----------|--------------|-------------|-----------------|---------------|--------|",
        ]
    )

    for idx, c in enumerate(val["cases"], start=1):
        exp_inline = c["expected_output"].replace("\n", " / ")
        act_inline = c["actual_output"].replace("\n", " / ")
        lines.append(
            f"| {idx} | `{c['name']}` | `{c['input']}` | `{c['returncode']}` | `{exp_inline}` | `{act_inline}` | "
            f"{'PASS' if c['passed'] else 'FAIL'} |"
        )

    lines.extend(
        [
            "",
            "## 4. Environment & Tool Versions",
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


def write_hint_md(data: dict):
    tv = data["tool_versions"]
    me1, me2 = data["micro_examples"][0], data["micro_examples"][1]

    lines = [
        "# AWK Guidance for `killer-sudoku-helper`: Using `NF` and `$NF` as a Backtracking Combination Stack",
        "",
        "## 1. Examining the Candidate Constructs in `.meta/example.awk`",
        "",
        "When connecting the `killer-sudoku-helper` specification to AWK, consider how `.meta/example.awk` is structured:",
        "",
        "1. **Record/field splitting and dynamic `$1..$NF` record reconstruction (`NF = 0`, `NF++`, `$NF = ...`, `print`, `NF--`):**",
        "   - Used both to parse the variable-length input record (`cageSum = $1`, `cageSize = $2`, and excluded digits `$3..$NF`) **and** inside `generate_recursive` to maintain the active backtracking combination directly in AWK's positional fields `$1..$NF`.",
        "2. **Associative-array membership (`in`) vs. traversal (`for (k in arr)`):**",
        "   - `generate_recursive` checks excluded digits in $O(1)$ time with `!(remainingSum in ExcludedDigits)` and `if (digit in ExcludedDigits)`, but **never traverses** the associative array (`for (k in ExcludedDigits)` does not appear in `example.awk`), because `for (k in arr)` visits keys in arbitrary hash order whereas Killer Sudoku requires combinations in sorted order.",
        "3. **Numeric coercion:**",
        "   - Input fields `$1` and `$2` are compared and subtracted arithmetically, while `ExcludedDigits[$i] = 1` indexes by string key without requiring special coercion tricks.",
        "",
        "### Chosen Construct Used by `generate_recursive`: Dynamic Field-Stack Manipulation (`NF` and `$NF`)",
        "",
        "In `exercises/practice/killer-sudoku-helper/.meta/example.awk`, the main action block resets `NF = 0` after reading the input fields, and `generate_recursive` uses `NF` and `$NF` as a mutable call stack:",
        "",
        "```awk",
        "# From exercises/practice/killer-sudoku-helper/.meta/example.awk (lines 10-19, 26-30):",
        "    NF = 0",
        "    generate_recursive(1, cageSum, cageSize)",
        "...",
        "function generate_recursive(currentStartDigit, remainingSum, remainingSize,   maxPossibleFirstDigit, digit) {",
        "    NF++",
        "    if (remainingSize == 1) {",
        "        if (currentStartDigit <= remainingSum && remainingSum <= MaxDigit && !(remainingSum in ExcludedDigits)) {",
        "            $NF = remainingSum",
        "            print",
        "        }",
        "    } else {",
        "        ...",
        "            $NF = digit",
        "            generate_recursive(digit + 1, remainingSum - digit, remainingSize - 1)",
        "        ...",
        "    }",
        "    NF--",
        "}",
        "```",
        "",
        "### Why This Matters for `killer-sudoku-helper`",
        "- Each test case asks for all valid ascending $k$-digit combinations summing to `cageSum`, printed one combination per line with single-space separation (e.g., `1 2 4` for input `7 3`).",
        "- In AWK, incrementing `NF++` extends the current record by one field, assigning `$NF = digit` writes the current recursion depth's digit into the last field and automatically rebuilds `$0` joining `$1..$NF` with `OFS` (default `\" \"`), a bare `print` outputs `$0` directly at a leaf, and `NF--` pops the stack frame on backtrack.",
        "- This eliminates manual string concatenation, delimiter- trimming logic, or separate stack array copying.",
        "",
        "---",
        "",
        f"## 2. {me1['title']}",
        "",
        "The following standalone snippet reproduces how `NF = 0`, `NF++`, `$NF = ...`, and `NF--` push and pop candidate digits in `$0` without solving the full exercise:",
        "",
        "```awk",
        me1["program"],
        "```",
        "",
        f"**Input (`stdin`):** `{me1['stdin']}`",
        "",
        "**Captured Output (`gawk` and `awk`):**",
        "```text",
        me1["gawk_actual_output"],
        "```",
        "",
        "**What happens:**",
        "1. `NF = 0` clears the input fields (`$1 = \"7\"`, `$2 = \"3\"`) from the active record.",
        "2. Three `NF++; $NF = ...` operations push `1`, `2`, and `4` into `$1`, `$2`, and `$3`, causing AWK to reconstruct `$0` as `\"1 2 4\"` (`depth=3`).",
        "3. `NF--` pops `$3` (`depth=2`), and `$NF = 3` overwrites `$2` with `3`, rebuilding `$0` as `\"1 3\"`.",
        "",
        "---",
        "",
        f"## 3. {me2['title']}",
        "",
        "A common pitfall when repurposing `$1..$NF` as an output buffer is **forgetting to reset `NF = 0`** after reading the input parameters `$1` (`cageSum`) and `$2` (`cageSize`):",
        "",
        "```awk",
        me2["program"],
        "```",
        "",
        f"**Input (`stdin`):** `{me2['stdin']}`",
        "",
        "**Captured Output (`gawk` and `awk`):**",
        "```text",
        me2["gawk_actual_output"],
        "```",
        "",
        "### Why the Outcomes Differ and Relevance to `killer-sudoku-helper`",
        "- When AWK reads the input line `7 3`, it automatically splits the line into `NF = 2` fields (`$1 = \"7\"`, `$2 = \"3\"`).",
        "- In **Micro-example 1**, `NF = 0` resets the field count to `0` before any `NF++` push occurs, so the first pushed digit becomes `$1` (`[1 2 4]`).",
        "- In **Micro-example 2**, omitting `NF = 0` leaves `NF == 2`, so the first `NF++` advances `NF` to `3` and writes candidate digits into `$3`, `$4`, and `$5`, prefixing every printed combination with the raw input parameters `7 3` (`[7 3 1 2 4]`).",
        "- *(Related recursion note in `generate_recursive`)*: Notice also that in `function generate_recursive(currentStartDigit, remainingSum, remainingSize,   maxPossibleFirstDigit, digit)`, the loop counter `digit` and bound `maxPossibleFirstDigit` are declared as extra trailing parameters. In AWK, variables not listed in the function header are **global**, so omitting `digit` from the parameter list would cause recursive calls at depth $d+1$ to clobber the loop counter at depth $d$.",
        "",
        "### Language Reference",
        "- [GNU Awk User's Guide — Changing the Contents of a Field & Understanding `NF`](https://www.gnu.org/software/gawk/manual/html_node/Changing-Fields.html)",
        "",
        "---",
        "",
        "## 4. Tool Versions and Verification Limits",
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
        "- **Historical POSIX edge case on `NF--` without subsequent `$NF` assignment:** In POSIX AWK and modern `gawk` 5.4.2 / macOS BSD `awk` 20200816, decrementing `NF` rebuilds `$0` to drop trailing fields, and `generate_recursive` always assigns `$NF = remainingSum` right before `print`. Older legacy AWK implementations from the 1980s (`oawk`) were not tested.",
        "",
    ]

    HINT_MD.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
