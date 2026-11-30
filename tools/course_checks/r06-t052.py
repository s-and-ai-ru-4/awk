#!/usr/bin/env python3
"""Reusable verification check for beer-song test generation and validation (R06-T052)."""

from __future__ import annotations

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

EXPECTED_MAPPING: list[tuple[str, str]] = [
    ("5a02fd08-d336-4607-8006-246fe6fa9fb0", "first_generic_verse"),
    ("77299ca6-545e-4217-a9cc-606b342e0187", "3rd_last_generic_verse"),
    ("102cbca0-b197-40fd-b548-e99609b06428", "2nd_last_generic_verse"),
    ("b8ef9fce-960e-4d85-a0c9-980a04ec1972", "penultimate_verse"),
    ("c59d4076-f671-4ee3-baaa-d4966801f90d", "verse_with_zero_bottles"),
    ("7e17c794-402d-4ca6-8f96-4d8f6ee1ec7e", "first_two_verses"),
    ("949868e7-67e8-43d3-9bb4-69277fe020fb", "last_three_verses"),
    ("bc220626-126c-4e72-8df4-fddfc0c3e458", "all_verses"),
]

ANCHORED_CASES: tuple[str, ...] = (
    "first_generic_verse",
    "3rd_last_generic_verse",
    "2nd_last_generic_verse",
)

EXERCISE_REL = pathlib.Path("exercises/practice/beer-song")


class CheckError(AssertionError):
    """Raised when any verification check fails."""


