# Poker exercise file map

The poker exercise declares its files in
[`exercises/practice/poker/.meta/config.json`](../../exercises/practice/poker/.meta/config.json):

| Role | Path | Purpose |
| --- | --- | --- |
| `solution` | `poker.awk` | Unsolved learner starter |
| `example` | `.meta/example.awk` | Maintained reference implementation |
| `test` | `test-poker.bats` | Generated Bats test suite |
| `editor` | *(not declared)* | No editor-only files |

`bin/validate_one_exercise exercises/practice/poker` reads the `files` object:
it takes the first `test` path for the Bats suite and the first `example` path
for the reference. The validator copies that reference to the configured
`solution` filename in a temporary directory, then runs the configured test
file there. It does not need to modify the learner starter.

The Bats tests are generated artifacts (the file has a generated timestamp);
update their canonical test source and regenerate them instead of editing the
generated file by hand. `.meta/tests.toml` contains generated test descriptions,
not the implementation. Keep `poker.awk` as an unsolved learner stub.

Run the metadata path and containment check, followed by the isolated reference
tests, with:

```sh
python3 tools/course_checks/r06-t048.py
python3 work/R06-T048/check.py
```

The checks require Python 3, GNU awk, Bats, GNU bash, and jq.
