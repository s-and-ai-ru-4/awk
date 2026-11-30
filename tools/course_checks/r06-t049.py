import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/yacht")
REQUIRED_CASES = {"Yacht", "Not Yacht", "Ones"}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def configured_paths(repo_root):
    exercise_root = repo_root / EXERCISE_REL
    config_path = exercise_root / ".meta" / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    files = config.get("files", {})
    paths = {}
    for role in ("solution", "test", "example"):
        entries = files.get(role)
        if not isinstance(entries, list) or not entries or not entries[0]:
            raise ValueError(f"Missing configured {role} file in {config_path}")
        relative = Path(entries[0])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Invalid configured {role} path: {entries[0]}")
        resolved = (exercise_root / relative).resolve()
        try:
            resolved.relative_to(exercise_root.resolve())
        except ValueError as exc:
            raise ValueError(
                f"Configured {role} path escapes the exercise: {entries[0]}"
            ) from exc
        if not resolved.is_file():
            raise ValueError(f"Configured {role} file does not exist: {entries[0]}")
        paths[role] = entries[0]
    return exercise_root, paths


def run_check(repo_root=REPO_ROOT):
    repo_root = Path(repo_root).resolve()
    exercise_root, paths = configured_paths(repo_root)
    learner = exercise_root / paths["solution"]
    stub_hash_before = sha256(learner)
    temp_path = None
    try:
        with tempfile.TemporaryDirectory(prefix="r06-t049-yacht-") as temp_dir:
            temp_path = Path(temp_dir)
            temp_exercise = temp_path / EXERCISE_REL
            temp_exercise.parent.mkdir(parents=True)
            shutil.copytree(exercise_root, temp_exercise)
            (temp_path / "bin").mkdir()
            shutil.copy2(
                repo_root / "bin" / "validate_one_exercise",
                temp_path / "bin" / "validate_one_exercise",
            )
            shutil.copy2(
                exercise_root / paths["example"],
                temp_exercise / paths["solution"],
            )

            env = os.environ.copy()
            env["LC_ALL"] = "C"
            homebrew_bin = Path("/opt/homebrew/bin")
            if homebrew_bin.is_dir():
                env["PATH"] = f"{homebrew_bin}:{env.get('PATH', '')}"
            result = subprocess.run(
                ["bin/validate_one_exercise", str(EXERCISE_REL)],
                cwd=temp_path,
                env=env,
                capture_output=True,
                text=True,
            )
            output = result.stdout + "\n" + result.stderr
            if result.returncode:
                raise RuntimeError(
                    f"Validator exited {result.returncode}:\n{output}"
                )
            tap = re.findall(
                r"^(ok|not ok)\s+\d+\s+(.+?)\s*$",
                output,
                flags=re.MULTILINE,
            )
            executed_names = [
                name
                for status, name in tap
                if status == "ok" and not re.search(r"\s+#\s*skip\b", name)
            ]
            if not executed_names:
                raise RuntimeError("Zero executed Bats tests")
            missing = REQUIRED_CASES - set(executed_names)
            if missing:
                raise RuntimeError(
                    f"Missing required passing Bats cases: {sorted(missing)}"
                )
            summary = {
                "validator_exit_code": result.returncode,
                "executed_cases": len(executed_names),
                "executed_case_names": executed_names,
                "resolved_paths": paths,
                "learner_stub_sha256": stub_hash_before,
            }
    finally:
        if temp_path is not None and temp_path.exists():
            raise RuntimeError(f"Temporary directory was not cleaned: {temp_path}")
        stub_hash_after = sha256(learner)
        if stub_hash_before != stub_hash_after:
            raise RuntimeError("Learner solution changed during the runner")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run yacht reference tests in isolation")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=REPO_ROOT,
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args(argv)
    summary = run_check(args.repo_root)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"Yacht reference check failed: {exc}", file=sys.stderr)
        sys.exit(1)
