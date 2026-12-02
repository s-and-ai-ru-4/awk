# Maintenance Map: `exercises/practice/knapsack`

## File-role map

| Role | Path (relative to `exercises/practice/knapsack`) | Origin / Status |
|---|---|---|
| Learner stub (`files.solution[0]`) | `knapsack.awk` | Maintained unsolved starter file |
| Reference solution (`files.example[0]`) | `.meta/example.awk` | Maintained track reference |
| Test suite (`files.test[0]`) | `test-knapsack.bats` | Generated from `.meta/template.j2` (`# generated on ...`) |
| Test helper | `bats-extra.bash` | Track Bats helper loaded by `test-knapsack.bats` |
| Exercise metadata | `.meta/config.json` | Maintained configuration (`files` map) |
| Test generator template | `.meta/template.j2` | Maintained Jinja2 template for `bin/generate_tests` |
| Problem-spec sync files | `.docs/instructions.md`, `.docs/introduction.md`, `.meta/tests.toml` | Synced from Exercism `problem-specifications` via `configlet sync` |

## How the runner discovers tests and the reference

`bin/validate_one_exercise exercises/practice/knapsack` reads `./.meta/config.json` with `jq`:

1. `stub` <- `.files.solution[0]` (`knapsack.awk`)
2. `tests` <- `.files.test[0]` (`test-knapsack.bats`)
3. `solution` <- `.files.example[0] // .files.exemplar[0]` (`.meta/example.awk`)
4. `editor_files` <- `.files.editor[]?` (empty for `knapsack`)

It then copies `solution` into a temporary directory under the `stub` filename (`knapsack.awk`), copies `test-knapsack.bats`, `bats-extra.bash`, and any `editor_files` into that temporary directory, and executes `BATS_RUN_SKIPPED=true bats test-knapsack.bats` there so the repository's learner stub stays untouched.

## Reproducible validation commands

Check metadata paths and verify no parent-directory traversal or missing declarations:

```bash
python3 tools/course_checks/r06-t058.py
```

Validate all enabled `knapsack` Bats cases against `.meta/example.awk`:

```bash
bin/validate_one_exercise exercises/practice/knapsack
```
