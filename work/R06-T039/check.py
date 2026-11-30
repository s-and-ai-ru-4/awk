#!/usr/bin/env python3
"""R06-T039 check: the isolated pythagorean-triplet runner.

Exercises tools/course_checks/r06-t039.py with the real reference, a
deliberately failing reference, an empty test selection and an interrupted
run. For every run it checks the exit status, the reported case count,
removal of temporary files, and learner-file hashes before and after.

Run from the repository root:  python3 work/R06-T039/check.py
Exits non-zero if any assertion fails.
"""

import json
import pathlib
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as c  # noqa: E402

SLUG = "pythagorean-triplet"
NAMED = ["triplets whose sum is 12", "triplets whose sum is 108", "triplets whose sum is 1000"]
RUNNER = c.REPO / "tools" / "course_checks" / "r06-t039.py"

SCENARIOS = [
    # name, extra args, expected exit status
    ("real reference", [], 0),
    ("failing reference", ["--reference", str(c.HERE / "failing-reference.awk")], 1),
    ("empty test selection", ["--filter", "^no such test$"], 3),
    ("interrupted run", ["--reference", str(c.HERE / "slow-reference.awk")], 130),
]


def run_scenario(name, extra, interrupt):
    with tempfile.TemporaryDirectory(prefix="t039-tmproot-") as tmproot, \
            tempfile.TemporaryDirectory(prefix="t039-json-") as jdir:
        report = pathlib.Path(jdir) / "report.json"
        env = c.child_env() | {"TMPDIR": tmproot}
        cmd = [sys.executable, str(RUNNER), "--json", str(report)] + extra
        proc = subprocess.Popen(cmd, cwd=c.REPO, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        if interrupt:
            time.sleep(3)  # Bats is now inside the slow test
            proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=120)
        leftovers = sorted(p.name for p in pathlib.Path(tmproot).iterdir())
        data = json.loads(report.read_text()) if report.exists() else {}
    return {"scenario": name, "command": " ".join(["python3", "tools/course_checks/r06-t039.py"] + extra),
            "exit_status": proc.returncode, "stdout": out, "stderr": err,
            "leftover_temp_entries": leftovers, "report": data}


def main() -> int:
    r = c.Report("R06-T039")
    c.require_tools("gawk", "bats", "jq")
    cfg = c.load_config(SLUG)

    # Baseline through the shared harness, for the named cases.
    base = c.run_validator(SLUG)
    r.save("validator-reference.tap", base["stdout"])
    problems = c.verdict(base, NAMED)
    r.check("reference passes all enabled cases incl. sums 12/108/1000", not problems,
            expected=[], actual=problems)
    print(f"       executed {base['executed']} case(s)")

    evidence = []
    for name, extra, want in SCENARIOS:
        before = c.hash_learner_files(cfg)
        res = run_scenario(name, extra, interrupt=(want == 130))
        after = c.hash_learner_files(cfg)
        res["learner_hashes"] = {"before": before, "after": after}
        evidence.append(res)
        rep = res["report"]
        r.check(f"{name}: exit status {want}", res["exit_status"] == want,
                expected=want, actual=res["exit_status"])
        r.check(f"{name}: temporary files cleaned up",
                not res["leftover_temp_entries"] and rep.get("tmpdir_removed") is True,
                expected=[], actual=res["leftover_temp_entries"])
        r.check(f"{name}: learner hashes identical before/after",
                before == after and rep.get("learner_files_unchanged") is True,
                expected=before, actual=after)
        if want == 0:
            r.check(f"{name}: reports the real case count",
                    rep.get("executed") == base["executed"] > 0
                    and f"executed {base['executed']} case(s)" in res["stdout"],
                    expected=base["executed"], actual=rep.get("executed"))
            passed = {t["name"] for t in rep.get("tests", []) if t["ok"]}
            r.check(f"{name}: named cases passed", set(NAMED) <= passed,
                    expected=NAMED, actual=sorted(passed))
        if want == 1:
            r.check(f"{name}: assertion failures are reported",
                    len(rep.get("failed", [])) > 0, expected="> 0 failed",
                    actual=rep.get("failed"))
        if want == 3:
            r.check(f"{name}: zero executed cases reported", rep.get("executed") == 0,
                    expected=0, actual=rep.get("executed"))

    stub = c.stub_is_unsolved(cfg)
    r.check("learner stub is still unsolved", stub["unsolved"], expected=True, actual=stub)
    r.save("scenarios.json", [
        {k: v for k, v in e.items() if k != "report"} |
        {"report": {k: e["report"].get(k) for k in
                    ("executed", "passed", "failed", "skipped", "plan", "returncode",
                     "interrupted", "tmpdir_removed", "learner_files_unchanged", "exit_status")}}
        for e in evidence])
    return r.finish()


if __name__ == "__main__":
    sys.exit(main())
