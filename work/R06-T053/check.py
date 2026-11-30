#!/usr/bin/env python3
"""Coursework verification harness for R06-T053 (exercises/practice/wordy)."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

EXERCISE_REL = pathlib.Path("exercises/practice/wordy")
ANCHORED_CASES = ("just a number", "just a zero", "just a negative number")
REJECTING_CASE = "just a negative number"
REJECTING_UUID = "607c08ee-2241-4288-916d-dae5455c87e6"

ORIGINAL_LINE = "return num ~ /^[+-]?[[:digit:]]+$/"
MUTANT_LINE = "return num ~ /^[[:digit:]]+$/"

DIRECT_PROBES = [
    {
        "label": "just a number",
        "stdin": "What is 5?\n",
        "expected_rc": 0,
        "expected_stdout": "5",
        "expected_stderr": "",
        "mutant_should_fail": False,
    },
    {
        "label": "just a zero",
        "stdin": "What is 0?\n",
        "expected_rc": 0,
        "expected_stdout": "0",
        "expected_stderr": "",
        "mutant_should_fail": False,
    },
    {
        "label": "just a negative number",
        "stdin": "What is -123?\n",
        "expected_rc": 0,
        "expected_stdout": "-123",
        "expected_stderr": "",
        "mutant_should_fail": True,
    },
    {
        "label": "smallest rejecting input",
        "stdin": "What is -1?\n",
        "expected_rc": 0,
        "expected_stdout": "-1",
        "expected_stderr": "",
        "mutant_should_fail": True,
    },
]


class CheckError(AssertionError):
    """Raised when any verification check fails."""


def sha256_bytes(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _bash_major(bash_bin: str) -> int:
    proc = subprocess.run(
        [bash_bin, "-c", "echo ${BASH_VERSINFO[0]}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return 0
    try:
        return int(proc.stdout.strip())
    except ValueError:
        return 0


def build_tool_env() -> dict[str, str]:
    env = os.environ.copy()
    bash_bin = shutil.which("bash", path=env.get("PATH"))
    if not bash_bin or _bash_major(bash_bin) < 4:
        for extra in ("/opt/homebrew/bin", "/usr/local/bin"):
            cand = pathlib.Path(extra) / "bash"
            if cand.is_file() and _bash_major(str(cand)) >= 4:
                env["PATH"] = f"{extra}:{env.get('PATH', '')}"
                break
    return env


def resolve_exercise_paths(exercise_dir: pathlib.Path) -> dict[str, pathlib.Path]:
    config_path = exercise_dir / ".meta" / "config.json"
    if not config_path.is_file():
        raise CheckError(f"Missing config: {config_path}")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files = config.get("files", {})
    root_resolved = exercise_dir.resolve()
    resolved: dict[str, pathlib.Path] = {"config": config_path}

    for role in ("solution", "test", "example"):
        entries = files.get(role) or []
        if not entries:
            raise CheckError(f"Missing '{role}' in {config_path}")
        candidate = (exercise_dir / entries[0]).resolve()
        if not candidate.is_relative_to(root_resolved):
            raise CheckError(f"Path '{role}' escapes exercise directory: {entries[0]}")
        if not candidate.is_file():
            raise CheckError(f"Missing '{role}' file: {candidate}")
        resolved[role] = candidate
    return resolved


def parse_tap_output(tap_text: str, *, allow_failures: bool = False) -> dict:
    lines = [line.strip() for line in tap_text.splitlines() if line.strip()]
    plan_match = next((re.fullmatch(r"1\.\.(\d+)", line) for line in lines if line.startswith("1..")), None)
    if not plan_match:
        raise CheckError(f"Missing TAP plan line in output:\n{tap_text}")
    planned = int(plan_match.group(1))
    if planned <= 0:
        raise CheckError(f"Zero-test run detected (TAP plan 1..{planned})")

    case_re = re.compile(r"^(ok|not ok)\s+(\d+)\s+(.+)$")
    cases: list[dict] = []
    for line in lines:
        match = case_re.match(line)
        if not match:
            continue
        status, num_str, rest = match.groups()
        skipped = "# skip" in rest.lower()
        name = re.split(r"\s+#\s+", rest, maxsplit=1)[0].strip()
        cases.append({"number": int(num_str), "name": name, "status": status, "skipped": skipped})

    if not cases:
        raise CheckError("Zero executed test cases found in TAP output")
    if len(cases) != planned:
        raise CheckError(f"Executed cases ({len(cases)}) != planned ({planned})")

    skipped = [c["name"] for c in cases if c["skipped"]]
    if skipped:
        raise CheckError(f"Skipped test cases found: {skipped}")

    failed = [c["name"] for c in cases if c["status"] != "ok"]
    if not allow_failures and failed:
        raise CheckError(f"Test assertions failed: {failed}")

    return {
        "planned": planned,
        "executed": len(cases),
        "passed": len(cases) - len(failed),
        "failed": len(failed),
        "failed_names": failed,
        "cases": cases,
    }


def _copy_workspace(repo_root: pathlib.Path, tmp_root: pathlib.Path) -> pathlib.Path:
    shutil.copytree(repo_root / "bin", tmp_root / "bin", symlinks=True)
    dst_ex = tmp_root / EXERCISE_REL
    dst_ex.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(repo_root / EXERCISE_REL, dst_ex, symlinks=True)
    return dst_ex


def _strip_comments_and_ws(code: str) -> str:
    lines = [re.sub(r"#.*$", "", line).strip() for line in code.splitlines()]
    return " ".join(part for part in lines if part)


def create_mutant_source(original_code: str) -> str:
    if ORIGINAL_LINE not in original_code:
        raise CheckError(f"Expected line not found in example.awk: {ORIGINAL_LINE}")
    mutated = original_code.replace(ORIGINAL_LINE, MUTANT_LINE, 1)
    if _strip_comments_and_ws(mutated) == _strip_comments_and_ws(original_code):
        raise CheckError("Mutation only changed formatting/whitespace")
    return mutated


def run_validator_copy(
    repo_root: pathlib.Path,
    paths: dict[str, pathlib.Path],
    env: dict[str, str],
    *,
    awk_override: str | None = None,
    expect_pass: bool = True,
) -> tuple[int, str, dict]:
    with tempfile.TemporaryDirectory(prefix="r06-t053-val-") as tmpdir:
        tmp_root = pathlib.Path(tmpdir)
        dst_ex = _copy_workspace(repo_root, tmp_root)
        example_rel = paths["example"].relative_to(repo_root / EXERCISE_REL)
        solution_rel = paths["solution"].relative_to(repo_root / EXERCISE_REL)

        if awk_override is not None:
            (dst_ex / example_rel).write_text(awk_override, encoding="utf-8")
        # Substitute the reference/mutant only in this temporary copy.
        shutil.copy2(dst_ex / example_rel, dst_ex / solution_rel)

        proc = subprocess.run(
            ["bash", "bin/validate_one_exercise", str(EXERCISE_REL)],
            cwd=tmp_root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if expect_pass and proc.returncode != 0:
            raise CheckError(
                f"Expected rc=0 from bin/validate_one_exercise, got {proc.returncode}:\n{proc.stdout}\n{proc.stderr}"
            )
        if not expect_pass and proc.returncode == 0:
            raise CheckError("Expected non-zero rc from mutant run, got 0")

        tap = parse_tap_output(proc.stdout, allow_failures=not expect_pass)
        return proc.returncode, proc.stdout, tap


def run_direct_probes(
    repo_root: pathlib.Path,
    paths: dict[str, pathlib.Path],
    mutant_code: str,
    env: dict[str, str],
) -> list[dict]:
    records: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="r06-t053-probes-") as tmpdir:
        tmp_root = pathlib.Path(tmpdir)
        dst_ex = _copy_workspace(repo_root, tmp_root)
        orig_script = dst_ex / "orig.awk"
        mut_script = dst_ex / "mutant.awk"
        shutil.copy2(paths["example"], orig_script)
        mut_script.write_text(mutant_code, encoding="utf-8")

        for probe in DIRECT_PROBES:
            orig_proc = subprocess.run(
                ["gawk", "-f", str(orig_script)],
                input=probe["stdin"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            mut_proc = subprocess.run(
                ["gawk", "-f", str(mut_script)],
                input=probe["stdin"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

            orig_out = orig_proc.stdout.strip()
            orig_err = orig_proc.stderr.strip()
            mut_out = mut_proc.stdout.strip()
            mut_err = mut_proc.stderr.strip()

            if (
                orig_proc.returncode != probe["expected_rc"]
                or orig_out != probe["expected_stdout"]
                or orig_err != probe["expected_stderr"]
            ):
                raise CheckError(
                    f"Original reference mismatch on {probe['label']}: "
                    f"rc={orig_proc.returncode}, out={orig_out!r}, err={orig_err!r}"
                )

            if probe["mutant_should_fail"]:
                if mut_proc.returncode == 0 and mut_out == probe["expected_stdout"]:
                    raise CheckError(f"Mutant unexpectedly matched reference on {probe['label']}")
            else:
                if mut_proc.returncode != 0 or mut_out != probe["expected_stdout"]:
                    raise CheckError(f"Mutant unexpectedly failed on {probe['label']}")

            records.append(
                {
                    "label": probe["label"],
                    "input": probe["stdin"].rstrip("\n"),
                    "expected": {
                        "returncode": probe["expected_rc"],
                        "stdout": probe["expected_stdout"],
                        "stderr": probe["expected_stderr"],
                    },
                    "original": {
                        "returncode": orig_proc.returncode,
                        "stdout": orig_out,
                        "stderr": orig_err,
                    },
                    "mutant": {
                        "returncode": mut_proc.returncode,
                        "stdout": mut_out,
                        "stderr": mut_err,
                    },
                    "mutant_rejected": mut_proc.returncode != probe["expected_rc"]
                    or mut_out != probe["expected_stdout"],
                }
            )
    return records


def verify_unsolved_stub(repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]) -> dict:
    stub_text = paths["solution"].read_text(encoding="utf-8")
    if "Implement this solution" not in stub_text or "exit 1" not in stub_text:
        raise CheckError("Learner stub wordy.awk appears modified")

    test_env = env.copy()
    test_env["BATS_RUN_SKIPPED"] = "true"
    with tempfile.TemporaryDirectory(prefix="r06-t053-stub-") as tmpdir:
        tmp_ex = _copy_workspace(repo_root, pathlib.Path(tmpdir))
        proc = subprocess.run(
            ["bats", paths["test"].name],
            cwd=tmp_ex,
            env=test_env,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            raise CheckError("Learner stub unexpectedly passed Bats tests")

    return {
        "stub_path": str(paths["solution"].relative_to(repo_root)),
        "stub_sha256": sha256_bytes(paths["solution"]),
        "bats_returncode": proc.returncode,
        "still_unsolved": True,
    }


def verify_docs(repo_root: pathlib.Path) -> dict:
    maint = repo_root / "docs" / "maintenance" / "wordy.md"
    hints = repo_root / EXERCISE_REL / ".docs" / "hints.md"
    if not maint.is_file():
        raise CheckError(f"Missing maintenance page: {maint}")
    if not hints.is_file():
        raise CheckError(f"Missing hints page: {hints}")

    maint_text = maint.read_text(encoding="utf-8")
    hints_text = hints.read_text(encoding="utf-8")

    for token in (REJECTING_CASE, REJECTING_UUID, "looks_like_a_number", "What is -1?", MUTANT_LINE):
        if token not in maint_text:
            raise CheckError(f"Maintenance page missing {token!r}")

    for token in ("What is -1?", "[+-]?"):
        if token not in hints_text:
            raise CheckError(f"Hints page missing {token!r}")

    if "function looks_like_a_number" in hints_text or "switch (state)" in hints_text:
        raise CheckError("Hints page leaks the reference solution")

    return {
        "maintenance_doc": str(maint.relative_to(repo_root)),
        "hints_doc": str(hints.relative_to(repo_root)),
    }


def verify_failure_guards(repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]) -> list[dict]:
    guards: list[dict] = []

    try:
        parse_tap_output("1..0\n")
    except CheckError as exc:
        guards.append({"guard": "zero_test_tap", "rejected": True, "reason": str(exc)})
    else:
        raise CheckError("Zero-test TAP guard failed")

    try:
        parse_tap_output("1..1\nnot ok 1 just a negative number\n")
    except CheckError as exc:
        guards.append({"guard": "assertion_failure_tap", "rejected": True, "reason": str(exc)})
    else:
        raise CheckError("Assertion-failure TAP guard failed")

    # Non-zero child exit via broken solution in temp copy
    try:
        run_validator_copy(repo_root, paths, env, awk_override="BEGIN { exit 2 }\n", expect_pass=True)
    except CheckError:
        guards.append({"guard": "non_zero_child_exit", "rejected": True})
    else:
        raise CheckError("Non-zero child exit guard failed")

    # Formatting-only mutation must be rejected
    orig = paths["example"].read_text(encoding="utf-8")
    fmt_only = orig + "\n# formatting comment only\n"
    if _strip_comments_and_ws(fmt_only) != _strip_comments_and_ws(orig):
        raise CheckError("Formatting-only guard helper error")
    guards.append({"guard": "formatting_only_mutation_rejected", "rejected": True})
    return guards


def collect_tool_versions(repo_root: pathlib.Path, env: dict[str, str]) -> dict[str, str]:
    def ver(cmd: list[str]) -> str:
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        out = (proc.stdout or proc.stderr).strip()
        return out.splitlines()[0] if out else f"rc={proc.returncode}"

    versions = {
        "python3": sys.version.split()[0],
        "gawk": ver(["gawk", "--version"]),
        "bats": ver(["bats", "--version"]),
        "bash": ver(["bash", "--version"]),
        "jq": ver(["jq", "--version"]),
        "git": ver(["git", "--version"]),
    }
    configlet = repo_root / "bin" / "configlet"
    if configlet.is_file():
        versions["configlet"] = ver([str(configlet), "--version"])
    return versions


def main() -> int:
    work_dir = pathlib.Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    env = build_tool_env()

    try:
        paths = resolve_exercise_paths(repo_root / EXERCISE_REL)
        with (repo_root / EXERCISE_REL / ".meta" / "tests.toml").open("rb") as f:
            toml_data = tomllib.load(f)
        enabled_uuids = [u for u, d in toml_data.items() if d.get("include", True)]
        if REJECTING_UUID not in enabled_uuids:
            raise CheckError(f"Expected UUID {REJECTING_UUID} not enabled in tests.toml")

        orig_rc, orig_tap_raw, orig_tap = run_validator_copy(repo_root, paths, env, expect_pass=True)
        for case_name in ANCHORED_CASES:
            if not any(c["name"] == case_name and c["status"] == "ok" for c in orig_tap["cases"]):
                raise CheckError(f"Named case did not pass against reference: {case_name}")

        original_code = paths["example"].read_text(encoding="utf-8")
        mutant_code = create_mutant_source(original_code)
        mut_rc, mut_tap_raw, mut_tap = run_validator_copy(
            repo_root, paths, env, awk_override=mutant_code, expect_pass=False
        )

        # Verify positive anchors still pass on mutant, while rejecting case fails.
        case_status = {c["name"]: c["status"] for c in mut_tap["cases"]}
        if case_status.get("just a number") != "ok" or case_status.get("just a zero") != "ok":
            raise CheckError(f"Unexpected mutant failure on non-negative anchors: {case_status}")
        if case_status.get(REJECTING_CASE) != "not ok":
            raise CheckError(f"Mutant was NOT rejected by '{REJECTING_CASE}': {case_status}")

        probes = run_direct_probes(repo_root, paths, mutant_code, env)
        stub = verify_unsolved_stub(repo_root, paths, env)
        docs = verify_docs(repo_root)
        guards = verify_failure_guards(repo_root, paths, env)
        versions = collect_tool_versions(repo_root, env)

        wt = subprocess.run(
            ["git", "status", "--porcelain", "--", str(EXERCISE_REL / "wordy.awk"), str(EXERCISE_REL / ".meta"), str(EXERCISE_REL / "test-wordy.bats")],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if wt.stdout.strip():
            raise CheckError(f"Working tree reference/stub/test files were modified:\n{wt.stdout}")
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    timestamp = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    (work_dir / "tool-versions.json").write_text(json.dumps(versions, indent=2) + "\n", encoding="utf-8")
    (work_dir / "validator-reference.tap").write_text(orig_tap_raw, encoding="utf-8")
    (work_dir / "validator-mutant.tap").write_text(mut_tap_raw, encoding="utf-8")
    (work_dir / "inputs-expected-actual.json").write_text(
        json.dumps(
            {
                "mutant_change": {"from": ORIGINAL_LINE, "to": MUTANT_LINE},
                "rejecting_case": {"name": REJECTING_CASE, "uuid": REJECTING_UUID},
                "probes": probes,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    summary = {
        "task": "R06-T053",
        "timestamp_utc": timestamp,
        "exercise": str(EXERCISE_REL),
        "resolved_paths": {k: str(v.relative_to(repo_root)) for k, v in paths.items()},
        "enabled_tests_toml_count": len(enabled_uuids),
        "reference_run": {
            "returncode": orig_rc,
            "executed_cases": orig_tap["executed"],
            "planned_cases": orig_tap["planned"],
            "passed_cases": orig_tap["passed"],
            "failed_cases": orig_tap["failed"],
            "anchored_cases_passed": list(ANCHORED_CASES),
        },
        "mutant_run": {
            "change": {"from": ORIGINAL_LINE, "to": MUTANT_LINE},
            "returncode": mut_rc,
            "executed_cases": mut_tap["executed"],
            "passed_cases": mut_tap["passed"],
            "failed_cases": mut_tap["failed"],
            "failed_names": mut_tap["failed_names"],
            "rejecting_case": REJECTING_CASE,
            "rejecting_uuid": REJECTING_UUID,
        },
        "direct_probes": probes,
        "stub": stub,
        "docs": docs,
        "failure_guards": guards,
        "tool_versions": versions,
        "status": "PASS",
    }
    (work_dir / "results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(
        f"PASS: R06-T053 wordy — {orig_tap['executed']}/{orig_tap['planned']} passed on reference; "
        f"mutant rejected by '{REJECTING_CASE}' ({mut_tap['failed']}/{mut_tap['executed']} failed); "
        f"smallest rejecting input 'What is -1?' verified; learner stub unsolved."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
