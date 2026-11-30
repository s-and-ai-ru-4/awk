#!/usr/bin/env python3
"""R06-T043 check: an existing two-fer test rejects a deliberate mutant.

Run from the repository root:  python3 work/R06-T043/check.py
Exits non-zero if any assertion fails.
"""

import pathlib
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as c  # noqa: E402

SLUG = "two-fer"
NAMED = ["no file given", "empty file given", "a name given"]
REJECTING = "empty file given"
MUTANT = c.HERE / "mutant.awk"
HINTS = c.REPO / "exercises/practice/two-fer/.docs/hints.md"
DOC = c.REPO / "docs/maintenance/two-fer.md"

# (label, stdin bytes or None for /dev/null, expected output)
INPUTS = [
    ("no input (/dev/null)", None, "One for you, one for me."),
    ("0-byte input", b"", "One for you, one for me."),
    ("one blank line", b"\n", "One for you, one for me."),
    ("Alice", b"Alice\n", "One for Alice, one for me."),
    ("Mary Ann", b"Mary Ann\n", "One for Mary Ann, one for me."),
]


def run_awk(program: pathlib.Path, data):
    with tempfile.TemporaryDirectory() as tmp:
        if data is None:
            proc = subprocess.run(["gawk", "-f", str(program)], stdin=subprocess.DEVNULL,
                                  capture_output=True, cwd=tmp)
        else:
            f = pathlib.Path(tmp) / "input.txt"
            f.write_bytes(data)
            proc = subprocess.run(["gawk", "-f", str(program), str(f)],
                                  capture_output=True, cwd=tmp)
    return proc.returncode, proc.stdout.decode().rstrip("\n")


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def main() -> int:
    r = c.Report("R06-T043")
    c.require_tools("gawk", "bats", "jq")
    cfg = c.load_config(SLUG)
    reference = cfg["dir"] / cfg["example"]
    before = c.hash_learner_files(cfg)

    # 1. original reference passes everything
    run = c.run_validator(SLUG)
    r.save("validator-reference.tap", run["stdout"])
    problems = c.verdict(run, NAMED)
    r.check("reference passes all enabled cases incl. named cases", not problems,
            expected=[], actual=problems)
    print(f"       executed {run['executed']} case(s)")
    empty = c.run_validator(SLUG, bats_filter="^no such test$")
    r.check("zero-test run is rejected", "zero tests executed" in c.verdict(empty),
            expected="zero tests executed", actual=c.verdict(empty))

    # 2. mutant is a real (non-formatting) change
    r.check("mutant differs from reference beyond whitespace",
            squash(MUTANT.read_text()) != squash(reference.read_text()),
            expected="different token stream", actual="identical" if
            squash(MUTANT.read_text()) == squash(reference.read_text()) else "different")

    # 3. mutant fails exactly the named assertion through the track validator
    mrun = c.run_validator(SLUG, reference=MUTANT)
    r.save("validator-mutant.tap", mrun["stdout"])
    failed = [t["name"] for t in mrun["tests"] if t["status"] == "not ok"]
    r.check("mutant run exits non-zero", mrun["returncode"] != 0,
            expected="!= 0", actual=mrun["returncode"])
    r.check(f"mutant is rejected by exactly '{REJECTING}'", failed == [REJECTING],
            expected=[REJECTING], actual=failed)
    r.check("mutant run still executed every case", mrun["executed"] == run["executed"] > 0,
            expected=run["executed"], actual=mrun["executed"])

    # 4. direct comparison and minimal rejecting input
    table = []
    for label, data, want in INPUTS:
        _, orig = run_awk(reference, data)
        _, mut = run_awk(MUTANT, data)
        table.append({"input": label, "stdin": None if data is None else data.decode(),
                      "expected": want, "original": orig, "mutant": mut})
    r.save("inputs-expected-actual.json", table)
    r.check("original matches the contract on every input",
            all(t["original"] == t["expected"] for t in table), expected="all equal",
            actual=[t["input"] for t in table if t["original"] != t["expected"]])
    killers = [t for t in table if t["mutant"] != t["expected"]]
    r.check("only the blank-line input separates original and mutant",
            [t["input"] for t in killers] == ["one blank line"],
            expected=["one blank line"], actual=[t["input"] for t in killers])
    r.check("smallest rejecting input is one byte (0 bytes does not reject)",
            next(t for t in table if t["input"] == "0-byte input")["mutant"] ==
            "One for you, one for me.",
            expected="0-byte passes, 1-byte '\\n' rejects", actual=[t["mutant"] for t in table[1:3]])

    # 5. documentation
    hints = HINTS.read_text() if HINTS.exists() else ""
    r.check("hint explains blank-line contract with a diagnostic input",
            "printf '\\n'" in hints and "blank line" in hints,
            expected="diagnostic + explanation", actual=bool(hints))
    r.check("hint does not publish the reference solution",
            "name = $0" not in hints and "NF" not in hints and squash(reference.read_text()) not in squash(hints),
            expected="no solution code", actual="ok" if "name = $0" not in hints else "leaks code")
    doc = DOC.read_text() if DOC.exists() else ""
    needed = ["{name = $0}", "NF", REJECTING, "#2", "One for , one for me."]
    r.check("docs/maintenance/two-fer.md records mutant, test id and behaviour",
            all(n in doc for n in needed), expected=needed,
            actual=[n for n in needed if n not in doc] or "all present")

    # 6. learner files
    stub = c.stub_is_unsolved(cfg)
    r.check("learner stub is still unsolved", stub["unsolved"], expected=True, actual=stub)
    after = c.hash_learner_files(cfg)
    r.check("learner files unchanged (sha256)", before == after, expected=before, actual=after)
    r.save("learner-hashes.json", {"before": before, "after": after})
    r.save("runs.json", {"reference": c.strip_output(run), "mutant": c.strip_output(mrun)})
    return r.finish()


if __name__ == "__main__":
    sys.exit(main())
