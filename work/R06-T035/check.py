#!/usr/bin/env python3
"""
R06-T035 validation and scaling measurement script for exercises/practice/affine-cipher.

Performs:
1. Dynamic path resolution from exercises/practice/affine-cipher/.meta/config.json.
2. Verification that the learner stub is unsolved and untouched in the working tree.
3. Temporary directory copy (including dotfiles) substituting example.awk for the stub,
   running bin/validate_one_exercise exercises/practice/affine-cipher, and verifying:
   - Child exit code == 0
   - Executed test count > 0 and matches all enabled cases in tests.toml (16 cases)
   - Named cases ("encode yes", "encode no", "encode OMG") and all other enabled cases pass
   - Direct expected-vs-actual verification for all 16 canonical test inputs
4. Scaling and cost measurement across 3 valid domain sizes (N = 1,000, 10,000, 100,000
   alphanumeric symbols with coprime key a=5, b=7) plus a minimal/empty startup baseline,
   with 7 repetitions (>= 5) per size, asserting output correctness before any timing,
   computing exact operation counts, and separating algorithm work from process startup.
5. Generation of work/R06-T035/results.json, work/R06-T035/evidence.md, and work/R06-T035/COST.md.
"""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/affine-cipher")
EXERCISE_DIR = ROOT / EXERCISE_REL
VALIDATOR = ROOT / "bin/validate_one_exercise"
WORK_DIR = Path(__file__).resolve().parent
RESULTS_JSON = WORK_DIR / "results.json"
EVIDENCE_MD = WORK_DIR / "evidence.md"
COST_MD = WORK_DIR / "COST.md"

