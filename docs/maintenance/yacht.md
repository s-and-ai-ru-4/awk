# Yacht reference test runner

Run the isolated reference check from the repository root:

```sh
python3 tools/course_checks/r06-t049.py
```

The runner reads the `solution`, `test`, and `example` paths from
`exercises/practice/yacht/.meta/config.json`. It copies the complete exercise
(including hidden metadata) into a temporary directory, places the configured
reference at the configured solution path in that copy, and invokes
`bin/validate_one_exercise exercises/practice/yacht`. It reports how many Bats
cases actually ran, fails if no cases ran or a required named case is absent,
and propagates validator failures. The learner file `yacht.awk` is never used
as a write target; its SHA-256 is checked before and after each run. Temporary
files are removed when the runner exits, including after a failing test.

Run the assignment checks, including successful, failing-reference, and
zero-executed-test scenarios, with:

```sh
python3 work/R06-T049/check.py
```

The checks require Python 3, GNU awk, Bats, GNU bash, and jq.
