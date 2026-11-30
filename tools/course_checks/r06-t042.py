#!/usr/bin/env python3
"""Focused regeneration check for exercises/practice/pascals-triangle.

Regenerates the Bats test file twice, each time in a fresh temporary copy of
the track, using the track's own generator (``bin/generate_tests``), then:

* compares the two generations after normalising the ``# generated on
  <timestamp>`` header line (the only documented nondeterminism);
* compares the result against the committed test file the same way;
* checks that every case enabled in ``.meta/tests.toml`` is present in the
  generated file, in canonical order, followed only by the track-specific
  cases that ``.meta/template.j2`` adds by hand.

The working tree is never written to.  Problem specifications are located the
same way the generator does (``$XDG_CACHE_HOME/exercism/configlet/
problem-specifications``); ``--specs`` points at another checkout.

Exit status: 0 when everything matches, 1 on any difference, 2 on setup error.

Usage:
    python3 tools/course_checks/r06-t042.py [--specs DIR] [--json OUT]
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

REPO = pathlib.Path(__file__).resolve().parents[2]
SLUG = "pascals-triangle"
EXERCISE = pathlib.Path("exercises/practice") / SLUG
TIMESTAMP = re.compile(r"^# generated on \S+$")
# Cases written literally in template.j2 rather than taken from canonical data.
TEMPLATE_ONLY_CASES = ["two triangles"]


def normalise(text: str) -> list[str]:
    """Drop the timestamp line, which is the only expected difference."""
    return [line for line in text.strip().splitlines() if not TIMESTAMP.match(line)]


def test_names(text: str) -> list[str]:
    return re.findall(r'^@test "(.*)" \{$', text, flags=re.MULTILINE)


def enabled_cases(exercise: pathlib.Path) -> list[tuple[str, str]]:
    toml = tomllib.loads((exercise / ".meta" / "tests.toml").read_text())
    return [(uuid, d["description"]) for uuid, d in toml.items() if d.get("include", True)]


def canonical_order(specs: pathlib.Path, uuids: set[str]) -> list[str]:
    data = json.loads((specs / "exercises" / SLUG / "canonical-data.json").read_text())
    out = []

    def walk(cases):
        for case in cases:
            if "cases" in case:
                walk(case["cases"])
            elif case["uuid"] in uuids:
                out.append(case["description"])

    walk(data["cases"])
    return out


def generate_once(xdg_cache: pathlib.Path) -> str:
    """Run bin/generate_tests in a fresh copy and return the generated file."""
    config = json.loads((REPO / EXERCISE / ".meta" / "config.json").read_text())
    test_file = config["files"]["test"][0]
    with tempfile.TemporaryDirectory(prefix="regen-") as tmp:
        root = pathlib.Path(tmp)
        shutil.copytree(REPO / "bin", root / "bin",
                        ignore=shutil.ignore_patterns("configlet", "configlet.exe"))
        shutil.copytree(REPO / EXERCISE, root / EXERCISE)
        # Remove the committed output so the generator must write a new file
        # (it skips writing when only the timestamp would change).
        (root / EXERCISE / test_file).unlink()
        env = dict(os.environ, XDG_CACHE_HOME=str(xdg_cache))
        proc = subprocess.run([sys.executable, "bin/generate_tests", SLUG],
                              cwd=root, env=env, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"bin/generate_tests failed ({proc.returncode}):\n{proc.stderr}")
        return (root / EXERCISE / test_file).read_text()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--specs", type=pathlib.Path,
                        help="problem-specifications checkout (default: generator's cache path)")
    parser.add_argument("--json", type=pathlib.Path, help="write a JSON report here")
    args = parser.parse_args()

    if args.specs:
        specs = args.specs.resolve()
        # The generator only knows $XDG_CACHE_HOME, so build a cache dir pointing at --specs.
        xdg_holder = tempfile.TemporaryDirectory(prefix="xdg-")
        xdg = pathlib.Path(xdg_holder.name)
        (xdg / "exercism" / "configlet").mkdir(parents=True)
        (xdg / "exercism" / "configlet" / "problem-specifications").symlink_to(specs)
    else:
        xdg = pathlib.Path(os.getenv("XDG_CACHE_HOME", os.path.expanduser("~/.cache")))
        specs = xdg / "exercism" / "configlet" / "problem-specifications"
    if not (specs / "exercises" / SLUG / "canonical-data.json").exists():
        print(f"problem specifications not found at {specs}; run "
              "`bin/fetch-configlet && bin/configlet sync` or pass --specs", file=sys.stderr)
        return 2

    try:
        first = generate_once(xdg)
        second = generate_once(xdg)
    except (RuntimeError, ModuleNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 2

    config = json.loads((REPO / EXERCISE / ".meta" / "config.json").read_text())
    committed = (REPO / EXERCISE / config["files"]["test"][0]).read_text()

    enabled = enabled_cases(REPO / EXERCISE)
    expected_names = canonical_order(specs, {u for u, _ in enabled}) + TEMPLATE_ONLY_CASES
    missing_from_specs = [d for u, d in enabled if d not in expected_names]

    report = {
        "exercise": str(EXERCISE),
        "command": f"bin/generate_tests {SLUG}",
        "specs": str(specs),
        "specs_commit": subprocess.run(["git", "-C", str(specs), "rev-parse", "HEAD"],
                                       capture_output=True, text=True).stdout.strip() or None,
        "enabled_cases": [d for _, d in enabled],
        "generated_cases": test_names(first),
        "checks": {
            "two_generations_identical_after_normalisation": normalise(first) == normalise(second),
            "generation_matches_committed_file": normalise(first) == normalise(committed),
            "raw_difference_is_timestamp_only": all(
                TIMESTAMP.match(line)
                for line in set(first.splitlines()) ^ set(second.splitlines())),
            "every_enabled_case_generated_in_order": test_names(first) == expected_names,
            "every_enabled_case_found_in_specs": not missing_from_specs,
        },
    }
    for name, ok in report["checks"].items():
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    print(f"generated {len(report['generated_cases'])} cases "
          f"({len(enabled)} from tests.toml + {len(TEMPLATE_ONLY_CASES)} template-only)")
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n")
    return 0 if all(report["checks"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
