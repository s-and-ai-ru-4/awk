# R06-T036 Evidence: Comparing Two AWK Approaches for `exercises/practice/acronym`

- **Student:** Yash Jit (`2601010399`)
- **Task:** R06-T036 (Task 3 of 5)
- **Exercise:** `exercises/practice/acronym`
- **Resolved paths from `.meta/config.json`:** solution=`acronym.awk`, test=`test-acronym.bats`, example=`.meta/example.awk`
- **Reference executed cases:** `9` (`9` passed, `0` failed, exit code `0`)
- **Alternative executed cases:** `9` (`9` passed, `0` failed, exit code `0`)
- **Learner stub unsolved & unchanged:** `unsolved=True`, `unchanged=True` (SHA-256: `f24fb8f97ca628345685ef6e78f349d5cfe86bee162f48c84ce2842abed28552`)

## 1. Canonical Test Cases (`tests.toml` / `test-acronym.bats`): Reference vs. Alternative

| # | Test Case | Input Phrase | Expected | Reference Actual | Alternative Actual | Match |
|---|-----------|--------------|----------|------------------|--------------------|-------|
| 1 | `basic` | `Portable Network Graphics` | `PNG` | `PNG` | `PNG` | PASS (Identical) |
| 2 | `lowercase words` | `Ruby on Rails` | `ROR` | `ROR` | `ROR` | PASS (Identical) |
| 3 | `punctuation` | `First In, First Out` | `FIFO` | `FIFO` | `FIFO` | PASS (Identical) |
| 4 | `all caps word` | `GNU Image Manipulation Program` | `GIMP` | `GIMP` | `GIMP` | PASS (Identical) |
| 5 | `punctuation without whitespace` | `Complementary metal-oxide semiconductor` | `CMOS` | `CMOS` | `CMOS` | PASS (Identical) |
| 6 | `very long abbreviation` | `Rolling On The Floor Laughing So Hard That My Dogs Came Over And Licked Me` | `ROTFLSHTMDCOALM` | `ROTFLSHTMDCOALM` | `ROTFLSHTMDCOALM` | PASS (Identical) |
| 7 | `consecutive delimiters` | `Something - I made up from thin air` | `SIMUFTA` | `SIMUFTA` | `SIMUFTA` | PASS (Identical) |
| 8 | `apostrophes` | `Halley's Comet` | `HC` | `HC` | `HC` | PASS (Identical) |
| 9 | `underscore emphasis` | `The Road _Not_ Taken` | `TRNT` | `TRNT` | `TRNT` | PASS (Identical) |

## 2. Extra Edge-Case Inputs Comparison

| # | Category | Input Phrase | Expected | Reference Actual | Alternative Actual | Agree |
|---|----------|--------------|----------|------------------|--------------------|-------|
| 1 | hyphenated phrase | `Liquid-crystal-display monitor` | `LCDM` | `LCDM` | `LCDM` | YES |
| 2 | phrase with apostrophes | `Thank George It's Friday! Don't Worry` | `TGIFDW` | `TGIFDW` | `TGIFDW` | YES |
| 3 | extra whitespace and tabs | `   As   	  Soon 		 As   Possible   ` | `ASAP` | `ASAP` | `ASAP` | YES |
| 4 | underscore emphasis and punctuation | `__Hyper_Text__ -- _Markup_ *Language*!` | `HML` | `HML` | `HML` | YES |
| 5 | leading non-letter after hyphen | `Self-__contained underwater - 'breathing' apparatus` | `SCUBA` | `SCUBA` | `SCUBA` | YES |

## 3. Structural Comparison Verification

- **Normalized AST/token skeletons differ:** `True`
- **Differing structural axes (7 / 7):** `uses_BEGIN_block, sets_FS, iterates_NF_fields, uses_gsub, mutates_fields_dollar_i, uses_length_dollar_0, uses_regex_match_operator`

| Structural Feature | Reference (`.meta/example.awk`) | Alternative (`work/R06-T036/alternative.awk`) |
|--------------------|---------------------------------|-----------------------------------------------|
| `uses_BEGIN_block` | `True` | `False` |
| `sets_FS` | `True` | `False` |
| `iterates_NF_fields` | `True` | `False` |
| `uses_gsub` | `True` | `False` |
| `mutates_fields_dollar_i` | `True` | `False` |
| `uses_length_dollar_0` | `False` | `True` |
| `uses_regex_match_operator` | `False` | `True` |

## 4. Environment & Tool Versions

- **OS:** `Darwin 27.0.0 (arm64) - macOS-27.0.1-arm64-arm-64bit-Mach-O`
- **Python 3:** `Python 3.14.7`
- **GNU Awk (`gawk`):** `GNU Awk 5.4.2, API 4.1, PMA Avon 8-g1, (GNU MPFR 4.2.2, GNU MP 6.3.0)`
- **System `awk`:** `awk version 20200816`
- **Bats:** `Bats 1.14.0`
- **Bash:** `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- **jq:** `jq-1.8.2`
- **Git:** `git version 2.55.0`
