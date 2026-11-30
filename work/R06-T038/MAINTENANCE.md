# Maintenance & Metadata Map: `exercises/practice/rotational-cipher`

## 1. Declared File Map in `exercises/practice/rotational-cipher/.meta/config.json`

Parsing the `files` object of `exercises/practice/rotational-cipher/.meta/config.json` directly (without filename heuristics) yields the following declared paths, all of which resolve strictly inside `exercises/practice/rotational-cipher/`:

| Role (`files.<key>`) | Declared Path in `.meta/config.json` | Repository-Relative Path | Exists Inside Exercise Root | Purpose |
|----------------------|--------------------------------------|--------------------------|-----------------------------|---------|
| `files.solution[0]` | `rotational-cipher.awk` | `exercises/practice/rotational-cipher/rotational-cipher.awk` | `True` | Learner starter stub (unsolved in repository; invokes `exit 1` with `"Implement this solution"`). |
| `files.test[0]` | `test-rotational-cipher.bats` | `exercises/practice/rotational-cipher/test-rotational-cipher.bats` | `True` | Bats test suite executing `gawk -f rotational-cipher.awk -v distance=<k>` across all 10 cases. |
| `files.example[0]` | `.meta/example.awk` | `exercises/practice/rotational-cipher/.meta/example.awk` | `True` | Maintained reference solution using `@load "ordchr"`, `FS = ""`, `OFS = ""`, and modular ASCII shifting. |
| `files.editor` | `[]` (not declared / empty) | *(none)* | *(n/a — optional)* | Optional additional read-only files copied into the test runner directory when present (`jq -r '.files.editor[]?'`). |

### Other Committed Exercise Files in `exercises/practice/rotational-cipher/`
- `exercises/practice/rotational-cipher/bats-extra.bash` — Shared Bats assertion helper loaded by `test-rotational-cipher.bats` (`load bats-extra`).
- `exercises/practice/rotational-cipher/.meta/tests.toml` — Canonical test case UUIDs and descriptions synchronized via `configlet`.
- `exercises/practice/rotational-cipher/.meta/template.j2` — Jinja2 template used by the track test generator (`bin/test_generator.py`) to render `test-rotational-cipher.bats` from problem-specifications canonical data.
- `exercises/practice/rotational-cipher/.docs/instructions.md` & `instructions.append.md` — Problem instructions and the track-specific note explaining GNU Awk's `@load "ordchr"` extension.

---

## 2. How the Runner (`bin/validate_one_exercise`) Finds the Test File and Reference Solution

Reading `bin/validate_one_exercise` line by line shows that the runner **never guesses filenames by pattern matching**; instead, it changes into the exercise directory and queries `.meta/config.json` using `jq`:

1. **Enters the exercise directory and locates `.meta/config.json` (lines 15–18):**
   ```bash
   cd "$1" || die "Cannot cd to $1"
   config=./.meta/config.json
   [[ -f ${config} ]] || die "no $config file: you're in the wrong directory"
   ```
2. **Extracts the learner stub path from `.files.solution[0]` (lines 23–24):**
   ```bash
   stub=$(jq -r '.files.solution[0]' "$config")
   [[ -f ${stub} ]] || die "Missing stub file for $exercise"
   ```
   For `rotational-cipher`, `stub` resolves to `rotational-cipher.awk`.
3. **Extracts the Bats test file path from `.files.test[0]` (lines 26–27):**
   ```bash
   tests=$(jq -r '.files.test[0]' "$config")
   [[ -f ${tests} ]] || die "Missing tests file for $exercise"
   ```
   For `rotational-cipher`, `tests` resolves to `test-rotational-cipher.bats`.
4. **Extracts the maintained reference path from `.files.example[0] // .files.exemplar[0]` (lines 29–30):**
   ```bash
   solution=$(jq -r '.files.example[0] // .files.exemplar[0]' "$config")
   [[ -f ${solution} ]] || die "Missing solution file for $exercise"
   ```
   For practice exercises like `rotational-cipher`, `.files.example[0]` is non-null, so `solution` resolves to `.meta/example.awk` (whereas concept exercises use `.files.exemplar[0]`).
5. **Extracts optional editor files from `.files.editor[]?` (line 33):**
   ```bash
   readarray -t editor_files < <(jq -r '.files.editor[]?' "$config")
   ```
6. **Verify-and-substitute in an ephemeral `mktemp -d` directory (lines 37–58):**
   - Lines 37–41 verify that `${tests}` contains exactly one commented skip directive (`# [[ $BATS_RUN_SKIPPED == "true" ]] || skip`).
   - Lines 51–54 create `dir=$(mktemp -d)` (registered with `trap cleanup EXIT`), copy `${solution}` (`.meta/example.awk`) over `${dir}/${stub}` (`rotational-cipher.awk`), and copy `${tests}`, `bats-extra.bash`, and `${editor_files[@]}` into `${dir}`.
   - Lines 57–58 `cd "${dir}"` and execute `BATS_RUN_SKIPPED=true bats "${tests}"`, so every test in `test-rotational-cipher.bats` runs `gawk -f rotational-cipher.awk ...` against the copied reference solution without modifying the working tree.

