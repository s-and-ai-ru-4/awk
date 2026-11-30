#!/usr/bin/env python3
"""Coursework verification harness for R06-T055 (exercises/practice/leap)."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib

EXERCISE_REL = pathlib.Path("exercises/practice/leap")
ANCHORED_CASES = (
    "year not divisible by 4 in common year",
    "year divisible by 2, not divisible by 4 in common year",
    "year divisible by 4, not divisible by 100 in leap year",
)

BENCHMARK_INPUTS = [
    {
        "case": "year not divisible by 4 in common year",
        "uuid": "6466b30d-519c-438e-935d-388224ab5223",
        "stdin": "2015\n",
        "expected_stdout": "false",
        "modulos_executed": 1,
        "comparisons_executed": 1,
        "branch": "not divisible by 4 (short-circuit &&)",
    },
    {
        "case": "year divisible by 2, not divisible by 4 in common year",
        "uuid": "ac227e82-ee82-4a09-9eb6-4f84331ffdb0",
        "stdin": "1970\n",
        "expected_stdout": "false",
        "modulos_executed": 1,
        "comparisons_executed": 1,
        "branch": "divisible by 2, not 4 (short-circuit &&)",
    },
    {
        "case": "year divisible by 4, not divisible by 100 in leap year",
        "uuid": "4fe9b84c-8e65-489e-970b-856d60b8b78e",
        "stdin": "1996\n",
        "expected_stdout": "true",
        "modulos_executed": 2,
        "comparisons_executed": 2,
        "branch": "divisible by 4, not 100 (short-circuit ||)",
    },
    {
        "case": "year divisible by 100, not divisible by 400 in common year",
        "uuid": "78a7848f-9667-4192-ae53-87b30c9a02dd",
        "stdin": "2100\n",
        "expected_stdout": "false",
        "modulos_executed": 3,
        "comparisons_executed": 3,
        "branch": "divisible by 100, not 400 (all 3 checks)",
    },
    {
        "case": "year divisible by 400 is leap year",
        "uuid": "42ee56ad-d3e6-48f1-8e3f-c84078d916fc",
        "stdin": "2000\n",
        "expected_stdout": "true",
        "modulos_executed": 3,
        "comparisons_executed": 3,
        "branch": "divisible by 400 (all 3 checks)",
    },
]

REPETITIONS = 5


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


def parse_tap_output(tap_text: str) -> dict:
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
        raise CheckError("Zero executed test cases parsed from TAP output")
    if len(cases) != planned:
        raise CheckError(f"Executed cases ({len(cases)}) != planned ({planned})")

    failed = [c["name"] for c in cases if c["status"] != "ok"]
    skipped = [c["name"] for c in cases if c["skipped"]]
    if failed:
        raise CheckError(f"Test assertions failed: {failed}")
    if skipped:
        raise CheckError(f"Skipped test cases detected: {skipped}")

    return {"planned": planned, "executed": len(cases), "passed": len(cases), "failed": 0, "cases": cases}


def _copy_workspace(repo_root: pathlib.Path, tmp_root: pathlib.Path) -> pathlib.Path:
    shutil.copytree(repo_root / "bin", tmp_root / "bin", symlinks=True)
    dst_ex = tmp_root / EXERCISE_REL
    dst_ex.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(repo_root / EXERCISE_REL, dst_ex, symlinks=True)
    return dst_ex


def run_validator_copy(
    repo_root: pathlib.Path,
    paths: dict[str, pathlib.Path],
    env: dict[str, str],
    *,
    awk_override: str | None = None,
) -> tuple[int, str, dict]:
    with tempfile.TemporaryDirectory(prefix="r06-t055-val-") as tmpdir:
        tmp_root = pathlib.Path(tmpdir)
        dst_ex = _copy_workspace(repo_root, tmp_root)
        example_rel = paths["example"].relative_to(repo_root / EXERCISE_REL)
        solution_rel = paths["solution"].relative_to(repo_root / EXERCISE_REL)

        if awk_override is not None:
            (dst_ex / example_rel).write_text(awk_override, encoding="utf-8")
        # Substitute reference only in this temporary copy.
        shutil.copy2(dst_ex / example_rel, dst_ex / solution_rel)

        proc = subprocess.run(
            ["bash", "bin/validate_one_exercise", str(EXERCISE_REL)],
            cwd=tmp_root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise CheckError(
                f"bin/validate_one_exercise failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}"
            )
        tap = parse_tap_output(proc.stdout)
        return proc.returncode, proc.stdout, tap


def measure_fixed_domain_timings(
    repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]
) -> list[dict]:
    """Assert correctness first, then run 5 repetitions per representative branch input."""
    results: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="r06-t055-bench-") as tmpdir:
        tmp_ex = _copy_workspace(repo_root, pathlib.Path(tmpdir))
        example_rel = paths["example"].relative_to(repo_root / EXERCISE_REL)
        solution_rel = paths["solution"].relative_to(repo_root / EXERCISE_REL)
        shutil.copy2(tmp_ex / example_rel, tmp_ex / solution_rel)

        # Warmup invocation (excluded from timings)
        subprocess.run(
            ["gawk", "-f", str(solution_rel)],
            cwd=tmp_ex,
            input="2015\n",
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )

        for item in BENCHMARK_INPUTS:
            # 1. Assert correctness BEFORE timing
            verify = subprocess.run(
                ["gawk", "-f", str(solution_rel)],
                cwd=tmp_ex,
                input=item["stdin"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            actual = verify.stdout.strip()
            if verify.returncode != 0 or actual != item["expected_stdout"]:
                raise CheckError(
                    f"Correctness assertion failed before timing for {item['case']}: "
                    f"rc={verify.returncode}, out={actual!r}"
                )

            # 2. Measure 5 repetitions holding input and environment constant
            samples_ms: list[float] = []
            for _ in range(REPETITIONS):
                t0 = time.perf_counter_ns()
                run_proc = subprocess.run(
                    ["gawk", "-f", str(solution_rel)],
                    cwd=tmp_ex,
                    input=item["stdin"],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                t1 = time.perf_counter_ns()
                if run_proc.returncode != 0 or run_proc.stdout.strip() != item["expected_stdout"]:
                    raise CheckError(f"Timing run failed correctness on {item['case']}")
                samples_ms.append(round((t1 - t0) / 1_000_000.0, 3))

            results.append(
                {
                    "case": item["case"],
                    "uuid": item["uuid"],
                    "input": item["stdin"].strip(),
                    "expected_output": item["expected_stdout"],
                    "actual_output": actual,
                    "branch": item["branch"],
                    "modulos_executed": item["modulos_executed"],
                    "comparisons_executed": item["comparisons_executed"],
                    "repetitions": REPETITIONS,
                    "samples_ms": samples_ms,
                    "median_ms": round(statistics.median(samples_ms), 3),
                    "min_ms": min(samples_ms),
                    "max_ms": max(samples_ms),
                }
            )
    return results


def verify_unsolved_stub(repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]) -> dict:
    stub_text = paths["solution"].read_text(encoding="utf-8")
    if "Implement this solution" not in stub_text or "exit 1" not in stub_text:
        raise CheckError("Learner stub leap.awk appears modified")

    test_env = env.copy()
    test_env["BATS_RUN_SKIPPED"] = "true"
    with tempfile.TemporaryDirectory(prefix="r06-t055-stub-") as tmpdir:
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
            raise CheckError("Learner stub unexpectedly passed Bats suite")

    return {
        "stub_path": str(paths["solution"].relative_to(repo_root)),
        "stub_sha256": sha256_bytes(paths["solution"]),
        "bats_returncode": proc.returncode,
        "still_unsolved": True,
    }


def verify_docs_and_comments(repo_root: pathlib.Path, paths: dict[str, pathlib.Path]) -> dict:
    example_text = paths["example"].read_text(encoding="utf-8")
    if "O(1)" not in example_text or "% 400" not in example_text:
        raise CheckError("example.awk missing complexity/bound comment")

    maint = repo_root / "docs" / "maintenance" / "leap.md"
    if not maint.is_file():
        raise CheckError(f"Missing maintenance page: {maint}")
    maint_text = maint.read_text(encoding="utf-8")
    for token in (*ANCHORED_CASES, "O(1)", "startup"):
        if token not in maint_text:
            raise CheckError(f"Maintenance page missing {token!r}")

    wt = subprocess.run(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            str(EXERCISE_REL / "leap.awk"),
            str(EXERCISE_REL / "test-leap.bats"),
            str(EXERCISE_REL / ".meta" / "config.json"),
            str(EXERCISE_REL / ".meta" / "tests.toml"),
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if wt.stdout.strip():
        raise CheckError(f"Unexpected working tree modifications:\n{wt.stdout}")

    return {"maintenance_doc": str(maint.relative_to(repo_root)), "example_comment_present": True}


def verify_failure_guards(repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]) -> list[dict]:
    guards: list[dict] = []

    try:
        parse_tap_output("1..0\n")
    except CheckError as exc:
        guards.append({"guard": "zero_test_tap", "rejected": True, "reason": str(exc)})
    else:
        raise CheckError("Zero-test TAP guard failed")

    try:
        parse_tap_output("1..1\nnot ok 1 year not divisible by 4 in common year\n")
    except CheckError as exc:
        guards.append({"guard": "assertion_failure_tap", "rejected": True, "reason": str(exc)})
    else:
        raise CheckError("Assertion failure TAP guard failed")

    try:
        run_validator_copy(repo_root, paths, env, awk_override="BEGIN { exit 2 }\n")
    except CheckError:
        guards.append({"guard": "non_zero_child_exit", "rejected": True})
    else:
        raise CheckError("Non-zero child exit guard failed")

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

        rc, tap_raw, tap = run_validator_copy(repo_root, paths, env)
        for case_name in ANCHORED_CASES:
            if not any(c["name"] == case_name and c["status"] == "ok" for c in tap["cases"]):
                raise CheckError(f"Anchored case did not pass: {case_name}")

        timings = measure_fixed_domain_timings(repo_root, paths, env)
        stub = verify_unsolved_stub(repo_root, paths, env)
        docs = verify_docs_and_comments(repo_root, paths)
        guards = verify_failure_guards(repo_root, paths, env)
        versions = collect_tool_versions(repo_root, env)
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    timestamp = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    (work_dir / "tool-versions.json").write_text(json.dumps(versions, indent=2) + "\n", encoding="utf-8")
    (work_dir / "validator-reference.tap").write_text(tap_raw, encoding="utf-8")
    (work_dir / "timings.json").write_text(json.dumps(timings, indent=2) + "\n", encoding="utf-8")

    summary = {
        "task": "R06-T055",
        "timestamp_utc": timestamp,
        "exercise": str(EXERCISE_REL),
        "resolved_paths": {k: str(v.relative_to(repo_root)) for k, v in paths.items()},
        "enabled_tests_toml_count": len(enabled_uuids),
        "validation": {
            "returncode": rc,
            "executed_cases": tap["executed"],
            "planned_cases": tap["planned"],
            "passed_cases": tap["passed"],
            "failed_cases": tap["failed"],
            "anchored_cases_passed": list(ANCHORED_CASES),
        },
        "complexity": {
            "input_size_definition": "One single-record integer year ($1); fixed-domain exercise",
            "time_bound": "O(1) per record (1 to 3 modulo checks, 1 to 3 comparisons, short-circuit && and ||)",
            "space_bound": "O(1) (no loops or arrays)",
            "stream_note": "Process startup and AWK compilation dominate single-record runtime; multi-record streams scale O(N) across N lines.",
        },
        "timings": timings,
        "stub": stub,
        "docs": docs,
        "failure_guards": guards,
        "tool_versions": versions,
        "status": "PASS",
    }
    (work_dir / "results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(
        f"PASS: R06-T055 leap — {tap['executed']}/{tap['planned']} Bats cases passed; "
        f"{len(timings)} fixed-domain branch inputs measured ({REPETITIONS} reps each); "
        f"learner stub unsolved."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
