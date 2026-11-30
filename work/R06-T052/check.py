#!/usr/bin/env python3
"""Coursework verification harness for R06-T052 (exercises/practice/beer-song)."""

from __future__ import annotations

import datetime
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile


def _load_course_check(repo_root: pathlib.Path):
    module_path = repo_root / "tools" / "course_checks" / "r06-t052.py"
    spec = importlib.util.spec_from_file_location("r06_t052", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ANCHORED_PROBES = [
    {
        "name": "first_generic_verse",
        "uuid": "5a02fd08-d336-4607-8006-246fe6fa9fb0",
        "args": ["-v", "verse=99"],
        "expected": (
            "99 bottles of beer on the wall, 99 bottles of beer.\n"
            "Take one down and pass it around, 98 bottles of beer on the wall."
        ),
    },
    {
        "name": "3rd_last_generic_verse",
        "uuid": "77299ca6-545e-4217-a9cc-606b342e0187",
        "args": ["-v", "verse=3"],
        "expected": (
            "3 bottles of beer on the wall, 3 bottles of beer.\n"
            "Take one down and pass it around, 2 bottles of beer on the wall."
        ),
    },
    {
        "name": "2nd_last_generic_verse",
        "uuid": "102cbca0-b197-40fd-b548-e99609b06428",
        "args": ["-v", "verse=2"],
        "expected": (
            "2 bottles of beer on the wall, 2 bottles of beer.\n"
            "Take one down and pass it around, 1 bottle of beer on the wall."
        ),
    },
]


def _run_version_cmd(cmd: list[str], env: dict[str, str]) -> str:
    try:
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    except OSError as exc:
        return f"unavailable ({exc})"
    output = (proc.stdout or proc.stderr).strip()
    return output.splitlines()[0] if output else f"exit {proc.returncode}"


def collect_tool_versions(repo_root: pathlib.Path, cc) -> dict[str, str]:
    env = cc.build_tool_env(repo_root)
    versions = {
        "python3": sys.version.split()[0],
        "gawk": _run_version_cmd(["gawk", "--version"], env),
        "bats": _run_version_cmd(["bats", "--version"], env),
        "bash": _run_version_cmd(["bash", "--version"], env),
        "jq": _run_version_cmd(["jq", "--version"], env),
        "git": _run_version_cmd(["git", "--version"], env),
    }
    configlet = repo_root / "bin" / "configlet"
    if configlet.is_file():
        versions["configlet"] = _run_version_cmd([str(configlet), "--version"], env)
    return versions


def probe_anchored_cases(repo_root: pathlib.Path, paths: dict[str, pathlib.Path], cc) -> list[dict]:
    """Run direct gawk invocations for the three anchored cases in a temp copy."""
    env = cc.build_tool_env(repo_root)
    results: list[dict] = []

    with tempfile.TemporaryDirectory(prefix="r06-t052-probes-") as tmpdir:
        tmp_ex = cc._copy_exercise_workspace(repo_root, pathlib.Path(tmpdir))
        example_rel = paths["example"].relative_to(repo_root / cc.EXERCISE_REL)
        solution_rel = paths["solution"].relative_to(repo_root / cc.EXERCISE_REL)
        shutil.copy2(tmp_ex / example_rel, tmp_ex / solution_rel)

        for probe in ANCHORED_PROBES:
            cmd = ["gawk", "-f", str(solution_rel), *probe["args"]]
            proc = subprocess.run(
                cmd,
                cwd=tmp_ex,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            actual = proc.stdout.rstrip("\n")
            if proc.returncode != 0 or actual != probe["expected"]:
                raise cc.CheckError(
                    f"Anchored probe {probe['name']} failed (rc={proc.returncode}): "
                    f"expected={probe['expected']!r}, actual={actual!r}"
                )
            results.append(
                {
                    "name": probe["name"],
                    "uuid": probe["uuid"],
                    "command": cmd,
                    "returncode": proc.returncode,
                    "expected": probe["expected"],
                    "actual": actual,
                    "matched": True,
                }
            )
    return results


def verify_failure_guards(repo_root: pathlib.Path, cc) -> list[dict]:
    """Verify the check rejects zero-test runs, non-zero child exits, and assertion failures."""
    guards: list[dict] = []

    # 1. Zero-test TAP guard
    try:
        cc.parse_tap_output("1..0\n")
    except cc.CheckError as exc:
        guards.append({"guard": "zero_test_tap", "rejected": True, "reason": str(exc)})
    else:
        raise cc.CheckError("Guard failed to reject 1..0 zero-test TAP output")

    # 2. Assertion failure (not ok) TAP guard
    try:
        cc.parse_tap_output("1..1\nnot ok 1 first_generic_verse\n")
    except cc.CheckError as exc:
        guards.append({"guard": "assertion_failure_tap", "rejected": True, "reason": str(exc)})
    else:
        raise cc.CheckError("Guard failed to reject 'not ok' TAP output")

    # 3. Real non-zero child exit via bin/validate_one_exercise on broken solution in temp copy
    env = cc.build_tool_env(repo_root)
    with tempfile.TemporaryDirectory(prefix="r06-t052-neg-") as tmpdir:
        tmp_root = pathlib.Path(tmpdir)
        tmp_ex = cc._copy_exercise_workspace(repo_root, tmp_root)
        # Overwrite .meta/example.awk only inside this temp copy to trigger child failure.
        (tmp_ex / ".meta" / "example.awk").write_text("BEGIN { exit 2 }\n", encoding="utf-8")
        proc = subprocess.run(
            ["bash", "bin/validate_one_exercise", str(cc.EXERCISE_REL)],
            cwd=tmp_root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            raise cc.CheckError("Broken solution unexpectedly passed bin/validate_one_exercise")
        guards.append(
            {
                "guard": "non_zero_child_exit",
                "rejected": True,
                "child_returncode": proc.returncode,
            }
        )

    # 4. Non-timestamp generation diff guard
    a = cc.normalize_generated_lines("# generated on 2026-01-01T00:00:00+00:00\n@test 'a' {\n}\n")
    b = cc.normalize_generated_lines("# generated on 2026-01-02T00:00:00+00:00\n@test 'b' {\n}\n")
    if a == b:
        raise cc.CheckError("Timestamp normalization unexpectedly hid a test-body diff")
    guards.append({"guard": "non_timestamp_diff", "rejected": True})

    return guards


def verify_working_tree_exercise_clean(repo_root: pathlib.Path, cc) -> dict:
    proc = subprocess.run(
        ["git", "status", "--porcelain", "--", str(cc.EXERCISE_REL)],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise cc.CheckError(f"git status failed: {proc.stderr}")
    if proc.stdout.strip():
        raise cc.CheckError(f"Working tree exercise files were modified:\n{proc.stdout}")
    return {"exercise_working_tree_clean": True}


def main() -> int:
    work_dir = pathlib.Path(__file__).resolve().parent
    repo_root = work_dir.parents[1]
    cc = _load_course_check(repo_root)

    try:
        report = cc.run_all_checks(repo_root)
        exercise_dir = repo_root / cc.EXERCISE_REL
        paths = cc.resolve_exercise_paths(exercise_dir)
        anchored_probes = probe_anchored_cases(repo_root, paths, cc)
        failure_guards = verify_failure_guards(repo_root, cc)
        clean_check = verify_working_tree_exercise_clean(repo_root, cc)
        tool_versions = collect_tool_versions(repo_root, cc)
    except cc.CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    timestamp = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()

    (work_dir / "tool-versions.json").write_text(
        json.dumps(tool_versions, indent=2) + "\n", encoding="utf-8"
    )
    (work_dir / "regeneration.json").write_text(
        json.dumps(report["regeneration"], indent=2) + "\n", encoding="utf-8"
    )
    (work_dir / "validator-reference.tap").write_text(
        report["validation"]["tap_raw"], encoding="utf-8"
    )

    summary = {
        "task": "R06-T052",
        "timestamp_utc": timestamp,
        "exercise": report["exercise"],
        "resolved_paths": report["resolved_paths"],
        "executed_cases": report["validation"]["tap_summary"]["executed"],
        "planned_cases": report["validation"]["tap_summary"]["planned"],
        "passed_cases": report["validation"]["tap_summary"]["passed"],
        "failed_cases": report["validation"]["tap_summary"]["failed"],
        "skipped_cases": report["validation"]["tap_summary"]["skipped"],
        "anchored_probes": anchored_probes,
        "mapping": report["mapping"],
        "validation_returncode": report["validation"]["returncode"],
        "validation_cases": report["validation"]["tap_summary"]["cases"],
        "stub": report["stub"],
        "maintenance_doc": report["maintenance_doc"],
        "failure_guards": failure_guards,
        "working_tree": clean_check,
        "tool_versions": tool_versions,
        "status": "PASS",
    }
    (work_dir / "results.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )

    print(
        f"PASS: R06-T052 check.py — {summary['executed_cases']}/{summary['planned_cases']} "
        f"cases passed against reference; 3 anchored probes matched; "
        f"{len(failure_guards)} negative guards verified; learner stub unsolved."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
