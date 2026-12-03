# Maintenance Map: `exercises/practice/say`

## File-role map

| Role | Path (relative to `exercises/practice/say`) | Origin / Status |
| --- | --- | --- |
| Learner stub (`files.solution[0]`) | `say.awk` | Maintained unsolved starter file |
| Reference solution (`files.example[0]`) | `.meta/example.awk` | Maintained track reference |
| Test suite (`files.test[0]`) | `test-say.bats` | Generated artifact from `.meta/template.j2` (`# generated on ...`) |
| Editor helper files (`files.editor`) | *(empty array / omitted)* | No extra editor files declared in `.meta/config.json` |
| Test helper | `bats-extra.bash` | Track Bats helper loaded by `test-say.bats` |
| Exercise metadata | `.meta/config.json` | Maintained configuration (`files` map) |
| Test generator template | `.meta/template.j2` | Maintained Jinja2 template for `bin/generate_tests` |
| Problem-spec sync files | `.docs/instructions.md`, `.docs/introduction.md`, `.meta/tests.toml` | Generated/synced from Exercism `problem-specifications` via `configlet sync` |

## How the runner discovers tests and the reference

`bin/validate_one_exercise exercises/practice/say` changes into `exercises/practice/say` and parses `./.meta/config.json` with `jq`:

1. `stub` <- `.files.solution[0]` (`say.awk`)
2. `tests` <- `.files.test[0]` (`test-say.bats`)
3. `solution` <- `.files.example[0] // .files.exemplar[0]` (`.meta/example.awk`)
4. `editor_files` <- `.files.editor[]?` (none for `say`)

It then creates a temporary directory (`mktemp -d`), copies `.meta/example.awk` into that directory under the `stub` filename (`say.awk`), copies `test-say.bats`, `bats-extra.bash`, and any `editor_files` into the temporary directory, and runs `BATS_RUN_SKIPPED=true bats test-say.bats` there so the repository's learner stub `say.awk` stays unsolved.

## Reproducible validation commands

Check metadata paths and verify no parent-directory traversal, outside-exercise escapes, or missing declarations:

```bash
python3 tools/course_checks/r06-t028.py
```

Validate all 19 enabled `say` Bats cases (including `zero`, `one`, and `fourteen`) against `.meta/example.awk`:

```bash
bin/validate_one_exercise exercises/practice/say
```