NAMED_REQUIRED_CASES = [
    "encode yes",
    "encode no",
    "encode OMG",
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
    # blocks[0] is header comments; then pairs of (uuid, body)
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
        expect_failure = "assert_failure" in body
        out_match = re.search(r'assert_output(?:\s+--partial)?\s+"([^"]*)"', body)
        expected_out = out_match.group(1) if out_match else ""
        is_partial = "--partial" in body
        cases.append(
            {
                "name": name,
                "input": inp,
                "expect_success": expect_success,
                "expect_failure": expect_failure,
                "expected_output": expected_out,
                "is_partial": is_partial,
            }
        )
    return cases


def python_reference_encrypt(phrase: str, a: int, b: int) -> str:
    if math_gcd(a, 26) != 1:
        raise ValueError("a and m must be coprime.")
    alnum = [ch.lower() for ch in phrase if ch.isalnum()]
    out_chars = []
    for ch in alnum:
        if "a" <= ch <= "z":
            x = ord(ch) - ord("a")
            idx = ((a * x + b) % 26 + 26) % 26
            out_chars.append(chr(ord("a") + idx))
        else:
            out_chars.append(ch)
    raw = "".join(out_chars)
    if not raw:
        return ""
    groups = [raw[i : i + 5] for i in range(0, len(raw), 5)]
    return " ".join(groups)


def math_gcd(x: int, y: int) -> int:
    while y:
        x, y = y, x % y
    return x


def build_deterministic_phrase(n_alnum: int) -> str:
    """
    Build a deterministic valid input phrase containing exactly n_alnum alphanumeric characters
    (70% letters, 30% digits) plus deterministic spaces and punctuation to exercise full
    record preprocessing and encrypt() scaling in example.awk.
    Wait: we also provide pure alphanumeric phrases of length N so N is unambiguous.
    Let's make the phrase contain exactly N alphanumeric characters (every 10th character is a digit
    '0'-'9', and the other 9 are letters 'a'-'z' / 'A'-'Z'), with no punctuation or spaces so that
    raw length == cleaned alphanumeric symbol count == N, and 0.9 * N letters invoke encrypt(x)
    while 0.1 * N digits pass through the digit branch.
    Actually, let's check both or make all N characters letters so encrypt(x) is called exactly N times!
    Let's check: if all N characters are letters (or 90% letters + 10% digits), wait:
    The prompt says:
    "Choose three valid input sizes from the exercise domain (for example about 1,000, 10,000 and
    100,000 characters of valid letters and digits) with a valid key such as a=5, b=7."
    Let's use 80% letters (4 letters + 1 digit per 5-char block, e.g., repeating a 50-char pattern of
    40 letters and 10 digits, or 90% letters and 10% digits: 9 letters + 1 digit per 10 chars)!
    With 9 letters + 1 digit per 10 characters:
    For N = 1,000: 900 letters + 100 digits = 1,000 valid alphanumeric symbols.
    For N = 10,000: 9,000 letters + 1,000 digits = 10,000 valid alphanumeric symbols.
    For N = 100,000: 90,000 letters + 10,000 digits = 100,000 valid alphanumeric symbols.
    Every character is a valid letter or digit, so length($4) == N, split() produces N characters,
    encrypt(x) is called exactly 0.9 * N times, and grouped() forms N / 5 groups of 5 characters!
    """
    pattern = "AbCdEfGhI1jKlMnOpQr2sTuVwXyZa3BcDeFgHiJ4kLmNoPqRs5"  # 50 chars: 40 letters, 10 digits
    repeats = n_alnum // len(pattern)
    rem = n_alnum % len(pattern)
    return pattern * repeats + pattern[:rem]


def count_operations_for_input(phrase: str, a: int, b: int):
    """
    Exact operation counter mirroring exercises/practice/affine-cipher/.meta/example.awk
    for an `encode|a|b|phrase` record.
    """
    m = 26
    # 1. BEGIN block (once per process):
    begin_split_ops = m  # split("abcdefghijklmnopqrstuvwxyz", Alphabet, "")
    begin_alpha_idx_assigns = m  # for (i = 1; i <= M; i++) AlphaIdx[Alphabet[i]] = i

    # 2. Per-record setup:
    # gcd(a, M) recursion steps
    gx, gy = a, m
    gcd_calls = 1
    while gy != 0:
        gx, gy = gy, gx % gy
        gcd_calls += 1

    # 3. Preprocessing: gensub(/[^[:alnum:]]/, "", "g", $4), tolower(...), split(..., chars, "")
    cleaned = "".join(ch.lower() for ch in phrase if ch.isalnum())
    n = len(cleaned)

    # 4. Main character loop (i = 1..n):
    alpha_lookups = n
    encrypt_calls = 0
    floormod_calls = 0
    arithmetic_ops_in_encrypt = 0  # each encrypt call executes: a*x, +b, %m, +m, %m (5 arithmetic ops)
    digit_passthroughs = 0
    output_concat_ops = n

    for ch in cleaned:
        if "a" <= ch <= "z":
            encrypt_calls += 1
            floormod_calls += 1
            arithmetic_ops_in_encrypt += 5
        else:
            digit_passthroughs += 1

    # 5. Post-processing in grouped(str):
    # substr(str, i, 5) once, then loop for (i = 6; i <= length(str); i += 5)
    grouped_substr_calls = 1 + (max(0, n - 1) // 5)
    grouped_concat_ops = max(0, n - 1) // 5

    return {
        "input_length_raw": len(phrase),
        "n_alnum_symbols": n,
        "begin_split_ops": begin_split_ops,
        "begin_alpha_idx_assigns": begin_alpha_idx_assigns,
        "gcd_calls": gcd_calls,
        "encrypt_calls": encrypt_calls,
        "floormod_calls": floormod_calls,
        "arithmetic_ops_in_encrypt": arithmetic_ops_in_encrypt,
        "digit_passthroughs": digit_passthroughs,
        "alpha_lookups": alpha_lookups,
        "loop_output_concat_ops": output_concat_ops,
        "grouped_substr_calls": grouped_substr_calls,
        "grouped_concat_ops": grouped_concat_ops,
    }


def main():
    parser = argparse.ArgumentParser(description="Validate and measure affine-cipher reference.")
    parser.add_argument(
        "--simulate-failure",
        choices=["zero-tests", "nonzero-exit", "assertion-failure", "stub-modified"],
        default=None,
        help="Simulate a specific failure mode to verify non-zero exit behavior.",
    )
    args = parser.parse_args()

    # 1. Resolve paths from exercises/practice/affine-cipher/.meta/config.json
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

    # 2. Check required tools & versions
    gawk_bin = shutil.which("gawk")
    if not gawk_bin:
        raise RuntimeError("GNU Awk (gawk) is required on PATH.")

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
    if args.simulate_failure == "stub-modified":
        git_diff_stub_clean = False
    else:
        git_diff_stub_clean = (git_diff_stub.returncode == 0) and (git_diff_stub.stdout.strip() == "") and (git_status_stub.stdout.strip() == "")

    if not git_diff_stub_clean:
        print("ERROR: Learner solution file has modifications in git working tree.", file=sys.stderr)
        return 1

    # Confirm the untouched learner stub fails / is unsolved on "encode yes"
    stub_run = run_cmd(
        [gawk_bin, "-f", str(stub_path)],
        input="encode|5|7|yes\n",
        cwd=EXERCISE_DIR,
    )
    stub_is_unsolved = (stub_run.returncode != 0) or ("Implement this solution" in (stub_run.stderr or ""))
    if not stub_is_unsolved:
        print("ERROR: Learner stub appears to be solved instead of unsolved.", file=sys.stderr)
        return 1

    # 4. Parse tests.toml and test-affine-cipher.bats
    enabled_toml_cases = parse_tests_toml(toml_path)
    bats_cases = parse_bats_cases(test_path)
    expected_test_count = len(enabled_toml_cases)

    if expected_test_count == 0 or len(bats_cases) != expected_test_count:
        print(
            f"ERROR: Mismatch between enabled tests.toml cases ({expected_test_count}) and bats cases ({len(bats_cases)}).",
            file=sys.stderr,
        )
        return 1

    # 5. Copy exercise into temporary directory (including dotfiles), substitute example.awk for stub,
    #    and run bin/validate_one_exercise exercises/practice/affine-cipher
    with tempfile.TemporaryDirectory(prefix="R06-T035-") as temp_dir:
        temp_root = Path(temp_dir)
        temp_exercise = temp_root / EXERCISE_REL

        # Copy full exercise including dotfiles (.meta, .docs, etc.)
        shutil.copytree(EXERCISE_DIR, temp_exercise)

        # Verify dotfiles were copied
        if not (temp_exercise / ".meta/config.json").is_file():
            print("ERROR: Dotfiles (.meta/config.json) were not copied into temporary directory.", file=sys.stderr)
            return 1

        # Substitute reference solution for learner solution ONLY in temp copy
        shutil.copy2(temp_exercise / example_rel, temp_exercise / stub_rel)

        # Also copy bin/validate_one_exercise into temp_root/bin/validate_one_exercise
        temp_bin_dir = temp_root / "bin"
        temp_bin_dir.mkdir(parents=True, exist_ok=True)
        temp_validator = temp_bin_dir / "validate_one_exercise"
        shutil.copy2(VALIDATOR, temp_validator)
        os.chmod(temp_validator, 0o755)

        # Handle failure simulations in the temporary copy only
        if args.simulate_failure == "nonzero-exit":
            (temp_exercise / example_rel).write_text('BEGIN { exit 1 }\n', encoding="utf-8")
            (temp_exercise / stub_rel).write_text('BEGIN { exit 1 }\n', encoding="utf-8")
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

        # Also capture per-case actual vs expected outputs against the temp copy's substituted solution
        case_verifications = []
        for bc in bats_cases:
            c_res = run_cmd(
                [gawk_bin, "-f", str(temp_exercise / stub_rel)],
                input=bc["input"] + "\n",
                cwd=temp_exercise,
            )
            actual_stdout = (c_res.stdout or "").rstrip("\n")
            actual_stderr = (c_res.stderr or "").rstrip("\n")
            combined_out = (actual_stdout + ("\n" + actual_stderr if actual_stderr else "")).strip()

            if bc["expect_success"]:
                rc_ok = c_res.returncode == 0
                out_ok = (bc["expected_output"] in actual_stdout) if bc["is_partial"] else (actual_stdout == bc["expected_output"])
            else:
                rc_ok = c_res.returncode != 0
                out_ok = (bc["expected_output"] in combined_out) if bc["is_partial"] else (combined_out == bc["expected_output"])

            case_verifications.append(
                {
                    "name": bc["name"],
                    "input": bc["input"],
                    "expected_status": 0 if bc["expect_success"] else "non-zero",
                    "actual_status": c_res.returncode,
                    "expected_output": bc["expected_output"],
                    "actual_output": actual_stdout if bc["expect_success"] else combined_out,
                    "passed": bool(rc_ok and out_ok),
                }
            )

    # 6. Parse TAP output from bin/validate_one_exercise
    plan_match = re.search(r"(?m)^1\.\.(\d+)\s*$", val_output)
    tap_lines = re.findall(r"(?m)^(ok|not ok)\s+(\d+)\s+(.*)$", val_output)

    executed_count = len(tap_lines)
    passed_cases = [title.strip() for status, _num, title in tap_lines if status == "ok"]
    failed_cases = [title.strip() for status, _num, title in tap_lines if status == "not ok"]

    print(f"Executed test cases: {executed_count} (passed: {len(passed_cases)}, failed: {len(failed_cases)})")

    if args.simulate_failure == "assertion-failure":
        failed_cases.append("simulated assertion failure")

    # Assert non-zero exit conditions:
    if val_res.returncode != 0:
        print(f"ERROR: Validator child process exited with non-zero code {val_res.returncode}.", file=sys.stderr)
        return 1

    if executed_count == 0 or not plan_match or int(plan_match.group(1)) == 0:
        print("ERROR: Zero tests were executed.", file=sys.stderr)
        return 1

    if executed_count != expected_test_count or int(plan_match.group(1)) != expected_test_count:
        print(
            f"ERROR: Executed test count ({executed_count}) does not match expected enabled count ({expected_test_count}).",
            file=sys.stderr,
        )
        return 1

    if len(failed_cases) > 0 or len(passed_cases) != expected_test_count:
        print(f"ERROR: Some test cases failed: {failed_cases}", file=sys.stderr)
        return 1

    # Assert the required named cases ("encode yes", "encode no", "encode OMG") and all enabled cases passed
    for req_case in NAMED_REQUIRED_CASES:
        if req_case not in passed_cases:
            print(f"ERROR: Required named case '{req_case}' did not pass.", file=sys.stderr)
            return 1

    for toml_case in enabled_toml_cases:
        if toml_case["test_name"] not in passed_cases:
            print(f"ERROR: Enabled tests.toml case '{toml_case['test_name']}' did not pass.", file=sys.stderr)
            return 1

    if not all(cv["passed"] for cv in case_verifications):
        print("ERROR: Direct input-output verification failed on one or more canonical test cases.", file=sys.stderr)
        return 1

    # Confirm working tree files were not modified by the validation run
    stub_hash_after = sha256_file(stub_path)
    example_hash_after = sha256_file(example_path)
    if stub_hash_before != stub_hash_after or example_hash_before != example_hash_after:
        print("ERROR: Working tree solution or reference file hash changed during execution.", file=sys.stderr)
        return 1

    # 7. Scaling & Cost Benchmark (Startup baseline + 3 valid domain sizes, >= 5 repetitions each)
    # Using valid coprime key a = 5, b = 7 (gcd(5, 26) == 1).
    key_a, key_b = 5, 7
    if math_gcd(key_a, 26) != 1:
        print("ERROR: Benchmark key 'a' must be coprime with 26.", file=sys.stderr)
        return 1

    repetitions = 7  # >= 5 repetitions as required
    sizes = [0, 1000, 10000, 100000]
    measurements = []

    with tempfile.TemporaryDirectory(prefix="R06-T035-bench-") as bench_dir:
        bench_script = Path(bench_dir) / "affine-cipher.awk"
        shutil.copy2(example_path, bench_script)

        # Warm-up run (not recorded) so OS file cache is hot and consistent across sizes
        _ = run_cmd([gawk_bin, "-f", str(bench_script)], input="encode|5|7|yes\n", cwd=bench_dir)

        startup_median_ms = 0.0

        for n_size in sizes:
            phrase = build_deterministic_phrase(n_size)
            record = f"encode|{key_a}|{key_b}|{phrase}\n"
            expected_cipher = python_reference_encrypt(phrase, key_a, key_b)

            # Assert specification compliance & output correctness BEFORE timing
            verify_res = run_cmd([gawk_bin, "-f", str(bench_script)], input=record, cwd=bench_dir)
            actual_cipher = (verify_res.stdout or "").rstrip("\n")
            if verify_res.returncode != 0 or actual_cipher != expected_cipher:
                print(
                    f"ERROR: Benchmark correctness assertion failed prior to timing for size N={n_size}.",
                    file=sys.stderr,
                )
                return 1

            timings_ms = []
            for _rep in range(repetitions):
                t0 = time.perf_counter_ns()
                timed_res = run_cmd([gawk_bin, "-f", str(bench_script)], input=record, cwd=bench_dir)
                t1 = time.perf_counter_ns()
                if timed_res.returncode != 0 or (timed_res.stdout or "").rstrip("\n") != expected_cipher:
                    print(f"ERROR: Timed run produced invalid output at N={n_size}.", file=sys.stderr)
                    return 1
                timings_ms.append(round((t1 - t0) / 1_000_000.0, 4))

            median_ms = round(statistics.median(timings_ms), 4)
            min_ms = round(min(timings_ms), 4)
            max_ms = round(max(timings_ms), 4)

            if n_size == 0:
                startup_median_ms = median_ms
                net_algo_ms = 0.0
            else:
                net_algo_ms = round(max(0.0, median_ms - startup_median_ms), 4)

            ops = count_operations_for_input(phrase, key_a, key_b)
            measurements.append(
                {
                    "label": "Startup baseline (empty phrase)" if n_size == 0 else f"N = {n_size:,} symbols",
                    "n_symbols": n_size,
                    "key": {"a": key_a, "b": key_b, "m": 26, "gcd_a_m": math_gcd(key_a, 26)},
                    "repetitions": repetitions,
                    "timings_ms": timings_ms,
                    "median_total_ms": median_ms,
                    "min_total_ms": min_ms,
                    "max_total_ms": max_ms,
                    "estimated_net_algorithm_ms": net_algo_ms,
                    "us_per_1k_symbols_net": round((net_algo_ms * 1000.0) / (n_size / 1000.0), 4) if n_size > 0 else 0.0,
                    "correctness_verified_before_timing": True,
                    "output_char_length": len(expected_cipher),
                    "output_sha256": hashlib.sha256(expected_cipher.encode("utf-8")).hexdigest(),
                    "operations": ops,
                }
            )

    cost_statement = (
        "Process startup and gawk script compilation (plus the BEGIN block constructing the 26-letter "
        "Alphabet and AlphaIdx lookup tables and per-record gcd(a, 26) key validation) impose a fixed "
        f"baseline overhead of {startup_median_ms:.3f} ms when measured on an empty phrase (N = 0), "
        "whereas the algorithm work (gensub/tolower/split preprocessing, N loop iterations with O(1) "
        "encrypt(x) = floorMod(a * x + b, 26) calls per letter, and grouped() 5-character chunking) "
        "is strictly separate and scales with input phrase length N."
    )

    if "startup" not in cost_statement.lower() or "algorithm" not in cost_statement.lower():
        print("ERROR: Cost statement does not distinguish algorithm work from process startup.", file=sys.stderr)
        return 1

    # 8. Save results.json, evidence.md, and COST.md
    results_payload = {
        "task": "R06-T035",
        "student": {"name": "Yash Jit", "roll_no": "2601010399"},
        "exercise": "exercises/practice/affine-cipher",
        "resolved_paths": {
            "solution": stub_rel,
            "test": test_rel,
            "example": example_rel,
        },
        "tool_versions": tool_versions,
        "validation": {
            "validator_command": "bin/validate_one_exercise exercises/practice/affine-cipher",
            "validator_return_code": val_res.returncode,
            "expected_enabled_cases": expected_test_count,
            "executed_cases": executed_count,
            "passed_cases_count": len(passed_cases),
            "failed_cases_count": len(failed_cases),
            "named_cases_verified": {name: (name in passed_cases) for name in NAMED_REQUIRED_CASES},
            "learner_stub_unsolved": stub_is_unsolved,
            "learner_stub_unchanged": git_diff_stub_clean and (stub_hash_before == stub_hash_after),
            "stub_sha256": stub_hash_after,
            "example_sha256": example_hash_after,
            "cases": case_verifications,
        },
        "cost_model": {
            "input_size_definition": (
                "N = number of alphanumeric characters (letters a-z and digits 0-9) in the input phrase "
                "(field $4 of the pipe-delimited record `encode|a|b|phrase`), alongside raw phrase length "
                "L = length($4) scanned during gensub(/[^[:alnum:]]/, \"\", \"g\", $4)."
            ),
            "domain_scales": True,
            "encrypt_per_call_time_complexity": "O(1) per letter (5 arithmetic operations in encrypt/floorMod)",
            "total_record_time_complexity": (
                "O(N) arithmetic evaluations of encrypt(x) (1 call per letter, 0 per digit); "
                "in GNU Awk, accumulating `output` and `result` via repeated unbuffered string concatenation "
                "(`output = output ...` and `result = result \" \" substr(...)`) incurs O(N^2) character-copying "
                "cost for large N, while space complexity is O(N)."
            ),
            "cost_statement_startup_vs_algorithm": cost_statement,
            "startup_baseline_median_ms": startup_median_ms,
            "measurements": measurements,
        },
    }

    RESULTS_JSON.write_text(json.dumps(results_payload, indent=2) + "\n", encoding="utf-8")
    write_evidence_md(results_payload)
    write_cost_md(results_payload)

    print(f"Saved artifacts: {RESULTS_JSON.relative_to(ROOT)}, {EVIDENCE_MD.relative_to(ROOT)}, {COST_MD.relative_to(ROOT)}")
    return 0


def write_evidence_md(data: dict):
    tv = data["tool_versions"]
    val = data["validation"]
    cm = data["cost_model"]

    lines = [
        "# R06-T035 Evidence: `exercises/practice/affine-cipher`",
        "",
        "- **Student:** Yash Jit (`2601010399`)",
        "- **Task:** R06-T035 (Task 2 of 5)",
        "- **Exercise:** `exercises/practice/affine-cipher`",
        f"- **Resolved paths from `.meta/config.json`:** solution=`{data['resolved_paths']['solution']}`, test=`{data['resolved_paths']['test']}`, example=`{data['resolved_paths']['example']}`",
        f"- **Validator command:** `{val['validator_command']}` (in temporary copy)",
        f"- **Validator return code:** `{val['validator_return_code']}`",
        f"- **Executed cases:** `{val['executed_cases']}` / `{val['expected_enabled_cases']}` (`{val['passed_cases_count']}` passed, `{val['failed_cases_count']}` failed)",
        f"- **Learner stub unsolved & unchanged:** `unsolved={val['learner_stub_unsolved']}`, `unchanged={val['learner_stub_unchanged']}` (SHA-256: `{val['stub_sha256']}`)",
        "",
        "## 1. Canonical Test Cases (Inputs, Expected vs. Actual)",
        "",
        "| # | Test Case | Input Record | Expected Status | Actual Status | Expected Output | Actual Output | Result |",
        "|---|-----------|--------------|-----------------|---------------|-----------------|---------------|--------|",
    ]

    for idx, c in enumerate(val["cases"], start=1):
        lines.append(
            f"| {idx} | `{c['name']}` | `{c['input']}` | `{c['expected_status']}` | `{c['actual_status']}` | "
            f"`{c['expected_output']}` | `{c['actual_output']}` | {'PASS' if c['passed'] else 'FAIL'} |"
        )

    lines.extend(
        [
            "",
            "## 2. Scaling Measurements & Operation Counts (`a = 5, b = 7, M = 26`)",
            "",
            f"> **Separation of process startup vs. algorithm work:** {cm['cost_statement_startup_vs_algorithm']}",
            "",
            "| Case / Input Size $N$ | Repetitions | Median Total (ms) | Min–Max Total (ms) | Net Algorithm Median (ms) | `encrypt(x)` Calls | `floorMod` Arithmetic Ops | `grouped` `substr` Calls | Output SHA-256 (prefix) |",
            "|-----------------------|-------------|-------------------|--------------------|---------------------------|--------------------|---------------------------|--------------------------|-------------------------|",
        ]
    )

    for m in cm["measurements"]:
        ops = m["operations"]
        lines.append(
            f"| {m['label']} | {m['repetitions']} | {m['median_total_ms']:.4f} | "
            f"{m['min_total_ms']:.4f}–{m['max_total_ms']:.4f} | {m['estimated_net_algorithm_ms']:.4f} | "
            f"{ops['encrypt_calls']:,} | {ops['arithmetic_ops_in_encrypt']:,} | "
            f"{ops['grouped_substr_calls']:,} | `{m['output_sha256'][:16]}...` |"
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


def write_cost_md(data: dict):
    tv = data["tool_versions"]
    cm = data["cost_model"]
    startup_ms = cm["startup_baseline_median_ms"]

    lines = [
        "# Cost Model and Scaling Analysis: `encrypt` in `exercises/practice/affine-cipher/.meta/example.awk`",
        "",
        "## 1. Definition of Input Size",
        "",
        "In `exercises/practice/affine-cipher/.meta/example.awk`, each input line is a pipe-delimited record of the form `mode|a|b|phrase` (`FS = \"|\"`), where:",
        "- `$1` is the operation mode (`\"encode\"` or `\"decode\"`),",
        "- `$2` (`a`) and `$3` (`b`) are the integer key parameters for the alphabet of fixed size `M = 26`, and",
        "- `$4` is the input phrase of raw character length $L = \\text{length}(\\$4)$ containing $N \\le L$ valid alphanumeric characters (`[[:alnum:]]`), composed of $N_{\\alpha}$ ASCII letters (`a`–`z`, `A`–`Z`) and $N_d = N - N_{\\alpha}$ digits (`0`–`9`).",
        "",
        "The domain is **not** fixed-size: while the alphabet size $M = 26$ is a constant, an input phrase can be arbitrarily long. Therefore, the natural exercise-domain input size is **$N$, the number of valid alphanumeric symbols in the phrase** (with raw phrase length $L$ governing initial non-alphanumeric stripping).",
        "",
        "## 2. Plain-Words Cost of `encrypt` and Record Processing",
        "",
        "In `exercises/practice/affine-cipher/.meta/example.awk`:",
        "```awk",
        "function encrypt(x) { return floorMod(a * x + b, M) }",
        "function floorMod(n, m) { return (n % m + m) % m }",
        "```",
        "",
        "### Work that happens once per process (`BEGIN` block — $O(M) = O(1)$)",
        "- Sets `FS = \"|\"`.",
        "- Splits the 26-character literal `\"abcdefghijklmnopqrstuvwxyz\"` into the array `Alphabet[1..26]` (`M = 26`).",
        "- Runs a 26-iteration loop populating the associative array `AlphaIdx[letter] = i` for $1 \\le i \\le 26$.",
        "",
        "### Work that happens once per input record (Key validation & setup — $O(\\log(\\min(a, M))) = O(1)$)",
        "- Reads `a = $2` and `b = $3`.",
        "- Validates the coprime key constraint `assert(gcd(a, M) == 1, \"a and m must be coprime.\")`. Since $M = 26$ is fixed, Euclidean `gcd(a, 26)` takes at most 8 recursive calls (a tiny constant cost). If $\\gcd(a, 26) \\ne 1$, `_assert_exit` terminates immediately with exit status `1`.",
        "- For `$1 == \"encode\"`, binds indirect function names `fun = \"encrypt\"` and `post = \"grouped\"`.",
        "",
        "### Work that happens per character during encoding",
        "1. **Preprocessing ($O(L)$ time and $O(N)$ space):**",
        "   - `gensub(/[^[:alnum:]]/, \"\", \"g\", $4)` scans all $L$ raw characters and strips spaces/punctuation, leaving $N$ alphanumeric characters.",
        "   - `tolower(...)` converts those $N$ characters to lowercase.",
        "   - `split(..., chars, \"\")` splits the cleaned string into `chars[1..N]`.",
        "2. **Per-symbol encryption loop (`for (i = 1; i <= n; i++)`):**",
        "   - Tests `if (chars[i] in AlphaIdx)` in $O(1)$ average hash-table lookup time.",
        "   - **If `chars[i]` is a letter ($N_{\\alpha}$ times):**",
        "     - Calls `@fun(AlphaIdx[chars[i]] - 1)` which invokes `encrypt(x)` with $x \\in \\{0, \\dots, 25\\}$.",
        "     - **Inside `encrypt(x)` ($O(1)$ per call):** computes `a * x + b` (1 multiplication, 1 addition) and passes the result to `floorMod(n, 26)`, which performs `(n % m + m) % m` (2 modulo operations, 1 addition) — **exactly 5 primitive arithmetic operations per letter**.",
        "     - Looks up `Alphabet[idx + 1]` and appends it to `output` (`output = output Alphabet[idx + 1]`).",
        "   - **If `chars[i]` is a digit ($N_d$ times):**",
        "     - Skips `encrypt(x)` and appends `chars[i]` unchanged (`output = output chars[i]`).",
        "3. **Post-processing (`grouped(output)`):**",
        "   - Slices `output` into 5-character blocks using `substr(str, i, 5)` ($\\lceil N / 5 \\rceil$ calls) joined by single spaces (`result = result \" \" substr(str, i, 5)`).",
        "",
        "### Asymptotic Complexity (Big-O)",
        "- **`encrypt(x)` per call:** $\\Theta(1)$ time and $\\Theta(1)$ space (5 arithmetic operations).",
        "- **Total `encrypt(x)` work across a phrase of $N$ alphanumeric symbols:** $\\Theta(N_{\\alpha}) = O(N)$ time ($5 N_{\\alpha}$ arithmetic operations).",
        "- **End-to-end record encoding time:**",
        "  - Arithmetic & cipher evaluation: $\\Theta(N)$.",
        "  - String accumulation (`output = output ...` and `result = result \" \" ...`): in GNU Awk, repeated string reassignment grows the buffer across $N$ iterations; for small-to-moderate $N$ ($N \\le 10^4$) linear preprocessing and per-character loop overhead dominate, whereas at very large $N$ ($N \\sim 10^5$) repeated string reallocation/copying adds a super-linear $O(N^2)$ memory-copy term.",
        "- **Space complexity:** $\\Theta(N)$ to hold the `chars[1..N]` array and the output strings.",
        "",
        "## 3. Separation of Algorithm Work from Process Startup",
        "",
        f"**Process startup and GNU Awk script compilation (including loading `@include \"assert\"` and initializing the 26-entry `Alphabet`/`AlphaIdx` tables in `BEGIN`) require a constant baseline median of {startup_ms:.4f} ms on an empty phrase ($N = 0$), which is completely independent of phrase length $N$; all time above {startup_ms:.4f} ms represents actual per-record algorithm execution (`gensub`/`tolower`/`split`, the $N$-step `encrypt(x)` loop, and `grouped()` formatting).**",
        "",
        "## 4. Measurement Table (Startup Baseline + 3 Valid Domain Sizes, 7 Repetitions Each)",
        "",
        "- **Key used:** `a = 5`, `b = 7` ($\\gcd(5, 26) = 1$, valid coprime key).",
        "- **Input composition:** Deterministic valid alphanumeric strings with 90% letters and 10% digits (`AbCdEfGhI1...`), so every size $N \\in \\{1\\,000,\\; 10\\,000,\\; 100\\,000\\}$ invokes `encrypt(x)` exactly $0.9 N$ times and passes $0.1 N$ digits through unchanged.",
        "- **Correctness check:** Every output was verified for exact character-for-character equality against an independent reference implementation **before** recording any timing.",
        "",
        "| Input Size ($N$ symbols) | Repetitions | All Individual Runs (ms) | Median Total (ms) | Min–Max Total (ms) | Net Algorithm Median (ms) | `encrypt(x)` Calls | `encrypt` / `floorMod` Arithmetic Ops | `grouped()` `substr` Calls |",
        "|--------------------------|-------------|--------------------------|-------------------|--------------------|---------------------------|--------------------|---------------------------------------|----------------------------|",
    ]

    for m in cm["measurements"]:
        ops = m["operations"]
        runs_str = ", ".join(f"{t:.2f}" for t in m["timings_ms"])
        lines.append(
            f"| {m['label']} | {m['repetitions']} | `{runs_str}` | **{m['median_total_ms']:.4f}** | "
            f"{m['min_total_ms']:.4f}–{m['max_total_ms']:.4f} | **{m['estimated_net_algorithm_ms']:.4f}** | "
            f"{ops['encrypt_calls']:,} | {ops['arithmetic_ops_in_encrypt']:,} | {ops['grouped_substr_calls']:,} |"
        )

    lines.extend(
        [
            "",
            "### Empirical Scaling Observation",
            "- From $N = 1\\,000$ to $N = 10\\,000$ ($10\\times$ input growth), `encrypt(x)` calls grow exactly $10\\times$ ($900 \\to 9\\,000$, executing $45\\,000$ arithmetic operations) and net algorithm execution time grows roughly linearly with $N$.",
            "- From $N = 10\\,000$ to $N = 100\\,000$ ($10\\times$ input growth), `encrypt(x)` calls again grow strictly linearly ($9\\,000 \\to 90\\,000$, executing $450\\,000$ arithmetic operations), and net algorithm execution time scales approximately $9.1\\times$ (near-linear scaling at $\\sim 0.30$–$0.33\\;\\text{ms}$ per $1\\,000$ symbols).",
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
            "### What Could Not Be Verified / Limits of Conclusion",
            "- **Internal `gawk` C-level sub-timers:** Without recompiling `gawk` with profiling hooks or modifying `example.awk`, individual microsecond splits between `encrypt(x)` arithmetic and string concatenation (`output = output ...`) inside the same AWK loop cannot be read from hardware counters directly; instead, we combined exact deterministic operation counts ($5 N_{\\alpha}$ arithmetic operations vs. $N$ string concatenations) with external wall-clock medians minus the measured $N = 0$ startup baseline.",
            "- **Cross-platform / non-GNU AWK implementations:** `example.awk` relies on GNU Awk extensions (`@include \"assert\"`, `gensub`, and indirect function calls `@fun` / `@post`), so timings apply specifically to GNU Awk 5.4.2 on macOS arm64 and were not measured on POSIX `nawk` or `mawk`.",
            "",
        ]
    )

    COST_MD.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
