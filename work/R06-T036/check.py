#!/usr/bin/env python3
"""
R06-T036 validation and approach comparison script for exercises/practice/acronym.

Performs:
1. Dynamic path resolution from exercises/practice/acronym/.meta/config.json.
2. Verification that the learner stub is unsolved and untouched in the working tree.
3. Temporary directory validation (including dotfiles via shutil.copytree) for BOTH:
   - Maintained reference implementation (exercises/practice/acronym/.meta/example.awk)
   - Genuinely different alternative implementation (work/R06-T036/alternative.awk)
   running `bin/validate_one_exercise exercises/practice/acronym` against each copy,
   checking child return codes and executed test counts (9 enabled cases in tests.toml).
4. Verification that the named cases ("basic", "lowercase words", "punctuation") and all
   other enabled cases pass against both implementations.
5. Structural comparison asserting that example.awk and alternative.awk differ in data
   representation, AST/construct usage, and control flow (not merely renamed variables).
6. Comparison on extra edge-case inputs (hyphenated phrase, apostrophes, extra whitespace,
   underscores, mixed punctuation) asserting identical outputs.
7. Generation of work/R06-T036/results.json, work/R06-T036/evidence.md, and work/R06-T036/HINT.md.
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
EXERCISE_REL = Path("exercises/practice/acronym")
EXERCISE_DIR = ROOT / EXERCISE_REL
VALIDATOR = ROOT / "bin/validate_one_exercise"
WORK_DIR = Path(__file__).resolve().parent
ALTERNATIVE_AWK = WORK_DIR / "alternative.awk"
RESULTS_JSON = WORK_DIR / "results.json"
EVIDENCE_MD = WORK_DIR / "evidence.md"
HINT_MD = WORK_DIR / "HINT.md"

NAMED_REQUIRED_CASES = [
    "basic",
    "lowercase words",
    "punctuation",
]

EXTRA_EDGE_CASES = [
    {
        "category": "hyphenated phrase",
        "input": "Liquid-crystal-display monitor",
        "expected": "LCDM",
    },
    {
        "category": "phrase with apostrophes",
        "input": "Thank George It's Friday! Don't Worry",
        "expected": "TGIFDW",
    },
    {
        "category": "extra whitespace and tabs",
        "input": "   As   \t  Soon \t\t As   Possible   ",
        "expected": "ASAP",
    },
    {
        "category": "underscore emphasis and punctuation",
        "input": "__Hyper_Text__ -- _Markup_ *Language*!",
        "expected": "HML",
    },
    {
        "category": "leading non-letter after hyphen",
        "input": "Self-__contained underwater - 'breathing' apparatus",
        "expected": "SCUBA",
    },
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
        expect_success = "assert_success" in body
        out_match = re.search(r'assert_output\s+"([^"]*)"', body)
        expected_out = out_match.group(1) if out_match else ""
        cases.append(
            {
                "name": name,
                "input": inp,
                "expect_success": expect_success,
                "expected_output": expected_out,
            }
        )
    return cases


def normalize_awk_skeleton(awk_source: str) -> str:
    """
    Strip comments, collapse whitespace, and replace user identifiers (keeping AWK
    keywords, built-in variables like FS/NF, and built-in functions like gsub/substr/length/toupper)
    with a generic token `ID`. If two files are merely variable-renamed versions of each other,
    their normalized skeletons will be identical.
    """
    RESERVED = {
        "BEGIN",
        "END",
        "FS",
        "NF",
        "NR",
        "FNR",
        "OFS",
        "ORS",
        "RS",
        "if",
        "else",
        "for",
        "while",
        "do",
        "in",
        "print",
        "printf",
        "gsub",
        "sub",
        "substr",
        "length",
        "toupper",
        "tolower",
        "split",
        "match",
        "gensub",
        "return",
        "function",
        "exit",
        "next",
    }
    no_comments = re.sub(r"#.*", "", awk_source)
    no_strings = re.sub(r'"(?:\\.|[^"\\])*"', '"STR"', no_comments)
    no_regex = re.sub(r"/(?:\\.|[^/\\])+/", "/REGEX/", no_strings)

    def repl_ident(match):
        tok = match.group(0)
        return tok if tok in RESERVED else "ID"

    normalized = re.sub(r"\b[A-Za-z_][A-Za-z0-9_]*\b", repl_ident, no_regex)
    return re.sub(r"\s+", " ", normalized).strip()


def analyze_structural_differences(ref_source: str, alt_source: str) -> dict:
    ref_nc = re.sub(r"#.*", "", ref_source)
    alt_nc = re.sub(r"#.*", "", alt_source)

    ref_skeleton = normalize_awk_skeleton(ref_source)
    alt_skeleton = normalize_awk_skeleton(alt_source)

    ref_features = {
        "uses_BEGIN_block": bool(re.search(r"\bBEGIN\b", ref_nc)),
        "sets_FS": bool(re.search(r"\bFS\s*=", ref_nc)),
        "iterates_NF_fields": bool(re.search(r"\bNF\b", ref_nc)),
        "uses_gsub": bool(re.search(r"\bgsub\s*\(", ref_nc)),
        "mutates_fields_dollar_i": bool(re.search(r"\$[A-Za-z_]", ref_nc)),
        "uses_length_dollar_0": bool(re.search(r"\blength\s*\(\s*\$0\s*\)", ref_nc)),
        "uses_regex_match_operator": bool(re.search(r"~", ref_nc)),
    }

    alt_features = {
        "uses_BEGIN_block": bool(re.search(r"\bBEGIN\b", alt_nc)),
        "sets_FS": bool(re.search(r"\bFS\s*=", alt_nc)),
        "iterates_NF_fields": bool(re.search(r"\bNF\b", alt_nc)),
        "uses_gsub": bool(re.search(r"\bgsub\s*\(", alt_nc)),
        "mutates_fields_dollar_i": bool(re.search(r"\$[A-Za-z_]", alt_nc)),
        "uses_length_dollar_0": bool(re.search(r"\blength\s*\(\s*\$0\s*\)", alt_nc)),
        "uses_regex_match_operator": bool(re.search(r"~", alt_nc)),
    }

    differing_axes = [
        k for k in ref_features if ref_features[k] != alt_features[k]
    ]

    return {
        "skeletons_differ": ref_skeleton != alt_skeleton,
        "ref_skeleton": ref_skeleton,
        "alt_skeleton": alt_skeleton,
        "ref_features": ref_features,
        "alt_features": alt_features,
        "differing_structural_axes": differing_axes,
        "differing_axes_count": len(differing_axes),
    }


def validate_implementation_in_temp(
    label: str,
    impl_source_path: Path,
    stub_rel: str,
    test_rel: str,
    example_rel: str,
    bats_cases: list,
    tool_paths: dict,
    simulate_failure: str = None,
):
    with tempfile.TemporaryDirectory(prefix=f"R06-T036-{label}-") as temp_dir:
        temp_root = Path(temp_dir)
        temp_exercise = temp_root / EXERCISE_REL

        # 1. Copy the whole exercise into a temp directory, including dotfiles
        shutil.copytree(EXERCISE_DIR, temp_exercise)
        if not (temp_exercise / ".meta/config.json").is_file():
            raise RuntimeError("Dotfiles (.meta/config.json) were not copied to temporary directory.")

        # 2. Substitute the implementation for BOTH example and learner solution in the temp copy
        #    so that bin/validate_one_exercise (which copies .meta/example.awk over stub) and
        #    direct invocations in the temp copy both test the target implementation.
        shutil.copy2(impl_source_path, temp_exercise / example_rel)
        shutil.copy2(impl_source_path, temp_exercise / stub_rel)

        # 3. Copy bin/validate_one_exercise into temp_root/bin/validate_one_exercise
        temp_bin_dir = temp_root / "bin"
        temp_bin_dir.mkdir(parents=True, exist_ok=True)
        temp_validator = temp_bin_dir / "validate_one_exercise"
        shutil.copy2(VALIDATOR, temp_validator)
        os.chmod(temp_validator, 0o755)

        if simulate_failure == "nonzero-exit":
            (temp_exercise / example_rel).write_text("BEGIN { exit 1 }\n", encoding="utf-8")
            (temp_exercise / stub_rel).write_text("BEGIN { exit 1 }\n", encoding="utf-8")
        elif simulate_failure == "zero-tests":
            (temp_exercise / test_rel).write_text(
                '#!/usr/bin/env bats\nload bats-extra\n# [[ $BATS_RUN_SKIPPED == "true" ]] || skip\n',
                encoding="utf-8",
            )

        val_res = run_cmd(
            [tool_paths["bash"], str(temp_validator), str(EXERCISE_REL)],
            cwd=temp_root,
        )
        val_output = (val_res.stdout or "") + (val_res.stderr or "")
        print(f"--- [{label}] bin/validate_one_exercise output ---")
        print(val_output, end="")

        plan_match = re.search(r"(?m)^1\.\.(\d+)\s*$", val_output)
        tap_lines = re.findall(r"(?m)^(ok|not ok)\s+(\d+)\s+(.*)$", val_output)
        executed_count = len(tap_lines)
        passed_names = [title.strip() for status, _num, title in tap_lines if status == "ok"]
        failed_names = [title.strip() for status, _num, title in tap_lines if status == "not ok"]

        # Capture individual expected vs actual outputs for all canonical cases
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

        print(
            f"[{label}] Executed cases: {executed_count} "
            f"(passed: {len(passed_names)}, failed: {len(failed_names)}, returncode: {val_res.returncode})"
        )

        return {
            "label": label,
            "source_path": str(impl_source_path.relative_to(ROOT)),
            "sha256": sha256_file(impl_source_path),
            "validator_returncode": val_res.returncode,
            "tap_plan_count": int(plan_match.group(1)) if plan_match else 0,
            "executed_count": executed_count,
            "passed_count": len(passed_names),
            "failed_count": len(failed_names),
            "passed_names": passed_names,
            "failed_names": failed_names,
            "cases": case_results,
        }


def main():
    parser = argparse.ArgumentParser(description="Validate and compare two AWK acronym implementations.")
    parser.add_argument(
        "--simulate-failure",
        choices=[
            "zero-tests",
            "nonzero-exit",
            "assertion-failure",
            "identical-structure",
            "stub-modified",
        ],
        default=None,
        help="Simulate a failure mode to verify non-zero exit.",
    )
    args = parser.parse_args()

    # 1. Resolve solution, test, and example paths from .meta/config.json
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

    for p in (stub_path, test_path, example_path, toml_path, VALIDATOR, ALTERNATIVE_AWK):
        if not p.is_file():
            raise FileNotFoundError(f"Required file not found: {p}")

    # 2. Gather tool versions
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
        input="Portable Network Graphics\n",
        cwd=EXERCISE_DIR,
    )
    stub_is_unsolved = (stub_run.returncode != 0) or ("Implement this solution" in (stub_run.stderr or ""))
    if not stub_is_unsolved:
        print("ERROR: Learner stub appears to be solved instead of unsolved.", file=sys.stderr)
        return 1

    # 4. Parse tests.toml and test-acronym.bats
    enabled_toml_cases = parse_tests_toml(toml_path)
    bats_cases = parse_bats_cases(test_path)
    expected_count = len(enabled_toml_cases)
    if expected_count == 0 or len(bats_cases) != expected_count:
        print(
            f"ERROR: Mismatch between tests.toml count ({expected_count}) and bats count ({len(bats_cases)}).",
            file=sys.stderr,
        )
        return 1

    # 5. Validate BOTH reference (example.awk) and alternative (work/R06-T036/alternative.awk) in temp copies
    ref_report = validate_implementation_in_temp(
        label="reference",
        impl_source_path=example_path,
        stub_rel=stub_rel,
        test_rel=test_rel,
        example_rel=example_rel,
        bats_cases=bats_cases,
        tool_paths=tool_paths,
        simulate_failure=args.simulate_failure if args.simulate_failure in ("zero-tests", "nonzero-exit") else None,
    )

    alt_report = validate_implementation_in_temp(
        label="alternative",
        impl_source_path=ALTERNATIVE_AWK,
        stub_rel=stub_rel,
        test_rel=test_rel,
        example_rel=example_rel,
        bats_cases=bats_cases,
        tool_paths=tool_paths,
        simulate_failure=None,
    )

    # Check child return codes and executed test counts for both implementations
    for rep in (ref_report, alt_report):
        if rep["validator_returncode"] != 0:
            print(
                f"ERROR: [{rep['label']}] validator exited with non-zero code {rep['validator_returncode']}.",
                file=sys.stderr,
            )
            return 1
        if rep["executed_count"] == 0 or rep["tap_plan_count"] == 0:
            print(f"ERROR: [{rep['label']}] zero tests were executed.", file=sys.stderr)
            return 1
        if rep["executed_count"] != expected_count or rep["passed_count"] != expected_count or rep["failed_count"] != 0:
            print(
                f"ERROR: [{rep['label']}] expected {expected_count} passing tests, got {rep['passed_count']} passed / {rep['failed_count']} failed.",
                file=sys.stderr,
            )
            return 1
        for named in NAMED_REQUIRED_CASES:
            if named not in rep["passed_names"]:
                print(f"ERROR: [{rep['label']}] required named case '{named}' did not pass.", file=sys.stderr)
                return 1
        for tc in enabled_toml_cases:
            if tc["test_name"] not in rep["passed_names"]:
                print(f"ERROR: [{rep['label']}] enabled case '{tc['test_name']}' did not pass.", file=sys.stderr)
                return 1
        if not all(c["passed"] for c in rep["cases"]):
            print(f"ERROR: [{rep['label']}] direct case output verification failed.", file=sys.stderr)
            return 1

    # Assert that both implementations agree on every canonical test case
    for rc, ac in zip(ref_report["cases"], alt_report["cases"]):
        if rc["actual_output"] != ac["actual_output"] or rc["returncode"] != ac["returncode"]:
            print(
                f"ERROR: Reference and alternative disagree on canonical case '{rc['name']}': "
                f"ref='{rc['actual_output']}' vs alt='{ac['actual_output']}'",
                file=sys.stderr,
            )
            return 1

    # 6. Assert structural difference (not just variable renaming)
    ref_text = example_path.read_text(encoding="utf-8")
    alt_text = ref_text if args.simulate_failure == "identical-structure" else ALTERNATIVE_AWK.read_text(encoding="utf-8")
    struct_diff = analyze_structural_differences(ref_text, alt_text)

    if not struct_diff["skeletons_differ"] or struct_diff["differing_axes_count"] < 5:
        print(
            "ERROR: Alternative implementation is not structurally distinct from reference implementation.",
            file=sys.stderr,
        )
        return 1

    # 7. Compare both implementations on extra edge-case inputs
    extra_comparisons = []
    for ec in EXTRA_EDGE_CASES:
        ref_ec = run_cmd(
            [tool_paths["gawk"], "-f", str(example_path)],
            input=ec["input"] + "\n",
            cwd=EXERCISE_DIR,
        )
        alt_ec = run_cmd(
            [tool_paths["gawk"], "-f", str(ALTERNATIVE_AWK)],
            input=ec["input"] + "\n",
            cwd=EXERCISE_DIR,
        )
        ref_out = (ref_ec.stdout or "").rstrip("\n")
        alt_out = (alt_ec.stdout or "").rstrip("\n")
        agree = (
            ref_ec.returncode == 0
            and alt_ec.returncode == 0
            and ref_out == alt_out
            and ref_out == ec["expected"]
        )
        extra_comparisons.append(
            {
                "category": ec["category"],
                "input": ec["input"],
                "expected_output": ec["expected"],
                "reference_output": ref_out,
                "alternative_output": alt_out,
                "agree": agree,
            }
        )

    if args.simulate_failure == "assertion-failure":
        extra_comparisons[0]["agree"] = False

    if not all(item["agree"] for item in extra_comparisons):
        print("ERROR: Reference and alternative disagreed on one or more extra inputs.", file=sys.stderr)
        return 1

    # 8. Confirm working tree files were not touched
    stub_hash_after = sha256_file(stub_path)
    example_hash_after = sha256_file(example_path)
    if stub_hash_before != stub_hash_after or example_hash_before != example_hash_after:
        print("ERROR: Working tree files were modified during check execution.", file=sys.stderr)
        return 1

    # 9. Write results.json, evidence.md, and HINT.md
    results_payload = {
        "task": "R06-T036",
        "student": {"name": "Yash Jit", "roll_no": "2601010399"},
        "exercise": "exercises/practice/acronym",
        "resolved_paths": {
            "solution": stub_rel,
            "test": test_rel,
            "example": example_rel,
        },
        "tool_versions": tool_versions,
        "learner_stub": {
            "unsolved": stub_is_unsolved,
            "unchanged_in_git": stub_git_clean and (stub_hash_before == stub_hash_after),
            "sha256": stub_hash_after,
        },
        "implementations": {
            "reference": ref_report,
            "alternative": alt_report,
        },
        "structural_comparison": struct_diff,
        "extra_edge_case_comparisons": extra_comparisons,
    }

    RESULTS_JSON.write_text(json.dumps(results_payload, indent=2) + "\n", encoding="utf-8")
    write_evidence_md(results_payload)
    write_hint_md(results_payload)

    print(
        f"Saved artifacts: {RESULTS_JSON.relative_to(ROOT)}, "
        f"{EVIDENCE_MD.relative_to(ROOT)}, {HINT_MD.relative_to(ROOT)}"
    )
    return 0


def write_evidence_md(data: dict):
    tv = data["tool_versions"]
    ref = data["implementations"]["reference"]
    alt = data["implementations"]["alternative"]
    sc = data["structural_comparison"]

    lines = [
        "# R06-T036 Evidence: Comparing Two AWK Approaches for `exercises/practice/acronym`",
        "",
        "- **Student:** Yash Jit (`2601010399`)",
        "- **Task:** R06-T036 (Task 3 of 5)",
        "- **Exercise:** `exercises/practice/acronym`",
        f"- **Resolved paths from `.meta/config.json`:** solution=`{data['resolved_paths']['solution']}`, test=`{data['resolved_paths']['test']}`, example=`{data['resolved_paths']['example']}`",
        f"- **Reference executed cases:** `{ref['executed_count']}` (`{ref['passed_count']}` passed, `{ref['failed_count']}` failed, exit code `{ref['validator_returncode']}`)",
        f"- **Alternative executed cases:** `{alt['executed_count']}` (`{alt['passed_count']}` passed, `{alt['failed_count']}` failed, exit code `{alt['validator_returncode']}`)",
        f"- **Learner stub unsolved & unchanged:** `unsolved={data['learner_stub']['unsolved']}`, `unchanged={data['learner_stub']['unchanged_in_git']}` (SHA-256: `{data['learner_stub']['sha256']}`)",
        "",
        "## 1. Canonical Test Cases (`tests.toml` / `test-acronym.bats`): Reference vs. Alternative",
        "",
        "| # | Test Case | Input Phrase | Expected | Reference Actual | Alternative Actual | Match |",
        "|---|-----------|--------------|----------|------------------|--------------------|-------|",
    ]

    for idx, (rc, ac) in enumerate(zip(ref["cases"], alt["cases"]), start=1):
        match_str = "PASS (Identical)" if (rc["passed"] and ac["passed"] and rc["actual_output"] == ac["actual_output"]) else "FAIL"
        lines.append(
            f"| {idx} | `{rc['name']}` | `{rc['input']}` | `{rc['expected_output']}` | "
            f"`{rc['actual_output']}` | `{ac['actual_output']}` | {match_str} |"
        )

    lines.extend(
        [
            "",
            "## 2. Extra Edge-Case Inputs Comparison",
            "",
            "| # | Category | Input Phrase | Expected | Reference Actual | Alternative Actual | Agree |",
            "|---|----------|--------------|----------|------------------|--------------------|-------|",
        ]
    )

    for idx, ec in enumerate(data["extra_edge_case_comparisons"], start=1):
        lines.append(
            f"| {idx} | {ec['category']} | `{ec['input']}` | `{ec['expected_output']}` | "
            f"`{ec['reference_output']}` | `{ec['alternative_output']}` | {'YES' if ec['agree'] else 'NO'} |"
        )

    lines.extend(
        [
            "",
            "## 3. Structural Comparison Verification",
            "",
            f"- **Normalized AST/token skeletons differ:** `{sc['skeletons_differ']}`",
            f"- **Differing structural axes ({sc['differing_axes_count']} / 7):** `{', '.join(sc['differing_structural_axes'])}`",
            "",
            "| Structural Feature | Reference (`.meta/example.awk`) | Alternative (`work/R06-T036/alternative.awk`) |",
            "|--------------------|---------------------------------|-----------------------------------------------|",
        ]
    )

    for feat, ref_val in sc["ref_features"].items():
        alt_val = sc["alt_features"][feat]
        lines.append(f"| `{feat}` | `{ref_val}` | `{alt_val}` |")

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

    lines = [
        "# Approaching `acronym` in AWK: Field-Splitting vs. Single-Pass State Scanning",
        "",
        "In the `acronym` exercise, whitespace and hyphens (`-`) act as word separators, whereas all other punctuation (such as apostrophes `'`, commas `,`, or underscores `_`) must be ignored without splitting a word. Below are two structurally different ways to model this rule in AWK.",
        "",
        "---",
        "",
        "## Approach 1: Regex Field Splitting + Per-Field Punctuation Stripping (Reference Technique)",
        "",
        "### Main Operation & Data Representation",
        "- **Representation:** Treats each input line as a sequence of `NF` word fields `$1, $2, ..., $NF` by configuring AWK's field separator regex in `BEGIN` to split on runs of whitespace or hyphens:",
        "  ```awk",
        "  BEGIN { FS = \"[[:blank:]-]+\" }",
        "  ```",
        "- **Per-field work:** Loops over `i = 1 .. NF`, strips non-alphabetic characters from `$i` in place with `gsub(/[^[:alpha:]]/, \"\", $i)`, and takes the first remaining letter via `substr($i, 1, 1)`, uppercasing the accumulated result at the end.",
        "",
        "---",
        "",
        "## Approach 2: Single-Pass Character Scanner with a Boundary State Flag (Alternative Technique)",
        "",
        "### Main Operation & Data Representation",
        "- **Representation:** Keeps `$0` intact as a single string of length $L = \\text{length}(\\$0)$ and scans left-to-right one character at a time (`ch = substr($0, pos, 1)`) while maintaining a single boolean state variable `at_word_start = 1`.",
        "- **State transitions:**",
        "  ```awk",
        "  if (ch ~ /[[:blank:]-]/)      at_word_start = 1",
        "  else if (ch ~ /[[:alpha:]]/) {",
        "      if (at_word_start) { result = result toupper(ch); at_word_start = 0 }",
        "  }",
        "  # Any other punctuation (e.g. ' or _) leaves at_word_start unchanged.",
        "  ```",
        "- Because non-separator punctuation neither triggers a letter emission nor resets `at_word_start`, leading punctuation like `_Not_` keeps `at_word_start == 1` until `N` is reached, while internal punctuation like `Halley's` keeps `at_word_start == 0` so `s` is skipped.",
        "",
        "---",
        "",
        "## Worked Examples",
        "",
        "### Example A: `\"Portable Network Graphics\"` $\\rightarrow$ `\"PNG\"` (`basic`)",
        "1. **Approach 1 (Field splitting):**",
        "   - `FS = \"[[:blank:]-]+\"` splits the record into `NF = 3` fields: `$1 = \"Portable\"`, `$2 = \"Network\"`, `$3 = \"Graphics\"`.",
        "   - `gsub(/[^[:alpha:]]/, \"\", $i)` leaves each word unchanged; `substr($i, 1, 1)` extracts `\"P\"`, `\"N\"`, `\"G\"`, and `toupper(\"PNG\")` prints `PNG`.",
        "2. **Approach 2 (Character scanner):**",
        "   - Starts with `at_word_start = 1`, sees `'P'`, appends `'P'`, and sets `at_word_start = 0`.",
        "   - Scans `'o'..'e'` with `at_word_start == 0` (ignored), sees `' '` (resets `at_word_start = 1`), sees `'N'` (appends `'N'`, sets `at_word_start = 0`), and repeats for `' '` and `'G'` to produce `PNG`.",
        "",
        "### Example B: `\"Complementary metal-oxide semiconductor\"` $\\rightarrow$ `\"CMOS\"` & `\"Halley's Comet\"` $\\rightarrow$ `\"HC\"` (Punctuation & Apostrophes)",
        "| Input Phrase | Step | Approach 1 (`FS` + `gsub`) | Approach 2 (State Scanner `at_word_start`) | Output |",
        "|--------------|------|----------------------------|--------------------------------------------|--------|",
        "| `Complementary metal-oxide semiconductor` | Hyphen `-` in `metal-oxide` | `FS = \"[[:blank:]-]+\"` splits `metal` (`$2`) and `oxide` (`$3`) into separate fields | Seeing `'-'` sets `at_word_start = 1`, so `'o'` in `oxide` is captured as the start of a new word | `CMOS` |",
        "| `Halley's Comet` | Apostrophe `'` in `Halley's` | `\"Halley's\"` stays a single field `$1`; `gsub` strips `'` to yield `\"Halleys\"`, and `substr($1, 1, 1)` takes `'H'` | Seeing `'H'` sets `at_word_start = 0`; `'` is neither `[[:blank:]-]` nor `[[:alpha:]]`, so `at_word_start` stays `0` and `'s'` is skipped | `HC` |",
        "| `The Road _Not_ Taken` | Underscores `_` in `_Not_` | `\"_Not_\"` is field `$3`; `gsub` removes both `_` characters to leave `\"Not\"`, and `substr($3, 1, 1)` takes `'N'` | Space before `_Not_` sets `at_word_start = 1`; leading `'_'` leaves `at_word_start = 1`, so `'N'` is captured next | `TRNT` |",
        "",
        "---",
        "",
        "## Trade-off Analysis: Clarity, Memory, and Work",
        "",
        "| Dimension | Approach 1: Field Splitting (`FS` + `gsub`) | Approach 2: Character State Scanner |",
        "|-----------|---------------------------------------------|-------------------------------------|",
        "| **When it is clearer** | Clearer when you think of an acronym declaratively as *\"split on spaces/hyphens, clean each word, take its first letter\"* — leverages AWK's idiomatic automatic field parsing (`FS`, `NF`, `$i`). | Clearer when you want explicit control over every character class transition in one place without mutating `$i` fields (which in AWK also triggers `$0` reconstruction side effects). |",
        "| **Extra memory used** | **$O(W + L)$ auxiliary memory** for $W = \\text{NF}$ field buffers (`$1..$NF`) allocated by AWK's field splitter plus mutated copies during `gsub`. | **$O(1)$ auxiliary memory** beyond the output acronym string (stores only `at_word_start`, `pos`, `len`, and 1-character `ch`). |",
        "| **Work performed per line of length $L$** | **Two passes over the characters:** first AWK's regex engine scans all $L$ characters to split `$0` by `FS`, and then `gsub(/[^[:alpha:]]/, \"\", $i)` scans the characters of every field a second time to strip punctuation. | **Single pass of exactly $L$ iterations:** visits each character once with `substr($0, pos, 1)`, without ever rewriting or shifting characters to delete punctuation. |",
        "",
        "---",
        "",
        "## Tool Versions and Verification Limits",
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
        "- **Non-ASCII / Unicode locale behavior:** All canonical `tests.toml` inputs and extra test inputs use ASCII characters under the default POSIX/`UTF-8` locale (`[[:alpha:]]`, `[[:blank:]]`). Behavior on multi-byte non-Latin scripts depends on the active `LC_CTYPE` locale configured in the user's environment.",
        "",
    ]

    HINT_MD.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
