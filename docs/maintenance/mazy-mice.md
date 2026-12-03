# Maintaining `mazy-mice` tests

The Bats test file `exercises/practice/mazy-mice/test-mazy-mice.bats` is
**hand-maintained**, not template-generated. Changes to tests should be made
directly in `test-mazy-mice.bats` (and its companion AWK maze verifier
`test-maze.awk` when structural validation changes), then verified with the
track validator.

## Why `bin/generate_tests` does not generate `mazy-mice`

`bin/generate_tests` discovers exercises to regenerate by globbing
`exercises/practice/*/.meta/template.j2` and reading each exercise's
`.meta/tests.toml` alongside Exercism's `problem-specifications`
`canonical-data.json`.

`exercises/practice/mazy-mice/.meta/` contains only `config.json` and
`example.awk` — it has **no** `.meta/template.j2` and **no** `.meta/tests.toml`.
Accordingly:

- Running `bin/generate_tests` with no arguments skips `mazy-mice`.
- Running `bin/generate_tests mazy-mice` fails because `.meta/tests.toml` and
  `.meta/template.j2` are absent, leaving `test-mazy-mice.bats` unchanged.
- `test-mazy-mice.bats` has no `# generated on <timestamp>` header line.

## File-role map

| File | Maintained by hand or generated | Role |
| --- | --- | --- |
| `exercises/practice/mazy-mice/.meta/config.json` | by hand | Declares `files.solution` (`mazy-mice.awk`), `files.test` (`test-mazy-mice.bats`), `files.example` (`.meta/example.awk`), and `files.editor` (`test-maze.awk`). |
| `exercises/practice/mazy-mice/test-mazy-mice.bats` | by hand | Maintained Bats suite containing 10 `@test` cases. |
| `exercises/practice/mazy-mice/test-maze.awk` | by hand (`files.editor[0]`) | AWK maze verifier invoked by `test-mazy-mice.bats`; checks borders, box-drawing symbols, `⇨` entrance/exit doors, and perfect-maze reachability. |
| `exercises/practice/mazy-mice/.meta/example.awk` | by hand | Reference solution validated in CI. |
| `exercises/practice/mazy-mice/mazy-mice.awk` | by hand | Learner stub; must stay unsolved. |
| `exercises/practice/mazy-mice/bats-extra.bash` | by hand (track helper) | Shared Bats helper copied into the runner temp dir by `bin/validate_one_exercise`. |

## Reproducible validation and round-trip commands

Validate all 10 cases against `.meta/example.awk` in an isolated temporary
directory (requires `jq`, GNU `bash` 4.0+, `bats`, and `gawk`):

```bash
bin/validate_one_exercise exercises/practice/mazy-mice
```

Run the focused round-trip and reproducibility check across two fresh
temporary copies:

```bash
python3 tools/course_checks/r06-t032.py
```

`bin/validate_one_exercise` copies `.meta/example.awk` to `mazy-mice.awk`,
copies `test-mazy-mice.bats`, `bats-extra.bash`, and `test-maze.awk` into a
fresh temp directory, and runs `BATS_RUN_SKIPPED=true bats test-mazy-mice.bats`.

## Case-to-output mapping

All 10 test cases live directly in `exercises/practice/mazy-mice/test-mazy-mice.bats`
(there is no `.meta/tests.toml` UUID table):

| # | Test name | Source location | Invocation / Inputs | Expected result |
| --- | --- | --- | --- | --- |
| 1 | `the smallest square maze is perfect` | `test-mazy-mice.bats:10-13` | `validate_maze 5 5` (`Rows=5`, `Cols=5`, unseeded) | `test-maze.awk` prints `The maze is perfect.` (11x11 chars) |
| 2 | `the small rectangular maze is perfect` | `test-mazy-mice.bats:15-18` | `validate_maze 5 10` (`Rows=5`, `Cols=10`, unseeded) | `test-maze.awk` prints `The maze is perfect.` (11x21 chars) |
| 3 | `the square maze is perfect` | `test-mazy-mice.bats:20-23` | `validate_maze 10 10` (`Rows=10`, `Cols=10`, unseeded) | `test-maze.awk` prints `The maze is perfect.` (21x21 chars) |
| 4 | `the large rectangular maze is perfect` | `test-mazy-mice.bats:25-28` | `validate_maze 10 20` | `test-maze.awk` prints `The maze is perfect.` |
| 5 | `the rectangular maze with aspect 2:1 is perfect` | `test-mazy-mice.bats:30-33` | `validate_maze 20 10` | `test-maze.awk` prints `The maze is perfect.` |
| 6 | `the huge rectangular maze is perfect` | `test-mazy-mice.bats:35-38` | `validate_maze 20 100` | `test-maze.awk` prints `The maze is perfect.` |
| 7 | `the huge square maze is perfect` | `test-mazy-mice.bats:40-43` | `validate_maze 100 100` | `test-maze.awk` prints `The maze is perfect.` |
| 8 | `if the seed parameter is specified, the perfect maze generated` | `test-mazy-mice.bats:45-48` | `validate_maze 50 50 2342342` | `test-maze.awk` prints `The maze is perfect.` |
| 9 | `if the seed parameter is omitted, random mazes should be generated` | `test-mazy-mice.bats:50-59` | Two unseeded `8x16` runs separated by `sleep 1` | `maze_one != maze_two` |
| 10 | `if the seed parameter is specified, the same maze should be generated` | `test-mazy-mice.bats:61-68` | Two `8x16` runs with `Seed=123` separated by `sleep 1` | `maze_one == maze_two` |

Note on `validate_one_exercise`: test #1 (`the smallest square maze is perfect`)
has its `skip` line commented out (`#[[ $BATS_RUN_SKIPPED == "true" ]] || skip`),
satisfying `bin/validate_one_exercise`'s requirement of exactly one commented
skip directive.