def sha256_text(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_exercise_paths(exercise_dir: pathlib.Path) -> dict[str, pathlib.Path]:
    """Resolve solution, test, and example paths from .meta/config.json."""
    config_path = exercise_dir / ".meta" / "config.json"
    if not config_path.is_file():
        raise CheckError(f"Missing exercise config: {config_path}")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    files = config.get("files", {})
    resolved: dict[str, pathlib.Path] = {"config": config_path}
    root_resolved = exercise_dir.resolve()

    for role in ("solution", "test", "example"):
        entries = files.get(role) or []
        if not entries:
            raise CheckError(f"Missing '{role}' entry in {config_path}")
        candidate = (exercise_dir / entries[0]).resolve()
        if not candidate.is_relative_to(root_resolved):
            raise CheckError(f"Path for '{role}' escapes exercise directory: {entries[0]}")
        if not candidate.is_file():
            raise CheckError(f"Resolved '{role}' file does not exist: {candidate}")
        resolved[role] = candidate

    bats_extra = exercise_dir / "bats-extra.bash"
    if not bats_extra.is_file():
        raise CheckError(f"Missing bats helper: {bats_extra}")
    resolved["bats_extra"] = bats_extra
    return resolved


def _bash_major_version(bash_bin: str) -> int:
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


def find_problem_specs_cache() -> pathlib.Path | None:
    """Locate cached problem-specifications directory if present."""
    candidates: list[pathlib.Path] = []
    xdg = os.getenv("XDG_CACHE_HOME")
    if xdg:
        candidates.append(pathlib.Path(xdg))
    home = pathlib.Path.home()
    candidates.extend([home / ".cache", home / "Library" / "Caches"])
    for base in candidates:
        specs = base / "exercism" / "configlet" / "problem-specifications"
        if specs.is_dir():
            return specs
    return None


def build_tool_env(repo_root: pathlib.Path) -> dict[str, str]:
    """Build subprocess environment ensuring bash 4+ and problem-specs cache."""
    env = os.environ.copy()
    current_bash = shutil.which("bash", path=env.get("PATH"))
    if not current_bash or _bash_major_version(current_bash) < 4:
        for extra_dir in ("/opt/homebrew/bin", "/usr/local/bin"):
            candidate = pathlib.Path(extra_dir) / "bash"
            if candidate.is_file() and _bash_major_version(str(candidate)) >= 4:
                env["PATH"] = f"{extra_dir}:{env.get('PATH', '')}"
                break

    specs = find_problem_specs_cache()
    if specs is not None:
        # specs is <cache_dir>/exercism/configlet/problem-specifications
        env["XDG_CACHE_HOME"] = str(specs.parents[2])
    return env


def find_jinja_python(repo_root: pathlib.Path) -> str | None:
    """Find a Python interpreter with jinja2 installed, if available."""
    candidates = [sys.executable, shutil.which("python3")]
    venv_python = repo_root.parent / ".venv" / "bin" / "python"
    if venv_python.is_file():
        candidates.append(str(venv_python))
    seen: set[str] = set()
    for py in candidates:
        if not py or py in seen:
            continue
        seen.add(py)
        proc = subprocess.run(
            [py, "-c", "import jinja2"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return py
    return None


def load_enabled_tests_toml(tests_toml: pathlib.Path) -> list[tuple[str, str]]:
    """Return enabled (uuid, description) pairs matching bin/generate_tests rules."""
    with tests_toml.open("rb") as f:
        data = tomllib.load(f)

    reimplemented = {
        details["reimplements"]
        for details in data.values()
        if details.get("include", True) and "reimplements" in details
    }
    return [
        (uuid, str(details.get("description", "")))
        for uuid, details in data.items()
        if details.get("include", True) and uuid not in reimplemented
    ]


def parse_bats_tests(bats_path: pathlib.Path) -> list[str]:
    """Extract @test names in declaration order from a Bats file."""
    pattern = re.compile(r"""^\s*@test\s+(['"])(.+?)\1\s*\{""", re.MULTILINE)
    return [match.group(2) for match in pattern.finditer(bats_path.read_text(encoding="utf-8"))]


def normalize_generated_lines(text: str) -> list[str]:
    """Normalize lines identically to bin/generate_tests (strip '# generated on' lines)."""
    return [line for line in text.strip().splitlines() if "generated on" not in line]


def _flatten_canonical_uuids(cases: list[dict]) -> list[str]:
    uuids: list[str] = []
    for item in cases:
        if "cases" in item:
            uuids.extend(_flatten_canonical_uuids(item["cases"]))
        else:
            uuids.append(item["uuid"])
    return uuids


def verify_case_mapping(repo_root: pathlib.Path, paths: dict[str, pathlib.Path]) -> dict:
    """Verify .meta/tests.toml -> test-beer-song.bats mapping with no dropped cases."""
    tests_toml = repo_root / EXERCISE_REL / ".meta" / "tests.toml"
    enabled = load_enabled_tests_toml(tests_toml)
    bats_cases = parse_bats_tests(paths["test"])

    if not enabled:
        raise CheckError("No enabled test cases found in .meta/tests.toml")
    if not bats_cases:
        raise CheckError("No @test cases found in test-beer-song.bats")

    enabled_uuids = [uuid for uuid, _ in enabled]
    expected_uuids = [uuid for uuid, _ in EXPECTED_MAPPING]
    expected_names = [name for _, name in EXPECTED_MAPPING]

    if enabled_uuids != expected_uuids:
        raise CheckError(f"Enabled UUIDs mismatch: got {enabled_uuids}, expected {expected_uuids}")
    if bats_cases != expected_names:
        raise CheckError(f"Bats case names mismatch: got {bats_cases}, expected {expected_names}")

    for anchored in ANCHORED_CASES:
        if anchored not in bats_cases:
            raise CheckError(f"Anchored case missing from Bats file: {anchored}")

    canonical_checked = False
    specs = find_problem_specs_cache()
    if specs is not None:
        canonical_path = specs / "exercises" / "beer-song" / "canonical-data.json"
        if canonical_path.is_file():
            canonical = json.loads(canonical_path.read_text(encoding="utf-8"))
            canonical_uuids = _flatten_canonical_uuids(canonical.get("cases", []))
            missing = [u for u in enabled_uuids if u not in canonical_uuids]
            if missing:
                raise CheckError(f"UUIDs in tests.toml missing from canonical-data.json: {missing}")
            canonical_checked = True

    return {
        "enabled_count": len(enabled_uuids),
        "bats_count": len(bats_cases),
        "anchored_cases_present": list(ANCHORED_CASES),
        "canonical_data_verified": canonical_checked,
        "mapping": [
            {"uuid": uuid, "description": desc, "bats_case": name}
            for (uuid, desc), (_, name) in zip(enabled, EXPECTED_MAPPING)
        ],
    }


def _copy_exercise_workspace(repo_root: pathlib.Path, dst_root: pathlib.Path) -> pathlib.Path:
    """Copy bin/, config.json, and exercises/practice/beer-song (with dotfiles) into dst_root."""
    shutil.copytree(repo_root / "bin", dst_root / "bin", symlinks=True)
    shutil.copy2(repo_root / "config.json", dst_root / "config.json")
    dst_ex = dst_root / EXERCISE_REL
    dst_ex.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(repo_root / EXERCISE_REL, dst_ex, symlinks=True)
    return dst_ex


def compare_two_generations(repo_root: pathlib.Path, paths: dict[str, pathlib.Path]) -> dict:
    """Regenerate in two fresh temporary copies and compare test-beer-song.bats."""
    template_path = repo_root / EXERCISE_REL / ".meta" / "template.j2"
    shared_template = repo_root / "bin" / "template.j2"
    if template_path.exists() or shared_template.exists():
        raise CheckError("Unexpected template.j2 found; update check for templated generation")

    committed_text = paths["test"].read_text(encoding="utf-8")
    committed_norm = normalize_generated_lines(committed_text)
    env = build_tool_env(repo_root)
    jinja_py = find_jinja_python(repo_root)
    specs = find_problem_specs_cache()

    runs: list[dict] = []
    norm_outputs: list[list[str]] = []
    raw_texts: list[str] = []
    explicit_beer_song_probe: dict | None = None

    for idx in (1, 2):
        with tempfile.TemporaryDirectory(prefix=f"r06-t052-gen{idx}-") as tmpdir:
            tmp_root = pathlib.Path(tmpdir)
            dst_ex = _copy_exercise_workspace(repo_root, tmp_root)
            gen_ran = False
            gen_rc: int | None = None
            gen_stdout = ""
            gen_stderr = ""

            if jinja_py and specs is not None:
                proc = subprocess.run(
                    [jinja_py, "bin/generate_tests"],
                    cwd=tmp_root,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                gen_ran = True
                gen_rc = proc.returncode
                gen_stdout = proc.stdout
                gen_stderr = proc.stderr
                if proc.returncode != 0:
                    raise CheckError(
                        f"bin/generate_tests failed in copy {idx} (rc={proc.returncode}): {proc.stderr}"
                    )

                if idx == 1:
                    explicit = subprocess.run(
                        [jinja_py, "bin/generate_tests", "beer-song"],
                        cwd=tmp_root,
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    explicit_beer_song_probe = {
                        "command": [jinja_py, "bin/generate_tests", "beer-song"],
                        "returncode": explicit.returncode,
                        "stderr_tail": explicit.stderr.strip().splitlines()[-1] if explicit.stderr.strip() else "",
                    }
                    if explicit.returncode == 0 or "TemplateNotFound" not in explicit.stderr:
                        raise CheckError(
                            "Expected bin/generate_tests beer-song to fail with TemplateNotFound"
                        )

            test_copy = dst_ex / paths["test"].name
            text = test_copy.read_text(encoding="utf-8")
            raw_texts.append(text)
            norm = normalize_generated_lines(text)
            norm_outputs.append(norm)
            runs.append(
                {
                    "copy": idx,
                    "generator_executed": gen_ran,
                    "generator_returncode": gen_rc,
                    "generator_stdout": gen_stdout,
                    "generator_stderr": gen_stderr,
                    "raw_sha256": sha256_text(test_copy),
                    "bats_cases": parse_bats_tests(test_copy),
                }
            )

    if norm_outputs[0] != norm_outputs[1]:
        diff = "\n".join(difflib.unified_diff(norm_outputs[0], norm_outputs[1], fromfile="gen1", tofile="gen2"))
        raise CheckError(f"Two generations differ after timestamp normalization:\n{diff}")

    if norm_outputs[0] != committed_norm:
        diff = "\n".join(
            difflib.unified_diff(committed_norm, norm_outputs[0], fromfile="committed", tofile="gen1")
        )
        raise CheckError(f"Generated output differs from committed file:\n{diff}")

    return {
        "has_template_j2": False,
        "problem_specs_cached": str(specs) if specs else None,
        "jinja2_python": jinja_py,
        "explicit_beer_song_probe": explicit_beer_song_probe,
        "timestamp_lines_removed_gen1": len(raw_texts[0].splitlines()) - len(norm_outputs[0]),
        "timestamp_lines_removed_gen2": len(raw_texts[1].splitlines()) - len(norm_outputs[1]),
        "normalized_identical_between_copies": True,
        "normalized_identical_to_committed": True,
        "runs": runs,
    }


def parse_tap_output(tap_text: str) -> dict:
    """Parse Bats TAP output and fail on zero tests, skips, or failures."""
    lines = [line.strip() for line in tap_text.splitlines() if line.strip()]
    plan_match = next((re.fullmatch(r"1\.\.(\d+)", line) for line in lines if line.startswith("1..")), None)
    if not plan_match:
        raise CheckError(f"Missing TAP plan line (1..N) in output:\n{tap_text}")
    planned = int(plan_match.group(1))
    if planned <= 0:
        raise CheckError(f"Zero-test run detected (TAP plan 1..{planned})")

    case_re = re.compile(r"^(ok|not ok)\s+(\d+)\s+(.+)$")
    results: list[dict] = []
    for line in lines:
        match = case_re.match(line)
        if not match:
            continue
        status, number_str, rest = match.groups()
        skipped = "# skip" in rest.lower()
        name = re.split(r"\s+#\s+", rest, maxsplit=1)[0].strip()
        results.append(
            {
                "number": int(number_str),
                "name": name,
                "status": status,
                "skipped": skipped,
            }
        )

    if not results:
        raise CheckError(f"Zero executed test cases parsed from TAP output:\n{tap_text}")
    if len(results) != planned:
        raise CheckError(f"Executed test count ({len(results)}) != planned count ({planned})")

    failed = [r["name"] for r in results if r["status"] != "ok"]
    skipped = [r["name"] for r in results if r["skipped"]]
    if failed:
        raise CheckError(f"Test assertions failed: {failed}")
    if skipped:
        raise CheckError(f"Skipped test cases detected: {skipped}")

    return {
        "planned": planned,
        "executed": len(results),
        "passed": len(results),
        "failed": 0,
        "skipped": 0,
        "cases": results,
    }


def run_validator_in_temp_copy(repo_root: pathlib.Path, paths: dict[str, pathlib.Path]) -> dict:
    """Copy exercise with dotfiles, substitute reference in copy, and run bin/validate_one_exercise."""
    env = build_tool_env(repo_root)
    with tempfile.TemporaryDirectory(prefix="r06-t052-validate-") as tmpdir:
        tmp_root = pathlib.Path(tmpdir)
        dst_ex = _copy_exercise_workspace(repo_root, tmp_root)

        # Substitute reference solution ONLY in the temporary copy.
        example_rel = paths["example"].relative_to(repo_root / EXERCISE_REL)
        solution_rel = paths["solution"].relative_to(repo_root / EXERCISE_REL)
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
                f"bin/validate_one_exercise failed (rc={proc.returncode}):\n"
                f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
            )

        tap = parse_tap_output(proc.stdout)
        expected_names = [name for _, name in EXPECTED_MAPPING]
        actual_names = [c["name"] for c in tap["cases"]]
        if actual_names != expected_names:
            raise CheckError(f"Executed case names {actual_names} != expected {expected_names}")

        for anchored in ANCHORED_CASES:
            if not any(c["name"] == anchored and c["status"] == "ok" for c in tap["cases"]):
                raise CheckError(f"Anchored case did not pass: {anchored}")

        return {
            "command": ["bash", "bin/validate_one_exercise", str(EXERCISE_REL)],
            "returncode": proc.returncode,
            "tap_raw": proc.stdout,
            "stderr": proc.stderr,
            "tap_summary": tap,
        }


def verify_unsolved_stub(repo_root: pathlib.Path, paths: dict[str, pathlib.Path]) -> dict:
    """Verify working-tree learner stub is still unsolved and fails the Bats suite."""
    stub_text = paths["solution"].read_text(encoding="utf-8")
    if "Implement this solution" not in stub_text or "exit 1" not in stub_text:
        raise CheckError("Learner stub beer-song.awk no longer looks unsolved")

    env = build_tool_env(repo_root)
    env["BATS_RUN_SKIPPED"] = "true"
    with tempfile.TemporaryDirectory(prefix="r06-t052-stub-") as tmpdir:
        tmp_ex = _copy_exercise_workspace(repo_root, pathlib.Path(tmpdir))
        proc = subprocess.run(
            ["bats", paths["test"].name],
            cwd=tmp_ex,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            raise CheckError("Learner stub unexpectedly passed the Bats test suite")

    return {
        "stub_path": str(paths["solution"].relative_to(repo_root)),
        "stub_sha256": sha256_text(paths["solution"]),
        "bats_returncode": proc.returncode,
        "still_unsolved": True,
    }


def verify_maintenance_doc(repo_root: pathlib.Path) -> dict:
    """Verify docs/maintenance/beer-song.md documents the anchored cases and commands."""
    doc_path = repo_root / "docs" / "maintenance" / "beer-song.md"
    if not doc_path.is_file():
        raise CheckError(f"Missing maintenance documentation: {doc_path}")
    text = doc_path.read_text(encoding="utf-8")

    required_tokens = [
        *ANCHORED_CASES,
        "5a02fd08-d336-4607-8006-246fe6fa9fb0",
        "77299ca6-545e-4217-a9cc-606b342e0187",
        "102cbca0-b197-40fd-b548-e99609b06428",
        "bin/generate_tests",
        "bin/validate_one_exercise exercises/practice/beer-song",
    ]
    missing = [token for token in required_tokens if token not in text]
    if missing:
        raise CheckError(f"Maintenance page missing required tokens: {missing}")

    return {"path": str(doc_path.relative_to(repo_root)), "verified_tokens": required_tokens}


def run_all_checks(repo_root: pathlib.Path) -> dict:
    """Run all course checks for R06-T052 and return structured results."""
    exercise_dir = repo_root / EXERCISE_REL
    paths = resolve_exercise_paths(exercise_dir)
    mapping = verify_case_mapping(repo_root, paths)
    regeneration = compare_two_generations(repo_root, paths)
    validation = run_validator_in_temp_copy(repo_root, paths)
    stub = verify_unsolved_stub(repo_root, paths)
    doc = verify_maintenance_doc(repo_root)

    return {
        "task": "R06-T052",
        "exercise": str(EXERCISE_REL),
        "resolved_paths": {k: str(v.relative_to(repo_root)) for k, v in paths.items()},
        "mapping": mapping,
        "regeneration": regeneration,
        "validation": validation,
        "stub": stub,
        "maintenance_doc": doc,
    }


def main() -> int:
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    try:
        report = run_all_checks(repo_root)
    except CheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    tap = report["validation"]["tap_summary"]
    print(
        f"PASS: R06-T052 beer-song — {tap['executed']}/{tap['planned']} Bats cases passed "
        f"(anchored: {', '.join(ANCHORED_CASES)}); "
        f"two-copy check identical; learner stub unsolved."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
