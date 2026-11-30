#!/usr/bin/env python3
"""Coursework verification harness for R06-T050 (exercises/practice/scrabble-score)."""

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

EXERCISE_REL = pathlib.Path("exercises/practice/scrabble-score")
ANCHORED_CASES = ("lowercase letter", "uppercase letter", "valuable letter")

DECISION_TABLE_CASES = [
    {
        "name": "lowercase letter",
        "uuid": "f46cda29-1ca5-4ef2-bd45-388a767e3db2",
        "stdin": "a\n",
        "expected_rc": 0,
        "expected_stdout": "A,1",
    },
    {
        "name": "uppercase letter",
        "uuid": "f7794b49-f13e-45d1-a933-4e48459b2201",
        "stdin": "A\n",
        "expected_rc": 0,
        "expected_stdout": "A,1",
    },
    {
        "name": "valuable letter",
        "uuid": "eaba9c76-f9fa-49c9-a1b0-d1ba3a5b31fa",
        "stdin": "f\n",
        "expected_rc": 0,
        "expected_stdout": "F,4",
    },
    {
        "name": "empty input",
        "uuid": "4efe3169-b3b6-4334-8bae-ff4ef24a7e4f",
        "stdin": "\n",
        "expected_rc": 0,
        "expected_stdout": ",0",
    },
    {
        "name": "bonus: blank tile counts as zero",
        "uuid": None,
        "stdin": "abcdefghijklmnop rstuvwxyz\n",
        "expected_rc": 0,
        "expected_stdout": "ABCDEFGHIJKLMNOP RSTUVWXYZ,77",
    },
]

UNSPECIFIED_PROBES = [
    {"label": "digit character (unspecified)", "stdin": "1\n"},
    {"label": "punctuation character (unspecified)", "stdin": "!\n"},
    {"label": "zero-byte stdin (unspecified)", "stdin": ""},
    {"label": "multi-line input (unspecified)", "stdin": "a\nf\n"},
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
    awk_override: str | None = None,
) -> tuple[int, str, dict]:
    with tempfile.TemporaryDirectory(prefix="r06-t050-val-") as tmpdir:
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


