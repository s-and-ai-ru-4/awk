#!/usr/bin/env python3
"""R06-T042 check: pascals-triangle test generation is reproducible.

Run from the repository root:  python3 work/R06-T042/check.py
Problem specifications are found like bin/generate_tests finds them
($XDG_CACHE_HOME/exercism/configlet/problem-specifications).
Exits non-zero if any assertion fails.
"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as c  # noqa: E402

SLUG = "pascals-triangle"
NAMED = ["zero rows", "single row", "two rows"]
TOOL = c.REPO / "tools" / "course_checks" / "r06-t042.py"
DOC = c.REPO / "docs" / "maintenance" / "pascals-triangle.md"


def main() -> int:
    r = c.Report("R06-T042")
    c.require_tools("gawk", "bats", "jq")
    cfg = c.load_config(SLUG)
    before = c.hash_learner_files(cfg)

    # 1. reference passes every enabled case, through the track entry point
    run = c.run_validator(SLUG)
    r.save("validator-reference.tap", run["stdout"])
    problems = c.verdict(run, NAMED)
    r.check("reference passes all enabled cases incl. zero/single/two rows",
            not problems, expected=[], actual=problems)
    r.check("executed case count reported and non-zero",
            run["executed"] > 0 and run["executed"] == run["plan"],
            expected="executed == plan > 0", actual=f"executed={run['executed']} plan={run['plan']}")
    print(f"       executed {run['executed']} case(s)")

    # 2. the detector is not vacuous: zero tests and a broken reference are rejected
    empty = c.run_validator(SLUG, bats_filter="^no such test$")
    r.check("zero-test run is rejected", "zero tests executed" in c.verdict(empty),
            expected="zero tests executed", actual=c.verdict(empty))
    with tempfile.NamedTemporaryFile("w", suffix=".awk", delete=False) as broken:
        broken.write('{ print "1" }\n')  # one row, whatever was asked
    bad = c.run_validator(SLUG, reference=pathlib.Path(broken.name))
    os.unlink(broken.name)
    bad_problems = c.verdict(bad)
    r.check("wrong reference is rejected (assertion failure + non-zero exit)",
            any("assertion failure" in p for p in bad_problems)
            and any("child exit" in p for p in bad_problems),
            expected="assertion failure, child exit status", actual=bad_problems)

    # 3. two fresh generations agree after timestamp normalisation, no case dropped
    regen = subprocess.run([sys.executable, str(TOOL), "--json", str(c.HERE / "regeneration.json")],
                           cwd=c.REPO, capture_output=True, text=True)
    r.save("regeneration.log", regen.stdout + regen.stderr)
    r.check("tools/course_checks/r06-t042.py: two generations reproduce the committed tests",
            regen.returncode == 0, expected=0, actual=regen.returncode)
    if (c.HERE / "regeneration.json").exists():
        report = json.loads((c.HERE / "regeneration.json").read_text())
        r.check("named cases come from tests.toml and are generated",
                all(n in report["enabled_cases"] and n in report["generated_cases"] for n in NAMED),
                expected=NAMED, actual=report["generated_cases"])

    # 4. named cases: input / expected / actual against the reference
    specs = pathlib.Path(os.getenv("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))) \
        / "exercism/configlet/problem-specifications/exercises" / SLUG / "canonical-data.json"
    if specs.exists():
        canonical = {k["description"]: k for k in json.loads(specs.read_text())["cases"]}
        rows = []
        for name in NAMED:
            case = canonical[name]
            want = "\n".join(" ".join(map(str, row)) for row in case["expected"])
            got = subprocess.run(["gawk", "-f", str(cfg["dir"] / cfg["example"])],
                                 input=f"{case['input']['count']}\n", capture_output=True,
                                 text=True).stdout.rstrip("\n")
            rows.append({"case": name, "uuid": case["uuid"], "input": case["input"],
                         "expected": want, "actual": got, "match": want == got})
        r.save("named-cases.json", rows)
        r.check("reference output equals canonical expectation for named cases",
                all(x["match"] for x in rows), expected="all match",
                actual=[x["case"] for x in rows if not x["match"]])

    # 5. maintenance page documents the source and the command
    doc = DOC.read_text() if DOC.exists() else ""
    needed = ["bin/generate_tests pascals-triangle", "canonical-data.json",
              "tools/course_checks/r06-t042.py"] + NAMED + \
             ["9920ce55-9629-46d5-85d6-4201f4a4234d", "70d643ce-a46d-4e93-af58-12d88dd01f21",
              "a6e5a2a2-fc9a-4b47-9f4f-ed9ad9fbe4bd"]
    r.check("docs/maintenance/pascals-triangle.md names sources, UUIDs and command",
            all(n in doc for n in needed), expected=needed,
            actual=[n for n in needed if n not in doc] or "all present")

    # 6. learner files untouched, stub still unsolved
    stub = c.stub_is_unsolved(cfg)
    r.check("learner stub is still unsolved", stub["unsolved"], expected=True, actual=stub)
    after = c.hash_learner_files(cfg)
    r.check("learner files unchanged (sha256)", before == after, expected=before, actual=after)
    r.save("learner-hashes.json", {"before": before, "after": after})
    r.save("runs.json", {"reference": c.strip_output(run), "zero_tests": c.strip_output(empty),
                         "broken_reference": c.strip_output(bad)})
    return r.finish()


if __name__ == "__main__":
    sys.exit(main())
