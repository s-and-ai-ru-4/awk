#!/usr/bin/env python3
"""Coursework verification script for R06-T033 (food-chain mutation-driven regression)."""

from __future__ import annotations

import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXERCISE_REL = Path("exercises/practice/food-chain")
EXERCISE_DIR = REPO_ROOT / EXERCISE_REL
MAINT_DOC = REPO_ROOT / "docs/maintenance/food-chain.md"
HINTS_DOC = EXERCISE_DIR / ".docs/hints.md"
WORK_DIR = Path(__file__).resolve().parent

OLD_LINE = 'if (critters[j] == "spider")'
MUTANT_LINE = 'if (critters[j] == "never")'

NAMED_PROBES = [
    {
        "id": "751dce68-9412-496e-b6e8-855998c56166",
        "name": "fly",
        "start": 1,
        "end": 1,
        "expected": (
            "I know an old lady who swallowed a fly.\n"
            "I don't know why she swallowed the fly. Perhaps she'll die."
        ),
    },
    {
        "id": "6c56f861-0c5e-4907-9a9d-b2efae389379",
        "name": "spider",
        "start": 2,
        "end": 2,
        "expected": (
            "I know an old lady who swallowed a spider.\n"
            "It wriggled and jiggled and tickled inside her.\n"
            "She swallowed the spider to catch the fly.\n"
            "I don't know why she swallowed the fly. Perhaps she'll die."
        ),
    },
    {
        "id": "3edf5f33-bef1-4e39-ae67-ca5eb79203fa",
        "name": "bird",
        "start": 3,
        "end": 3,
        "expected": (
            "I know an old lady who swallowed a bird.\n"
            "How absurd to swallow a bird!\n"
            "She swallowed the bird to catch the spider that wriggled and jiggled and tickled inside her.\n"
            "She swallowed the spider to catch the fly.\n"
            "I don't know why she swallowed the fly. Perhaps she'll die."
        ),
    },
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_tap(output: str) -> tuple[int, list[str], list[str]]:
    plan_match = re.search(r"^1\.\.(\d+)\s*$", output, flags=re.MULTILINE)
    planned = int(plan_match.group(1)) if plan_match else 0
    ok_cases = re.findall(r"^ok \d+ (.+)$", output, flags=re.MULTILINE)
    not_ok_cases = re.findall(r"^not ok \d+ (.+)$", output, flags=re.MULTILINE)
    return planned, ok_cases, not_ok_cases


def run_validator_isolated(
    example_text: str | None = None,
    empty_tests: bool = False,
) -> dict[str, object]:
    """Copy exercise + dotfiles into temp dir, optionally substitute reference, and run validator."""
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    test_rel = config["files"]["test"][0]
    example_rel = (config["files"].get("example") or config["files"].get("exemplar"))[0]

    with tempfile.TemporaryDirectory(prefix="r06-t033-val-") as tmp:
        tmp_root = Path(tmp)
        tmp_bin = tmp_root / "bin"
        tmp_bin.mkdir(parents=True)
        shutil.copy2(REPO_ROOT / "bin/validate_one_exercise", tmp_bin / "validate_one_exercise")

        tmp_ex = tmp_root / EXERCISE_REL
        shutil.copytree(EXERCISE_DIR, tmp_ex, symlinks=True)

        if example_text is not None:
            (tmp_ex / example_rel).write_text(example_text, encoding="utf-8")

        if empty_tests:
            (tmp_ex / test_rel).write_text(
                "#!/usr/bin/env bats\nload bats-extra\n\n# [[ $BATS_RUN_SKIPPED == \"true\" ]] || skip\n",
                encoding="utf-8",
            )

        proc = subprocess.run(
            [str(tmp_bin / "validate_one_exercise"), str(EXERCISE_REL)],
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
        }


def run_gawk_case(awk_path: Path, start: int, end: int) -> tuple[int, str]:
    proc = subprocess.run(
        ["gawk", "-f", str(awk_path), "-v", f"start={start}", "-v", f"end={end}"],
        text=True,
        capture_output=True,
        check=False,
    )
    return proc.returncode, proc.stdout.strip()


def collect_tool_versions() -> dict[str, str]:
    def first_line(cmd: list[str]) -> str:
        res = subprocess.run(cmd, text=True, capture_output=True, check=False)
        return (res.stdout or res.stderr).strip().splitlines()[0]

    return {
        "python": platform.python_version(),
        "gawk": first_line(["gawk", "--version"]),
        "bats": first_line(["bats", "--version"]),
        "bash": first_line(["bash", "--version"]),
        "jq": first_line(["jq", "--version"]),
        "git_head": first_line(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"]),
    }


def main() -> int:
    config = json.loads((EXERCISE_DIR / ".meta/config.json").read_text(encoding="utf-8"))
    stub_rel = config["files"]["solution"][0]
    test_rel = config["files"]["test"][0]
    example_rel = (config["files"].get("example") or config["files"].get("exemplar"))[0]

    stub_path = EXERCISE_DIR / stub_rel
    example_path = EXERCISE_DIR / example_rel

    assert "Implement this solution" in stub_path.read_text(encoding="utf-8"), "Learner stub must stay unsolved"
    stub_hash_before = sha256_file(stub_path)

    original_text = example_path.read_text(encoding="utf-8")
    assert original_text.count(OLD_LINE) == 1, f"Expected single occurrence of {OLD_LINE!r}"
    mutant_text = original_text.replace(OLD_LINE, MUTANT_LINE, 1)
    assert mutant_text != original_text

    # 1. Baseline validation with untouched reference.
    baseline_run = run_validator_isolated()
    assert baseline_run["returncode"] == 0, f"Baseline failed:\n{baseline_run['stdout']}\n{baseline_run['stderr']}"
    assert baseline_run["planned"] > 0 and len(baseline_run["ok_cases"]) == baseline_run["planned"]
    assert not baseline_run["not_ok_cases"]
    for probe in NAMED_PROBES:
        assert probe["name"] in baseline_run["ok_cases"], f"Baseline missing {probe['name']}"

    # 2. Mutated reference validation in isolated temp copy.
    mutant_run = run_validator_isolated(example_text=mutant_text)
    assert mutant_run["returncode"] != 0, "Mutant survived all tests!"
    assert mutant_run["planned"] == baseline_run["planned"]
    assert "fly" in mutant_run["ok_cases"]
    assert "spider" in mutant_run["ok_cases"]
    assert "bird" in mutant_run["not_ok_cases"], "Expected 'bird' test to reject the mutant"

    # 3. Direct gawk probes comparing original vs mutant on fly, spider, bird.
    probe_results = []
    with tempfile.NamedTemporaryFile("w", suffix=".awk", delete=False, encoding="utf-8") as mf:
        mf.write(mutant_text)
        mutant_file = Path(mf.name)
    try:
        for probe in NAMED_PROBES:
            orig_rc, orig_out = run_gawk_case(example_path, probe["start"], probe["end"])
            mut_rc, mut_out = run_gawk_case(mutant_file, probe["start"], probe["end"])
            assert orig_rc == 0 and orig_out == probe["expected"], f"Original probe failed for {probe['name']}"
            probe_results.append(
                {
                    "id": probe["id"],
                    "name": probe["name"],
                    "start": probe["start"],
                    "end": probe["end"],
                    "expected": probe["expected"],
                    "original_actual": orig_out,
                    "original_matches_expected": orig_out == probe["expected"],
                    "mutant_actual": mut_out,
                    "mutant_matches_expected": mut_out == probe["expected"],
                    "original_returncode": orig_rc,
                    "mutant_returncode": mut_rc,
                }
            )
    finally:
        mutant_file.unlink(missing_ok=True)

    assert probe_results[0]["mutant_matches_expected"] is True  # fly
    assert probe_results[1]["mutant_matches_expected"] is True  # spider
    assert probe_results[2]["mutant_matches_expected"] is False  # bird rejects mutant

    # 4. Negative guard: zero-test run must be detected.
    zero_run = run_validator_isolated(empty_tests=True)
    assert zero_run["planned"] == 0

    # 5. Verify maintenance doc and hints doc exist and cover required details.
    maint_text = MAINT_DOC.read_text(encoding="utf-8")
    hints_text = HINTS_DOC.read_text(encoding="utf-8")
    assert "3edf5f33-bef1-4e39-ae67-ca5eb79203fa" in maint_text
    assert "bird" in maint_text and "spider" in hints_text and "start=3 -v end=3" in hints_text

    stub_hash_after = sha256_file(stub_path)
    assert stub_hash_before == stub_hash_after, "Learner stub changed!"

    # 6. Persist evidence.
    (WORK_DIR / "tool-versions.json").write_text(
        json.dumps(collect_tool_versions(), indent=2) + "\n", encoding="utf-8"
    )
    (WORK_DIR / "validator-reference.tap").write_text(str(baseline_run["stdout"]), encoding="utf-8")
    (WORK_DIR / "validator-mutant.tap").write_text(str(mutant_run["stdout"]), encoding="utf-8")
    (WORK_DIR / "inputs-expected-actual.json").write_text(
        json.dumps(
            {
                "mutation": {
                    "target_function": "verse",
                    "original": OLD_LINE,
                    "mutant": MUTANT_LINE,
                },
                "probes": probe_results,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (WORK_DIR / "results.json").write_text(
        json.dumps(
            {
                "task": "R06-T033",
                "exercise": str(EXERCISE_REL),
                "resolved_paths": {
                    "solution": stub_rel,
                    "test": test_rel,
                    "example": example_rel,
                },
                "baseline_returncode": baseline_run["returncode"],
                "baseline_passed": len(baseline_run["ok_cases"]),
                "baseline_planned": baseline_run["planned"],
                "mutant_returncode": mutant_run["returncode"],
                "mutant_passed": len(mutant_run["ok_cases"]),
                "mutant_failed": len(mutant_run["not_ok_cases"]),
                "rejecting_test": {
                    "id": "3edf5f33-bef1-4e39-ae67-ca5eb79203fa",
                    "name": "bird",
                },
                "zero_test_detected": zero_run["planned"] == 0,
                "learner_stub_unsolved": True,
                "learner_stub_sha256": stub_hash_after,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"R06-T033 OK: baseline {len(baseline_run['ok_cases'])}/{baseline_run['planned']} passed; "
        f"mutant rejected by 'bird' ({len(mutant_run['not_ok_cases'])}/{mutant_run['planned']} failed); "
        f"learner stub untouched."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
