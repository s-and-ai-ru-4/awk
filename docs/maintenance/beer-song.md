# Beer Song Maintenance Notes

This page documents how `exercises/practice/beer-song/.meta/tests.toml` maps to
`exercises/practice/beer-song/test-beer-song.bats`, which files are generated
versus maintained by hand, and how to reproduce and validate the test suite.

## Status and Generator Route

- **Track status:** `config.json` marks `beer-song` as `"status": "deprecated"`
  (deprecated in favor of `bottle-song` in commit `219b4a5c`).
- **No Jinja2 template:** There is no `exercises/practice/beer-song/.meta/template.j2`
  and no shared `bin/template.j2`.
- **Track generator (`bin/generate_tests`):**
  - Running `bin/generate_tests` with no arguments globs
    `exercises/practice/*/.meta/template.j2`, so it **skips `beer-song`** and
    leaves `exercises/practice/beer-song/test-beer-song.bats` untouched.
  - Running `bin/generate_tests beer-song` fails with:
    `jinja2.exceptions.TemplateNotFound: 'template.j2' not found in search paths: 'bin', 'exercises/practice/beer-song/.meta'`.
  - For templated exercises, `bin/generate_tests` injects a
    `# generated on <ISO-8601 UTC timestamp>` header line and ignores lines
    containing `"generated on"` when comparing regenerated output against an
    existing `.bats` file. Because `test-beer-song.bats` is hand-maintained
    without a template, it contains no `# generated on` timestamp line and
    remains byte-for-byte identical across repeated runs in fresh copies.
- **`configlet sync` behavior:** `bin/configlet sync -e beer-song` exits with
  status `1` (`beer-song is not an slug in the track config`) because
  `configlet` skips exercises marked `"status": "deprecated"` in `config.json`.

## File Ownership

| File | Maintained By | Source / Notes |
| --- | --- | --- |
| `exercises/practice/beer-song/.docs/instructions.md` | Generated (`configlet sync --docs`) | Matches `problem-specifications/exercises/beer-song/description.md` (last synced in `3bb0c5ef`). |
| `exercises/practice/beer-song/.meta/tests.toml` | Generated (`configlet sync --tests`, prior to deprecation) | Lists all 8 enabled canonical UUIDs from `problem-specifications/exercises/beer-song/canonical-data.json`. |
| `exercises/practice/beer-song/.meta/config.json` | Hand-maintained / `configlet fmt` | Maps `solution` (`beer-song.awk`), `test` (`test-beer-song.bats`), and `example` (`.meta/example.awk`). |
| `exercises/practice/beer-song/test-beer-song.bats` | **Hand-maintained** | Ported from the Bash track in commit `b1a05aff` per `HOWTO-port-an-exercise.md`; defines 8 `@test` cases. |
| `exercises/practice/beer-song/.meta/example.awk` | **Hand-maintained** | Reference GNU AWK solution (`gawk`). |
| `exercises/practice/beer-song/beer-song.awk` | **Hand-maintained** | Unsolved learner stub (`exit 1`). |
| `exercises/practice/beer-song/bats-extra.bash` | Shared track helper | Loaded via `load bats-extra`. |

## Reproducing and Validating the Suite

1. **Validate all enabled tests against the reference solution** (in an isolated
   temporary directory created by the validator, leaving the learner stub
   unchanged):

   ```sh
   bin/validate_one_exercise exercises/practice/beer-song
   ```

   `bin/validate_one_exercise` reads `.meta/config.json`, checks that
   `test-beer-song.bats` has exactly one commented skip directive
   (`#[[ $BATS_RUN_SKIPPED == "true" ]] || skip`), copies `.meta/example.awk`
   over `beer-song.awk` inside a `mktemp -d` directory, and executes:

   ```sh
   BATS_RUN_SKIPPED=true bats test-beer-song.bats
   ```

2. **Verify two-copy regeneration equivalence, case mapping, and reference pass**
   (without modifying the working tree):

   ```sh
   python3 tools/course_checks/r06-t052.py
   ```

3. **Run individual anchored cases directly** (inside a temporary copy with
   `.meta/example.awk` copied to `beer-song.awk`):

   ```sh
   gawk -f beer-song.awk -v verse=99   # first_generic_verse
   gawk -f beer-song.awk -v verse=3    # 3rd_last_generic_verse
   gawk -f beer-song.awk -v verse=2    # 2nd_last_generic_verse
   ```