---

## 3. Distinction Between Committed Source Files and Generated / Ephemeral Artifacts

| Category | Files / Paths | Lifecycle & Rules |
|----------|---------------|-------------------|
| **Committed & Maintained Source Files** | `exercises/practice/rotational-cipher/.meta/config.json`<br>`exercises/practice/rotational-cipher/.meta/example.awk`<br>`exercises/practice/rotational-cipher/.meta/template.j2`<br>`exercises/practice/rotational-cipher/.meta/tests.toml`<br>`exercises/practice/rotational-cipher/.docs/instructions.md`<br>`exercises/practice/rotational-cipher/.docs/instructions.append.md`<br>`exercises/practice/rotational-cipher/rotational-cipher.awk` *(unsolved stub)*<br>`exercises/practice/rotational-cipher/bats-extra.bash` | Checked into git and maintained across the track. Learner stub `rotational-cipher.awk` must remain unsolved in git. |
| **Committed Track-Generated Test Suite** | `exercises/practice/rotational-cipher/test-rotational-cipher.bats` | Committed in git (`# generated on ...`), but generated from `.meta/template.j2`, `.meta/tests.toml`, and `problem-specifications` via `bin/test_generator.py` — must be updated through its template/metadata source rather than hand-edited. |
| **Runtime Ephemeral Temp Directories** | `mktemp -d` inside `bin/validate_one_exercise`<br>`tempfile.TemporaryDirectory` (`R06-T038-*`) inside `work/R06-T038/check.py` | Created in `/tmp` (or `$TMPDIR`) during validation where `.meta/example.awk` is copied over `rotational-cipher.awk` and where invalid `config.json` fixtures are tested; automatically deleted on process exit. |
| **Task Verification & Evidence Artifacts** | `work/R06-T038/check.py`<br>`work/R06-T038/MAINTENANCE.md`<br>`work/R06-T038/evidence.md`<br>`work/R06-T038/results.json` | Included in the coursework PR to the `s-and-ai-ru-4/awk` organisation fork for grading verification, and must be removed from any later upstream-bound branch. |

---

## 4. Verification of Deliberately Invalid Metadata Fixtures

To prove that `work/R06-T038/check.py` enforces path containment and file existence strictly from `.meta/config.json`, the checker runs three mutated temporary fixtures (while confirming the real `config.json` passes):

| Fixture | Mutated `.meta/config.json` Entry | Expected Failure Reason Prefix | Actual Checker Output |
|---------|-----------------------------------|--------------------------------|-----------------------|
| `missing_reference` | config.json points files.example[0] to non-existent '.meta/missing-example.awk' | `missing_reference (example):` | `missing_reference (example): declared file '.meta/missing-example.awk' does not exist at '/private/var/folders/cg/2qwfh13s50s4vf4bw5jq6_bh0000gn/T/R06-T038-fixture-missing_reference-wp54ta_r/rotational-cipher/.meta/missing-example.awk'` |
| `missing_test` | config.json points files.test[0] to non-existent 'missing-test-rotational-cipher.bats' | `missing_test (test):` | `missing_test (test): declared file 'missing-test-rotational-cipher.bats' does not exist at '/private/var/folders/cg/2qwfh13s50s4vf4bw5jq6_bh0000gn/T/R06-T038-fixture-missing_test-0lvzop7i/rotational-cipher/missing-test-rotational-cipher.bats'` |
| `outside_exercise_path` | config.json points files.example[0] to '../../../bin/validate_one_exercise' (parent traversal) | `outside_exercise_path (example):` | `outside_exercise_path (example): declared path '../../../bin/validate_one_exercise' uses parent traversal or absolute path escaping the exercise directory` |

---

## 5. Tool Versions and Verification Limits

### Tool Versions
- **OS / Kernel:** `Darwin 27.0.0 (arm64) - macOS-27.0.1-arm64-arm-64bit-Mach-O`
- **Python 3:** `Python 3.14.7`
- **GNU Awk (`gawk`):** `GNU Awk 5.4.2, API 4.1, PMA Avon 8-g1, (GNU MPFR 4.2.2, GNU MP 6.3.0)`
- **System `awk`:** `awk version 20200816`
- **Bats:** `Bats 1.14.0`
- **Bash:** `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- **jq:** `jq-1.8.2`
- **Git:** `git version 2.55.0`

### What Could Not Be Verified
- **`configlet` regeneration against remote `problem-specifications`:** Because `test-rotational-cipher.bats` is already up to date with `.meta/tests.toml` (all 10 enabled cases present and passing) and network fetching of `configlet` / `problem-specifications` is not required when no canonical test diff is requested, regeneration via `bin/test_generator.py` was inspected statically rather than re-run against an external `problem-specifications` checkout.
