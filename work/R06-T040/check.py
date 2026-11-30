#!/usr/bin/env python3
"""R06-T040 check: series hints' decision table matches the real tests.

Run from the repository root:  python3 work/R06-T040/check.py
Exits non-zero if any assertion fails.
"""

import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as c  # noqa: E402

SLUG = "series"
NAMED = ["slices of one from one", "slices of one from two", "slices of two"]
HINTS = c.REPO / "exercises/practice/series/.docs/hints.md"


def bats_cases(text: str) -> dict:
    """Extract len, stdin and assertion from each @test in the generated file."""
    cases = {}
    for name, body in re.findall(r'@test "(.*?)" \{\n(.*?)\n\}', text, flags=re.S):
        run = re.search(r'-v len=(\S+) <<< "(.*)"', body)
        out = re.search(r'assert_output (--partial )?"(.*)"', body)
        cases[name] = {"len": run.group(1), "stdin": run.group(2),
                       "success": "assert_success" in body,
                       "partial": bool(out.group(1)), "output": out.group(2)}
    return cases


def hint_walkthrough(text: str) -> dict:
    """Rows of the | Test | `len` | stdin | stdout | exit status | table."""
    rows = {}
    for line in text.splitlines():
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) == 5 and cells[0] in NAMED:
            rows[cells[0]] = {"len": cells[1].strip("`"), "stdin": cells[2].strip("`"),
                              "output": cells[3].strip("`"), "exit": int(cells[4])}
    return rows


def run_ref(ref, length, stdin):
    p = subprocess.run(["gawk", "-f", str(ref), "-v", f"len={length}"], input=stdin + "\n",
                       capture_output=True, text=True)
    return {"rc": p.returncode, "stdout": p.stdout.rstrip("\n"), "stderr": p.stderr.strip()}


def main() -> int:
    r = c.Report("R06-T040")
    c.require_tools("gawk", "bats", "jq")
    cfg = c.load_config(SLUG)
    ref = cfg["dir"] / cfg["example"]
    before = c.hash_learner_files(cfg)

    # 1. reference passes every enabled case through the track validator
    run = c.run_validator(SLUG)
    r.save("validator-reference.tap", run["stdout"])
    problems = c.verdict(run, NAMED)
    r.check("reference passes all enabled cases incl. the three named ones", not problems,
            expected=[], actual=problems)
    print(f"       executed {run['executed']} case(s)")
    empty = c.run_validator(SLUG, bats_filter="^no such test$")
    r.check("zero-test run is rejected", "zero tests executed" in c.verdict(empty),
            expected="zero tests executed", actual=c.verdict(empty))

    # 2. decision table rows == exact test inputs and outcomes
    tests = bats_cases((cfg["dir"] / cfg["test"]).read_text())
    hints = HINTS.read_text() if HINTS.exists() else ""
    table = hint_walkthrough(hints)
    rows = []
    for name in NAMED:
        t, h = tests.get(name), table.get(name)
        actual = run_ref(ref, t["len"], t["stdin"])
        rows.append({"case": name, "test": t, "hint_row": h, "reference": actual})
        r.check(f"hint row '{name}' matches test input/output exactly",
                h is not None and t["success"] and not t["partial"]
                and (h["len"], h["stdin"], h["output"], h["exit"]) ==
                (t["len"], t["stdin"], t["output"], 0),
                expected=t, actual=h)
        r.check(f"reference reproduces '{name}'",
                actual == {"rc": 0, "stdout": t["output"], "stderr": ""},
                expected=t["output"], actual=actual)

    # 3. canonical data agrees (when problem specifications are available)
    specs = pathlib.Path(os.getenv("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))) \
        / "exercism/configlet/problem-specifications/exercises/series/canonical-data.json"
    if specs.exists():
        canon = {k["description"]: k for k in json.loads(specs.read_text())["cases"]}
        for row in rows:
            k = canon[row["case"]]
            row["canonical"] = k
        r.check("hint rows agree with canonical-data.json",
                all(str(canon[n]["input"]["sliceLength"]) == table[n]["len"]
                    and canon[n]["input"]["series"] == table[n]["stdin"]
                    and " ".join(canon[n]["expected"]) == table[n]["output"] for n in NAMED),
                expected="match", actual={n: canon[n]["expected"] for n in NAMED})
    r.save("named-cases.json", rows)

    # 4. every error message in the decision table is one the tests assert
    messages = sorted({t["output"] for t in tests.values() if not t["success"]})
    in_table = sorted(set(re.findall(r"message contains `([^`]+)`", hints)))
    r.check("decision-table error messages == messages asserted by the tests",
            messages == in_table, expected=messages, actual=in_table)

    # 5. unspecified behaviour is stated and no extra rule is imposed
    r.check("hint states what is unspecified",
            "unspecified" in hints.lower() and "order in which you check" in hints,
            expected="explicit statement", actual="unspecified" in hints.lower())
    extra = [w for w in ("must reject", "must sort", "convert to a number", "strip leading zero")
             if w in hints.lower()]
    r.check("hint imposes no extra exception, coercion or ordering rule", not extra,
            expected=[], actual=extra)

    # Record (not assert) how the reference treats out-of-contract inputs.
    probes = {"empty series and len=0": run_ref(ref, "0", ""),
              "non-digit series": run_ref(ref, "2", "a1b"),
              "len empty (-v len=)": run_ref(ref, "", "123")}
    r.save("unspecified-probes.json", probes)

    # 6. learner files
    stub = c.stub_is_unsolved(cfg)
    r.check("learner stub is still unsolved", stub["unsolved"], expected=True, actual=stub)
    after = c.hash_learner_files(cfg)
    r.check("learner files unchanged (sha256)", before == after, expected=before, actual=after)
    r.save("learner-hashes.json", {"before": before, "after": after})
    r.save("runs.json", {"reference": c.strip_output(run), "zero_tests": c.strip_output(empty)})
    return r.finish()


if __name__ == "__main__":
    sys.exit(main())
