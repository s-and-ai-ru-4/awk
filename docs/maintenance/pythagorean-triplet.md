# Maintaining `pythagorean-triplet`: isolated test runner

`tools/course_checks/r06-t039.py` tests a solution for
`exercises/practice/pythagorean-triplet` **without touching the learner
files** (`pythagorean-triplet.awk`, which must stay an unsolved stub, and
`test-pythagorean-triplet.bats`).

## Command

From the repository root:

```sh
python3 tools/course_checks/r06-t039.py                       # test .meta/example.awk
python3 tools/course_checks/r06-t039.py --reference my.awk    # test another solution
python3 tools/course_checks/r06-t039.py --filter 'sum is 12'  # only matching tests
python3 tools/course_checks/r06-t039.py --json report.json    # machine-readable report
```

## What it does

1. Reads the `solution`, `test` and `example` paths from
   `exercises/practice/pythagorean-triplet/.meta/config.json`.
2. Hashes the learner files (SHA-256).
3. Copies the exercise (including `.meta/` and `.docs/`) and
   `bin/validate_one_exercise` into a fresh temporary directory. It writes
   the reference over the stub **only in that copy**.
4. Runs the track's own entry point there:
   `bin/validate_one_exercise exercises/practice/pythagorean-triplet`.
   This is the same script CI runs, with `BATS_RUN_SKIPPED=true`.
   `--filter` is passed to Bats through a small `bats` wrapper placed first on
   `PATH` in the temporary copy.
5. Parses the Bats TAP output and prints the real number of executed, passed,
   failed and skipped cases.
6. Always removes the temporary directory, also on failure, timeout,
   `SIGINT` or `SIGTERM`. It then hashes the learner files again. The
   validator runs in its own process group with `TMPDIR` inside the runner's
   temporary directory, so an interrupt also stops Bats and leaves nothing
   behind.

## Exit status

| Status | Meaning |
| --- | --- |
| 0 | every selected case ran and passed |
| 1 | an assertion failed, a test was skipped, or the validator exited non-zero |
| 2 | setup error: missing tool or reference file |
| 3 | zero tests executed (for example, `--filter` matched nothing) |
| 4 | learner files changed during the run |
| 130 / 143 | interrupted by `SIGINT` / `SIGTERM`; cleanup still done |

A run with zero tests is never reported as success.

## Tool requirements

| Tool | Why | Tested with |
| --- | --- | --- |
| GNU awk (`gawk`) | the tests call `gawk -f` | 5.4.2 (CI: 5.2.1) |
| Bats (`bats-core`) | test framework | 1.14.0 (CI: 1.10.0) |
| bash ≥ 4 | `validate_one_exercise` uses `readarray`; macOS ships 3.2, so install a newer bash (e.g. `brew install bash`) | 5.3 |
| jq | `validate_one_exercise` reads `config.json` | 1.7.1 |
| Python ≥ 3.8 | the runner | 3.14 |

The runner finds a bash ≥ 4 on its own (`PATH`, then the usual Homebrew and
system locations). Bats and the other tools must be on `PATH`.

## Cases

The enabled cases come from `.meta/tests.toml`, and the generator renders
them via `.meta/template.j2`. The input is passed as `-v sum=N`. Each
triplet is printed as `a,b,c`, one per line, in increasing `a`:

| Case | `sum` | Expected |
| --- | --- | --- |
| triplets whose sum is 12 | 12 | `3,4,5` |
| triplets whose sum is 108 | 108 | `27,36,45` |
| triplets whose sum is 1000 | 1000 | `200,375,425` |
| no matching triplets for 1001 | 1001 | *(no output)* |
| returns all matching triplets | 90 | 2 triplets |
| several matching triplets | 840 | 8 triplets |
| triplets for large number | 30000 | 5 triplets |
