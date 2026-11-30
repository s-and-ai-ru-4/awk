#!/usr/bin/env python3
"""R06-T044 check: eliuds-eggs reference refactor preserves behaviour.

Run from the repository root:  python3 work/R06-T044/check.py
Exits non-zero if any assertion fails.
"""

import hashlib
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as c  # noqa: E402

SLUG = "eliuds-eggs"
NAMED = ["0 eggs", "1 egg", "4 eggs"]
BEFORE = c.HERE / "example.before.awk"   # verbatim copy of the pre-refactor reference
REF_PATH = "exercises/practice/eliuds-eggs/.meta/example.awk"

# enabled cases (inputs from test-pop-count.bats) plus extra probes of the same interface
INPUTS = ["0", "16", "89", "2000000000",                       # enabled cases
          "1", "255", "256", "4294967295", "9007199254740991",  # bit patterns / large
          "0\n16\n89", "", "-5", "12abc"]                        # several records, outside-contract


def run(program: pathlib.Path, stdin: str):
    p = subprocess.run(["gawk", "-f", str(program)], input=stdin + "\n" if stdin else "",
                       capture_output=True, text=True)
    return {"rc": p.returncode, "stdout": p.stdout, "stderr": p.stderr}


def main() -> int:
    r = c.Report("R06-T044")
    c.require_tools("gawk", "bats", "jq")
    cfg = c.load_config(SLUG)
    after_ref = cfg["dir"] / cfg["example"]
    hashes_before = c.hash_learner_files(cfg)

    # the baseline really is the original reference
    upstream = subprocess.run(["git", "-C", str(c.REPO), "show", f"origin/main:{REF_PATH}"],
                              capture_output=True)
    if upstream.returncode == 0:
        r.check("example.before.awk is the reference from origin/main",
                upstream.stdout == BEFORE.read_bytes(),
                expected=hashlib.sha256(upstream.stdout).hexdigest(),
                actual=hashlib.sha256(BEFORE.read_bytes()).hexdigest())

    # 1. both versions pass every enabled case through the track validator
    runs = {}
    for label, ref in (("before", BEFORE), ("after", after_ref)):
        res = c.run_validator(SLUG, reference=ref)
        runs[label] = res
        r.save(f"validator-{label}.tap", res["stdout"])
        problems = c.verdict(res, NAMED)
        r.check(f"{label}: all enabled cases pass incl. 0/1/4 eggs", not problems,
                expected=[], actual=problems)
        print(f"       executed {res['executed']} case(s)")
    r.check("same executed case count before and after",
            runs["before"]["executed"] == runs["after"]["executed"] > 0,
            expected=runs["before"]["executed"], actual=runs["after"]["executed"])
    empty = c.run_validator(SLUG, bats_filter="^no such test$")
    r.check("zero-test run is rejected", "zero tests executed" in c.verdict(empty),
            expected="zero tests executed", actual=c.verdict(empty))

    # 2. before/after outputs agree on every probe, including outside-contract ones
    table = []
    for stdin in INPUTS:
        b, a = run(BEFORE, stdin), run(after_ref, stdin)
        table.append({"stdin": stdin, "before": b, "after": a, "same": a == b})
    r.save("before-after-outputs.json", table)
    r.check("before/after stdout, stderr and exit status identical on all probes",
            all(t["same"] for t in table), expected="identical",
            actual=[t["stdin"] for t in table if not t["same"]] or "identical")

    # 3. scope of the change: no new dependency, no new external interface
    src = after_ref.read_text()
    r.check("no new dependency (@load/@include/system/getline)",
            not any(k in src for k in ("@load", "@include", "system(", "getline")),
            expected="none", actual=[k for k in ("@load", "@include", "system(", "getline") if k in src])
    r.check("refactor is documented with the loop invariant", "Invariant" in src,
            expected="comment present", actual="Invariant" in src)
    diff = subprocess.run(["git", "-C", str(c.REPO), "diff", "--name-only", "origin/main", "--",
                           "exercises/"], capture_output=True, text=True).stdout.split()
    r.check("only the reference changed under exercises/", diff == [REF_PATH],
            expected=[REF_PATH], actual=diff)

    # 4. learner files
    stub = c.stub_is_unsolved(cfg)
    r.check("learner stub is still unsolved", stub["unsolved"], expected=True, actual=stub)
    hashes_after = c.hash_learner_files(cfg)
    r.check("learner files unchanged (sha256)", hashes_before == hashes_after,
            expected=hashes_before, actual=hashes_after)
    r.save("learner-hashes.json", {"before": hashes_before, "after": hashes_after})
    r.save("runs.json", {k: c.strip_output(v) for k, v in runs.items()} |
           {"zero_tests": c.strip_output(empty)})
    return r.finish()


if __name__ == "__main__":
    sys.exit(main())
