#!/usr/bin/env python3
"""Coursework verification harness for R06-T054 (exercises/practice/rna-transcription)."""

from __future__ import annotations

import datetime
import difflib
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

EXERCISE_REL = pathlib.Path("exercises/practice/rna-transcription")
ANCHORED_CASES = (
    "Empty RNA sequence",
    "RNA complement of cytosine is guanine",
    "RNA complement of guanine is cytosine",
)

BEHAVIORAL_INPUTS = [
    {"name": "Empty RNA sequence", "stdin": "\n", "expected_rc": 0, "expected_stdout": "", "expected_stderr": ""},
    {"name": "RNA complement of cytosine is guanine", "stdin": "C\n", "expected_rc": 0, "expected_stdout": "G", "expected_stderr": ""},
    {"name": "RNA complement of guanine is cytosine", "stdin": "G\n", "expected_rc": 0, "expected_stdout": "C", "expected_stderr": ""},
    {"name": "RNA complement of thymine is adenine", "stdin": "T\n", "expected_rc": 0, "expected_stdout": "A", "expected_stderr": ""},
    {"name": "RNA complement of adenine is uracil", "stdin": "A\n", "expected_rc": 0, "expected_stdout": "U", "expected_stderr": ""},
    {"name": "RNA complement", "stdin": "ACGTGGTCTTAA\n", "expected_rc": 0, "expected_stdout": "UGCACCAGAAUU", "expected_stderr": ""},
    {"name": "Handles invalid character", "stdin": "ACGTXCTTA\n", "expected_rc": 1, "expected_stdout": "", "expected_stderr": "Invalid nucleotide detected."},
    {"name": "Handles completely invalid string", "stdin": "XXXX\n", "expected_rc": 1, "expected_stdout": "", "expected_stderr": "Invalid nucleotide detected."},
    {"name": "Handles partially invalid string", "stdin": "ACGTXCTTAA\n", "expected_rc": 1, "expected_stdout": "", "expected_stderr": "Invalid nucleotide detected."},
    {"name": "Zero-byte stdin", "stdin": "", "expected_rc": 0, "expected_stdout": "", "expected_stderr": ""},
    {"name": "Multi-line strands", "stdin": "GCTA\nACGT\n", "expected_rc": 0, "expected_stdout": "CGAU\nUGCA", "expected_stderr": ""},
    {"name": "Lowercase invalid nucleotide", "stdin": "c\n", "expected_rc": 1, "expected_stdout": "", "expected_stderr": "Invalid nucleotide detected."},
    {"name": "Whitespace invalid character", "stdin": "A C\n", "expected_rc": 1, "expected_stdout": "", "expected_stderr": "Invalid nucleotide detected."},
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
    awk_source: str,
) -> tuple[int, str, dict]:
    with tempfile.TemporaryDirectory(prefix="r06-t054-val-") as tmpdir:
        tmp_root = pathlib.Path(tmpdir)
        dst_ex = _copy_workspace(repo_root, tmp_root)
        example_rel = paths["example"].relative_to(repo_root / EXERCISE_REL)
        solution_rel = paths["solution"].relative_to(repo_root / EXERCISE_REL)

        (dst_ex / example_rel).write_text(awk_source, encoding="utf-8")
        # Substitute the reference only in this temporary copy.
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


