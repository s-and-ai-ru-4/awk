#!/usr/bin/env python3
"""Focused round-trip and reproducibility check for exercises/practice/mazy-mice."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/mazy-mice")
NAMED_CASES = (
    "the smallest square maze is perfect",
    "the small rectangular maze is perfect",
    "the square maze is perfect",
)


def normalize_test_lines(text: str) -> list[str]:
    """Strip any '# generated on ...' header line before comparing test files."""
    return [line for line in text.strip().splitlines() if "generated on" not in line]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    """Parse Bats TAP output into (planned_count, ok_names, not_ok_names)."""
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def resolve_declared_path(exercise_dir: Path, role: str, raw_path: str) -> Path:
    """Resolve a relative config.json file path inside exercise_dir."""
    posix = PurePosixPath(raw_path)
    if posix.is_absolute() or ".." in posix.parts:
        raise ValueError(f"{role}: invalid path outside exercise: {raw_path!r}")
    candidate = (exercise_dir / raw_path).resolve()
    candidate.relative_to(exercise_dir.resolve())
    if not candidate.is_file():
        raise FileNotFoundError(f"{role}: missing declared file: {raw_path!r}")
    return candidate


def inspect_metadata_and_generator(repo_root: Path, exercise_dir: Path) -> dict[str, object]:
    """Verify mazy-mice metadata and confirm it is hand-maintained (no template.j2)."""
    config_path = exercise_dir / ".meta/config.json"
    if not config_path.is_file():
        raise FileNotFoundError(f"Missing {config_path}")

    files = json.loads(config_path.read_text(encoding="utf-8")).get("files", {})
    for role in ("solution", "test", "example", "editor"):
        for rel in files.get(role, []):
            resolve_declared_path(exercise_dir, role, rel)

    template_path = exercise_dir / ".meta/template.j2"
    tests_toml_path = exercise_dir / ".meta/tests.toml"
    if template_path.exists() or tests_toml_path.exists():
        raise AssertionError(
            "Expected mazy-mice to have no .meta/template.j2 or .meta/tests.toml; "
            "update this check if template generation was added."
        )

    templated_exercises = sorted(
        p.parent.parent.name for p in (repo_root / "exercises/practice").glob("*/.meta/template.j2")
    )
    if exercise_dir.name in templated_exercises:
        raise AssertionError("mazy-mice unexpectedly appears in template.j2 discovery")

    return {
        "files": files,
        "has_template_j2": False,
        "has_tests_toml": False,
        "templated_exercise_count": len(templated_exercises),
    }


def run_in_fresh_copy(repo_root: Path, exercise_rel: Path) -> dict[str, object]:
    """Copy validate_one_exercise and the exercise into a fresh temp dir and run it."""
    src_exercise = repo_root / exercise_rel
    src_validator = repo_root / "bin/validate_one_exercise"

    with tempfile.TemporaryDirectory(prefix="r06-t032-copy-") as tmp:
        tmp_root = Path(tmp)
        tmp_bin = tmp_root / "bin"
        tmp_bin.mkdir(parents=True)
        shutil.copy2(src_validator, tmp_bin / "validate_one_exercise")

        tmp_ex = tmp_root / exercise_rel
        shutil.copytree(src_exercise, tmp_ex, symlinks=True)

        test_rel = json.loads((tmp_ex / ".meta/config.json").read_text(encoding="utf-8"))["files"]["test"][0]
        test_text = (tmp_ex / test_rel).read_text(encoding="utf-8")

        proc = subprocess.run(
            [str(tmp_bin / "validate_one_exercise"), str(exercise_rel)],
            cwd=tmp_root,
            text=True,
            capture_output=True,
            check=False,
        )
        planned, ok_cases, not_ok_cases = parse_tap(proc.stdout)
        return {
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "planned": planned,
            "ok_cases": ok_cases,
            "not_ok_cases": not_ok_cases,
            "test_raw_sha256": sha256_bytes(test_text.encode("utf-8")),
            "test_normalized_lines": normalize_test_lines(test_text),
        }


def run_check(repo_root: Path = REPO_ROOT) -> int:
    exercise_dir = (repo_root / EXERCISE_REL).resolve()
    meta_info = inspect_metadata_and_generator(repo_root, exercise_dir)

    test_rel = meta_info["files"]["test"][0]
    committed_text = (exercise_dir / test_rel).read_text(encoding="utf-8")
    committed_norm = normalize_test_lines(committed_text)

    run_a = run_in_fresh_copy(repo_root, EXERCISE_REL)
    run_b = run_in_fresh_copy(repo_root, EXERCISE_REL)

    for label, run in (("copy_a", run_a), ("copy_b", run_b)):
        if run["returncode"] != 0:
            print(f"ERROR: {label} exited with {run['returncode']}\n{run['stderr']}", file=sys.stderr)
            return 1
        if run["planned"] == 0 or len(run["ok_cases"]) != run["planned"] or run["not_ok_cases"]:
            print(
                f"ERROR: {label} invalid TAP results: planned={run['planned']}, "
                f"ok={len(run['ok_cases'])}, not_ok={len(run['not_ok_cases'])}",
                file=sys.stderr,
            )
            return 1
        for case_name in NAMED_CASES:
            if case_name not in run["ok_cases"]:
                print(f"ERROR: {label} missing named passing case {case_name!r}", file=sys.stderr)
                return 1
        if run["test_normalized_lines"] != committed_norm:
            print(f"ERROR: {label} test file differs from committed {test_rel}", file=sys.stderr)
            return 1

    if run_a["test_normalized_lines"] != run_b["test_normalized_lines"]:
        print("ERROR: normalized test files differ between copy_a and copy_b", file=sys.stderr)
        return 1
    if run_a["ok_cases"] != run_b["ok_cases"]:
        print("ERROR: executed test case lists differ between copy_a and copy_b", file=sys.stderr)
        return 1

    print(
        f"R06-T032 check OK: {len(run_a['ok_cases'])}/{run_a['planned']} cases passed identically "
        f"across two fresh copies; hand-maintained {test_rel} matches committed file."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args()
    try:
        return run_check(args.repo_root.resolve())
    except (FileNotFoundError, ValueError, AssertionError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
