#!/usr/bin/env python3
"""Metadata and path checker for exercises/practice/knapsack/.meta/config.json."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISE_DIR = REPO_ROOT / "exercises/practice/knapsack"


def validate_member_path(exercise_root: Path, role: str, raw_path: str) -> Path:
    """Resolve a declared relative path inside exercise_root without traversal."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError(f"{role}: empty or non-string path {raw_path!r}")

    posix = PurePosixPath(raw_path)
    if posix.is_absolute() or raw_path.startswith("~"):
        raise ValueError(f"{role}: path must be relative to exercise root: {raw_path!r}")
    if ".." in posix.parts:
        raise ValueError(f"{role}: parent traversal '..' is forbidden: {raw_path!r}")

    candidate = (exercise_root / raw_path).resolve()
    try:
        candidate.relative_to(exercise_root.resolve())
    except ValueError as exc:
        raise ValueError(f"{role}: resolved path escapes exercise directory: {raw_path!r}") from exc

    if not candidate.is_file():
        raise FileNotFoundError(f"{role}: declared file does not exist: {raw_path!r}")

    return candidate


def check_exercise_config(exercise_dir: Path) -> dict[str, list[str]]:
    """Parse .meta/config.json and verify all declared file roles."""
    exercise_root = exercise_dir.resolve()
    config_path = exercise_root / ".meta/config.json"
    if not config_path.is_file():
        raise FileNotFoundError(f"Missing config file: {config_path}")

    data = json.loads(config_path.read_text(encoding="utf-8"))
    files = data.get("files")
    if not isinstance(files, dict):
        raise ValueError(".meta/config.json must contain a 'files' object")

    solution_paths = files.get("solution")
    test_paths = files.get("test")
    example_paths = files.get("example") or files.get("exemplar")
    editor_paths = files.get("editor", [])

    if not isinstance(solution_paths, list) or not solution_paths:
        raise ValueError("files.solution must be a non-empty list")
    if not isinstance(test_paths, list) or not test_paths:
        raise ValueError("files.test must be a non-empty list")
    if not isinstance(example_paths, list) or not example_paths:
        raise ValueError("files.example (or files.exemplar) must be a non-empty list")
    if not isinstance(editor_paths, list):
        raise ValueError("files.editor must be a list when present")

    resolved: dict[str, list[str]] = {}
    role_entries = [
        ("solution", solution_paths),
        ("test", test_paths),
        ("example", example_paths),
        ("editor", editor_paths),
    ]
    for role, entries in role_entries:
        resolved[role] = []
        for entry in entries:
            target = validate_member_path(exercise_root, role, entry)
            resolved[role].append(str(target.relative_to(exercise_root)))

    return resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify file roles declared in exercises/practice/knapsack/.meta/config.json"
    )
    parser.add_argument(
        "--exercise-dir",
        type=Path,
        default=DEFAULT_EXERCISE_DIR,
        help="Path to the exercise directory (default: exercises/practice/knapsack)",
    )
    args = parser.parse_args(argv)

    try:
        resolved = check_exercise_config(args.exercise_dir)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"OK: {args.exercise_dir} -> "
        + ", ".join(f"{k}={v}" for k, v in resolved.items() if v)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