## AWK-Specific Contract Differences vs. `canonical-data.json`

- **CLI variables instead of `startBottles` / `takeDown`:** Single-verse tests
  pass `-v verse=<n>`, and multi-verse tests pass `-v start=<n> -v stop=<m>`.
- **No blank lines between verses:** `canonical-data.json` inserts `""` between
  consecutive verses in multi-verse outputs, whereas `test-beer-song.bats` and
  `.meta/example.awk` emit consecutive verses back-to-back (`2` lines per verse,
  no blank separator line).

## Case-to-Output Mapping (`.meta/tests.toml` -> `test-beer-song.bats`)

All 8 enabled UUIDs in `exercises/practice/beer-song/.meta/tests.toml` map
1-to-1 in canonical order to `@test` blocks in
`exercises/practice/beer-song/test-beer-song.bats`:

| Anchored | `.meta/tests.toml` UUID | `.meta/tests.toml` Description | Canonical Input | `test-beer-song.bats` Case (Lines) | AWK Invocation | Expected Output Summary |
| --- | --- | --- | --- | --- | --- | --- |
| Yes | `5a02fd08-d336-4607-8006-246fe6fa9fb0` | `verse -> single verse -> first generic verse` | `startBottles=99, takeDown=1` | `first_generic_verse` (L4-L13) | `gawk -f beer-song.awk -v verse=99` | 2 lines: `99 bottles ...` / `Take one down and pass it around, 98 bottles of beer on the wall.` |
| Yes | `77299ca6-545e-4217-a9cc-606b342e0187` | `verse -> single verse -> last generic verse` | `startBottles=3, takeDown=1` | `3rd_last_generic_verse` (L15-L24) | `gawk -f beer-song.awk -v verse=3` | 2 lines: `3 bottles ...` / `Take one down and pass it around, 2 bottles of beer on the wall.` |
| Yes | `102cbca0-b197-40fd-b548-e99609b06428` | `verse -> single verse -> verse with 2 bottles` | `startBottles=2, takeDown=1` | `2nd_last_generic_verse` (L26-L35) | `gawk -f beer-song.awk -v verse=2` | 2 lines: `2 bottles ...` / `Take one down and pass it around, 1 bottle of beer on the wall.` |
| No | `b8ef9fce-960e-4d85-a0c9-980a04ec1972` | `verse -> single verse -> verse with 1 bottle` | `startBottles=1, takeDown=1` | `penultimate_verse` (L37-L46) | `gawk -f beer-song.awk -v verse=1` | 2 lines: `1 bottle ...` / `Take it down and pass it around, no more bottles of beer on the wall.` |
| No | `c59d4076-f671-4ee3-baaa-d4966801f90d` | `verse -> single verse -> verse with 0 bottles` | `startBottles=0, takeDown=1` | `verse_with_zero_bottles` (L48-L57) | `gawk -f beer-song.awk -v verse=0` | 2 lines: `No more bottles ...` / `Go to the store and buy some more, 99 bottles of beer on the wall.` |
| No | `7e17c794-402d-4ca6-8f96-4d8f6ee1ec7e` | `lyrics -> multiple verses -> first two verses` | `startBottles=99, takeDown=2` | `first_two_verses` (L59-L70) | `gawk -f beer-song.awk -v start=99 -v stop=98` | 4 lines: verses `99` and `98` without blank line separator. |
| No | `949868e7-67e8-43d3-9bb4-69277fe020fb` | `lyrics -> multiple verses -> last three verses` | `startBottles=2, takeDown=3` | `last_three_verses` (L72-L85) | `gawk -f beer-song.awk -v start=2 -v stop=0` | 6 lines: verses `2`, `1`, and `0` without blank line separator. |
| No | `bc220626-126c-4e72-8df4-fddfc0c3e458` | `lyrics -> multiple verses -> all verses` | `startBottles=99, takeDown=100` | `all_verses` (L87-L294) | `gawk -f beer-song.awk -v start=99 -v stop=0` | 200 lines: verses `99` down to `0` without blank line separator. |