def verify_bats_and_probes(
    repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]
) -> tuple[list[dict], list[dict]]:
    bats_text = paths["test"].read_text(encoding="utf-8")
    case_records: list[dict] = []
    unspecified_records: list[dict] = []

    with tempfile.TemporaryDirectory(prefix="r06-t050-probes-") as tmpdir:
        tmp_ex = _copy_workspace(repo_root, pathlib.Path(tmpdir))
        example_rel = paths["example"].relative_to(repo_root / EXERCISE_REL)
        solution_rel = paths["solution"].relative_to(repo_root / EXERCISE_REL)
        shutil.copy2(tmp_ex / example_rel, tmp_ex / solution_rel)

        for item in DECISION_TABLE_CASES:
            # Verify the Bats file actually contains the case and expected output
            if item["name"] not in bats_text or f"'{item['expected_stdout']}'" not in bats_text:
                raise CheckError(f"Bats test mismatch for {item['name']!r}")

            proc = subprocess.run(
                ["gawk", "-f", str(solution_rel)],
                cwd=tmp_ex,
                input=item["stdin"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            actual = proc.stdout.rstrip("\n")
            if proc.returncode != item["expected_rc"] or actual != item["expected_stdout"]:
                raise CheckError(
                    f"Reference mismatch on {item['name']!r}: "
                    f"rc={proc.returncode}, out={actual!r}, expected={item['expected_stdout']!r}"
                )
            case_records.append(
                {
                    "name": item["name"],
                    "uuid": item["uuid"],
                    "stdin": item["stdin"].rstrip("\n"),
                    "expected_returncode": item["expected_rc"],
                    "expected_stdout": item["expected_stdout"],
                    "actual_returncode": proc.returncode,
                    "actual_stdout": actual,
                    "actual_stderr": proc.stderr.rstrip("\n"),
                    "matched": True,
                }
            )

        for probe in UNSPECIFIED_PROBES:
            proc = subprocess.run(
                ["gawk", "-f", str(solution_rel)],
                cwd=tmp_ex,
                input=probe["stdin"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            unspecified_records.append(
                {
                    "label": probe["label"],
                    "stdin": probe["stdin"],
                    "observed_returncode": proc.returncode,
                    "observed_stdout": proc.stdout.rstrip("\n"),
                    "observed_stderr": proc.stderr.rstrip("\n"),
                }
            )

    return case_records, unspecified_records


def verify_hints_and_working_tree(repo_root: pathlib.Path) -> dict:
    hints = repo_root / EXERCISE_REL / ".docs" / "hints.md"
    if not hints.is_file():
        raise CheckError(f"Missing hints file: {hints}")
    hints_text = hints.read_text(encoding="utf-8")

    required_tokens = [
        *ANCHORED_CASES,
        "f46cda29-1ca5-4ef2-bd45-388a767e3db2",
        "f7794b49-f13e-45d1-a933-4e48459b2201",
        "eaba9c76-f9fa-49c9-a1b0-d1ba3a5b31fa",
        "A,1",
        "F,4",
        ",0",
        "ABCDEFGHIJKLMNOP RSTUVWXYZ,77",
        "Unspecified",
    ]
    missing = [tok for tok in required_tokens if tok not in hints_text]
    if missing:
        raise CheckError(f"hints.md missing required tokens: {missing}")

    wt = subprocess.run(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            str(EXERCISE_REL / "scrabble-score.awk"),
            str(EXERCISE_REL / "test-scrabble-score.bats"),
            str(EXERCISE_REL / ".docs" / "instructions.md"),
            str(EXERCISE_REL / ".meta"),
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if wt.stdout.strip():
        raise CheckError(f"Unexpected working tree modifications:\n{wt.stdout}")

    return {"hints_doc": str(hints.relative_to(repo_root)), "verified_tokens": required_tokens}


def verify_unsolved_stub(repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]) -> dict:
    stub_text = paths["solution"].read_text(encoding="utf-8")
    if "Implement this solution" not in stub_text or "exit 1" not in stub_text:
        raise CheckError("Learner stub scrabble-score.awk appears modified")

    test_env = env.copy()
    test_env["BATS_RUN_SKIPPED"] = "true"
    with tempfile.TemporaryDirectory(prefix="r06-t050-stub-") as tmpdir:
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


def verify_failure_guards(repo_root: pathlib.Path, paths: dict[str, pathlib.Path], env: dict[str, str]) -> list[dict]:
    guards: list[dict] = []

    try:
        parse_tap_output("1..0\n")
    except CheckError as exc:
        guards.append({"guard": "zero_test_tap", "rejected": True, "reason": str(exc)})
    else:
        raise CheckError("Zero-test TAP guard failed")

    try:
        parse_tap_output("1..1\nnot ok 1 lowercase letter\n")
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

        case_records, unspecified_records = verify_bats_and_probes(repo_root, paths, env)
        hints_info = verify_hints_and_working_tree(repo_root)
        stub = verify_unsolved_stub(repo_root, paths, env)
        guards = verify_failure_guards(repo_root, paths, env)
        versions = collect_tool_versions(repo_root, env)
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    timestamp = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    (work_dir / "tool-versions.json").write_text(json.dumps(versions, indent=2) + "\n", encoding="utf-8")
    (work_dir / "validator-reference.tap").write_text(tap_raw, encoding="utf-8")
    (work_dir / "named-cases.json").write_text(json.dumps(case_records, indent=2) + "\n", encoding="utf-8")
    (work_dir / "unspecified-probes.json").write_text(
        json.dumps(unspecified_records, indent=2) + "\n", encoding="utf-8"
    )

    summary = {
        "task": "R06-T050",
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
        "decision_table_cases": case_records,
        "unspecified_probes": unspecified_records,
        "hints": hints_info,
        "stub": stub,
        "failure_guards": guards,
        "tool_versions": versions,
        "status": "PASS",
    }
    (work_dir / "results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(
        f"PASS: R06-T050 scrabble-score — {tap['executed']}/{tap['planned']} Bats cases passed "
        f"(anchored: {', '.join(ANCHORED_CASES)}); decision table & hints verified; learner stub unsolved."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