def compare_before_after(
    before_source: str,
    after_source: str,
    env: dict[str, str],
) -> list[dict]:
    records: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="r06-t054-cmp-") as tmpdir:
        tmp_root = pathlib.Path(tmpdir)
        before_file = tmp_root / "before.awk"
        after_file = tmp_root / "after.awk"
        before_file.write_text(before_source, encoding="utf-8")
        after_file.write_text(after_source, encoding="utf-8")

        for item in BEHAVIORAL_INPUTS:
            b = subprocess.run(
                ["gawk", "-f", str(before_file)],
                input=item["stdin"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            a = subprocess.run(
                ["gawk", "-f", str(after_file)],
                input=item["stdin"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            b_out, b_err = b.stdout.rstrip("\n"), b.stderr.rstrip("\n")
            a_out, a_err = a.stdout.rstrip("\n"), a.stderr.rstrip("\n")

            if (b.returncode, b_out, b_err) != (a.returncode, a_out, a_err):
                raise CheckError(
                    f"Before/after mismatch on {item['name']!r}: "
                    f"before={(b.returncode, b_out, b_err)} vs after={(a.returncode, a_out, a_err)}"
                )
            if (a.returncode, a_out, a_err) != (
                item["expected_rc"],
                item["expected_stdout"],
                item["expected_stderr"],
            ):
                raise CheckError(
                    f"Unexpected result on {item['name']!r}: "
                    f"got {(a.returncode, a_out, a_err)}"
                )

            records.append(
                {
                    "name": item["name"],
                    "stdin": item["stdin"],
                    "expected": {
                        "returncode": item["expected_rc"],
                        "stdout": item["expected_stdout"],
                        "stderr": item["expected_stderr"],
                    },
                    "before": {"returncode": b.returncode, "stdout": b_out, "stderr": b_err},
                    "after": {"returncode": a.returncode, "stdout": a_out, "stderr": a_err},
                    "identical": True,
                }
            )
    return records


def verify_unsolved_stub(repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]) -> dict:
    stub_text = paths["solution"].read_text(encoding="utf-8")
    if "Implement this solution" not in stub_text or "exit 1" not in stub_text:
        raise CheckError("Learner stub rna-transcription.awk appears modified")

    test_env = env.copy()
    test_env["BATS_RUN_SKIPPED"] = "true"
    with tempfile.TemporaryDirectory(prefix="r06-t054-stub-") as tmpdir:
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


def verify_refactor_quality(before_source: str, after_source: str, repo_root: pathlib.Path) -> dict:
    if before_source == after_source:
        raise CheckError("Refactored example.awk is identical to before")
    if "function transcribe_strand(" not in after_source:
        raise CheckError("Expected transcribe_strand() helper function in example.awk")
    if "Invariant:" not in after_source:
        raise CheckError("Expected invariant comment in example.awk")

    # Verify stub, tests, config.json, and tests.toml were not touched.
    wt = subprocess.run(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            str(EXERCISE_REL / "rna-transcription.awk"),
            str(EXERCISE_REL / "test-rna-transcription.bats"),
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

    diff = "".join(
        difflib.unified_diff(
            before_source.splitlines(keepends=True),
            after_source.splitlines(keepends=True),
            fromfile="example.before.awk",
            tofile=".meta/example.awk",
        )
    )
    return {"diff": diff, "helper_extracted": "transcribe_strand", "invariant_comment_present": True}


def verify_failure_guards(repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]) -> list[dict]:
    guards: list[dict] = []

    try:
        parse_tap_output("1..0\n")
    except CheckError as exc:
        guards.append({"guard": "zero_test_tap", "rejected": True, "reason": str(exc)})
    else:
        raise CheckError("Zero-test TAP guard failed")

    try:
        parse_tap_output("1..1\nnot ok 1 Empty RNA sequence\n")
    except CheckError as exc:
        guards.append({"guard": "assertion_failure_tap", "rejected": True, "reason": str(exc)})
    else:
        raise CheckError("Assertion failure TAP guard failed")

    try:
        run_validator_copy(repo_root, paths, env, awk_source="BEGIN { exit 2 }\n")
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
        before_path = work_dir / "example.before.awk"
        if not before_path.is_file():
            raise CheckError(f"Missing baseline file: {before_path}")

        before_source = before_path.read_text(encoding="utf-8")
        after_source = paths["example"].read_text(encoding="utf-8")

        with (repo_root / EXERCISE_REL / ".meta" / "tests.toml").open("rb") as f:
            toml_data = tomllib.load(f)
        enabled_uuids = [u for u, d in toml_data.items() if d.get("include", True)]

        before_rc, before_tap_raw, before_tap = run_validator_copy(
            repo_root, paths, env, awk_source=before_source
        )
        after_rc, after_tap_raw, after_tap = run_validator_copy(
            repo_root, paths, env, awk_source=after_source
        )

        if before_tap["cases"] != after_tap["cases"]:
            raise CheckError("Before/after Bats TAP cases differ")
        for case_name in ANCHORED_CASES:
            if not any(c["name"] == case_name and c["status"] == "ok" for c in after_tap["cases"]):
                raise CheckError(f"Anchored case did not pass: {case_name}")

        comparisons = compare_before_after(before_source, after_source, env)
        refactor = verify_refactor_quality(before_source, after_source, repo_root)
        stub = verify_unsolved_stub(repo_root, paths, env)
        guards = verify_failure_guards(repo_root, paths, env)
        versions = collect_tool_versions(repo_root, env)
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    timestamp = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    (work_dir / "tool-versions.json").write_text(json.dumps(versions, indent=2) + "\n", encoding="utf-8")
    (work_dir / "validator-before.tap").write_text(before_tap_raw, encoding="utf-8")
    (work_dir / "validator-after.tap").write_text(after_tap_raw, encoding="utf-8")
    (work_dir / "before-after-outputs.json").write_text(
        json.dumps(comparisons, indent=2) + "\n", encoding="utf-8"
    )

    summary = {
        "task": "R06-T054",
        "timestamp_utc": timestamp,
        "exercise": str(EXERCISE_REL),
        "resolved_paths": {k: str(v.relative_to(repo_root)) for k, v in paths.items()},
        "enabled_tests_toml_count": len(enabled_uuids),
        "before_validation": {
            "returncode": before_rc,
            "executed_cases": before_tap["executed"],
            "planned_cases": before_tap["planned"],
            "passed_cases": before_tap["passed"],
        },
        "after_validation": {
            "returncode": after_rc,
            "executed_cases": after_tap["executed"],
            "planned_cases": after_tap["planned"],
            "passed_cases": after_tap["passed"],
            "anchored_cases_passed": list(ANCHORED_CASES),
        },
        "before_after_probe_count": len(comparisons),
        "all_before_after_identical": True,
        "refactor": refactor,
        "stub": stub,
        "failure_guards": guards,
        "tool_versions": versions,
        "status": "PASS",
    }
    (work_dir / "results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(
        f"PASS: R06-T054 rna-transcription — {after_tap['executed']}/{after_tap['planned']} "
        f"Bats cases passed before & after; {len(comparisons)}/13 behavioral probes identical; "
        f"learner stub unsolved."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
